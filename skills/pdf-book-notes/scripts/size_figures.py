#!/usr/bin/env python3
"""
Per-figure size planner for PDF book notes.

A single global `max-height` makes every tall diagram fill half a page and a
single `max-width` makes dense diagrams unreadable. This script sizes each
figure independently from its aspect ratio and visual density, then writes
Pandoc image attributes (`{width=NN%}`) into the Markdown source.

The percentages are tuned for the default print content width (540 pt / 7.5 in
inside 0.5 in page margins) and are capped so figures never upscale past their
native resolution.

Usage
-----
    # Inspect suggestions without touching NOTES.md
    python3 size_figures.py -i NOTES.md

    # Write widths for figures that do not have one yet
    python3 size_figures.py -i NOTES.md --write

    # Re-size every figure (overwrites existing width attributes)
    python3 size_figures.py -i NOTES.md --write --force

    # Hand-tune specific figures with a manifest, then apply
    python3 size_figures.py -i NOTES.md --manifest figure_sizes.json --write

    # Generate a labelled contact sheet for visual review
    python3 size_figures.py -i NOTES.md --contact-sheet figures.png

Manifest format (basename or fnmatch pattern -> override)::

    {
      "p278_fig_6_2_raw_ingredients_storage_systems_and_orig.png": {"width": 35},
      "p281_*": {"height_in": 2.9},
      "p470_*": {"width": 80}
    }

`height_in` is converted to a width using the image's own aspect ratio.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
except ImportError as exc:  # pragma: no cover - dependency guard
    raise SystemExit("size_figures.py requires Pillow and numpy: pip install pillow numpy") from exc


DEFAULT_CONTENT_WIDTH_PT = 540.0  # Letter width 612 pt minus 2 x 0.5 in margins
MIN_WIDTH_PCT = 24.0
MAX_NATIVE_SCALE = 1.0  # never display an image larger than its source pixels

# Markdown image match: ![caption](path){attrs}
IMAGE_RE = re.compile(
    r"(?P<prefix>!\[(?P<caption>[^\]]*)\]\()"
    r"(?P<src>[^)\s]+)"
    r"(?P<suffix>\)(?:\{[^}]*\})?)"
)
ATTR_RE = re.compile(r"\{([^}]*)\}")


def _split_attrs(attr_block: Optional[str]) -> List[str]:
    if not attr_block:
        return []
    inner = ATTR_RE.search(attr_block)
    if not inner:
        return []
    return [tok for tok in inner.group(1).split() if tok]


def _set_width_attr(attr_block: Optional[str], pct: int) -> str:
    """Return a Pandoc attribute block with width=NN%, preserving other attrs."""
    tokens = [tok for tok in _split_attrs(attr_block) if not tok.startswith("width=")]
    tokens.append(f"width={pct}%")
    return "{" + " ".join(tokens) + "}"


def _current_width(attr_block: Optional[str]) -> Optional[float]:
    for tok in _split_attrs(attr_block):
        if tok.startswith("width="):
            m = re.match(r"width=([0-9.]+)%?$", tok)
            if m:
                return float(m.group(1))
    return None


def _fenced_code_ranges(text: str) -> List[Tuple[int, int]]:
    """Return character ranges occupied by fenced code blocks (``` or ~~~)."""
    ranges: List[Tuple[int, int]] = []
    pos = 0
    in_fence = False
    start = 0
    for line in text.splitlines(keepends=True):
        if re.match(r"^\s*(```|~~~)", line):
            if not in_fence:
                in_fence = True
                start = pos
            else:
                in_fence = False
                ranges.append((start, pos + len(line)))
        pos += len(line)
    if in_fence:
        ranges.append((start, len(text)))
    return ranges


def _in_ranges(index: int, ranges: Sequence[Tuple[int, int]]) -> bool:
    return any(start <= index < end for start, end in ranges)


def _percentile_ranks(values: Sequence[float]) -> List[float]:
    """Map values to 0..1 by rank (robust to outliers and mixed scales)."""
    if len(values) <= 1:
        return [0.5] * len(values)
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    for rank, idx in enumerate(order):
        ranks[idx] = rank / (len(values) - 1)
    return ranks


