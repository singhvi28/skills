#!/usr/bin/env python3
"""
Utilities for textbook diagram and image extraction.
Includes caption parsing, multi-line caption merging, alpha-safe image trimming,
dark-mode color inversion, perceptual deduplication, unified dual-mode saving,
contact-sheet/manual cropping for un-OCRed scans, page range parsing,
safe Markdown integration, and manifest/catalog generation.
"""

import html as _html
import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
from PIL import Image, ImageOps


class CaptionHelper:
    """Detects, extracts, and parses figure captions from page text."""

    CAPTION_PATTERNS = [
        r'^\s*(Figure|Fig\.?|Diagram|Illustration|Scheme|Chart|Graph|Plate|Abb\.?)\s*(\d+[\.\-_]\d+[a-z]?|\d+[a-z]?)\s*[:\.\–\—\-]\s*(.*)',
        r'^\s*(Figure|Fig\.?)\s*(\d+[\.\-_]\d+)\s*(\([a-z]\))\s*[:\.\–\—\-]?\s*(.*)',
        r'^\s*(Figure|Fig\.?)\s+(\d+[\.\-_]\d+|\d+)\s+(?!(?:shows?|illustrates?|depicts?|is|are|was|were|presents?|can|gives?|represents?|in|of)\b)([A-Z\(].*)'
    ]

    @classmethod
    def is_caption_start(cls, text: str) -> bool:
        """Check if text line/block begins with a figure caption."""
        cleaned = text.strip()
        return any(re.match(pat, cleaned, re.IGNORECASE) for pat in cls.CAPTION_PATTERNS)

    @classmethod
    def parse_caption(cls, text: str) -> Optional[Dict[str, str]]:
        """Extract figure number, prefix, and caption text."""
        cleaned = " ".join(text.split())
        for pat in cls.CAPTION_PATTERNS:
            m = re.match(pat, cleaned, re.IGNORECASE)
            if m:
                groups = m.groups()
                prefix = groups[0]
                fig_num = groups[1]
                if len(groups) == 3:
                    caption_body = groups[2]
                elif len(groups) == 4:
                    fig_num = f"{fig_num}{groups[2]}"
                    caption_body = groups[3]
                else:
                    caption_body = ""

                clean_fig_id = re.sub(r'[\s\.\-]+', '_', fig_num).lower()
                clean_fig_id = re.sub(r'[^a-z0-9_]', '', clean_fig_id)

                return {
                    "full_caption": cleaned,
                    "prefix": prefix,
                    "figure_number": fig_num,
                    "figure_id": f"fig_{clean_fig_id}",
                    "caption_text": caption_body.strip(),
                }
        return None

    @classmethod
    def make_filename(
        cls,
        page_num: int,
        fig_info: Optional[Dict[str, str]] = None,
        index: int = 1,
        suffix: str = "",
        ext: str = "png",
        stem_override: str = "",
    ) -> str:
        """Generate a clean, standardized filename for an extracted diagram."""
        suf = f"_{suffix}" if suffix else ""
        if stem_override:
            return f"{stem_override}{suf}.{ext}"
        if fig_info and fig_info.get("figure_id"):
            fig_id = fig_info["figure_id"]
            body = fig_info.get("caption_text", "")
            slug = re.sub(r'[^a-zA-Z0-9]+', '_', body.lower()).strip('_')[:35]
            if slug:
                return f"p{page_num:03d}_{fig_id}_{slug}{suf}.{ext}"
            return f"p{page_num:03d}_{fig_id}{suf}.{ext}"
        return f"p{page_num:03d}_diagram_{index:02d}{suf}.{ext}"


