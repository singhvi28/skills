---
name: pdf-book-notes
description: >-
  Use when asked to create comprehensive study guides, exam notes, lecture notes, textbook summaries,
  step-by-step derivations, solved numerical suites, or formula sheets from textbook PDFs or Markdown notes,
  or when compiling technical Markdown into MathJax/Mermaid HTML and print-ready PDFs.
---

# 📚 PDF Book Notes & Master Study Guide Generator

Transform dense textbooks into rigorous, publication-ready study guides across **Markdown (`.md`)**, **Interactive Web (`.html`)**, and **Print-Ready Document (`.pdf`)**.

---

## ⚡ 6-Phase Workflow

1. **Outline Discovery & Page Mapping** → `scripts/extract_outline.py`
2. **Deep Concept & Derivation Synthesis** → First-principles theory, step-by-step proofs, SI/domain parameter tables
3. **Solved Numerical Problem Suite** → Symbolic formula first, explicit substitution, physical interpretation
4. **S/A-Tier Diagram Integration & Per-Figure Sizing** → Sibling `extract-textbook-diagrams` skill (or Mermaid / manual crops), then `scripts/size_figures.py`
5. **Master Formula & Cheat Sheet Reference** → Consolidated equation matrix + constants + scaling rules
6. **Multi-Format Build & DOM Audit** → `scripts/build_notes_pipeline.py` (MD → HTML → PDF)

---

## 🚀 Phase-by-Phase Execution

### Phase 1: Outline Discovery & Page Mapping
Extract the PDF's Table of Contents and map syllabus topics to exact page ranges before reading chapters:

```bash
python3 <pdf-book-notes-dir>/scripts/extract_outline.py -i "textbook.pdf" --chapter-ranges
python3 <pdf-book-notes-dir>/scripts/extract_outline.py -i "textbook.pdf" -s "<topic>" -o "outline.json"
```

### Phase 2: Deep Concept & Derivation Synthesis
- **Anti-Shallow Policy**: Never write generic summaries. Capture every theorem, algorithm, model, and architectural trade-off at textbook depth.
- **Complete Proofs**: State the scenario/assumptions and governing starting equations, show **every intermediate algebraic step**, box the final equation in `$$ ... $$`, and follow with a parameter table (with SI or domain units).
- **Programmatic Authoring**: If assembling Markdown via Python, **always use raw multiline strings (`r"""..."""`)** so `\frac`, `\right`, `\approx`, and `\text` are never mangled into ASCII control bytes (`0x0C`, `\r`, `0x07`, `\t`).
- **Math & Mermaid Hygiene**: Use `$...$` / `$$...$$` (never `\(...\)` or `\[...\]`), escape currency amounts as `\$100` (prevents MathJax delimiter inversion), never nest `$...$` inside `\text{...}`, and follow the Mermaid v10 rules in [10-Point Quality Standards](./references/quality_standards.md): always use HTML `<sub>`/`<sup>` (never raw `_`/`^` like `SS_total` or `MS_error`), use `<br/>` line breaks in long node labels, and use `flowchart LR` (vertical leaf stack) instead of wide `flowchart TD` for decision trees with $\ge 5$ leaf nodes so text remains large and legible.

### Phase 3: Solved Numerical Problem Suite
For every core model/unit, include worked problems in this exact order:
1. **Problem Statement** (all inputs, geometry, constraints)
2. **Given Parameters** (blank line before `-` list; include unit/dB conversions)
3. **Step-by-Step Solution** (state the **complete symbolic formula first** before plugging in numbers)
4. **Physical / Engineering Interpretation**

### Phase 4: S/A-Tier Diagram Integration
If the sibling **`extract-textbook-diagrams`** skill is available, extract dual-mode figures (`original/` for PDF, `inverted/` for HTML):

```bash
python3 <extract-textbook-diagrams-dir>/scripts/extract_textbook.py \
  -i "textbook.pdf" -p "<page_range>" -o "assets/figures" --dual-mode
```

