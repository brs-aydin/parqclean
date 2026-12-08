# ParqClean: Turkish Text Cleaning for Parquet and Hugging Face Datasets

**English** | [Türkçe](README.tr.md)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Apache Arrow](https://img.shields.io/badge/PyArrow-Parquet-D22128?logo=apache&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging%20Face-Datasets-FFD21E?logo=huggingface&logoColor=black)
![Language](https://img.shields.io/badge/Focus-Turkish%20NLP-E30A17)
![License](https://img.shields.io/badge/License-MIT-green)

**ParqClean** is an interactive Python CLI that cleans text in large **Parquet** files or **Hugging Face** datasets: it strips HTML, normalizes Unicode, repairs broken encodings (mojibake), drops rows with personal data (Turkish national ID numbers) or noise, removes duplicates, and writes a single-column Parquet file (plus optional JSONL) that is **ready for LLM / NLP training**.

It is built for turning raw web, forum or Q&A data into a clean corpus for Turkish LLM pre-training, fine-tuning or RAG.

> 📌 Developed by **Radius Teknoloji**.

---

## Table of contents

- [Why?](#why)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [Features](#features)
- [Installation](#installation)
- [Usage](#usage)
- [Input types](#input-types)
- [Parameters](#parameters)
- [Output format](#output-format)
- [Using it with CommonCrawler](#using-it-with-commoncrawler)
- [Tips and troubleshooting](#tips-and-troubleshooting)
- [Limitations](#limitations)
- [FAQ](#faq)
- [License](#license)

---

## Why?

Turkish text collected from the web, forums or existing datasets can't be used for training as-is. Typical problems:

| Problem | Example | What ParqClean does |
| --- | --- | --- |
| HTML leftovers | `<div><script>…</script>Merhaba</div>` | Removes `script`/`style` blocks and all tags, keeps the text, decodes entities like `&amp;` |
| Broken encoding (mojibake) | `ÅŸ`, `Ä±`, `Ã¼` → `ş`, `ı`, `ü` | `ftfy` + re-decoding attempts via latin-1 / cp1254 / cp1252 |
| Unicode inconsistencies | Full-width letters, composed characters | **NFKC** normalization |
| Personal data (GDPR / KVKK) | Rows containing a valid Turkish national ID (TCKN) | **Validates 11-digit numbers with the TCKN checksum** and drops the row if valid |
| Embedded files / images | base64 blocks of 100+ characters | Drops the row |
| Foreign script / symbol noise | Cyrillic, Chinese or emoji-heavy rows | Drops the row if the out-of-alphabet ratio exceeds a threshold |
| Very short, meaningless rows | `Tamam`, `👍` | Minimum length filter |
| Repeated content | Thousands of copies of the same text | Exact dedup with **BLAKE2b-128** hashes |

Result: a compressed, clean Parquet file with a single `text` column.

**Who is it for?**

- Researchers and ML engineers training Turkish LLMs / language models
- Anyone filtering a Hugging Face dataset by their own quality criteria
- Data teams building corpora from raw sources such as Common Crawl, forums, Q&A or exam data
- Projects that must strip personal data (TCKN) from training data for GDPR / KVKK compliance

---

## Screenshots

**1. Input and options:** every setting is asked with its default; pressing Enter accepts the default.

![ParqClean interactive start screen: input path, output file, minimum length and out-of-alphabet ratio prompts](docs/screenshots/01-ayarlar.png)

**2. Schema preview and column selection:** the schema and sample rows of the first Parquet file are shown; pick the columns to clean by number or name.

![ParqClean schema preview: column names, data types and sample rows](docs/screenshots/02-sema-kolon-secimi.png)

**3. Summary report:** how many rows were kept and how many each filter dropped.

![ParqClean summary report: total, kept and dropped-by-reason row counts](docs/screenshots/03-ozet.png)

> Screenshots are from a real run: 300 Turkish pages collected from the Common Crawl `CC-MAIN-2025-30` snapshot with [CommonCrawler](#using-it-with-commoncrawler) were cleaned with this tool; 298 rows were kept, 1 was dropped for a base64 blob and 1 for its out-of-alphabet ratio. Output size went from 1.09 MB (snappy) to 0.75 MB (zstd). Phone numbers and e-mail addresses are masked for privacy. The interactive prompts are in Turkish; see [Usage](#usage) for English explanations.

---

## How it works

```mermaid
flowchart LR
    A[Parquet file /<br/>folder / glob /<br/>Hugging Face dataset] --> B[Schema + sample<br/>preview]
    B --> C[Column selection<br/>e.g. title,text]
    C --> D[Concatenate columns<br/>per row]
    D --> E[NFKC normalize]
    E --> F[Strip HTML]
    F --> G[Repair mojibake]
    G --> H{Filters}
    H -- short --> X[Dropped]
    H -- base64 --> X
    H -- valid TCKN --> X
    H -- out-of-alphabet ratio --> X
    H -- passed --> I[BLAKE2b dedup]
    I --> J[(clean.parquet<br/>+ clean.jsonl)]
```

For each row, in order:

1. **Concatenation:** values of the selected columns (skipping nulls) are joined with spaces. Selecting `title` + `text` turns title and body into one row.
2. **NFKC normalization:** visually identical but differently encoded characters are unified.
3. **HTML stripping:** `<script>` and `<style>` blocks are removed with their content, other tags are removed as tags only; HTML entities are decoded and extra whitespace and blank lines are collapsed.
4. **Mojibake repair (optional):** `ftfy` is applied if installed; if `Ã`, `Ä`, `Å`, `Â` or `�` remain, re-decoding is attempted via latin-1 → cp1254 → cp1252.
5. **Filters** (the first matching filter is recorded as the drop reason):
   - `short`: cleaned text is shorter than the minimum length
   - `base64`: contains a base64-like block of 100+ characters
   - `tckn`: contains a Turkish national ID that passes the checksum algorithm (random 11-digit numbers are not dropped)
   - `outside_ratio`: the ratio of characters outside Turkish letters, digits, whitespace and punctuation exceeds the threshold
6. **Deduplication:** if the BLAKE2b (128-bit) hash of the cleaned text was seen before, the row is skipped.
7. **Writing:** kept rows are streamed to Parquet (and optionally JSONL) in batches; the dataset is never fully loaded into memory.

---

## Features

- 🔍 **Column preview & selection:** see the schema and sample rows, then decide which columns to clean.
- 📁 **Flexible input:** single file, folder, glob pattern (`data/**/*.parquet`), Hugging Face repo id or URL.
- 🧩 **Multi-column concatenation:** turns columns like `title,text` into a single training text.
- 🧼 **Cleaning:** HTML tags, `script`/`style` blocks, HTML entities, extra whitespace.
- 🔤 **Normalization:** Unicode NFKC + mojibake repair (`ftfy`-powered, optional).
- 🛡️ **Privacy-aware:** drops rows containing valid Turkish national IDs via checksum validation.
- 🇹🇷 **Turkish alphabet filter:** filters foreign-script and symbol noise with a ratio threshold.
- ♻️ **Deduplication:** exact dedup with BLAKE2b-128.
- 💾 **Streaming:** reads and writes in batches; the full dataset never sits in memory.
- 📦 **Outputs:** Parquet with `zstd` / `snappy` / `gzip` + optional JSONL (UTF-8, optional BOM).
- 📊 **Transparent report:** a summary of how many rows each filter dropped.

---

## Installation

**Requirements:** Python 3.10+.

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

| Package | Required? | Purpose |
| --- | --- | --- |
| `pyarrow` | ✅ Yes | Reading/writing Parquet |
| `ftfy` | Optional | Better mojibake repair |
| `huggingface_hub` | Optional | Using Hugging Face datasets directly as input |

---

## Usage

```bash
python parq-cleaner.py
```

The tool asks the following (prompts are in Turkish; the value in brackets is the default, accepted with Enter):

| Prompt | Meaning | Default |
| --- | --- | --- |
| `Girdi (yerel yol / glob / HF repo id / HF URL)` | Input: local path, glob, HF repo id or URL | none |
| `HF glob deseni` | Glob used inside a folder | `**/*.parquet` |
| `Çıkış Parquet dosyası` | Output Parquet file | `clean.parquet` |
| `Ayrıca JSONL çıksın mı?` | JSONL output file (empty = disabled) | `clean.jsonl` |
| `Minimum metin uzunluğu` | Minimum text length | `100` |
| `Initial alphabet dışı karakter oranı eşiği` | Max out-of-alphabet ratio | `0.05` |
| `Parquet sıkıştırma` | Parquet compression | `zstd` |
| `Mojibake düzeltme denensin mi?` | Try mojibake repair? | `y` |
| `JSONL dosyasına UTF-8 BOM eklensin mi?` | Add UTF-8 BOM to JSONL? | `n` |
| `Seçilecek kolon(lar)` | Columns to clean (after schema preview) | auto-suggested |
| `Okuma batch boyutu` | Read batch size | `8192` |

The schema and sample rows are shown before the column prompt; a summary is printed when processing finishes.

> 💡 **Column suggestion:** the default is derived from your file: whichever of `text`, `content`, `body`, `answer`, `konu`, `topic`, `exam`, `sinav`, `title`, `headline`, `description` **exist** are suggested. If none exist, the first string column is suggested. If you enter an invalid column, the tool lists the available columns and asks again.

---

## Input types

| Input | Example | Description |
| --- | --- | --- |
| Single file | `data/train.parquet` | Read directly |
| Folder | `data/` | Searched with the glob from the second prompt (default `**/*.parquet`, i.e. all subfolders) |
| Glob | `data/**/*.parquet` | All matches are processed as one dataset |
| Hugging Face repo id | `user/dataset` | Downloaded to the local cache with `huggingface_hub` |
| Hugging Face URL | `https://huggingface.co/datasets/user/dataset` | Converted to a repo id and downloaded |
| `hf://` path | `hf://datasets/user/dataset` | Converted to a repo id and downloaded |

With multiple files, the schema preview comes from the **first file**; selected columns must exist in every file.

---

## Parameters

| Parameter | Default | Description |
| --- | --- | --- |
| Output Parquet file | `clean.parquet` | Where clean data is written |
| JSONL output | `<parquet name>.jsonl` | Leave empty to skip JSONL |
| Minimum text length | `100` | Rows shorter than this **after cleaning** are dropped |
| Out-of-alphabet ratio | `0.05` | Rows whose share of characters outside Turkish letters/digits/whitespace/punctuation exceeds this are dropped (`0.05` = 5%) |
| Compression | `zstd` | `zstd` (recommended, smallest), `snappy` (fast), `gzip` (compatible) |
| Mojibake repair | `y` | `ftfy` + encoding re-decode attempts |
| JSONL BOM | `n` | `y` for tools that expect a BOM, such as Excel |
| Read batch size | `8192` | Lower it if memory is tight, raise it for speed |

**Allowed alphabet:** Turkish letters `a–z` (including ç, ğ, ı, ö, ş, ü; excluding q/w/x) and their uppercase forms, `0–9`, whitespace and common punctuation (`. , ; : ! ? ' " ( ) [ ] { } - _ / \ @ # % & * + = < > | ~ ^ $ ° © ® … – — “ ” ’ « »`). It is defined in the `INITIAL_ALPHABET` constant at the top of `parq-cleaner.py`; extend it for your language or domain.

---

## Output format

**Parquet** (`clean.parquet`):

| Column | Type | Description |
| --- | --- | --- |
| `text` | `string` | Cleaned, filtered, deduplicated text |

**JSONL** (`clean.jsonl`), one JSON object per line:

```json
{"text": "Cleaned text goes here..."}
```

Read it in Python:

```python
import pyarrow.parquet as pq
table = pq.read_table("clean.parquet")
print(table.num_rows, table["text"][0].as_py()[:200])
```

With Hugging Face `datasets`:

```python
from datasets import load_dataset
ds = load_dataset("parquet", data_files="clean.parquet")["train"]
```

---

## Using it with CommonCrawler

ParqClean forms an end-to-end Turkish corpus pipeline with its companion project **[CommonCrawler](https://github.com/brs-aydin/commoncrawler)**:

```mermaid
flowchart LR
    CC[(Common Crawl<br/>WET archive)] --> RC[CommonCrawler<br/>Turkish detection + dedup]
    RC --> P1[(CC-MAIN-…_tr_0000.parquet<br/>url, text)]
    P1 --> PC[ParqClean<br/>cleaning + PII + quality filters]
    PC --> P2[(clean.parquet<br/>text)]
    P2 --> LLM[LLM pre-training /<br/>fine-tuning / RAG]
```

1. Generate Turkish shards under `out/CC-MAIN-2025-30_tr/` with CommonCrawler.
2. Give ParqClean the folder `out/CC-MAIN-2025-30_tr` (or the pattern `out/CC-MAIN-2025-30_tr/*.parquet`); the column suggestion is `text` automatically.
3. The resulting `clean.parquet` is ready for training.

---

## Tips and troubleshooting

- **Too many rows dropped for `outside_ratio`:** English words and the letters `q`, `w`, `x` are common in web text. Raise the threshold to `0.1`–`0.2` or add those letters to `INITIAL_ALPHABET`.
- **Short-text datasets (Q&A, titles, tweets):** set the minimum length to `20`–`50`.
- **`huggingface_hub yüklü değil` (not installed):** run `pip install -U huggingface_hub`. For gated datasets, run `huggingface-cli login` first.
- **Running out of memory:** lower the batch size (e.g. `2048`). The dedup hash set takes about 16 bytes per unique row plus Python overhead.
- **Turkish characters broken when opening JSONL in Excel:** set the BOM option to `y`.

---

## Limitations

- Deduplication is **exact**; near-duplicates (MinHash) are not detected.
- Filters work per row; if a row contains a valid TCKN, the **whole** row is dropped (no masking).
- Personal data other than TCKN (phone numbers, e-mails, IBANs, addresses) is not filtered in this version.
- Only the `text` column is written; other columns such as source URLs or IDs are not preserved.
- Single-threaded.

---

## FAQ

**What is ParqClean?**
An open-source Python tool that strips HTML from and normalizes Turkish text in Parquet and Hugging Face datasets, repairs mojibake, drops rows containing Turkish national IDs or noise, removes duplicates and produces a clean Parquet/JSONL file ready for LLM training.

**Does it only work for Turkish?**
All filters are language-independent except the alphabet filter, which uses the Turkish character set by default. Change `INITIAL_ALPHABET` to use it for other languages.

**Can I clean a Hugging Face dataset without downloading it?**
The dataset is downloaded to the local cache with `huggingface_hub` and then processed as a stream. Just enter the repo id (`user/dataset`).

**Does the national ID filter also remove random 11-digit numbers?**
No. 11-digit numbers are checked with the TCKN checksum algorithm (10th and 11th digit validation); only rows containing a **valid** TCKN are dropped.

**Does it work with files of millions of rows?**
Yes. Data is read and written in batches, so memory use scales with batch size and the number of unique rows (hash set), not with file size.

**Which tools can read the output?**
The Parquet output works with Hugging Face `datasets`, pandas, Polars, DuckDB and Apache Spark; the JSONL output works directly with most LLM training frameworks.

---

## Project structure

```text
parqclean/
├── parq-cleaner.py     # Interactive cleaning tool
├── requirements.txt    # Dependencies
├── LICENSE             # MIT license
├── docs/screenshots/   # README screenshots
├── README.md           # English documentation
└── README.tr.md        # Turkish documentation
```

---

## License

Released under the [MIT](LICENSE) license. You can use, modify and distribute it freely, including commercially, as long as the license and copyright notice are kept.

---

**Keywords:** Turkish text cleaning, Parquet cleaning, Hugging Face dataset cleaning, LLM data preprocessing, NLP data preparation, Turkish corpus, deduplication, mojibake repair, PII filtering, GDPR, KVKK, PyArrow, Türkçe metin temizleme.

Built by **Barış Aydın** · Radius Teknoloji
