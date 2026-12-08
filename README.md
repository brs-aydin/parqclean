# ParqClean — Parquet ve Hugging Face Veri Setleri için Türkçe Metin Temizleme Aracı

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Apache Arrow](https://img.shields.io/badge/PyArrow-Parquet-D22128?logo=apache&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging%20Face-Datasets-FFD21E?logo=huggingface&logoColor=black)
![Dil](https://img.shields.io/badge/Odak-T%C3%BCrk%C3%A7e%20NLP-E30A17)
![Lisans](https://img.shields.io/badge/Lisans-MIT-green)

**ParqClean**, büyük **Parquet** dosyalarındaki veya **Hugging Face** veri setlerindeki metinleri; HTML'den arındıran, Unicode olarak normalize eden, bozuk karakter kodlamasını (mojibake) onaran, kişisel veri (TC Kimlik No) ve gürültü içeren satırları eleyen, tekrarları silen ve sonucu **LLM / NLP eğitimine hazır** tek kolonlu bir Parquet (ve isteğe bağlı JSONL) dosyası olarak yazan, interaktif bir Python komut satırı aracıdır.

Türkçe dil modeli (LLM) ön-eğitimi, ince ayar (fine-tuning) veya RAG için ham web/forum/soru-cevap verisini temiz bir korpusa dönüştürmek isteyenler için tasarlanmıştır.

> 📌 Bu uygulama **Radius Teknoloji** tarafından geliştirilmiştir.

---

## İçindekiler

- [Ne işe yarar?](#ne-işe-yarar)
- [Ekran görüntüleri](#ekran-görüntüleri)
- [Nasıl çalışır? (Temizleme hattı)](#nasıl-çalışır-temizleme-hattı)
- [Özellikler](#özellikler)
- [Kurulum](#kurulum)
- [Kullanım](#kullanım)
- [Girdi türleri](#girdi-türleri)
- [Parametreler](#parametreler)
- [Çıktı formatı](#çıktı-formatı)
- [CommonCrawler ile birlikte kullanım](#commoncrawler-ile-birlikte-kullanım)
- [İpuçları ve sorun giderme](#ipuçları-ve-sorun-giderme)
- [Sınırlamalar](#sınırlamalar)
- [Sık sorulan sorular](#sık-sorulan-sorular)
- [English summary](#english-summary)
- [Lisans](#lisans)

---

## Ne işe yarar?

Web'den, forumlardan veya hazır veri setlerinden toplanan Türkçe metinler doğrudan model eğitiminde kullanılamaz. Tipik sorunlar şunlardır:

| Sorun | Örnek | ParqClean ne yapar? |
| --- | --- | --- |
| HTML artıkları | `<div><script>…</script>Merhaba</div>` | `script`/`style` bloklarını ve tüm etiketleri siler, metni korur, `&amp;` gibi HTML varlıklarını çözer |
| Bozuk karakter kodlaması (mojibake) | `ÅŸ`, `Ä±`, `Ã¼` → `ş`, `ı`, `ü` | `ftfy` + latin-1 / cp1254 / cp1252 yeniden çözümleme denemesi |
| Unicode tutarsızlıkları | Tam genişlikli harfler, birleşik karakterler | **NFKC** normalizasyonu |
| Kişisel veri (KVKK) | Geçerli TC Kimlik Numarası içeren satırlar | 11 haneli sayıları **TCKN algoritmasıyla doğrular**, geçerliyse satırı eler |
| Gömülü dosya / görsel verisi | 100+ karakterlik base64 blokları | Satırı eler |
| Yabancı dil / sembol gürültüsü | Kiril, Çince, emoji ağırlıklı satırlar | Türkçe alfabe dışı karakter oranı eşiği aşılırsa eler |
| Çok kısa, anlamsız satırlar | `Tamam`, `👍` | Minimum uzunluk filtresi |
| Tekrarlanan içerik | Aynı metnin binlerce kopyası | **BLAKE2b-128** hash ile birebir tekrarları siler |

Sonuç: Tek bir `text` kolonundan oluşan, sıkıştırılmış, temiz bir Parquet dosyası.

**Kimler için?**

- Türkçe LLM / dil modeli eğiten araştırmacılar ve ML mühendisleri
- Hugging Face'teki bir veri setini kendi kalite kriterlerine göre süzmek isteyenler
- Common Crawl, forum, soru-cevap veya sınav verisi gibi ham kaynaklardan korpus hazırlayan veri ekipleri
- Eğitim verisinden kişisel verileri (TCKN) ayıklamak zorunda olan, KVKK'ya dikkat eden projeler

---

## Ekran görüntüleri

**1. Girdi ve seçenekler:** Araç tüm ayarları varsayılanlarıyla birlikte sorar; Enter'a basmak varsayılanı kabul eder.

![ParqClean interaktif başlangıç ekranı: girdi yolu, çıktı dosyası, minimum uzunluk ve alfabe dışı oran eşiği soruları](docs/screenshots/01-ayarlar.png)

**2. Şema önizleme ve kolon seçimi:** İlk Parquet dosyasının şeması ve örnek satırları gösterilir; temizlenecek kolonları numara veya isimle seçersiniz.

![ParqClean şema önizleme ekranı: kolon adları, veri tipleri ve örnek satırlar](docs/screenshots/02-sema-kolon-secimi.png)

**3. Özet rapor:** Kaç satırın kabul edildiği ve her filtrenin kaç satırı elediği raporlanır.

![ParqClean özet raporu: toplam, kabul edilen ve nedenine göre elenen satır sayıları](docs/screenshots/03-ozet.png)

> Ekran görüntüleri gerçek bir çalıştırmadan alınmıştır: [CommonCrawler](#commoncrawler-ile-birlikte-kullanım) ile Common Crawl `CC-MAIN-2025-30` snapshot'ından çekilen 300 Türkçe sayfa bu araçla temizlenmiş; 298 satır kabul edilmiş, 1 satır base64 bloğu ve 1 satır alfabe dışı karakter oranı nedeniyle elenmiştir. Çıktı boyutu 1,09 MB'tan (snappy) 0,75 MB'a (zstd) inmiştir. Görsellerdeki telefon numarası ve e-posta adresleri gizlilik için maskelenmiştir.

---

## Nasıl çalışır? (Temizleme hattı)

```mermaid
flowchart LR
    A[Parquet dosyası /<br/>klasör /<br/>Hugging Face dataset] --> B[Şema + örnek<br/>önizleme]
    B --> C[Kolon seçimi<br/>ör. title,text]
    C --> D[Kolonları satır bazında<br/>birleştir]
    D --> E[NFKC normalize]
    E --> F[HTML temizliği]
    F --> G[Mojibake düzeltme]
    G --> H{Filtreler}
    H -- kısa --> X[Elendi]
    H -- base64 --> X
    H -- geçerli TCKN --> X
    H -- alfabe dışı oran --> X
    H -- geçti --> I[BLAKE2b dedup]
    I --> J[(clean.parquet<br/>+ clean.jsonl)]
```

Her satır için sırasıyla:

1. **Birleştirme:** Seçilen kolonların değerleri (boş olanlar atlanarak) aralarına boşluk konularak tek metne dönüştürülür. Örneğin `title` + `text` seçilirse başlık ve gövde tek satır olur.
2. **NFKC normalizasyonu:** Görsel olarak aynı ama farklı kodlanmış karakterler tek biçime indirilir.
3. **HTML temizliği:** `<script>` ve `<style>` blokları içerikleriyle birlikte, diğer etiketler yalnızca etiket olarak silinir; HTML varlıkları çözülür, fazla boşluk ve boş satırlar sadeleştirilir.
4. **Mojibake düzeltme (opsiyonel):** `ftfy` kuruluysa uygulanır; metinde hâlâ `Ã`, `Ä`, `Å`, `Â` veya `�` varsa latin-1 → cp1254 → cp1252 sırasıyla yeniden çözümleme denenir.
5. **Filtreler** (ilk takılan filtre elenme nedeni olarak sayılır):
   - `short`: Temizlenmiş metin minimum uzunluktan kısa
   - `base64`: 100 karakter veya daha uzun base64 benzeri blok içeriyor
   - `tckn`: Kontrol hanesi algoritmasından geçen **geçerli** bir TC Kimlik Numarası içeriyor (rastgele 11 haneli sayılar elenmez)
   - `outside_ratio`: Türkçe harfler, rakamlar, boşluk ve noktalama dışındaki karakterlerin oranı eşikten yüksek
6. **Tekrar silme:** Temizlenmiş metnin BLAKE2b (128-bit) özeti daha önce görüldüyse satır atlanır.
7. **Yazma:** Kabul edilen satırlar batch'ler hâlinde akış olarak Parquet'e (ve istenirse JSONL'e) yazılır; tüm veri belleğe alınmaz.

---

## Özellikler

- 🔍 **Kolon önizleme & seçim:** Şemayı ve örnek satırları görüp hangi kolonların temizleneceğine siz karar verirsiniz.
- 📁 **Esnek girdi:** Tek dosya, klasör, glob deseni (`data/**/*.parquet`), Hugging Face repo id'si veya URL'si.
- 🧩 **Çoklu kolon birleştirme:** `title,text` gibi birden çok kolonu tek eğitim metnine dönüştürür.
- 🧼 **Temizleme:** HTML etiketleri, `script`/`style` blokları, HTML varlıkları, fazla boşluklar.
- 🔤 **Normalizasyon:** Unicode NFKC + mojibake onarımı (`ftfy` destekli, opsiyonel).
- 🛡️ **KVKK dostu:** Geçerli TCKN içeren satırları algoritmik doğrulamayla eler.
- 🇹🇷 **Türkçe alfabe filtresi:** Yabancı alfabe ve sembol gürültüsünü oran eşiğiyle süzer.
- ♻️ **Deduplikasyon:** BLAKE2b-128 ile birebir tekrar silme.
- 💾 **Akış (streaming) işleme:** Batch batch okur ve yazar; veri setinin tamamı belleğe yüklenmez.
- 📦 **Çıktılar:** `zstd` / `snappy` / `gzip` sıkıştırmalı Parquet + isteğe bağlı JSONL (UTF-8, istenirse BOM'lu).
- 📊 **Şeffaf rapor:** Her filtrenin kaç satırı elediğini gösteren özet.

---

## Kurulum

**Gereksinimler:** Python 3.10 veya üzeri.

```bash
git clone https://github.com/brs-aydin/parqclean.git
cd parqclean

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

| Paket | Zorunlu mu? | Ne için? |
| --- | --- | --- |
| `pyarrow` | ✅ Evet | Parquet okuma/yazma |
| `ftfy` | Opsiyonel | Mojibake düzeltmenin daha başarılı olması için |
| `huggingface_hub` | Opsiyonel | Hugging Face dataset'lerini doğrudan girdi olarak kullanmak için |

---

## Kullanım

```bash
python parq-cleaner.py
```

Araç sırasıyla şunları sorar (köşeli parantez içindeki değer varsayılandır, Enter ile kabul edilir):

```text
Parquet Metin Temizleyici — Kolon Önizleme & Seçim (Parquet + JSONL)
Girdi (yerel yol / glob / HF repo id / HF URL): data/ham_veri.parquet
HF glob deseni (yalnız HF klasörü için, örn. **/*.parquet) [varsayılan: **/*.parquet]:
Çıkış Parquet dosyası [varsayılan: clean.parquet]:
Ayrıca JSONL çıksın mı? (dosya adı ver; boş=devre dışı) [varsayılan: clean.jsonl]:
Minimum metin uzunluğu [varsayılan: 100]:
Initial alphabet dışı karakter oranı eşiği (0.05=%5) [varsayılan: 0.05]:
Parquet sıkıştırma (zstd/snappy/gzip) [varsayılan: zstd]:
Mojibake düzeltme denensin mi? (y/n) [varsayılan: y]:
JSONL dosyasına UTF-8 BOM eklensin mi? (y/n) [varsayılan: n]:
```

Ardından şema ve örnek satırlar gösterilir, kolon seçimi ve batch boyutu sorulur, işlem tamamlanınca özet basılır.

> 💡 **Kolon önerisi:** Varsayılan değer dosyanıza göre otomatik belirlenir: `text`, `content`, `body`, `answer`, `konu`, `topic`, `exam`, `sinav`, `title`, `headline`, `description` kolonlarından dosyada **bulunanlar** önerilir. Hiçbiri yoksa ilk metin (string) kolonu önerilir. Geçersiz bir kolon girerseniz araç mevcut kolonları listeleyip tekrar sorar.

---

## Girdi türleri

| Girdi | Örnek | Açıklama |
| --- | --- | --- |
| Tek dosya | `data/train.parquet` | Doğrudan okunur |
| Klasör | `data/` | İçinde ikinci sorudaki glob deseni (varsayılan `**/*.parquet`, yani tüm alt klasörler) ile arama yapılır |
| Glob | `data/**/*.parquet` | Eşleşen tüm dosyalar tek veri seti gibi işlenir |
| Hugging Face repo id | `kullanici/veri-seti` | `huggingface_hub` ile yerel önbelleğe indirilir |
| Hugging Face URL | `https://huggingface.co/datasets/kullanici/veri-seti` | Repo id'ye çevrilip indirilir |
| `hf://` yolu | `hf://datasets/kullanici/veri-seti` | Repo id'ye çevrilip indirilir |

Birden çok dosya verildiğinde şema önizlemesi **ilk dosyadan** yapılır; seçilen kolonların tüm dosyalarda bulunması gerekir.

---

## Parametreler

| Parametre | Varsayılan | Açıklama |
| --- | --- | --- |
| Çıkış Parquet dosyası | `clean.parquet` | Temiz verinin yazılacağı dosya |
| JSONL çıktısı | `<parquet adı>.jsonl` | Boş bırakılırsa JSONL üretilmez |
| Minimum metin uzunluğu | `100` | Temizlik **sonrası** karakter sayısı bundan kısaysa satır elenir |
| Alfabe dışı oran eşiği | `0.05` | Türkçe harf/rakam/boşluk/noktalama dışı karakter oranı bu değeri aşarsa satır elenir (`0.05` = %5) |
| Sıkıştırma | `zstd` | `zstd` (önerilen, küçük dosya), `snappy` (hızlı), `gzip` (uyumlu) |
| Mojibake düzeltme | `y` | `ftfy` + kodlama yeniden çözümleme denemesi |
| JSONL BOM | `n` | Excel gibi BOM bekleyen araçlar için `y` |
| Okuma batch boyutu | `8192` | Bellek kısıtlıysa küçültün, hız için büyütün |

**İzinli alfabe:** `a–z` Türkçe harfler (ç, ğ, ı, ö, ş, ü dahil, q/w/x hariç), büyük harfleri, `0–9`, boşluk karakterleri ve yaygın noktalama işaretleri (`. , ; : ! ? ' " ( ) [ ] { } - _ / \ @ # % & * + = < > | ~ ^ $ ° © ® … – — “ ” ’ « »`). Tanım `parq-cleaner.py` dosyasının başındaki `INITIAL_ALPHABET` sabitindedir; kendi dil veya alan ihtiyacınıza göre genişletebilirsiniz.

---

## Çıktı formatı

**Parquet** (`clean.parquet`):

| Kolon | Tip | Açıklama |
| --- | --- | --- |
| `text` | `string` | Temizlenmiş, filtrelenmiş, tekrarsız metin |

**JSONL** (`clean.jsonl`), satır başına bir JSON nesnesi:

```json
{"text": "Temizlenmiş metin burada yer alır..."}
```

Çıktıyı Python'da okumak için:

```python
import pyarrow.parquet as pq
tablo = pq.read_table("clean.parquet")
print(tablo.num_rows, tablo["text"][0].as_py()[:200])
```

Hugging Face `datasets` ile:

```python
from datasets import load_dataset
ds = load_dataset("parquet", data_files="clean.parquet")["train"]
```

---

## CommonCrawler ile birlikte kullanım

ParqClean, kardeş proje **[CommonCrawler](https://github.com/brs-aydin/commoncrawler)** ile uçtan uca bir Türkçe korpus hattı oluşturur:

```mermaid
flowchart LR
    CC[(Common Crawl<br/>WET arşivi)] --> RC[CommonCrawler<br/>Türkçe tespiti + dedup]
    RC --> P1[(CC-MAIN-…_tr_0000.parquet<br/>url, text)]
    P1 --> PC[ParqClean<br/>temizlik + KVKK + kalite filtresi]
    PC --> P2[(clean.parquet<br/>text)]
    P2 --> LLM[LLM ön-eğitim /<br/>fine-tuning / RAG]
```

1. CommonCrawler ile `out/CC-MAIN-2025-30_tr/` altına Türkçe shard'lar üretin.
2. ParqClean'de girdi olarak `out/CC-MAIN-2025-30_tr` klasörünü (veya `out/CC-MAIN-2025-30_tr/*.parquet` desenini) verin; kolon önerisi otomatik olarak `text` gelir.
3. Ortaya çıkan `clean.parquet` doğrudan eğitime hazırdır.

---

## İpuçları ve sorun giderme

- **Çok fazla satır `outside_ratio` nedeniyle eleniyor:** Web verisinde İngilizce kelimeler ve `q`, `w`, `x` harfleri yaygındır. Eşiği `0.1`–`0.2` aralığına çekin veya `INITIAL_ALPHABET`'e bu harfleri ekleyin.
- **Kısa veri seti (soru-cevap, başlık, tweet):** Minimum uzunluğu `20`–`50` yapın.
- **`huggingface_hub yüklü değil`:** `pip install -U huggingface_hub` çalıştırın. Özel (gated) veri setleri için önce `huggingface-cli login` yapın.
- **Bellek yetmiyor:** Okuma batch boyutunu küçültün (ör. `2048`). Tekrar silme için tutulan hash kümesi satır başına yaklaşık 16 bayt + Python ek yükü kadar yer kaplar.
- **Excel'de JSONL'de Türkçe karakterler bozuk:** BOM seçeneğini `y` yapın.

---

## Sınırlamalar

- Tekrar silme **birebir (exact)** eşleşmeye dayanır; neredeyse aynı metinleri (near-duplicate, MinHash) yakalamaz.
- Filtreler satır bazındadır; bir satırda geçerli TCKN varsa satırın **tamamı** elenir (maskeleme yapılmaz).
- TCKN dışındaki kişisel veriler (telefon, e-posta, IBAN, adres) bu sürümde filtrelenmez.
- Çıktıya yalnızca `text` kolonu yazılır; kaynak URL veya kimlik gibi diğer kolonlar korunmaz.
- Tek iş parçacığıyla (single-thread) çalışır.

---

## Sık sorulan sorular

**ParqClean nedir?**
Parquet ve Hugging Face veri setlerindeki Türkçe metinleri HTML'den arındırıp normalize eden, mojibake'i onaran, TCKN içeren ve gürültülü satırları eleyen, tekrarları silen ve LLM eğitimine hazır temiz bir Parquet/JSONL üreten açık kaynak bir Python aracıdır.

**Sadece Türkçe için mi çalışır?**
Filtrelerin tamamı dil bağımsızdır, yalnızca alfabe filtresi varsayılan olarak Türkçe karakter setini kullanır. `INITIAL_ALPHABET` değiştirilerek başka diller için de kullanılabilir.

**Hugging Face'teki bir veri setini indirmeden temizleyebilir miyim?**
Veri seti `huggingface_hub` ile yerel önbelleğe indirilir, ardından akış olarak işlenir. Repo id'sini (`kullanici/veri-seti`) girmeniz yeterlidir.

**TC Kimlik Numarası filtresi rastgele 11 haneli sayıları da siler mi?**
Hayır. 11 haneli sayılar TCKN kontrol hanesi algoritmasıyla (10. ve 11. hane doğrulaması) kontrol edilir; yalnızca **geçerli** bir TCKN içeren satırlar elenir.

**Milyonlarca satırlık dosyalarla çalışır mı?**
Evet. Veri batch'ler hâlinde okunup yazıldığı için bellek kullanımı veri boyutuyla değil, batch boyutu ve benzersiz satır sayısıyla (hash kümesi) orantılıdır.

**Çıktıyı hangi araçlarla kullanabilirim?**
Parquet çıktısı Hugging Face `datasets`, pandas, Polars, DuckDB ve Apache Spark ile; JSONL çıktısı ise çoğu LLM eğitim çatısıyla doğrudan uyumludur.

---

## English summary

**ParqClean** is an interactive Python CLI that cleans text columns in large **Parquet** files or **Hugging Face datasets** for **LLM / NLP training**, with a focus on **Turkish**. It previews the schema, lets you pick and concatenate columns, then streams every row through: Unicode NFKC normalization, HTML stripping, mojibake repair (`ftfy` + re-decoding), and filters for minimum length, long base64 blobs, **valid Turkish national ID numbers (TCKN)** and out-of-alphabet character ratio. Exact duplicates are removed with BLAKE2b-128 hashes. Output is a single-column (`text`) Parquet file (`zstd`/`snappy`/`gzip`) plus optional JSONL, along with a per-filter drop report. Pairs with **[CommonCrawler](https://github.com/brs-aydin/commoncrawler)** to build a Turkish web corpus end-to-end from Common Crawl.

```bash
pip install -r requirements.txt
python parq-cleaner.py
```

---

## Proje yapısı

```text
parqclean/
├── parq-cleaner.py     # Interaktif temizleme aracı
├── requirements.txt    # Bağımlılıklar
├── LICENSE             # MIT lisansı
├── docs/screenshots/   # README ekran görüntüleri
└── README.md
```

---

## Lisans

[MIT](LICENSE) lisansı ile dağıtılır. Ticari kullanım dahil serbestçe kullanabilir, değiştirebilir ve dağıtabilirsiniz; tek koşul lisans ve telif bildiriminin korunmasıdır.

---

**Anahtar kelimeler:** Türkçe metin temizleme, Parquet temizleme, Hugging Face dataset temizleme, LLM veri ön işleme, NLP veri hazırlama, Türkçe korpus, deduplikasyon, mojibake düzeltme, KVKK, TCKN filtreleme, PyArrow, Turkish text cleaning, LLM data preprocessing.

Geliştiren: **Radius Teknoloji** · Barış Aydın
