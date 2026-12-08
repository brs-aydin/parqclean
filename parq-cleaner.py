#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Parquet metin temizleyici (kolon önizleme & seçimli) — Interaktif
- HF dataset veya yerel dosya/klasör/glob
- Önce şema ve örnek veriyi gösterir; kullanıcı kolon(ları) seçer
- Seçilen kolonlar birleştirilip temizlenir/filtrelenir
- Çıktı: Parquet + (opsiyonel) JSONL
"""

import os
import re
import sys
import glob
import unicodedata
import hashlib
import json
from html import unescape
from typing import Tuple, Set, Optional, Iterator, List, Sequence

# Hugging Face dataset (opsiyonel)
try:
    from huggingface_hub import snapshot_download
    HF_AVAILABLE = True
except Exception:
    HF_AVAILABLE = False

# ftfy (opsiyonel, mojibake düzeltme)
try:
    from ftfy import fix_text as ftfy_fix
    FTFY_AVAILABLE = True
except Exception:
    FTFY_AVAILABLE = False

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

# Windows'ta (cp1252/cp1254 konsol veya dosyaya yönlendirme) Türkçe karakterlerde çökmesin
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# -------- Initial alphabet (TR + noktalama + rakam + boşluk) --------
TURKISH_LETTERS = (
    "abcçdefgğhıijklmnoöprsştuüvyz"
    "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ"
)
DIGITS = "0123456789"
WHITESPACE = " \t\n\r\f\v"
PUNCT = r""".,;:!?'"()[]{}-_/\\@#%&*+=<>\|~`^$°©®…–—”“’‚‚«»"""
INITIAL_ALPHABET = set(TURKISH_LETTERS + DIGITS + WHITESPACE + PUNCT)

# --------------------------- Regex’ler ---------------------------
RE_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
RE_STYLE  = re.compile(r"<style\b[^>]*>.*?</style>", re.IGNORECASE | re.DOTALL)
RE_TAGS   = re.compile(r"<[^>]+>")
RE_BASE64_LONG = re.compile(r"(?:[A-Za-z0-9+/=]{100,})")
RE_11DIGIT = re.compile(r"(?<!\d)(\d{11})(?!\d)")
LOSS_CHAR = "�"

# --------------------------- Yardımcılar ---------------------------
def ask(prompt: str, default: Optional[str]) -> str:
    msg = f"{prompt}"
    if default:
        msg += f" [varsayılan: {default}]"
    msg += ": "
    try:
        val = input(msg).strip()
    except EOFError:
        return default or ""
    return val if val != "" else (default or "")

def parse_float(v: str, fb: float) -> float:
    try: return float(v)
    except: return fb

def parse_int(v: str, fb: int) -> int:
    try: return int(v)
    except: return fb

def nfkc_normalize(s: str) -> str:
    return unicodedata.normalize("NFKC", s)

def strip_html_keep_text(s: str) -> str:
    if "<" in s and ">" in s:
        s = RE_SCRIPT.sub(" ", s)
        s = RE_STYLE.sub(" ", s)
        s = RE_TAGS.sub(" ", s)
    s = unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()

def try_mojibake_fixes(s: str) -> str:
    out = s
    if FTFY_AVAILABLE:
        out = ftfy_fix(out)
    if (LOSS_CHAR in out) or ("Ã" in out) or ("Ä" in out) or ("Å" in out) or ("Â" in out):
        for enc in ("latin-1", "cp1254", "cp1252"):
            try:
                out = out.encode(enc, errors="strict").decode("utf-8", errors="strict")
                break
            except Exception:
                pass
    return out

def contains_long_base64_blob(s: str) -> bool:
    return RE_BASE64_LONG.search(s) is not None

def contains_valid_tckn(s: str) -> bool:
    for m in RE_11DIGIT.finditer(s):
        t = m.group(1)
        if t[0] == "0":
            continue
        d = [int(c) for c in t]
        d10 = (((d[0]+d[2]+d[4]+d[6]+d[8]) * 7) - (d[1]+d[3]+d[5]+d[7])) % 10
        if d10 != d[9]:
            continue
        d11 = (sum(d[:10])) % 10
        if d11 != d[10]:
            continue
        return True
    return False

def outside_ratio(s: str, allowed: Set[str]) -> float:
    if not s: return 1.0
    total = 0; outside = 0
    for ch in s:
        if ch == "\u200b":
            continue
        total += 1
        if ch not in allowed:
            outside += 1
    return (outside/total) if total else 1.0

