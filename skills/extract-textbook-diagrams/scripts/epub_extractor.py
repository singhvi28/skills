#!/usr/bin/env python3
"""
EPUB Textbook Diagram and Image Extractor.
Extracts illustrations, schematics, and figures from EPUB books with caption
association from HTML/XHTML semantic tags and dual-mode asset export.
"""

import io
import os
import zipfile
from typing import Any, Dict, List, Optional, Set
from urllib.parse import unquote
from bs4 import BeautifulSoup
from PIL import Image
from utils import CaptionHelper, ImageHelper


class EPUBExtractor:
    """Extracts images and captions from EPUB textbooks."""

    def __init__(
        self,
        epub_path: str,
        output_dir: str,
        min_width: int = 120,
        min_height: int = 120,
        dual_mode: bool = False,
        invert: bool = False,
        trim: bool = True,
        deduplicate: bool = True,
        seen_hashes: Optional[Set[str]] = None,
    ):
        self.epub_path = epub_path
        self.output_dir = output_dir
        self.min_width = min_width
        self.min_height = min_height
        self.dual_mode = dual_mode
        self.invert = invert
        self.trim = trim
        self.deduplicate = deduplicate
        self.seen_hashes = seen_hashes if seen_hashes is not None else set()
        os.makedirs(output_dir, exist_ok=True)

    def extract_all(self) -> List[Dict[str, Any]]:
        """Extract all diagrams and images from the EPUB container."""
        results: List[Dict[str, Any]] = []
        if not zipfile.is_zipfile(self.epub_path):
            raise ValueError(f"File is not a valid zip/epub archive: {self.epub_path}")

        with zipfile.ZipFile(self.epub_path, "r") as z:
            namelist = z.namelist()
            html_files = [n for n in namelist if n.lower().endswith((".xhtml", ".html", ".htm", ".xml"))]

            caption_map: Dict[str, Dict[str, str]] = {}
            for hf in html_files:
                try:
                    content = z.read(hf).decode("utf-8", errors="ignore")
                    soup = BeautifulSoup(content, "html.parser")
                    self._parse_html_captions(soup, hf, caption_map)
                except Exception:
                    continue

            img_files = [n for n in namelist if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"))]
            idx = 0

            for img_name in sorted(img_files):
                try:
                    img_data = z.read(img_name)
                    if img_name.lower().endswith(".svg"):
                        idx += 1
                        cap_info = caption_map.get(img_name) or caption_map.get(os.path.basename(img_name))
                        filename = CaptionHelper.make_filename(idx, cap_info, idx, ext="svg")
                        out_dir = os.path.join(self.output_dir, "original") if self.dual_mode else self.output_dir
                        os.makedirs(out_dir, exist_ok=True)
                        out_path = os.path.join(out_dir, filename)
                        with open(out_path, "wb") as f:
                            f.write(img_data)
                        results.append({
                            "page_number": idx,
                            "figure_number": cap_info.get("figure_number", "") if cap_info else "",
                            "caption_text": cap_info.get("caption_text", "") if cap_info else "",
                            "full_caption": cap_info.get("full_caption", "") if cap_info else "",
                            "output_path": out_path,
                            "width": 0,
                            "height": 0,
                            "type": "epub_svg",
                        })
                    else:
                        pil_img = Image.open(io.BytesIO(img_data))
                        if pil_img.width < self.min_width or pil_img.height < self.min_height:
                            continue

                        if self.deduplicate and ImageHelper.is_duplicate(pil_img, self.seen_hashes):
                            continue

                        idx += 1
                        cap_info = caption_map.get(img_name) or caption_map.get(os.path.basename(img_name))
                        ext = os.path.splitext(img_name)[1].lstrip(".").lower() or "png"
                        img_out = ImageHelper.trim_whitespace(pil_img) if self.trim else pil_img

                        primary_out, inv_out = ImageHelper.save_asset(
                            img_out,
                            self.output_dir,
                            idx,
                            cap_info,
                            idx,
                            dual_mode=self.dual_mode,
                            invert=self.invert,
                            ext=ext,
                        )
                        item: Dict[str, Any] = {
                            "page_number": idx,
                            "figure_number": cap_info.get("figure_number", "") if cap_info else "",
                            "caption_text": cap_info.get("caption_text", "") if cap_info else "",
                            "full_caption": cap_info.get("full_caption", "") if cap_info else "",
                            "output_path": primary_out,
                            "width": img_out.width,
                            "height": img_out.height,
                            "type": "epub_raster",
                        }
                        if inv_out and self.dual_mode:
                            item["inverted_path"] = inv_out
                        results.append(item)
                except Exception:
                    continue

        return results

    @staticmethod
    def _normalize_src(base_dir: str, src: str) -> str:
        clean_src = unquote(src.split("#", 1)[0].split("?", 1)[0])
        joined = os.path.join(base_dir, clean_src) if base_dir else clean_src
        return os.path.normpath(joined).replace(os.sep, "/")

    def _parse_html_captions(self, soup: BeautifulSoup, base_path: str, caption_map: Dict[str, Dict[str, str]]):
        """Parse <figure>, <img> and neighboring captions."""
        base_dir = os.path.dirname(base_path)

        for fig in soup.find_all("figure"):
            img_tag = fig.find("img")
            figcaption = fig.find("figcaption")
            if img_tag and img_tag.get("src"):
                src = img_tag["src"]
                resolved_src = self._normalize_src(base_dir, src)
                cap_text = figcaption.get_text().strip() if figcaption else (img_tag.get("alt") or "")
                parsed = CaptionHelper.parse_caption(cap_text) if cap_text else None
                if parsed:
                    caption_map[resolved_src] = parsed
                    caption_map[os.path.basename(resolved_src)] = parsed

        for img_tag in soup.find_all("img"):
            src = img_tag.get("src")
            if not src:
                continue
            resolved_src = self._normalize_src(base_dir, src)
            if resolved_src in caption_map or os.path.basename(resolved_src) in caption_map:
                continue

            p_next = img_tag.find_next_sibling(["p", "div", "span"])
            if not p_next and img_tag.parent:
                p_next = img_tag.parent.find_next_sibling(["p", "div", "span"])

            if p_next:
                text = p_next.get_text().strip()
                if CaptionHelper.is_caption_start(text):
                    parsed = CaptionHelper.parse_caption(text)
                    if parsed:
                        caption_map[resolved_src] = parsed
                        caption_map[os.path.basename(resolved_src)] = parsed
