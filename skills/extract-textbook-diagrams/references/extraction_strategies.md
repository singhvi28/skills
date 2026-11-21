# 📚 Textbook Diagram & Image Extraction Strategies

Internal mechanisms, error-prevention protocols, and integration rules for `extract-textbook-diagrams`.

---

## 1. Document Architecture Detection

| Architecture | Characteristics | Extraction Strategy |
| :--- | :--- | :--- |
| **Native Vector PDF** | Digital text; diagrams are vector paths & labels | `PDFVectorExtractor`: Union-Find path clustering + 300 DPI clip |
| **Native Raster PDF** | Digital text; embedded bitmap streams (PNG/JPEG) | `PDFRasterExtractor`: extracts raw streams, deduplicates via dHash, pairs captions |
| **Scanned/OCR PDF** | Full-page bitmap with overlaid OCR text layer | `PDFScannedExtractor`: isolates region between prose paragraphs and caption |
| **Un-OCRed Scanned PDF** | Full-page bitmap with no OCR text | `--contact-sheet` + `--crop` (or OpenCV morphology fallback if installed) |
| **EPUB / XHTML** | Structured web-based book archive | `EPUBExtractor`: parses `<figure>`, `<figcaption>`, `<img>` tags |

---

## 2. Layout & Bounding Box Heuristics

1. **Caption Discovery**: Matches figure tags (`Figure 2.1:`, `Fig. 3-4.`, `Scheme 1`) and merges wrapped multi-line captions.
2. **Column Boundaries**: Distinguishes left-column, right-column, and full-width spanning figures.
3. **Prose Separation**: Filters running body text from short diagram labels using word density and stopword overlap (`is_prose_paragraph()`).
4. **Alpha-Safe Trimming & Inversion**: Composites transparent PNGs onto white before autocropping (`margin >= 14px`) or inverting colors so transparent dark-text graphics never turn into solid white blocks.

---

## 3. Critical Pitfalls & Rules

- **Fenced Code & Display Math**: Never insert figure HTML inside ```` ``` ```` blocks or `$$...$$` math environments; verify with `MarkdownIntegrationHelper.is_inside_block()`.
- **Dual Light/Dark Separation**: Keep Markdown pointing to `original/` for print PDFs; HTML pipelines swap to `inverted/` when inverted assets exist.
- **Perceptual Logo Filtering**: `ImageHelper.is_duplicate()` uses dHash Hamming distance (`<= 3`) across pages to suppress repeated publisher headers/logos.

---

## 4. Figure Relevance Tier Ranking (S–F)

| Tier | Description | Examples |
| :---: | :--- | :--- |
| **S** | **Foundational Core Models**: Core derivations, proofs, primary architectures. | Memory hierarchy diagram, Two-Ray geometry, B-Tree split |
| **A** | **Architecture & Design Charts**: System pipelines, quantitative trade-off curves. | Roofline performance plot, Erlang B chart, Event loop flow |
| **B** | **Supplementary / Empirical Data**: Secondary scatter plots, case-study measurements. | Benchmark distributions, sensitivity sweeps |
| **C / D** | **Minor Components**: Generic single-block schematics or basic waveforms. | Simple buffer diagram, standard interface pinout |
| **F** | **Non-Diagram Elements**: Publisher logos, decorative art, page borders. | O'Reilly/Pearson colophons, chapter ornaments |
