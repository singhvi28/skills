#!/usr/bin/env python3
"""
Scanned Textbook Diagram Extractor.
Extracts diagrams, schematics, and plots from scanned textbooks using
caption-guided layout analysis and optional OpenCV morphology segmentation.
Supports dual-mode export (original print-ready and dark-mode inverted).
"""

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
import pymupdf
from PIL import Image
from utils import CaptionHelper, ImageHelper

try:
    import cv2
except ImportError:
    cv2 = None


class PDFScannedExtractor:
    """Extracts diagrams from scanned/OCR PDF textbook pages."""

    def __init__(
        self,
        doc: pymupdf.Document,
        output_dir: str,
        dpi: int = 300,
        min_area: float = 8000.0,
        margin: int = 15,
        force_cv: bool = False,
        dual_mode: bool = False,
        invert: bool = False,
        trim: bool = True,
        deduplicate: bool = True,
        seen_hashes: Optional[Set[str]] = None,
    ):
        self.doc = doc
        self.output_dir = output_dir
        self.dpi = dpi
        self.min_area = min_area
        self.margin = margin
        self.force_cv = force_cv
        self.dual_mode = dual_mode
        self.invert = invert
        self.trim = trim
        self.deduplicate = deduplicate
        self.seen_hashes = seen_hashes if seen_hashes is not None else set()
        self.matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        os.makedirs(output_dir, exist_ok=True)

    def extract_from_page(self, page_index: int) -> List[Dict[str, Any]]:
        """Extract diagrams using caption-guided layout analysis or CV fallback."""
        page = self.doc[page_index]
        page_num = page_index + 1
        page_rect = page.rect

        if self.force_cv:
            return self._extract_via_cv(page, page_num)

        raw_blocks = page.get_text("blocks")
        total_text_len = sum(len(b[4].strip()) for b in raw_blocks) if raw_blocks else 0

        if not raw_blocks or total_text_len < 60:
            return self._extract_via_cv(page, page_num)

        caption_blocks, paragraph_blocks = self._classify_blocks(raw_blocks, page_rect)
        if caption_blocks:
            return self._extract_via_captions(page, page_num, caption_blocks, paragraph_blocks)
        return []

    @staticmethod
    def is_prose_paragraph(text: str) -> bool:
        """Distinguish running textbook prose from diagram labels, equations, or OCR noise."""
        clean = text.strip()
        lines = [l.strip() for l in clean.splitlines() if l.strip()]
        if not lines:
            return False
        words = [w for w in re.split(r'\s+', clean) if len(w) > 0]
        if len(words) < 8:
            return False

        words_per_line = len(words) / len(lines)
        if len(lines) > 1 and words_per_line < 3.2:
            return False

        common_words = {
            'the', 'and', 'of', 'in', 'to', 'a', 'is', 'that', 'for', 'with', 'as', 'was',
            'on', 'are', 'by', 'from', 'at', 'or', 'this', 'be', 'an', 'which', 'can', 'have',
            'has', 'not', 'been', 'were', 'will', 'would', 'these', 'those', 'also', 'such',
            'used', 'between', 'each', 'into', 'than', 'more', 'some', 'other', 'its',
        }
        word_set = {w.lower().strip('.,;:()[]"\'') for w in words}
        overlap = word_set.intersection(common_words)
        alpha_chars = sum(c.isalpha() or c.isspace() for c in clean)
        alpha_ratio = alpha_chars / max(1, len(clean))

        if alpha_ratio < 0.78:
            return False
        return (len(words) >= 12 and len(overlap) >= 2) or (len(overlap) >= 4)

    def _classify_blocks(
        self,
        raw_blocks: List[Tuple],
        page_rect: pymupdf.Rect,
    ) -> Tuple[List[Dict[str, Any]], List[Tuple[pymupdf.Rect, str]]]:
        """Separate blocks into figure captions (merged multi-line) and body paragraphs."""
        sorted_blocks = sorted(raw_blocks, key=lambda b: (round(b[1] / 10.0), b[0]))
        captions: List[Dict[str, Any]] = []
        paragraphs: List[Tuple[pymupdf.Rect, str]] = []

        i = 0
        while i < len(sorted_blocks):
            b = sorted_blocks[i]
            rect = pymupdf.Rect(b[0], b[1], b[2], b[3])
            text = b[4].strip()

            if rect.y0 < 35.0 or rect.y1 > page_rect.height - 30.0:
                i += 1
                continue

            if CaptionHelper.is_caption_start(text):
                full_text = text
                cap_rect = pymupdf.Rect(rect)
                j = i + 1
                while j < len(sorted_blocks):
                    next_b = sorted_blocks[j]
                    next_rect = pymupdf.Rect(next_b[0], next_b[1], next_b[2], next_b[3])
                    next_text = next_b[4].strip()
                    v_gap = next_rect.y0 - cap_rect.y1
                    if 0 <= v_gap <= 18.0 and abs(next_rect.x0 - cap_rect.x0) < 80.0:
                        if not CaptionHelper.is_caption_start(next_text) and len(next_text) < 200 and not self.is_prose_paragraph(next_text):
                            full_text += " " + next_text
                            cap_rect.include_rect(next_rect)
                            j += 1
                            continue
                    break

                captions.append({
                    "rect": cap_rect,
                    "text": full_text,
                    "info": CaptionHelper.parse_caption(full_text),
                })
                i = j
            else:
                if self.is_prose_paragraph(text) or len(text.split()) >= 15:
                    paragraphs.append((rect, text))
                i += 1

        return captions, paragraphs

    def _extract_via_captions(
        self,
        page: pymupdf.Page,
        page_num: int,
        caption_blocks: List[Dict[str, Any]],
        paragraph_blocks: List[Tuple[pymupdf.Rect, str]],
    ) -> List[Dict[str, Any]]:
        """Isolate diagram regions and pair them with captions."""
        results: List[Dict[str, Any]] = []
        page_rect = page.rect
        extracted_indices = 0

        for cap in caption_blocks:
            cap_rect = cap["rect"]
            cap_text = cap["text"]
            cap_info = cap["info"]

            page_mid_x = page_rect.width / 2.0
            is_left_col = cap_rect.x1 <= page_mid_x + 25.0 and cap_rect.x0 < page_mid_x
            is_right_col = cap_rect.x0 >= page_mid_x - 25.0

            if is_left_col:
                col_x0 = max(20.0, min(cap_rect.x0 - 15.0, 50.0))
                col_x1 = page_mid_x + 15.0
            elif is_right_col:
                col_x0 = page_mid_x - 15.0
                col_x1 = min(page_rect.width - 20.0, max(cap_rect.x1 + 15.0, page_rect.width - 50.0))
            else:
                col_x0 = 30.0
                col_x1 = page_rect.width - 30.0

            closest_above_y = 45.0
            closest_below_y = page_rect.height - 45.0

            for p_rect, _ in paragraph_blocks:
                if max(0, min(col_x1, p_rect.x1) - max(col_x0, p_rect.x0)) > 25.0:
                    if p_rect.y1 <= cap_rect.y0 and p_rect.y1 > closest_above_y:
                        closest_above_y = p_rect.y1
                    elif p_rect.y0 >= cap_rect.y1 and p_rect.y0 < closest_below_y:
                        closest_below_y = p_rect.y0

            for other_cap in caption_blocks:
                other_rect = other_cap["rect"]
                if max(0, min(col_x1, other_rect.x1) - max(col_x0, other_rect.x0)) > 25.0:
                    if other_rect.y1 <= cap_rect.y0 and other_rect.y1 > closest_above_y:
                        closest_above_y = other_rect.y1
                    elif other_rect.y0 >= cap_rect.y1 and other_rect.y0 < closest_below_y:
                        closest_below_y = other_rect.y0

            space_above = cap_rect.y0 - closest_above_y
            space_below = closest_below_y - cap_rect.y1

            if space_above >= space_below:
                fig_y0 = max(40.0, closest_above_y + 2.0)
                fig_y1 = cap_rect.y1 + 4.0
            else:
                fig_y0 = cap_rect.y0 - 4.0
                fig_y1 = min(page_rect.height - 40.0, closest_below_y - 2.0)

            fig_x0 = max(10.0, col_x0)
            fig_x1 = min(page_rect.width - 10.0, col_x1)

            if (fig_y1 - fig_y0) >= 40.0 and (fig_x1 - fig_x0) >= 50.0:
                clip_rect = pymupdf.Rect(fig_x0, fig_y0, fig_x1, fig_y1)
                pix = page.get_pixmap(matrix=self.matrix, clip=clip_rect)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img_out = ImageHelper.trim_whitespace(img, margin=self.margin) if self.trim else img

                if img_out.width >= 70 and img_out.height >= 50:
                    if self.deduplicate and ImageHelper.is_duplicate(img_out, self.seen_hashes):
                        continue

                    extracted_indices += 1
                    primary_out, inv_out = ImageHelper.save_asset(
                        img_out,
                        self.output_dir,
                        page_num,
                        cap_info,
                        extracted_indices,
                        dual_mode=self.dual_mode,
                        invert=self.invert,
                        ext="png",
                    )

                    fig_num = cap_info.get("figure_number", "") if cap_info else ""
                    cap_text_clean = cap_info.get("caption_text", "") if cap_info else ""
                    item: Dict[str, Any] = {
                        "page_number": page_num,
                        "figure_number": fig_num,
                        "caption_text": cap_text_clean,
                        "full_caption": cap_text,
                        "output_path": primary_out,
                        "width": img_out.width,
                        "height": img_out.height,
                        "bbox": [clip_rect.x0, clip_rect.y0, clip_rect.x1, clip_rect.y1],
                        "type": "scanned_diagram",
                    }
                    if inv_out and self.dual_mode:
                        item["inverted_path"] = inv_out
                    results.append(item)

        return results

    def _extract_via_cv(self, page: pymupdf.Page, page_num: int) -> List[Dict[str, Any]]:
        """Fallback computer vision segmentation for scanned pages without OCR."""
        if cv2 is None:
            raise RuntimeError(
                "opencv-python-headless is required for un-OCRed scanned PDF CV fallback. "
                "Install it with `pip install opencv-python-headless` or use `--contact-sheet` + `--crop`."
            )

        results: List[Dict[str, Any]] = []
        page_rect = page.rect

        cv_mat = pymupdf.Matrix(200.0 / 72.0, 200.0 / 72.0)
        pix = page.get_pixmap(matrix=cv_mat)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)

        _, thresh = cv2.threshold(gray, 230, 255, cv2.THRESH_BINARY_INV)
        kernel_h = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 5))
        kernel_v = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 25))
        morph = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel_h)
        morph = cv2.morphologyEx(morph, cv2.MORPH_CLOSE, kernel_v)
        dilated = cv2.dilate(morph, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)), iterations=1)
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        idx = 0
        scale = 72.0 / 200.0

        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            if w * h < self.min_area or w < 120 or h < 90:
                continue
            if w > img.width * 0.90 and h > img.height * 0.90:
                continue

            clip_rect = pymupdf.Rect(
                max(0, x * scale - 6),
                max(0, y * scale - 6),
                min(page_rect.width, (x + w) * scale + 6),
                min(page_rect.height, (y + h) * scale + 6),
            )
            high_res_pix = page.get_pixmap(matrix=self.matrix, clip=clip_rect)
            cropped = Image.frombytes("RGB", [high_res_pix.width, high_res_pix.height], high_res_pix.samples)
            img_out = ImageHelper.trim_whitespace(cropped, margin=self.margin) if self.trim else cropped

            if img_out.width >= 100 and img_out.height >= 80:
                if self.deduplicate and ImageHelper.is_duplicate(img_out, self.seen_hashes):
                    continue

                idx += 1
                stem = f"p{page_num:03d}_cv_diagram_{idx:02d}"
                primary_out, inv_out = ImageHelper.save_asset(
                    img_out,
                    self.output_dir,
                    page_num,
                    index=idx,
                    dual_mode=self.dual_mode,
                    invert=self.invert,
                    ext="png",
                    stem_override=stem,
                )
                item: Dict[str, Any] = {
                    "page_number": page_num,
                    "figure_number": "",
                    "caption_text": "",
                    "full_caption": "",
                    "output_path": primary_out,
                    "width": img_out.width,
                    "height": img_out.height,
                    "bbox": [clip_rect.x0, clip_rect.y0, clip_rect.x1, clip_rect.y1],
                    "type": "cv_segmented",
                }
                if inv_out and self.dual_mode:
                    item["inverted_path"] = inv_out
                results.append(item)

        return results
