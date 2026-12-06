# 🛡️ 10-Point Academic Rigor & Quality Standards

Canonical checklist for every generated study guide, covering mathematical rigor, LaTeX safety, Mermaid v10+ syntax, AST safety, and multi-format print/web compilation.

## Contents
- [1. Mathematical Derivations & LaTeX Hygiene](#1-mathematical-derivations--latex-hygiene)
- [2. Parameter Tables with Units](#2-parameter-tables-with-units)
- [3. Syllabus & Topic Alignment](#3-syllabus--topic-alignment)
- [4. Solved Numerical Problem Suite](#4-solved-numerical-problem-suite)
- [5. High-Resolution S/A-Tier Diagrams & Per-Figure Sizing](#5-high-resolution-sa-tier-diagrams--per-figure-sizing)
- [6. AST-Safe Markdown Insertion](#6-ast-safe-markdown-insertion)
- [7. Dual Light/Dark Media Pipeline](#7-dual-lightdark-media-pipeline)
- [8. Interactive Mermaid v10+ Diagrams](#8-interactive-mermaid-v10-diagrams)
- [9. Master Formula Reference Cheat Sheet](#9-master-formula-reference-cheat-sheet)
- [10. Multi-Format Publication & Headless DOM Audit](#10-multi-format-publication--headless-dom-audit)

---

### 1. Mathematical Derivations & LaTeX Hygiene
- **Zero Omissions**: Never skip steps or use hand-waving phrases (*"after algebraic manipulation"*, *"it can easily be shown"*).
- **Explicit Assumptions**: State coordinate frames, boundary conditions, and Taylor/small-angle approximations.
- **Dimensional Homogeneity**: Verify both sides of every equation share identical physical/domain units.
- **Raw String Mandate (`r"""..."""`)**: Python generator scripts must strictly use raw multiline strings; standard `"""..."""` turns `\frac` into Form Feed (`0x0C`), `\approx` into Bell (`0x07`), `\right`/`\rfloor` into `\r`, and `\text`/`\times` into `\t`.
- **Currency Dollar Sign Escaping**: Escape monetary amounts outside math blocks as `\$100,000` or `&#36;100,000` so MathJax never pairs a currency `$` with a later inline `$...$` and inverts the entire document.
- **No Nested `$` in `\text{...}`**: Write `\text{14.5 vCPUs}` instead of `\text{$14.5$ vCPUs}`.
- **Standard Pandoc Delimiters**: Use `$...$` and `$$...$$` (never `\(...\)` or `\[...\]`).

### 2. Parameter Tables with Units
- Follow every major equation with a Markdown table defining all variables, Greek symbols, and units (e.g., $\text{W}, \text{m}, \text{Hz}, \text{s}, \text{bytes}, \text{FLOP/s}$).

### 3. Syllabus & Topic Alignment
- Cross-reference the extracted book outline against the user's syllabus so every required theorem, model, and trade-off is covered.

### 4. Solved Numerical Problem Suite
- Structure every worked problem as: **Problem Statement** $\to$ **Given Parameters** $\to$ **Complete Symbolic Formula** $\to$ **Step-by-Step Substitution** $\to$ **Final Value with Units** $\to$ **Physical / Engineering Interpretation**.

### 5. High-Resolution S/A-Tier Diagrams & Per-Figure Sizing
- Prioritize **S-Tier** (core derivations, geometry, state transitions) and **A-Tier** (system architectures, quantitative plots) figures at $300+\text{ DPI}$ with complete labels and captions.
- **Size every included figure individually** with `scripts/size_figures.py`; do not rely on one global `max-height`. Persist the result as `![caption](path){width=NN%}` in the Markdown.
- **Height budget**: mean figure height $\approx 2.2\text{ in}$, tallest $\le 3.5\text{ in}$ (Letter, 0.5 in margins). Figures over $\approx 4\text{ in}$ read as page-filling graphics and make the PDF jarring to scroll.
- **Density-aware**: dense label-heavy or near-square figures get a tighter height cap; simple wide diagrams can run 75–83% width because they cost little vertical space. Screenshots/dashboards need extra width (use a manifest override if the heuristic under-sizes them).
- **Never upscale**: cap each width at the image's native resolution. The template must not set `width: auto` on `img` (that overrides the per-image attribute); keep `height: auto`, `max-width: 85%`, and a safety `max-height`. On screen, cap at `min(85%, 600px)`.

### 6. AST-Safe Markdown Insertion
- Never insert `<div...><img...>` or `![...]` inside fenced code blocks (` ``` `) or display math (`$$...$$`, `\begin{...}...\end{...}`). Insert strictly at top-level paragraph boundaries.

### 7. Dual Light/Dark Media Pipeline
- Keep Markdown pointing to `original/` assets for portable viewing.
- HTML uses `inverted/` assets with dark container styling (falling back to `original/` if inverted files are absent).
- Print PDF strictly uses `original/` light-background assets.

### 8. Interactive Mermaid v10+ Diagrams
- **No Raw LaTeX or Numeric `#` Entities**: Mermaid renders HTML, not MathJax. Always use `<sub>`/`<sup>` and UTF-8 (`ε<sub>r</sub>`, `SS<sub>total</sub>`, `MS<sub>error</sub>`, `F<sub>AB</sub>`, `X̂<sub>k</sub>`, `≤`, `→`) instead of raw underscore/caret syntax (`SS_total`, `MS_error`, `ε_r`, `d^-2`, `X_{N-1}`) or numeric entities (`&#770;`) in **both** node labels and edge labels.
- **Double-Quote Edge Labels with Special Characters**: Always quote pipe edge labels containing `(`, `)`, `:`, `/`, `,`, `<`, or `>`: `-->|"Syscalls: clone, cgroups"|`.
- **Deterministic Unique SVG IDs**: Render sequentially via `mermaid.render(\`mermaid-diagram-\${i}\`, text)` (never `mermaid.run()` under Chrome `--virtual-time-budget`, which freezes `Date.now()` and stacks diagrams).
- **No Bare `&` or `|` in Node Labels**: Write `[A and B]` (or quote `"A & B"`) and `[Capacity: 80GB &bull; 3.35 TB/s]`.
- **No Semicolons (`;`) in Sequence Notes or Messages**: Replace `;` with ` - ` or `, `.
- **No `<placeholder>` Angle Brackets**: Write `[R1_IP]` instead of `<R1_IP>` so HTML parsers don't treat placeholders as unclosed tags.
- **No Nested Colons in `stateDiagram-v2` Transitions**: Use `=` or `-` in transition descriptions (e.g., `Running --> Failed: RestartPolicy = Never`).
- **No Reserved `sequenceDiagram` Participant IDs**: Avoid `Loop`, `End`, `Alt`, `Else`, `Opt`, `Par`, `Rect`, `Note`, `Break`, `Critical`; use safe aliases like `EV`.
- **Explicit Subgraph IDs**: Use `subgraph id ["Title"]` with valid directional edges.
- **Readable Orientation for Wide Trees**: For decision trees with $\ge 5$ leaf nodes, use `flowchart LR` (stacking leaves vertically) with `<br/>` line breaks in long labels instead of `flowchart TD`, so Mermaid never shrinks wide horizontal rows into unreadable tiny text.

### 9. Master Formula Reference Cheat Sheet
- Group all key equations by unit/topic at the end of the guide. Split `>10`-row formula tables into thematic sub-tables so Chromium PDF pagination keeps headings anchored without blank-page gaps.

### 10. Multi-Format Publication & Headless DOM Audit
- **Markdown List & Horizontal-Rule Spacing**: Always leave a blank line before `-` or `1.` lists following prose, `where:`, `**Solution:**`, or closing `$$` so Pandoc `-f markdown` never collapses lists into `<p>`. Always leave a blank line after `---` horizontal rules before `#` headings so Pandoc never parses the following section (and its Mermaid diagrams) as a multiline table.
- **Table & Callout Hygiene**: Ensure even inline backticks per line (unclosed backticks break pipe tables) and write callouts as bold blockquotes (`> **Key Insight:** ...`) rather than literal `[!NOTE]` markers.
- **Screen vs. Print CSS**: Use `@media screen` dark syntax blocks (`#0f172a` / `#e2e8f0`) with scrollable wide equations, reset Pandoc's default `table { display: block; overflow-x: auto; }` to `table { display: table; overflow: visible; }` + `tbody { margin-top: 0; }` inside a `.table-wrap` (`overflow-x: auto; overflow-y: visible;`) so stacked MathJax fractions never spawn vertical table scrollbars, and use `@media print` light syntax blocks (`#f8fafc` / `#0f172a`) with `page-break-inside: auto` on `table`, `tr { break-inside: avoid }`, `thead { display: table-header-group }`, and `h1..h4 { break-after: avoid }`.
- **Headless DOM Gate**: `build_notes_pipeline.py` runs `DOMRenderValidator` to verify zero MathJax errors, zero Mermaid errors/blank containers/duplicate SVG IDs, zero collapsed lists, and zero missing local images.