def _figure_metrics(path: str) -> Optional[Dict[str, float]]:
    try:
        with Image.open(path) as im:
            # Composite transparency onto white so ink/edge metrics are not
            # skewed by a transparent layer being converted to black.
            if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                rgba = im.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, "white")
                canvas.paste(rgba, mask=rgba.split()[-1])
                im = canvas
            else:
                im = im.convert("RGB")
            w, h = im.size
            if not w or not h:
                return None

            gray = im.convert("L")
            scale = min(1.0, 480.0 / max(w, h))
            if scale < 1.0:
                gray = gray.resize((max(1, int(w * scale)), max(1, int(h * scale))))

            arr = np.asarray(gray, dtype=np.float32)
            background = float(np.median(arr))
            ink = float(np.mean(np.abs(arr - background) > 22.0))

            edges = np.asarray(gray.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
            edge = float(np.mean(edges > 35.0))

            thumb = np.asarray(im.resize((64, 64)), dtype=np.float32)
            color_std = float(thumb.std())

            return {
                "width": float(w),
                "height": float(h),
                "aspect": w / h,
                "ink": ink,
                "edge": edge,
                "color_std": color_std,
            }
    except Exception:
        return None


def _native_max_pct(width_px: float, content_width_pt: float) -> float:
    # CSS px -> pt is 0.75; also never upscale beyond 100% of the text column.
    native_pct = width_px * 0.75 / content_width_pt * 100.0
    return max(MIN_WIDTH_PCT, min(100.0, native_pct * MAX_NATIVE_SCALE))


def _suggest_width(metrics: Dict[str, float], detail: float, content_width_pt: float) -> int:
    """Compute a per-figure width percentage.

    Edge density (text/label transitions) dominates; solid fills count less. Very wide
    figures get a small width bonus because their vertical cost is low; portrait
    figures are kept narrower so they do not dominate a page.
    """
    aspect = metrics["aspect"]
    photo_like = metrics["color_std"] > 58.0 and metrics["edge"] < 0.14 and metrics["ink"] < 0.80
    # Dashboards/screenshots have thin, low-ink UI lines but need width to stay legible.
    screenshot_like = (
        aspect > 1.6
        and metrics["ink"] < 0.18
        and 0.09 < metrics["edge"] < 0.16
        and metrics["color_std"] < 35.0
    )

    base = 52.0 + 30.0 * detail
    if aspect >= 2.5:
        base += 12.0
    if aspect >= 3.5:
        base += 5.0
    if aspect < 1.1:
        base -= 8.0
    if screenshot_like:
        base += 18.0

    # Maximum vertical footprint (points) before scrolling becomes jarring.
    height_cap = 160.0 + 100.0 * detail
    if aspect < 1.05:
        height_cap += 15.0
    if photo_like:
        height_cap -= 45.0
    if screenshot_like:
        height_cap += 25.0
    height_cap = max(155.0, min(285.0, height_cap))

    width_by_height = height_cap * aspect / content_width_pt * 100.0
    width = min(base, width_by_height)
    width = max(MIN_WIDTH_PCT, min(width, _native_max_pct(metrics["width"], content_width_pt)))
    return int(round(width))


def load_manifest(path: Optional[str]) -> Dict[str, Dict[str, float]]:
    if not path:
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise SystemExit("Manifest must be a JSON object mapping filenames to overrides.")
    return data


def _manifest_override(
    basename: str, manifest: Dict[str, Dict[str, float]]
) -> Optional[Dict[str, float]]:
    if not manifest:
        return None
    if basename in manifest:
        return manifest[basename]
    for pattern, value in manifest.items():
        if fnmatch.fnmatch(basename, pattern):
            return value
    return None


def plan_figures(
    md_text: str,
    base_dir: str,
    manifest: Optional[Dict[str, Dict[str, float]]] = None,
    force: bool = False,
    content_width_pt: float = DEFAULT_CONTENT_WIDTH_PT,
) -> Tuple[str, List[Dict[str, object]]]:
    """Return (new_markdown, rows) with a width decision for every image."""
    manifest = manifest or {}
    code_ranges = _fenced_code_ranges(md_text)
    matches = [m for m in IMAGE_RE.finditer(md_text) if not _in_ranges(m.start(), code_ranges)]
    if not matches:
        return md_text, []

    prepared: List[Dict[str, object]] = []
    for m in matches:
        src = m.group("src")
        if re.match(r"^[a-z]+://|^data:|^//", src, re.IGNORECASE):
            continue
        clean = src.split("#", 1)[0].split("?", 1)[0]
        path = os.path.normpath(os.path.join(base_dir, clean))
        if not os.path.isfile(path):
            continue
        metrics = _figure_metrics(path)
        if not metrics:
            continue
        suffix = m.group("suffix") or ""
        # suffix is ")" or "){...}"; strip the closing paren before reading attrs.
        attr_block = suffix[1:] if suffix[1:].startswith("{") else ""
        prepared.append(
            {
                "match": m,
                "src": src,
                "path": path,
                "basename": os.path.basename(path),
                "caption": m.group("caption"),
                "attr_block": attr_block or None,
                "current": _current_width(attr_block or None),
                "metrics": metrics,
            }
        )

    if not prepared:
        return md_text, []

    # Normalise detail across the whole book so "dense" is relative, not absolute.
    inks = [float(item["metrics"]["ink"]) for item in prepared]  # type: ignore[index]
    edges = [float(item["metrics"]["edge"]) for item in prepared]  # type: ignore[index]
    ink_rank = _percentile_ranks(inks)
    edge_rank = _percentile_ranks(edges)

    rows: List[Dict[str, object]] = []
    replacements: List[Tuple[re.Match, str]] = []

    for i, item in enumerate(prepared):
        metrics = item["metrics"]  # type: ignore[assignment]
        assert isinstance(metrics, dict)
        detail = 0.30 * ink_rank[i] + 0.70 * edge_rank[i]

        override = _manifest_override(str(item["basename"]), manifest)
        source = "heuristic"
        width: Optional[int] = None
        if override:
            if "width" in override:
                width = int(round(float(override["width"])))
                source = "manifest"
            elif "height_in" in override:
                height_pt = float(override["height_in"]) * 72.0
                width = int(round(height_pt * float(metrics["aspect"]) / content_width_pt * 100.0))
                source = "manifest"
            elif override.get("auto"):
                width = _suggest_width(metrics, detail, content_width_pt)
                source = "manifest(auto)"

        if width is None:
            width = _suggest_width(metrics, detail, content_width_pt)

        width = int(max(MIN_WIDTH_PCT, min(width, _native_max_pct(float(metrics["width"]), content_width_pt))))
        current = item["current"]
        apply_width = force or current is None or source.startswith("manifest")

        new_attr = item["attr_block"]
        if apply_width:
            new_attr = _set_width_attr(item["attr_block"], width)  # type: ignore[arg-type]
            m = item["match"]
            assert isinstance(m, re.Match)
            replacements.append((m, f"{m.group('prefix')}{item['src']}{m.group('suffix')[0]}{new_attr}"))

        height_pt = width / 100.0 * content_width_pt / float(metrics["aspect"])
        rows.append(
            {
                "basename": item["basename"],
                "path": item["path"],
                "aspect": float(metrics["aspect"]),
                "ink": float(metrics["ink"]),
                "edge": float(metrics["edge"]),
                "detail": detail,
                "current": current,
                "width": width,
                "height_in": height_pt / 72.0,
                "source": source,
                "applied": apply_width,
                "caption": item["caption"],
            }
        )

    new_text = md_text
    # Apply from the end so earlier match offsets stay valid.
    for m, replacement in sorted(replacements, key=lambda pair: pair[0].start(), reverse=True):
        new_text = new_text[: m.start()] + replacement + new_text[m.end():]

    return new_text, rows


def _write_contact_sheet(rows: List[Dict[str, object]], out_path: str, base_dir: str) -> None:
    cols, cell_w, cell_h = 3, 640, 520
    import math

    n = len(rows)
    if not n:
        return
    sheet = Image.new("RGB", (cols * cell_w, math.ceil(n / cols) * cell_h), "white")
    draw = ImageDraw.Draw(sheet)
    for i, row in enumerate(rows):
        src = os.path.join(base_dir, str(row["basename"]))
        # basename is enough only if all figures share one directory; fall back to a
        # full path stored on the row when available.
        src = str(row.get("path") or src)
        try:
            im = Image.open(src).convert("RGB")
        except Exception:
            continue
        im.thumbnail((cell_w - 24, cell_h - 70))
        x = (i % cols) * cell_w + 12
        y = (i // cols) * cell_h + 42
        sheet.paste(im, (x, y))
        label = f"{i + 1}. {row['basename'][:44]}  ->  {row['width']}%  ({row['height_in']:.1f} in)"
        if row.get("current"):
            label += f"  [was {int(row['current'])}%]"
        draw.text((x, y - 30), label, fill="#111111")
    sheet.save(out_path)


def _print_table(rows: List[Dict[str, object]], applied_file: Optional[str]) -> None:
    if not rows:
        print("No local Markdown image references found.")
        return
    print(f"{'#':>3}  {'figure':50} {'aspect':>6} {'detail':>6} {'now':>5} {'size':>5} {'height':>7}  source")
    for i, row in enumerate(rows, 1):
        current = row["current"]
        current_s = f"{int(current)}%" if current else "-"
        print(
            f"{i:>3}  {str(row['basename'])[:50]:50} "
            f"{float(row['aspect']):6.2f} {float(row['detail']):6.2f} "
            f"{current_s:>5} {int(row['width']):4d}% {float(row['height_in']):6.2f}in  "
            f"{row['source']}"
        )
    heights = [float(r["height_in"]) for r in rows]
    print(
        f"\n{len(rows)} figures | tallest {max(heights):.2f} in | "
        f"mean {sum(heights) / len(heights):.2f} in"
    )
    if applied_file:
        print(f"Wrote per-figure widths to {applied_file}")
    else:
        print("Dry run: re-run with --write to persist width attributes.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Assign a custom display width to every figure in a Markdown study guide."
    )
    parser.add_argument("-i", "--input", required=True, help="Markdown file (e.g. NOTES.md)")
    parser.add_argument("--write", action="store_true", help="Persist widths into the Markdown file")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-size every figure, overwriting existing width attributes",
    )
    parser.add_argument("--manifest", default="", help="JSON file with per-figure width/height overrides")
    parser.add_argument(
        "--content-width-pt",
        type=float,
        default=DEFAULT_CONTENT_WIDTH_PT,
        help=f"Printable text-column width in points (default {DEFAULT_CONTENT_WIDTH_PT:.0f})",
    )
    parser.add_argument("--contact-sheet", default="", help="Optional PNG contact sheet for visual review")
    parser.add_argument("--json", action="store_true", help="Emit the decision table as JSON")
    args = parser.parse_args()

    input_path = os.path.abspath(args.input)
    if not os.path.isfile(input_path):
        print(f"Error: input not found: {input_path}", file=sys.stderr)
        return 1

    base_dir = os.path.dirname(input_path)
    with open(input_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    manifest = load_manifest(args.manifest or None)
    new_text, rows = plan_figures(
        md_text,
        base_dir,
        manifest=manifest,
        force=args.force,
        content_width_pt=args.content_width_pt,
    )

    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        _print_table(rows, input_path if args.write else None)

    if args.contact_sheet:
        _write_contact_sheet(rows, os.path.abspath(args.contact_sheet), base_dir)
        print(f"Contact sheet: {os.path.abspath(args.contact_sheet)}")

    if args.write and new_text != md_text:
        with open(input_path, "w", encoding="utf-8") as f:
            f.write(new_text)
        return 0
    if args.write:
        print("No width changes were needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