class ImageHelper:
    """Image processing, alpha-safe whitespace trimming, dark-mode inversion, perceptual deduplication, and unified saving."""

    @staticmethod
    def _to_opaque_rgb(img: Image.Image) -> Image.Image:
        """Composite transparent images onto a white background before converting to RGB."""
        if img.mode == "RGB":
            return img
        if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            composited = Image.alpha_composite(bg, rgba)
            return composited.convert("RGB")
        return img.convert("RGB")

    @classmethod
    def trim_whitespace(cls, img: Image.Image, margin: int = 14, threshold: int = 245) -> Image.Image:
        """
        Autocrop surrounding blank whitespace from diagrams while preserving a safe margin
        so antenna tips, axis labels, tick marks, and subfigure notes are not clipped.
        """
        rgb_img = cls._to_opaque_rgb(img)
        arr = np.array(rgb_img)
        non_white = (arr[:, :, 0] < threshold) | (arr[:, :, 1] < threshold) | (arr[:, :, 2] < threshold)

        if not np.any(non_white):
            return rgb_img

        y_indices, x_indices = np.where(non_white)
        top, bottom = int(np.min(y_indices)), int(np.max(y_indices))
        left, right = int(np.min(x_indices)), int(np.max(x_indices))

        w, h = rgb_img.size
        top = max(0, top - margin)
        bottom = min(h, bottom + margin + 1)
        left = max(0, left - margin)
        right = min(w, right + margin + 1)

        if right > left and bottom > top:
            return rgb_img.crop((left, top, right, bottom))
        return rgb_img

    @classmethod
    def invert_colors(cls, img: Image.Image) -> Image.Image:
        """
        Invert diagram colors for dark-mode viewing (turns white background into dark background
        and dark line art into crisp light lines), safely compositing alpha channels onto white first.
        """
        rgb_img = cls._to_opaque_rgb(img)
        return ImageOps.invert(rgb_img)

    @staticmethod
    def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
        """Compute difference hash (dHash) to detect duplicate logos/headers."""
        resized = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = np.array(resized)
        diff = pixels[:, 1:] > pixels[:, :-1]
        return hex(int("".join(["1" if v else "0" for v in diff.flatten()]), 2))[2:].zfill(hash_size * hash_size // 4)

    @classmethod
    def hamming_distance(cls, hash1: str, hash2: str) -> int:
        """Compute Hamming distance between two hex hashes."""
        if len(hash1) != len(hash2):
            return 999
        return bin(int(hash1, 16) ^ int(hash2, 16)).count("1")

    @classmethod
    def is_duplicate(cls, img: Image.Image, seen_hashes: Set[str], max_distance: int = 3) -> bool:
        """Check if `img` is perceptually similar to any hash in `seen_hashes`; adds hash if new."""
        img_hash = cls.compute_dhash(img)
        for existing in seen_hashes:
            if cls.hamming_distance(img_hash, existing) <= max_distance:
                return True
        seen_hashes.add(img_hash)
        return False

    @classmethod
    def save_asset(
        cls,
        img: Image.Image,
        output_dir: str,
        page_num: int,
        cap_info: Optional[Dict[str, str]] = None,
        index: int = 1,
        dual_mode: bool = False,
        invert: bool = False,
        ext: str = "png",
        stem_override: str = "",
    ) -> Tuple[str, Optional[str]]:
        """
        Unified asset saver supporting single-mode, invert-only, and dual-mode (original/ + inverted/).
        Returns (primary_output_path, inverted_path_or_None).
        """
        rgb_img = cls._to_opaque_rgb(img)
        save_ext = "png" if (dual_mode or invert or ext.lower() not in ("png", "jpg", "jpeg", "webp")) else ext.lower()

        if dual_mode:
            orig_dir = os.path.join(output_dir, "original")
            inv_dir = os.path.join(output_dir, "inverted")
            os.makedirs(orig_dir, exist_ok=True)
            os.makedirs(inv_dir, exist_ok=True)

            orig_name = CaptionHelper.make_filename(page_num, cap_info, index, suffix="orig", ext="png", stem_override=stem_override)
            inv_name = CaptionHelper.make_filename(page_num, cap_info, index, suffix="inverted", ext="png", stem_override=stem_override)
            orig_path = os.path.join(orig_dir, orig_name)
            inv_path = os.path.join(inv_dir, inv_name)

            rgb_img.save(orig_path, "PNG")
            cls.invert_colors(rgb_img).save(inv_path, "PNG")
            return orig_path, inv_path

        os.makedirs(output_dir, exist_ok=True)
        if invert:
            filename = CaptionHelper.make_filename(page_num, cap_info, index, suffix="inverted", ext="png", stem_override=stem_override)
            out_path = os.path.join(output_dir, filename)
            cls.invert_colors(rgb_img).save(out_path, "PNG")
            return out_path, out_path

        filename = CaptionHelper.make_filename(page_num, cap_info, index, ext=save_ext, stem_override=stem_override)
        out_path = os.path.join(output_dir, filename)
        rgb_img.save(out_path)
        return out_path, None


class MarkdownIntegrationHelper:
    """
    Guarantees safe insertion of diagrams into Markdown documents without corrupting
    fenced code blocks (mermaid, python, bash) or multi-line LaTeX math blocks.
    """

    @staticmethod
    def is_inside_block(text: str, pos: int) -> Tuple[bool, str]:
        """Check if character position `pos` lies inside a code fence or display math block."""
        for m in re.finditer(r'```[a-zA-Z0-9_\-]*\n.*?```', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "code_fence"

        for m in re.finditer(r'\$\$.*?\$\$', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "math_display"

        for m in re.finditer(r'\\begin\{[a-zA-Z0-9\*]+\}.*?\\end\{[a-zA-Z0-9\*]+\}', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "latex_env"

        return False, "safe"

    @classmethod
    def make_figure_block(cls, rel_path: str, caption: str, width_pct: str = "75%", dark_mode: bool = False) -> str:
        """Create a clean, responsive HTML/Markdown figure wrapper."""
        safe_alt = _html.escape(caption, quote=True)
        safe_cap = _html.escape(caption, quote=False)
        extra_style = "background: #0b0f19; padding: 10px; border: 1px solid #1f2937;" if dark_mode else ""
        return (
            f'\n<div align="center" style="margin: 1.8rem 0;">\n'
            f'  <img src="{rel_path}" alt="{safe_alt}" style="max-width: {width_pct}; width: {width_pct}; height: auto; border-radius: 6px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); {extra_style}">\n'
            f'  <p style="margin-top: 0.5rem; font-size: 0.88rem; color: #4a5568;"><em><b>Figure:</b> {safe_cap}</em></p>\n'
            f'</div>\n'
        )


class PageRangeHelper:
    """Parses human-friendly page range strings (e.g. '1-10, 15, 20-30')."""

    @staticmethod
    def parse_pages(pages_str: Optional[str], total_pages: int) -> List[int]:
        """Returns 0-based list of page indices."""
        if not pages_str or pages_str.strip().lower() == 'all':
            return list(range(total_pages))

        pages = set()
        for part in pages_str.split(','):
            part = part.strip()
            if not part:
                continue
            if '-' in part:
                subparts = part.split('-')
                start = int(subparts[0].strip())
                end = int(subparts[1].strip())
                for p in range(max(1, start), min(total_pages, end) + 1):
                    pages.add(p - 1)
            else:
                p = int(part)
                if 1 <= p <= total_pages:
                    pages.add(p - 1)

        return sorted(pages)


class ContactSheetHelper:
    """Renders coordinate-gridded contact sheets and performs manual fractional crops for un-OCRed scans."""

    @staticmethod
    def render_contact_sheets(doc: Any, page_indices: List[int], output_dir: str, dpi: int = 150) -> List[str]:
        """Render pages with 0.1 fractional gridlines for visual bounding-box inspection."""
        import pymupdf
        from PIL import ImageDraw

        sheet_dir = os.path.join(output_dir, "contact_sheets")
        os.makedirs(sheet_dir, exist_ok=True)
        matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        outputs: List[str] = []

        for p_idx in page_indices:
            page = doc[p_idx]
            pix = page.get_pixmap(matrix=matrix)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            draw = ImageDraw.Draw(img)

            w, h = img.size
            for step in range(1, 10):
                frac = step / 10.0
                x = int(w * frac)
                y = int(h * frac)
                draw.line([(x, 0), (x, h)], fill=(220, 38, 38), width=1)
                draw.line([(0, y), (w, y)], fill=(220, 38, 38), width=1)
                draw.text((x + 3, 4), f"{frac:.1f}", fill=(220, 38, 38))
                draw.text((4, y + 3), f"{frac:.1f}", fill=(220, 38, 38))

            out_path = os.path.join(sheet_dir, f"p{p_idx + 1:03d}_grid.png")
            img.save(out_path, "PNG")
            outputs.append(out_path)

        return outputs

    @staticmethod
    def crop_manual(
        doc: Any,
        page_num_1based: int,
        frac_bbox: Tuple[float, float, float, float],
        output_dir: str,
        dpi: int = 300,
        trim: bool = True,
        dual_mode: bool = False,
        invert: bool = False,
        index: int = 1,
    ) -> Dict[str, Any]:
        """Crop a fractional bounding box (x0, y0, x1, y1 in [0, 1]) at high DPI."""
        import pymupdf

        page = doc[page_num_1based - 1]
        rect = page.rect
        x0, y0, x1, y1 = frac_bbox
        clip = pymupdf.Rect(rect.width * x0, rect.height * y0, rect.width * x1, rect.height * y1)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72.0, dpi / 72.0), clip=clip)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        if trim:
            img = ImageHelper.trim_whitespace(img, margin=16)

        primary_out, inv_out = ImageHelper.save_asset(
            img, output_dir, page_num_1based, index=index, dual_mode=dual_mode, invert=invert, ext="png"
        )
        item: Dict[str, Any] = {
            "page_number": page_num_1based,
            "figure_number": "",
            "caption_text": "",
            "full_caption": "",
            "output_path": primary_out,
            "width": img.width,
            "height": img.height,
            "bbox": [clip.x0, clip.y0, clip.x1, clip.y1],
            "type": "manual_crop",
        }
        if inv_out and dual_mode:
            item["inverted_path"] = inv_out
        return item


class CatalogHelper:
    """Generates JSON manifest and Markdown visual catalog with relative links."""

    @staticmethod
    def write_manifest(manifest_path: str, items: List[Dict[str, Any]], meta: Dict[str, Any]):
        """Write detailed JSON manifest."""
        data = {
            "metadata": meta,
            "total_extracted": len(items),
            "figures": items,
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @staticmethod
    def write_markdown_catalog(catalog_path: str, items: List[Dict[str, Any]], source_doc: str):
        """Write visual Markdown catalog using paths relative to `catalog_path`."""
        catalog_dir = os.path.dirname(os.path.abspath(catalog_path))
        with open(catalog_path, "w", encoding="utf-8") as f:
            f.write("# 📖 Textbook Diagrams & Figures Catalog\n\n")
            f.write(f"**Source Document:** `{os.path.basename(source_doc)}`  \n")
            f.write(f"**Total Figures Extracted:** `{len(items)}`  \n\n")
            f.write("---\n\n")

            f.write("## 📑 Table of Figures & Tier Ranking\n\n")
            f.write("| Fig # | Tier | Page | Caption | Type | File Link |\n")
            f.write("| :--- | :---: | :---: | :--- | :---: | :--- |\n")
            for item in items:
                fig_num = item.get("figure_number", "N/A")
                tier = item.get("tier", "A")
                page = item.get("page_number", "N/A")
                caption = (item.get("caption_text") or item.get("full_caption") or "No caption").replace("|", "\\|")
                if len(caption) > 80:
                    caption = caption[:77] + "..."
                fig_type = item.get("type", "diagram")
                rel_link = os.path.relpath(item["output_path"], catalog_dir).replace(os.sep, "/")
                filename = os.path.basename(item["output_path"])
                f.write(f"| **{fig_num}** | **{tier}** | Page {page} | {caption} | `{fig_type}` | [{filename}]({rel_link}) |\n")

            f.write("\n---\n\n")
            f.write("## 🖼️ Visual Gallery\n\n")

            for item in items:
                fig_num = item.get("figure_number", "")
                tier = item.get("tier", "A")
                page = item.get("page_number", "")
                title = f"Figure {fig_num} [Tier {tier}] (Page {page})" if fig_num else f"Page {page} Diagram"
                rel_link = os.path.relpath(item["output_path"], catalog_dir).replace(os.sep, "/")
                filename = os.path.basename(item["output_path"])
                caption = item.get("full_caption") or item.get("caption_text") or ""
                bbox = item.get("bbox", [])

                f.write(f"### {title}\n\n")
                f.write(f"![{title}]({rel_link})\n\n")
                if caption:
                    f.write(f"> **Caption:** {caption}\n\n")
                f.write(f"- **Tier:** `{tier}`\n")
                f.write(f"- **File:** `{rel_link}`\n")
                f.write(f"- **Dimensions:** `{item.get('width', 0)}x{item.get('height', 0)} px`\n")
                f.write(f"- **Extraction Type:** `{item.get('type', 'standard')}`\n")
                if bbox:
                    f.write(f"- **Page Coordinates (BBox):** `({bbox[0]:.1f}, {bbox[1]:.1f}, {bbox[2]:.1f}, {bbox[3]:.1f})`\n")
                f.write("\n---\n\n")
