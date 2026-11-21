#!/usr/bin/env python3
"""
Raster Image Extractor for digital PDF textbooks.
Extracts embedded bitmap images, pairs them with nearby figure captions,
deduplicates repeated logos via perceptual dHash, and supports dual-mode output.
"""

import io
import os
from typing import Any, Dict, List, Optional, Set
import pymupdf
from PIL import Image
from utils import CaptionHelper, ImageHelper


class PDFRasterExtractor:
    """Extracts embedded raster images and pairs them with captions."""

    def __init__(
        self,
        doc: pymupdf.Document,
        output_dir: str,
        min_width: int = 120,
        min_height: int = 120,
        deduplicate: bool = True,
        dual_mode: bool = False,
        invert: bool = False,
        trim: bool = True,
        seen_hashes: Optional[Set[str]] = None,
    ):
        self.doc = doc
        self.output_dir = output_dir
        self.min_width = min_width
        self.min_height = min_height
        self.deduplicate = deduplicate
        self.dual_mode = dual_mode
        self.invert = invert
        self.trim = trim
        self.seen_hashes: Set[str] = seen_hashes if seen_hashes is not None else set()
        self.seen_xrefs: Set[int] = set()
        os.makedirs(output_dir, exist_ok=True)

    def extract_from_page(self, page_index: int) -> List[Dict[str, Any]]:
        """Extract all valid embedded raster images on a given page."""
        page = self.doc[page_index]
        page_num = page_index + 1
        page_rect = page.rect

        try:
            image_infos = page.get_image_info(xrefs=True)
        except Exception:
            image_infos = []

        if not image_infos:
            return []

        text_blocks = page.get_text("blocks")
        caption_blocks = []
        for b in text_blocks:
            rect = pymupdf.Rect(b[0], b[1], b[2], b[3])
            text = b[4].strip()
            if CaptionHelper.is_caption_start(text):
                caption_blocks.append((rect, text, CaptionHelper.parse_caption(text)))

        results: List[Dict[str, Any]] = []
        img_idx = 0

        for img_info in image_infos:
            xref = img_info.get("xref", 0)
            if xref == 0:
                continue
            if self.deduplicate and xref in self.seen_xrefs:
                continue

            bbox_coords = img_info.get("bbox")
            img_rect = pymupdf.Rect(bbox_coords) if bbox_coords else pymupdf.Rect(0, 0, page_rect.width, page_rect.height)

            if img_rect.width >= page_rect.width * 0.98 and img_rect.height >= page_rect.height * 0.98:
                continue

            try:
                base_img = self.doc.extract_image(xref)
            except Exception:
                continue

            if not base_img:
                continue

            width = base_img["width"]
            height = base_img["height"]
            if width < self.min_width or height < self.min_height:
                continue

            try:
                pil_img = Image.open(io.BytesIO(base_img["image"]))
            except Exception:
                continue

            if self.deduplicate:
                self.seen_xrefs.add(xref)
                if ImageHelper.is_duplicate(pil_img, self.seen_hashes):
                    continue

            matched_caption = None
            matched_caption_info = None
            for cap_rect, cap_text, cap_info in caption_blocks:
                v_dist = cap_rect.y0 - img_rect.y1
                h_overlap = max(0, min(img_rect.x1, cap_rect.x1) - max(img_rect.x0, cap_rect.x0))
                if -20 <= v_dist <= 70 and (h_overlap > 0 or abs(cap_rect.x0 - img_rect.x0) < 60):
                    matched_caption, matched_caption_info = cap_text, cap_info
                    break
                if cap_rect.y1 <= img_rect.y0 and (img_rect.y0 - cap_rect.y1) <= 40:
                    matched_caption, matched_caption_info = cap_text, cap_info
                    break

            img_idx += 1
            img_out = ImageHelper.trim_whitespace(pil_img) if self.trim else pil_img
            ext = base_img.get("ext", "png")

            primary_out, inv_out = ImageHelper.save_asset(
                img_out,
                self.output_dir,
                page_num,
                matched_caption_info,
                img_idx,
                dual_mode=self.dual_mode,
                invert=self.invert,
                ext=ext,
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
                "bbox": [img_rect.x0, img_rect.y0, img_rect.x1, img_rect.y1],
                "type": "raster_embedded",
            }
            if inv_out and self.dual_mode:
                item["inverted_path"] = inv_out
            results.append(item)

        return results