- **Un-OCRed Scanned PDFs** (`text_len == 0`): Render `0.1`-gridded contact sheets (`--contact-sheet`) to inspect coordinates, then crop at 300 DPI (`--crop PAGE:x0,y0,x1,y1 --dual-mode`).
- **Fallback**: If `extract-textbook-diagrams` is unavailable, render clean Mermaid diagrams or embed cropped figures directly.
- **AST Safety**: **Never** insert `<div...><img...>` or `![...]` inside fenced code blocks (` ``` `) or display math (`$$...$$`). Use `MarkdownSafetyHelper.safe_insert()` from `scripts/utils.py` or insert strictly at top-level paragraph boundaries.

#### Per-Figure Custom Sizing (required before the PDF build)

A single global `max-height` makes every tall diagram dominate a page; a single `max-width` makes dense diagrams unreadable. Size **each** figure from its own aspect ratio and visual density, and persist the result as Pandoc attributes:

```bash
# 1. Inspect: shows aspect, density, current vs suggested width, and final height in inches
python3 <pdf-book-notes-dir>/scripts/size_figures.py -i "NOTES.md"

# 2. Optional visual review
python3 <pdf-book-notes-dir>/scripts/size_figures.py -i "NOTES.md" --contact-sheet figures.png

# 3. Persist {width=NN%} for figures that don't have one yet
python3 <pdf-book-notes-dir>/scripts/size_figures.py -i "NOTES.md" --write

# 4. Retune every figure, or hand-tune specific outliers via a manifest
python3 <pdf-book-notes-dir>/scripts/size_figures.py -i "NOTES.md" --write --force
python3 <pdf-book-notes-dir>/scripts/size_figures.py -i "NOTES.md" --manifest figure_sizes.json --write
```

- **Heuristic**: ranks each figure's edge density (text/label transitions) and ink coverage, then combines that with aspect ratio. Dense or near-square figures are capped to a shorter height; simple wide diagrams may run 75–83% width because their vertical cost is low. Output is always capped at the image's native size, so nothing is upscaled.
- **Target budget**: mean figure height ≈ 2.2 in, tallest ≤ ~3.5 in on a Letter page. Anything over ~4 in will feel like a page-filling graphic and should be tightened.
- **Manual overrides**: use a JSON manifest for dashboards/screenshots (needs width for tiny UI text), photos (can be smaller), or exceptions the heuristic gets wrong. `{"p278_*": {"width": 35}, "p281_*": {"height_in": 2.9}}`.
- **Markdown syntax**: the script writes `![caption](assets/figures/original/fig.png){width=55%}`. Pandoc keeps the width through the HTML (`inverted/`) and PDF (`original/`) asset swap.
- **CSS contract**: the header template must **not** declare `width: auto` on `img` (it overrides the per-image attribute). Keep `height: auto`, `max-width: 85%`, and a safety `max-height`. On screen, cap at `min(85%, 600px)` so figures never upscale past their native resolution.

### Phase 5: Master Formula & Cheat Sheet Reference
End the guide with a consolidated **Master Formula Reference Matrix** grouped by unit/topic (split `>10`-row formula tables into thematic sub-tables for clean PDF pagination), plus constants and scaling laws. You can also extract raw equations via `--dump-formulas formulas.md`.

### Phase 6: Multi-Format Build & Headless DOM Audit
Compile and verify `.html` and `.pdf` in a single command:

```bash
python3 <pdf-book-notes-dir>/scripts/build_notes_pipeline.py \
  -i "NOTES.md" \
  --title "Course Name — Master Study Guide"
```

- **Safe by Default**: `build_notes_pipeline.py` auto-repairs LaTeX control bytes, Mermaid hazards, and tight list spacing **in memory** during compilation; pass `--in-place` (or `--fix`) to persist repairs back to `NOTES.md`.
- **Per-Figure Sizing**: `--size-figures` adds widths only where missing, `--resize-figures` recomputes every figure, and `--figure-manifest FILE` applies hand-tuned overrides. Sizing runs in memory before Pandoc; add `--in-place` to persist the resulting `{width=NN%}` attributes.
- **Single-Pass Pandoc + Dual Assets**: Compiles HTML with `inverted/` diagrams (falling back to `original/` if inverted assets don't exist) and PDF via Headless Chrome/Chromium strictly with `original/` diagrams.
- **Automated Gate**: `DOMRenderValidator` audits local image paths, MathJax (`mjx-error`, leaked `$$`), Mermaid (syntax errors, blank containers, duplicate SVG IDs), and collapsed Pandoc lists, exiting non-zero on failure.

---

## 📚 References & Templates

- [10-Point Quality Standards](./references/quality_standards.md) — Canonical LaTeX, Mermaid v10, Markdown list, and print-PDF rules
- [Per-Figure Sizing Script](./scripts/size_figures.py) — Aspect/density-based `{width=NN%}` planner with manifest overrides
- [Figure Size Manifest Example](./templates/figure_sizes.example.json) — `{pattern: {width | height_in}}` override format
- [Academic Prompt Blueprints](./references/prompt_blueprints.md) — Reusable synthesis sub-prompts
- [Standard Notes Template](./templates/notes_template.md)
- [Formula Sheet Template](./templates/formula_sheet_template.md)
- [HTML Header & Print CSS](./templates/html_header.html)
