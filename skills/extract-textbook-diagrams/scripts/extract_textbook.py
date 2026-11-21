#!/usr/bin/env python3
"""
Master CLI & Python API for extracting diagrams and images from textbooks.
Supports PDF (vector, raster, scanned/OCR) and EPUB formats, plus coordinate-gridded
contact sheets and manual high-DPI cropping for un-OCRed scans.
"""

import argparse
import os
import sys
import time
from typing import Any, Dict, List, Set
import pymupdf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from epub_extractor import EPUBExtractor
from pdf_raster_extractor import PDFRasterExtractor
from pdf_scanned_extractor import PDFScannedExtractor
from pdf_vector_extractor import PDFVectorExtractor
from utils import CatalogHelper, ContactSheetHelper, PageRangeHelper


def detect_pdf_type(doc: pymupdf.Document) -> str:
    """
    Classify PDF as 'scanned', 'vector', or 'raster' using text density,
    image page-coverage ratio, and vector drawing counts.
    """
    total_pages = len(doc)
    check_indices = list(range(min(5, total_pages)))
    if total_pages > 20:
        check_indices.extend([total_pages // 4, total_pages // 2, (3 * total_pages) // 4])

    scanned_indicators = 0
    vector_indicators = 0
    raster_indicators = 0

    for idx in check_indices:
        if idx >= total_pages:
            continue
        page = doc[idx]
        page_area = max(1.0, page.rect.width * page.rect.height)
        text_len = len(page.get_text("text").strip())
        drawings = page.get_drawings()

        try:
            image_infos = page.get_image_info(xrefs=False)
        except Exception:
            image_infos = []

        has_full_page_scan = False
        for info in image_infos:
            bbox = info.get("bbox")
            if bbox:
                r = pymupdf.Rect(bbox)
                coverage = (r.width * r.height) / page_area
                if coverage >= 0.80 and text_len < 120:
                    has_full_page_scan = True
                    break

        if has_full_page_scan or (text_len < 40 and len(page.get_images()) > 0 and len(drawings) < 10):
            scanned_indicators += 1
        elif len(drawings) > 15:
            vector_indicators += 1
        elif len(page.get_images()) > 0:
            raster_indicators += 1

    if scanned_indicators >= len(check_indices) * 0.4:
        return "scanned"
    if vector_indicators > raster_indicators:
        return "vector"
    return "raster"


def _parse_crop_spec(spec: str):
    """Parse 'PAGE:x0,y0,x1,y1' into (page_num_1based, (x0, y0, x1, y1))."""
    page_part, coords_part = spec.split(":", 1)
    page_num = int(page_part.strip())
    coords = tuple(float(c.strip()) for c in coords_part.split(","))
    if len(coords) != 4:
        raise ValueError(f"Expected 4 fractional coordinates in --crop '{spec}'")
    return page_num, coords


def main():
    parser = argparse.ArgumentParser(
        description="Extract diagrams, schematics, and figures from textbook PDFs and EPUBs with caption recognition."
    )
    parser.add_argument("-i", "--input", required=True, help="Path to input textbook file (.pdf or .epub)")
    parser.add_argument("-o", "--output", default="extracted_diagrams", help="Output directory (default: ./extracted_diagrams)")
    parser.add_argument(
        "-m", "--mode",
        choices=["auto", "scanned", "vector", "raster", "epub", "all"],
        default="auto",
        help="Extraction mode (default: auto)"
    )
    parser.add_argument("-p", "--pages", default="all", help="Page range to extract e.g. '1-20', '22,23,45-50', or 'all'")
    parser.add_argument("--dpi", type=int, default=300, help="DPI resolution for rendered diagrams (default: 300)")
    parser.add_argument("--min-size", type=int, default=100, help="Minimum width and height in pixels (default: 100)")
    parser.add_argument("--dual-mode", action="store_true", help="Generate both original/ and inverted/ assets")
    parser.add_argument("--invert", action="store_true", help="Invert extracted diagrams for dark mode")
    parser.add_argument("--no-trim", action="store_true", help="Disable whitespace trimming")
    parser.add_argument("--no-dedup", action="store_true", help="Disable perceptual deduplication of icons/logos")
    parser.add_argument("--contact-sheet", action="store_true", help="Render 0.1-grid contact sheets for target pages")
    parser.add_argument("--crop", action="append", default=[], help="Manual fractional crop 'PAGE:x0,y0,x1,y1' (repeatable)")
    parser.add_argument("--manifest", default="figures_manifest.json", help="Manifest filename (default: figures_manifest.json)")
    parser.add_argument("--catalog", default="diagrams_catalog.md", help="Markdown catalog filename (default: diagrams_catalog.md)")

    args = parser.parse_args()

    input_path = os.path.abspath(args.input)
    if not os.path.exists(input_path):
        print(f"❌ Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    output_dir = os.path.abspath(args.output)
    os.makedirs(output_dir, exist_ok=True)

    ext = os.path.splitext(input_path)[1].lower()
    start_time = time.time()
    trim = not args.no_trim
    dedup = not args.no_dedup
    shared_hashes: Set[str] = set()
    extracted_items: List[Dict[str, Any]] = []

    print(f"📖 Processing: {os.path.basename(input_path)}")
    print(f"📂 Output Directory: {output_dir}")
    if args.dual_mode:
        print("🌓 Dual-Mode Enabled: Generating both original/ and inverted/ assets.")

    if ext == ".epub" or args.mode == "epub":
        print("📑 Detected EPUB format. Running EPUB extractor...")
        extractor = EPUBExtractor(
            input_path,
            output_dir,
            min_width=args.min_size,
            min_height=args.min_size,
            dual_mode=args.dual_mode,
            invert=args.invert,
            trim=trim,
            deduplicate=dedup,
            seen_hashes=shared_hashes,
        )
        extracted_items = extractor.extract_all()

    elif ext == ".pdf":
        doc = pymupdf.open(input_path)
        total_pages = len(doc)
        page_indices = PageRangeHelper.parse_pages(args.pages, total_pages)

        if args.contact_sheet:
            sheets = ContactSheetHelper.render_contact_sheets(doc, page_indices, output_dir)
            print(f"🗂️ Rendered {len(sheets)} gridded contact sheet(s) in {os.path.join(output_dir, 'contact_sheets')}")
            doc.close()
            return

        if args.crop:
            for c_idx, spec in enumerate(args.crop, 1):
                p_num, bbox = _parse_crop_spec(spec)
                if not (1 <= p_num <= total_pages):
                    print(f"⚠️ Skipping out-of-range crop page {p_num} (1..{total_pages})")
                    continue
                extracted_items.append(
                    ContactSheetHelper.crop_manual(
                        doc,
                        p_num,
                        bbox,
                        output_dir,
                        dpi=args.dpi,
                        trim=trim,
                        dual_mode=args.dual_mode,
                        invert=args.invert,
                        index=c_idx,
                    )
                )
            doc.close()
        else:
            print(f"📄 Total PDF Pages: {total_pages} | Pages to scan: {len(page_indices)}")
            mode = args.mode
            if mode == "auto":
                mode = detect_pdf_type(doc)
                print(f"🔍 Auto-detected PDF profile: '{mode}'")

            vector_ext = PDFVectorExtractor(
                doc, output_dir, dpi=args.dpi, min_area=float(args.min_size * args.min_size / 4),
                dual_mode=args.dual_mode, invert=args.invert, trim=trim,
                deduplicate=dedup, seen_hashes=shared_hashes,
            )
            raster_ext = PDFRasterExtractor(
                doc, output_dir, min_width=args.min_size, min_height=args.min_size,
                deduplicate=dedup, dual_mode=args.dual_mode, invert=args.invert,
                trim=trim, seen_hashes=shared_hashes,
            )
            scanned_ext = PDFScannedExtractor(
                doc, output_dir, dpi=args.dpi, min_area=float(args.min_size * args.min_size / 2),
                dual_mode=args.dual_mode, invert=args.invert, trim=trim,
                deduplicate=dedup, seen_hashes=shared_hashes,
            )

            for p_idx in page_indices:
                p_num = p_idx + 1
                print(f"\rScanning page {p_num}/{total_pages}...", end="", flush=True)

                page_items: List[Dict[str, Any]] = []
                if mode in ["vector", "raster", "digital"]:
                    page_items.extend(vector_ext.extract_from_page(p_idx))
                    page_items.extend(raster_ext.extract_from_page(p_idx))
                elif mode == "scanned":
                    page_items = scanned_ext.extract_from_page(p_idx)
                elif mode == "all":
                    page_items.extend(vector_ext.extract_from_page(p_idx))
                    page_items.extend(raster_ext.extract_from_page(p_idx))
                    if not page_items:
                        page_items.extend(scanned_ext.extract_from_page(p_idx))

                extracted_items.extend(page_items)

            print()
            doc.close()
    else:
        print(f"❌ Unsupported file extension: {ext}. Only .pdf and .epub are currently supported.", file=sys.stderr)
        sys.exit(1)

    extracted_items.sort(key=lambda x: (x.get("page_number", 0), x.get("figure_number", "")))

    manifest_file = os.path.join(output_dir, args.manifest)
    catalog_file = os.path.join(output_dir, args.catalog)

    meta = {
        "source_file": os.path.basename(input_path),
        "source_path": input_path,
        "mode_used": args.mode,
        "dpi": args.dpi,
        "dual_mode": args.dual_mode,
        "trimmed": trim,
        "extracted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "time_taken_seconds": round(time.time() - start_time, 2),
    }

    CatalogHelper.write_manifest(manifest_file, extracted_items, meta)
    CatalogHelper.write_markdown_catalog(catalog_file, extracted_items, input_path)

    elapsed = round(time.time() - start_time, 2)
    print(f"\n✅ Extraction Complete in {elapsed}s!")
    print(f"✨ Total Figures Extracted: {len(extracted_items)}")
    print(f"📋 Visual Catalog: {catalog_file}")
    print(f"📊 Metadata Manifest: {manifest_file}")


if __name__ == "__main__":
    main()
