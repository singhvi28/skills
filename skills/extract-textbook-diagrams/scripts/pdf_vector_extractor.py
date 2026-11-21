#!/usr/bin/env python3
"""
Vector Diagram Extractor for digital / native PDF textbooks.
Clusters vector paths, shapes, curves, and schematic labels using Union-Find
and renders high-resolution clipped images with dual-mode support.
"""

import os
from typing import Any, Dict, List, Optional, Set
import pymupdf
from PIL import Image
from utils import CaptionHelper, ImageHelper


class PDFVectorExtractor:
    """Extracts vector graphics and schematics from digital PDFs."""

    def __init__(
        self,
        doc: pymupdf.Document,
        output_dir: str,
        dpi: int = 300,
        min_area: float = 2500.0,
        margin: float = 8.0,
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
        self.dual_mode = dual_mode
        self.invert = invert
        self.trim = trim
        self.deduplicate = deduplicate
        self.seen_hashes = seen_hashes if seen_hashes is not None else set()
        self.matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        os.makedirs(output_dir, exist_ok=True)

    def extract_from_page(self, page_index: int) -> List[Dict[str, Any]]:
        """Find vector drawing clusters and extract diagrams on a single page."""
        page = self.doc[page_index]
        page_num = page_index + 1
        page_rect = page.rect
        drawings = page.get_drawings()

        if not drawings:
            return []

        valid_rects: List[pymupdf.Rect] = []
        for d in drawings:
            r = pymupdf.Rect(d["rect"])
            if r.width > page_rect.width * 0.95 and r.height > page_rect.height * 0.95:
                continue
            if r.height < 3.0 and r.width > page_rect.width * 0.2:
                continue
            if r.width < 3.0 and r.height > page_rect.height * 0.2:
                continue

            color = d.get("color")
            fill = d.get("fill")
            stroke_op = d.get("stroke_opacity", 1.0)
            fill_op = d.get("fill_opacity", 1.0)

            has_stroke = color is not None and stroke_op > 0
            has_fill = fill is not None and fill_op > 0
            if not has_stroke and not has_fill:
                continue

            is_white_fill = has_fill and (list(fill) == [1.0, 1.0, 1.0])
            if not has_stroke and is_white_fill:
                continue

            if max(r.width, r.height) < 15.0:
                continue

            valid_rects.append(r)

        if not valid_rects:
            return []

        clusters = self._cluster_rects(valid_rects, distance_threshold=22.0)

        text_blocks = sorted(page.get_text("blocks"), key=lambda b: (round(b[1] / 10.0), b[0]))
        caption_blocks = []
        regular_blocks = []

        i = 0
        while i < len(text_blocks):
            b = text_blocks[i]
            rect = pymupdf.Rect(b[0], b[1], b[2], b[3])
            text = b[4].strip()
            if CaptionHelper.is_caption_start(text):
                full_text = text
                cap_rect = pymupdf.Rect(rect)
                j = i + 1
                while j < len(text_blocks):
                    nb = text_blocks[j]
                    nrect = pymupdf.Rect(nb[0], nb[1], nb[2], nb[3])
                    ntext = nb[4].strip()
                    v_gap = nrect.y0 - cap_rect.y1
                    if 0 <= v_gap <= 18.0 and abs(nrect.x0 - cap_rect.x0) < 80.0:
                        if not CaptionHelper.is_caption_start(ntext) and len(ntext) < 200 and len(ntext.split()) < 28:
                            full_text += " " + ntext
                            cap_rect.include_rect(nrect)
                            j += 1
                            continue
                    break
                caption_blocks.append((cap_rect, full_text, CaptionHelper.parse_caption(full_text)))
                i = j
            else:
                regular_blocks.append((rect, text))
                i += 1

        results: List[Dict[str, Any]] = []
        extracted_indices = 0

        for cluster_rect in clusters:
            if cluster_rect.width * cluster_rect.height < self.min_area:
                continue

            matched_caption = None
            matched_caption_info = None
            matched_cap_rect = None

            for cap_rect, cap_text, cap_info in caption_blocks:
                v_dist = cap_rect.y0 - cluster_rect.y1
                h_overlap = max(0, min(cluster_rect.x1, cap_rect.x1) - max(cluster_rect.x0, cap_rect.x0))
                if -20 <= v_dist <= 60 and (h_overlap > 0 or abs(cap_rect.x0 - cluster_rect.x0) < 50):
                    matched_caption, matched_caption_info, matched_cap_rect = cap_text, cap_info, cap_rect
                    break
                if cap_rect.y1 <= cluster_rect.y0 and (cluster_rect.y0 - cap_rect.y1) <= 30:
                    matched_caption, matched_caption_info, matched_cap_rect = cap_text, cap_info, cap_rect
                    break

            expanded_rect = pymupdf.Rect(cluster_rect)
            for reg_rect, reg_text in regular_blocks:
                if len(reg_text.split()) > 6:
                    continue
                if cluster_rect.intersects(reg_rect) or (
                    abs(reg_rect.y0 - cluster_rect.y0) < 15 and abs(reg_rect.x0 - cluster_rect.x0) < 20
                ):
                    expanded_rect.include_rect(reg_rect)

            is_paragraph_bg = False
            for reg_rect, reg_text in regular_blocks:
                if len(reg_text.split()) > 15:
                    overlap = pymupdf.Rect(expanded_rect).intersect(reg_rect)
                    if not overlap.is_empty:
                        overlap_area = overlap.width * overlap.height
                        cluster_area = expanded_rect.width * expanded_rect.height
                        if cluster_area > 0 and overlap_area / cluster_area > 0.8:
                            is_paragraph_bg = True
                            break

            if is_paragraph_bg:
                continue

            if matched_cap_rect:
                expanded_rect.include_rect(matched_cap_rect)

            expanded_rect.x0 = max(0, expanded_rect.x0 - self.margin)
            expanded_rect.y0 = max(0, expanded_rect.y0 - self.margin)
            expanded_rect.x1 = min(page_rect.width, expanded_rect.x1 + self.margin)
            expanded_rect.y1 = min(page_rect.height, expanded_rect.y1 + self.margin)

            pix = page.get_pixmap(matrix=self.matrix, clip=expanded_rect)
            if pix.width < 50 or pix.height < 50:
                continue

            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img_out = ImageHelper.trim_whitespace(img) if self.trim else img

            if self.deduplicate and ImageHelper.is_duplicate(img_out, self.seen_hashes):
                continue

            extracted_indices += 1
            primary_out, inv_out = ImageHelper.save_asset(
                img_out,
                self.output_dir,
                page_num,
                matched_caption_info,
                extracted_indices,
                dual_mode=self.dual_mode,
                invert=self.invert,
                ext="png",
            )

            fig_num = matched_caption_info.get("figure_number", "") if matched_caption_info else ""
            cap_text = matched_caption_info.get("caption_text", "") if matched_caption_info else ""

            item: Dict[str, Any] = {
                "page_number": page_num,
                "figure_number": fig_num,
                "caption_text": cap_text,
                "full_caption": matched_caption or "",
                "output_path": primary_out,
                "width": img_out.width,
                "height": img_out.height,
                "bbox": [expanded_rect.x0, expanded_rect.y0, expanded_rect.x1, expanded_rect.y1],
                "type": "vector_diagram",
            }
            if inv_out and self.dual_mode:
                item["inverted_path"] = inv_out
            results.append(item)

        return results

    @staticmethod
    def _cluster_rects(rects: List[pymupdf.Rect], distance_threshold: float = 20.0) -> List[pymupdf.Rect]:
        """Merge nearby/overlapping bounding boxes using Disjoint-Set (Union-Find)."""
        n = len(rects)
        if n == 0:
            return []

        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        # Sort by x0 for fast sweep-line pruning
        order = sorted(range(n), key=lambda idx: rects[idx].x0)
        for pos_i, i in enumerate(order):
            ri = rects[i]
            max_x = ri.x1 + distance_threshold
            y0_exp = ri.y0 - distance_threshold
            y1_exp = ri.y1 + distance_threshold
            for pos_j in range(pos_i + 1, n):
                j = order[pos_j]
                rj = rects[j]
                if rj.x0 > max_x:
                    break
                if rj.y0 <= y1_exp and rj.y1 >= y0_exp:
                    union(i, j)

        groups: Dict[int, pymupdf.Rect] = {}
        for i in range(n):
            root = find(i)
            if root not in groups:
                groups[root] = pymupdf.Rect(rects[i])
            else:
                groups[root].include_rect(rects[i])

        return list(groups.values())
