# 🔍 Caption Heuristics & Regular Expressions

This reference documents the regex patterns and rules used to detect, parse, and associate figure captions in academic textbooks.

---

## 1. Supported Caption Formats

The extractor supports standard and publisher-specific numbering formats:

| Format Pattern | Example | Parsed ID | Parsed Caption Text |
| :--- | :--- | :--- | :--- |
| `Figure X.Y: Text` | `Figure 2.1: Timing Diagram` | `fig_2_1` | `Timing Diagram` |
| `Figure X-Y. Text` | `Figure 2-3. SRAM memory cell` | `fig_2_3` | `SRAM memory cell` |
| `Figure X.Y - Text` | `Figure 3.1 - Hexagonal cellular cluster` | `fig_3_1` | `Hexagonal cellular cluster` |
| `Fig. X.Y(a) Text` | `Fig. 4.12(a) Full-bridge converter` | `fig_4_12a` | `Full-bridge converter` |
| `Diagram X: Text` | `Diagram 5: State Machine` | `fig_5` | `State Machine` |
| `Scheme X.Y. Text` | `Scheme 1.2. Synthesis Route` | `fig_1_2` | `Synthesis Route` |
| `Plate X: Text` | `Plate 3: Geological Cross-section` | `fig_3` | `Geological Cross-section` |
| `Abb. X.Y: Text` | `Abb. 3.1: Blockschaltbild` | `fig_3_1` | `Blockschaltbild` |

---

## 2. Distinction from In-Text Sentence References

To prevent capturing running sentences such as *"Figure 2-3 shows an MOS cell..."* or *"As seen in Figure 4.1..."*, the parser enforces:
- Post-identifier punctuation delimiters (`:`, `.`, `–`, `—`, `-`).
- Subfigure tags e.g. `(a)`.
- Negative lookahead for English sentence verbs (`shows`, `illustrates`, `depicts`, `is`, `are`, `presents`, etc.) when no punctuation delimiter is present.

---

## 3. Multi-Line Caption Merging & Subfigure Aggregation

Captions that wrap over 2 to 4 lines are automatically reconstructed by:
- Checking the vertical gap between subsequent OCR blocks ($\le 18$ pt).
- Checking left alignment indentation ($\le 80$ pt).
- Confirming that continuation text is not a new prose paragraph (using prose density filter).
- Aggregating subfigure descriptions such as `(a) First stage`, `(b) Second stage`.
