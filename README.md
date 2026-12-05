# 📚 PDF Book Notes & Textbook Diagram Extractor

A two-skill Agent Skill suite and standalone CLI pipeline for turning dense textbook PDFs/EPUBs into rigorous **Markdown (`.md`)**, **Interactive MathJax/Mermaid HTML (`.html`)**, and **Print-Ready PDFs (`.pdf`)**.

---

## ✨ What's Included

| Component | Path | Purpose |
| :--- | :--- | :--- |
| **`pdf-book-notes`** | [`skills/pdf-book-notes/`](skills/pdf-book-notes/SKILL.md) | 6-phase study guide workflow, outline extractor, self-healing LaTeX/Mermaid/list validators, single-pass Pandoc + Chrome PDF compiler, and Headless DOM auditor |
| **`extract-textbook-diagrams`** | [`skills/extract-textbook-diagrams/`](skills/extract-textbook-diagrams/SKILL.md) | High-DPI figure extraction for vector, raster, scanned/OCR PDFs & EPUBs, dual-mode (`original/` + `inverted/`) export, perceptual logo deduplication, and `0.1`-gridded contact sheets |
| **`interview-notes`** | [`skills/interview-notes/`](skills/interview-notes/SKILL.md) | Grounded 3-file interview-prep generator (`NOTES.md` architecture reference, `NOTES1.md` systems concepts deep-dive, `NOTES2.md` adversarial Q&A + scaling math + observability) with sync-update mode and section blueprints |

### Key Engineering Highlights
- **Self-Healing Validators**: Repairs Python non-raw string control bytes (`0x0C` `\frac`, `0x07` `\approx`, `\t` `\text`/`\times`, `\r` `\right`), normalizes `\(...\)` / `\[...\]`, fixes Mermaid v10 syntax hazards, and prevents Pandoc from collapsing tight lists.
- **Safe by Default**: `build_notes_pipeline.py` runs repairs **in memory** during compilation; pass `--in-place` (`--fix`) to write repairs back to your source `.md`.
- **Single-Pass Pandoc + Dual Media**: Compiles Markdown once, swaps `original/` ↔ `inverted/` only when inverted assets exist on disk, and renders print PDFs with high-contrast light syntax blocks and multi-page table headers.
- **Headless Chromium DOM Gate**: Verifies zero `Math input error` blocks, zero Mermaid syntax/blank/duplicate-ID errors, zero missing local images, and zero collapsed list paragraphs.

---

## 🛠️ Prerequisites

- **Python** `>= 3.10`
- **Pandoc** (`>= 2.19` recommended)
- **Google Chrome or Chromium** (for PDF rendering and Headless DOM audit)
- *Note*: Interactive HTML loads MathJax 3, Mermaid 10, and Google Fonts from public CDNs by default (override with `--mathjax-url` / `--mermaid-url` for offline setups).

Install Python dependencies:

```bash
pip install -r requirements.txt
# Optional: OpenCV fallback for un-OCRed scanned PDFs
pip install ".[vision]"
```

---

## 🚀 Standalone CLI Quickstart

### 1. Extract Book Outline & Chapter Page Ranges
```bash
python3 skills/pdf-book-notes/scripts/extract_outline.py -i textbook.pdf --chapter-ranges
python3 skills/pdf-book-notes/scripts/extract_outline.py -i textbook.pdf -s "Profiling" -o outline.json
```

### 2. Extract Dual-Mode Textbook Diagrams
```bash
python3 skills/extract-textbook-diagrams/scripts/extract_textbook.py \
  -i textbook.pdf -p "21-60" -o assets/figures --dual-mode
```

For un-OCRed scans, render `0.1`-gridded contact sheets first, then crop at 300 DPI:
```bash
python3 skills/extract-textbook-diagrams/scripts/extract_textbook.py \
  -i scan.pdf -o assets/figures -p "42-45" --contact-sheet
python3 skills/extract-textbook-diagrams/scripts/extract_textbook.py \
  -i scan.pdf -o assets/figures --crop "42:0.1,0.15,0.9,0.55" --dual-mode
```

### 3. Size Figures Individually & Compile Notes to HTML & Print PDF
```bash
# Inspect aspect/density-based widths & optionally render a visual contact sheet
python3 skills/pdf-book-notes/scripts/size_figures.py -i NOTES.md --contact-sheet figures.png
python3 skills/pdf-book-notes/scripts/size_figures.py -i NOTES.md --write

# Compile HTML & PDF (or size in-memory during build)
python3 skills/pdf-book-notes/scripts/build_notes_pipeline.py \
  -i NOTES.md --title "Course Name — Master Study Guide" --size-figures
```

Useful flags:
- `--in-place` / `--fix` — persist auto-repairs and figure widths back to `NOTES.md`
- `--size-figures` / `--resize-figures` / `--figure-manifest FILE` — apply per-figure `{width=NN%}` sizing
- `--skip-pdf` / `--skip-dom` — faster HTML-only or offline iteration
- `--toc` — include Pandoc Table of Contents
- `--dump-formulas formulas.md` — extract display equations into a Markdown matrix

---

## 🤖 Installing as Agent Skills

Copy or symlink the skill folders under `skills/` into your agent's skills directory (e.g. `~/.agents/skills/`, `~/.claude/skills/`, or `~/.gemini/config/skills/`):

```bash
mkdir -p ~/.agents/skills
cp -r skills/pdf-book-notes skills/extract-textbook-diagrams skills/interview-notes ~/.agents/skills/
```

---

## 🧪 Running Tests

```bash
pip install -e ".[dev]"
pytest tests -v
```

---

## 📄 License

[MIT](LICENSE)