def clean_and_filter(
    text: str,
    min_len: int,
    max_outside_ratio: float,
    allowed_alphabet: Set[str],
    use_mojibake_fix: bool = True,
) -> Tuple[bool, str, Optional[str]]:
    if text is None:
        return (False, "", "none")
    s = nfkc_normalize(str(text))
    s = strip_html_keep_text(s)
    if use_mojibake_fix:
        s = try_mojibake_fixes(s)
    if len(s) < min_len:
        return (False, "", "short")
    if contains_long_base64_blob(s):
        return (False, "", "base64")
    if contains_valid_tckn(s):
        return (False, "", "tckn")
    if outside_ratio(s, allowed_alphabet) > max_outside_ratio:
        return (False, "", "outside_ratio")
    return (True, s, None)

# -------- Girdi çözümleme: yerel / HF --------
def resolve_input_to_local_root(input_hint: str) -> str:
    if os.path.exists(input_hint):
        return os.path.abspath(input_hint)

    # Glob deseni (ör. data/**/*.parquet): HF repo id'si sanılmasın, olduğu gibi genişletilsin
    if ("*" in input_hint) or ("?" in input_hint):
        return input_hint

    is_hf = (
        input_hint.startswith("https://huggingface.co/datasets/")
        or input_hint.startswith("hf://datasets/")
        or ("/" in input_hint and not input_hint.startswith("http"))
    )
    if not is_hf:
        print(f"[!] Girdi yolu bulunamadı: {input_hint}")
        sys.exit(1)
    if not HF_AVAILABLE:
        print("[!] huggingface_hub yüklü değil. `pip install -U huggingface_hub` ile kurun.")
        sys.exit(1)

    if input_hint.startswith("https://huggingface.co/datasets/"):
        parts = input_hint.replace("https://huggingface.co/datasets/", "").strip("/").split("/")
        repo_id = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
    elif input_hint.startswith("hf://datasets/"):
        parts = input_hint.replace("hf://datasets/", "").strip("/").split("/")
        repo_id = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
    else:
        repo_id = input_hint

    print(f"[*] HF repo indiriliyor: {repo_id}")
    local_dir = snapshot_download(repo_id=repo_id, repo_type="dataset", local_dir_use_symlinks=False)
    resolved = os.path.abspath(local_dir)
    print(f"[+] HF snapshot: {resolved}")
    return resolved

def expand_to_parquet_file_list(root_or_pattern: str, hf_glob: str) -> List[str]:
    paths: List[str] = []
    if ("*" in root_or_pattern) or ("?" in root_or_pattern):
        paths = glob.glob(root_or_pattern, recursive=True)
    elif os.path.isfile(root_or_pattern) and root_or_pattern.lower().endswith(".parquet"):
        paths = [root_or_pattern]
    elif os.path.isdir(root_or_pattern):
        pattern = hf_glob.strip() if hf_glob.strip() else "**/*.parquet"
        search_pattern = os.path.join(root_or_pattern, pattern)
        paths = glob.glob(search_pattern, recursive=True)

    paths = [os.path.abspath(p) for p in paths if p.lower().endswith(".parquet") and os.path.isfile(p)]
    if not paths:
        raise FileNotFoundError(
            f"Parquet dosyası bulunamadı.\n- Yol/pattern: {root_or_pattern}\n- Glob: {hf_glob}"
        )
    return paths

# -------- Kolon önizleme & seçim --------
def preview_schema_and_samples(first_file: str, sample_rows: int = 5) -> List[str]:
    """
    İlk dosyanın şemasını ve sınırlı sayıda örnek satırı gösterir.
    Dönen değer: tüm kolon adları (şemadaki sıra).
    """
    pf = pq.ParquetFile(first_file)
    schema = pf.schema_arrow
    names = list(schema.names)

    print("\n=== ŞEMA (ilk dosya) ===")
    for i, (n, f) in enumerate(zip(names, schema)):
        print(f"[{i}] {n} : {f.type}")

    # Örnekleri göstermek için ilk row-group'tan küçük bir dilim alalım
    print("\n=== ÖRNEK SATIRLAR (ilk dosya) ===")
    cols_to_show = names[: min(6, len(names))]  # çok kalabalık olmasın
    # okuma: az satır
    table = pf.read_row_group(0, columns=cols_to_show)
    limit = min(sample_rows, table.num_rows)
    for r in range(limit):
        row_parts = []
        for c, arr in zip(cols_to_show, table.columns):
            try:
                val = arr[r].as_py()
            except Exception:
                val = None
            row_parts.append(f"{c}={repr(val)[:120]}")
        print(f"- {', '.join(row_parts)}")
    if table.num_rows > limit:
        print(f"... ({table.num_rows - limit} satır daha var)")
    return names

