#!/usr/bin/env python3
"""
PDF Outline & Table of Contents (TOC) Extractor.
Extracts hierarchical bookmarks, chapter boundaries, page labels, and chapter page ranges
from textbook PDFs. Provides keyword search across chapter/section titles.
"""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List
import pymupdf


def extract_toc_tree(doc: pymupdf.Document, max_depth: int = 4) -> List[Dict[str, Any]]:
    """
    Extract hierarchical Table of Contents bookmarks from PyMuPDF document.
    Filters out broken destinations (page < 1) and enriches with PDF page labels if present.
    """
    raw_toc = doc.get_toc(simple=False)
    if not raw_toc:
        return []

    total_pages = len(doc)
    tree: List[Dict[str, Any]] = []
    for item in raw_toc:
        lvl, title, page = item[0], item[1].strip(), item[2]
        if lvl > max_depth or page < 1 or page > total_pages:
            continue
        entry: Dict[str, Any] = {
            "level": lvl,
            "title": title,
            "page": page,
        }
        try:
            label = doc[page - 1].get_label()
            if label:
                entry["page_label"] = label
        except Exception:
            pass
        if len(item) > 3 and item[3] is not None:
            entry["dest"] = str(item[3])
        tree.append(entry)
    return tree


def compute_chapter_ranges(toc: List[Dict[str, Any]], total_pages: int, target_level: int = 1) -> List[Dict[str, Any]]:
    """Compute [start_page, end_page] spans for entries at `target_level`."""
    top_items = [item for item in toc if item["level"] == target_level]
    if not top_items and toc:
        min_lvl = min(item["level"] for item in toc)
        top_items = [item for item in toc if item["level"] == min_lvl]

    ranges: List[Dict[str, Any]] = []
    for i, item in enumerate(top_items):
        start_p = item["page"]
        if i + 1 < len(top_items):
            end_p = max(start_p, top_items[i + 1]["page"] - 1)
        else:
            end_p = total_pages
        ranges.append({
            "title": item["title"],
            "start_page": start_p,
            "end_page": end_p,
            "page_count": end_p - start_p + 1,
        })
    return ranges


def search_toc(toc: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """Filter TOC items matching keyword query (case-insensitive)."""
    q = query.lower()
    return [item for item in toc if q in item["title"].lower()]


def fallback_scan_headings(doc: pymupdf.Document, max_pages_to_scan: int = 30) -> List[Dict[str, Any]]:
    """
    Fallback heuristic for PDFs without bookmark trees: scans initial pages for Table of Contents text,
    supporting multi-level section numbers (e.g., 1.2.3) and dotted leaders.
    """
    toc_candidates: List[Dict[str, Any]] = []
    chapter_pattern = re.compile(
        r'^(?:Chapter|Unit|Part|Section|Appendix|\d+(?:\.\d+)*)\b[\s:.\-–—]*.*?[\s.]+(\d+)$',
        re.IGNORECASE,
    )

    for p_idx in range(min(max_pages_to_scan, len(doc))):
        text = doc[p_idx].get_text("text")
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            m = chapter_pattern.match(line)
            if m:
                target_page = int(m.group(1))
                if target_page < 1 or target_page > len(doc):
                    continue
                is_top = bool(re.match(r'^(?:Chapter|Unit|Part|Appendix)\b', line, re.IGNORECASE))
                clean_title = re.sub(r'[\s.]{3,}\d+$', '', line).strip()
                toc_candidates.append({
                    "level": 1 if is_top else 2,
                    "title": clean_title,
                    "page": target_page,
                    "source": f"scanned_toc_p{p_idx + 1}",
                })
    return toc_candidates


def print_outline(toc: List[Dict[str, Any]]):
    """Pretty-print outline hierarchy with page numbers."""
    if not toc:
        print("  (No outline items found)")
        return
    for item in toc:
        indent = "  " * (item["level"] - 1)
        lbl = f" (book p.{item['page_label']})" if item.get("page_label") else ""
        print(f"{indent}• [{item['page']:3d}]{lbl} {item['title']}")


def main():
    parser = argparse.ArgumentParser(
        description="Extract book outline, chapter list, and section page mapping from PDF."
    )
    parser.add_argument("-i", "--input", required=True, help="Path to textbook PDF")
    parser.add_argument("-o", "--output", default="", help="Optional JSON output file path")
    parser.add_argument("-s", "--search", default="", help="Search query to filter TOC entries")
    parser.add_argument("--max-depth", type=int, default=3, help="Max outline nesting depth (default: 3)")
    parser.add_argument("--chapter-ranges", action="store_true", help="Print computed chapter start-end page ranges")
    args = parser.parse_args()

    input_path = os.path.abspath(args.input)
    if not os.path.exists(input_path):
        print(f"❌ Error: File not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    doc = pymupdf.open(input_path)
    total_pages = len(doc)
    print(f"📖 Analyzing: {os.path.basename(input_path)} ({total_pages} pages)")

    toc = extract_toc_tree(doc, max_depth=args.max_depth)
    source_type = "pdf_bookmarks"

    if not toc:
        print("⚠️ No embedded bookmark tree found. Running fallback TOC scan...")
        toc = fallback_scan_headings(doc)
        source_type = "scanned_text"

    chapters = compute_chapter_ranges(toc, total_pages)

    if args.search:
        results = search_toc(toc, args.search)
        print(f"\n🔍 Search Results for '{args.search}' ({len(results)} matches):")
        print_outline(results)
    elif args.chapter_ranges:
        print(f"\n📚 Chapter Page Ranges ({len(chapters)} top-level entries):")
        for ch in chapters:
            print(f"  • [{ch['start_page']:3d}-{ch['end_page']:3d}] ({ch['page_count']} pp.) {ch['title']}")
    else:
        print(f"\n📑 Book Outline ({len(toc)} entries, source: {source_type}):")
        print_outline(toc)

    if args.output:
        out_path = os.path.abspath(args.output)
        payload = {
            "book": os.path.basename(input_path),
            "total_pages": total_pages,
            "source_type": source_type,
            "entries_count": len(toc),
            "chapter_ranges": chapters,
            "outline": toc,
        }
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"\n💾 Saved outline map to: {out_path}")

    doc.close()


if __name__ == "__main__":
    main()
