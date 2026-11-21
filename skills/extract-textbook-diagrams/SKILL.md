---
name: extract-textbook-diagrams
description: >-
  Use when extracting figures, diagrams, schematics, circuits, plots, or illustrations from
  textbook PDFs (vector, raster, scanned/un-OCRed) or EPUBs, generating dual-mode light/dark
  assets, JSON manifests, visual catalogs, or gridded contact sheets for manual cropping.
---

# 📖 Extract Textbook Diagrams & Images

Extract high-resolution diagrams, schematics, charts, and illustrations from PDFs and EPUBs with caption association, whitespace trimming, perceptual deduplication, and dual-mode (`original/` + `inverted/`) export.

---

## 🚀 Quick Start (CLI)

```bash
# Auto-detect PDF/EPUB mode & export dual-mode (original/ + inverted/) figures
python3 <extract-textbook-diagrams-dir>/scripts/extract_textbook.py \
  -i "textbook.pdf" -o "assets/figures" --dual-mode

# Specific page range at 300 DPI
python3 <extract-textbook-diagrams-dir>/scripts/extract_textbook.py \
  -i "textbook.pdf" -o "figures_ch3" -p "130-180" --dpi 300 --dual-mode

# Un-OCRed scanned PDFs: render 0.1-gridded contact sheets, then crop manually
python3 <extract-textbook-diagrams-dir>/scripts/extract_textbook.py \
  -i "scan.pdf" -o "assets/figures" -p "42-45" --contact-sheet
python3 <extract-textbook-diagrams-dir>/scripts/extract_textbook.py \
  -i "scan.pdf" -o "assets/figures" --crop "42:0.1,0.15,0.9,0.55" --dual-mode
```

---

## 🛠️ Command-Line Options

| Option | Shorthand | Default | Description |
| :--- | :---: | :---: | :--- |
| `--input` | `-i` | *(Required)* | Path to textbook file (`.pdf` or `.epub`) |
| `--output` | `-o` | `extracted_diagrams` | Destination directory for images and catalogs |
| `--mode` | `-m` | `auto` | Strategy: `auto`, `scanned`, `vector`, `raster`, `epub`, `all` |
| `--pages` | `-p` | `all` | Page range (`1-20`, `23,25,30-40`, `all`) |
| `--dpi` | | `300` | Rendering resolution for vector/scanned/manual crops |
| `--min-size` | | `100` | Minimum width/height in pixels to ignore tiny icons |
| `--dual-mode` | | `False` | Generate both `original/` (print) and `inverted/` (dark web) assets |
| `--invert` | | `False` | Export inverted dark-mode assets only |
| `--no-trim` | | `False` | Disable automatic whitespace trimming |
| `--no-dedup` | | `False` | Disable perceptual dHash deduplication of logos/banners |
| `--contact-sheet` | | `False` | Render `0.1` fractional grid contact sheets for visual inspection |
| `--crop` | | `[]` | Manual fractional crop `PAGE:x0,y0,x1,y1` (repeatable) |
| `--manifest` | | `figures_manifest.json` | JSON metadata manifest filename |
| `--catalog` | | `diagrams_catalog.md` | Markdown gallery catalog filename |

---

## 🎯 Figure Relevance Tiers & Integration Rules

Rank extracted figures before embedding into study notes:
- **S-Tier**: Core derivations, geometric proofs, state machines, primary algorithms
- **A-Tier**: System architectures, quantitative design plots, performance curves
- **B-Tier**: Supplementary empirical distributions / secondary tables
- **C/D-Tier**: Minor single-component schematics
- **F-Tier**: Publisher logos, decorative borders, watermarks (discard)

**Safety Rules:**
- **AST Safety**: Never insert `<img>` or `![...]` inside ```` ``` ```` code fences or `$$...$$` math blocks; use `MarkdownIntegrationHelper.is_inside_block()`.
- **Dual-Mode Separation**: Keep source Markdown pointing to `original/` so print PDFs stay crisp; let the HTML pipeline swap to `inverted/`.
- **Safe Margins**: Maintain `margin >= 14px` when trimming whitespace so axis labels and thin lines aren't clipped.

---

## 📚 References

- [Extraction Strategies & Error Prevention](./references/extraction_strategies.md)
- [Caption Regex & Parsing Heuristics](./references/caption_heuristics.md)