DEFAULT_TEXT_COLUMN_CANDIDATES = (
    "text", "content", "body", "answer", "konu", "topic",
    "exam", "sinav", "title", "headline", "description",
)

def suggest_default_columns(first_file: str, names: List[str]) -> str:
    """
    Varsayılan kolon önerisi: bilinen metin kolonlarından dosyada bulunanlar.
    Hiçbiri yoksa ilk string kolon, o da yoksa ilk kolon.
    """
    present = [c for c in DEFAULT_TEXT_COLUMN_CANDIDATES if c in names]
    if present:
        return ",".join(present)
    schema = pq.ParquetFile(first_file).schema_arrow
    for f in schema:
        if pa.types.is_string(f.type) or pa.types.is_large_string(f.type):
            return f.name
    return names[0] if names else ""

def parse_column_selection(user_input: str, names: List[str]) -> List[str]:
    """
    '1,3,5' veya 'answer,topic' gibi girdiyi kolon isimlerine çevirir.
    """
    tokens = [t.strip() for t in user_input.split(",") if t.strip()]
    selected: List[str] = []
    for t in tokens:
        if t.isdigit():
            idx = int(t)
            if idx < 0 or idx >= len(names):
                raise ValueError(f"Geçersiz kolon index: {idx}")
            selected.append(names[idx])
        else:
            if t not in names:
                raise ValueError(f"Geçersiz kolon adı: {t}")
            selected.append(t)
    # tekrarları at
    return list(dict.fromkeys(selected))

# -------- Batch okuyucu: seçili kolonlardan birleşik metin üret --------
def iter_text_batches(
    files: List[str],
    selected_cols: List[str],
    batch_size: int
) -> Iterator[List[str]]:
    """
    Her batch'te seçili kolonları birlikte okur ve satır bazında birleştirip
    Python string listesi döndürür.
    """
    if not selected_cols:
        raise ValueError("Seçili kolon yok.")
    # Tek dosya ise ParquetFile.iter_batches
    if len(files) == 1:
        pf = pq.ParquetFile(files[0])
        schema = pf.schema_arrow
        for c in selected_cols:
            if c not in schema.names:
                raise ValueError(f"[HATA] '{c}' kolonu dosyada yok. ({files[0]})")
        for b in pf.iter_batches(columns=selected_cols, batch_size=batch_size):
            # b: RecordBatch
            # Her satır için kolonları string'e çevirip birleştir
            cols = [b.column(i).to_pylist() for i in range(len(selected_cols))]
            out = []
            for row_vals in zip(*cols):
                parts = [str(x) for x in row_vals if x is not None]
                out.append(" ".join(parts))
            yield out
        return

    # Çoklu dosya → dataset
    dataset = ds.dataset(files, format="parquet")
    for c in selected_cols:
        if c not in dataset.schema.names:
            raise ValueError(f"[HATA] '{c}' kolonu dataset'te yok.")
    scanner = dataset.scanner(columns=selected_cols, batch_size=batch_size)
    for b in scanner.to_batches():
        cols = [b.column(i).to_pylist() for i in range(len(selected_cols))]
        out = []
        for row_vals in zip(*cols):
            parts = [str(x) for x in row_vals if x is not None]
            out.append(" ".join(parts))
        yield out

# -------- Ana iş: Parquet + JSONL eşzamanlı yaz --------
def process_parquet(
    text_rows_iter: Iterator[List[str]],
    output_parquet_path: str,
    output_jsonl_path: Optional[str],
    min_len: int = 100,
    max_outside_ratio: float = 0.05,
    compression: str = "zstd",
    use_mojibake_fix: bool = True,
    write_jsonl_bom: bool = False,
) -> None:
    seen_hashes: Set[bytes] = set()
    kept = 0
    dropped = {"short":0, "base64":0, "tckn":0, "outside_ratio":0, "none":0}
    total = 0

    writer = None
    jsonlf = None
    try:
        if output_jsonl_path:
            jsonlf = open(output_jsonl_path, "w", encoding="utf-8", newline="\n")
            if write_jsonl_bom:
                jsonlf.write("\ufeff")  # UTF-8 BOM

        for out_texts in text_rows_iter:
            # Temizle/filtrele + dedup
            cleaned_rows = []
            for raw in out_texts:
                total += 1
                ok, cleaned, reason = clean_and_filter(
                    raw,
                    min_len=min_len,
                    max_outside_ratio=max_outside_ratio,
                    allowed_alphabet=INITIAL_ALPHABET,
                    use_mojibake_fix=use_mojibake_fix,
                )
                if not ok:
                    if reason in dropped:
                        dropped[reason] += 1
                    continue
                h = hashlib.blake2b(cleaned.encode("utf-8"), digest_size=16).digest()
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                kept += 1
                cleaned_rows.append(cleaned)

            if not cleaned_rows:
                continue

            table = pa.table({"text": pa.array(cleaned_rows, type=pa.string())})
            if writer is None:
                writer = pq.ParquetWriter(
                    output_parquet_path,
                    schema=table.schema,
                    compression=compression,
                    use_dictionary=True,
                )
            writer.write_table(table)

            if jsonlf is not None:
                # satır başına JSON
                for s in cleaned_rows:
                    # json.dumps tüm kontrol karakterlerini doğru kaçışlar; Türkçe karakterler okunur kalır
                    jsonlf.write(json.dumps({"text": s}, ensure_ascii=False) + "\n")

    finally:
        if writer is not None:
            writer.close()
        if jsonlf is not None:
            jsonlf.close()

    print("\n=== ÖZET ===")
    print(f"Toplam satır      : {total}")
    print(f"Kabul edilen      : {kept}")
    print(f"Elendi (kısa)     : {dropped['short']}")
    print(f"Elendi (base64)   : {dropped['base64']}")
    print(f"Elendi (TCKN)     : {dropped['tckn']}")
    print(f"Elendi (oran>%s)  : {dropped['outside_ratio']}" % max_outside_ratio)

# --------------------------- CLI ---------------------------
def main():
    print("Parquet Metin Temizleyici — Kolon Önizleme & Seçim (Parquet + JSONL)")

    # 1) Girdi ve temel seçenekler
    input_hint = ask("Girdi (yerel yol / glob / HF repo id / HF URL)", None).strip()
    while not input_hint:
        print("[!] Girdi boş olamaz.")
        input_hint = ask("Girdi (yerel yol / glob / HF repo id / HF URL)", None).strip()

    hf_glob = ask("HF glob deseni (yalnız HF klasörü için, örn. **/*.parquet)", "**/*.parquet")

    out_parquet = ask("Çıkış Parquet dosyası", "clean.parquet")
    suggested_jsonl = os.path.splitext(out_parquet)[0] + ".jsonl"
    out_jsonl = ask("Ayrıca JSONL çıksın mı? (dosya adı ver; boş=devre dışı)", suggested_jsonl)
    if out_jsonl.strip() == "":
        out_jsonl = None

    min_len = parse_int(ask("Minimum metin uzunluğu", "100"), 100)
    max_outside_ratio = parse_float(ask("Initial alphabet dışı karakter oranı eşiği (0.05=%5)", "0.05"), 0.05)
    compression = ask("Parquet sıkıştırma (zstd/snappy/gzip)", "zstd")
    use_mojibake_fix = ask("Mojibake düzeltme denensin mi? (y/n)", "y").lower().startswith("y")
    write_jsonl_bom = ask("JSONL dosyasına UTF-8 BOM eklensin mi? (y/n)", "n").lower().startswith("y")

    # 2) Dosyaları çöz
    local_root = resolve_input_to_local_root(input_hint)
    files = expand_to_parquet_file_list(local_root, hf_glob=hf_glob)

    # 3) Şema & örnek göster, kolonları seçtir
    names = preview_schema_and_samples(files[0], sample_rows=5)
    default_cols = suggest_default_columns(files[0], names)
    print("\nİpucu: Numara veya isimle seçim yapabilirsin. Örn: 'answer,topic' ya da '1,3'")
    while True:
        sel_inp = ask("Seçilecek kolon(lar) (virgülle)", default_cols)
        try:
            selected_cols = parse_column_selection(sel_inp, names)
            if selected_cols:
                break
            print("[!] En az bir kolon seçmelisin.")
        except ValueError as e:
            print(f"[!] {e}. Mevcut kolonlar: {', '.join(names)}")
    print(f"Seçilen kolonlar: {selected_cols}")

    # 4) Batch iteratörü: seçilen kolonlardan metin oluştur
    batch_size = parse_int(ask("Okuma batch boyutu", "8192"), 8192)
    text_iter = iter_text_batches(files, selected_cols=selected_cols, batch_size=batch_size)

    # 5) İşle ve yaz
    print("\nİşlem başlıyor...")
    process_parquet(
        text_rows_iter=text_iter,
        output_parquet_path=out_parquet,
        output_jsonl_path=out_jsonl,
        min_len=min_len,
        max_outside_ratio=max_outside_ratio,
        compression=compression,
        use_mojibake_fix=use_mojibake_fix,
        write_jsonl_bom=write_jsonl_bom,
    )
    print("\nBitti. ✅")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nİptal edildi.")
