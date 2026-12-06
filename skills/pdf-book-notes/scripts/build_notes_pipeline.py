#!/usr/bin/env python3
"""
Master Compilation Pipeline for Book Notes.
Transforms Markdown study notes into:
1. Interactive Web Guide (.html) with MathJax, Mermaid, and inverted dark-mode figures.
2. Publication-Quality Print Document (.pdf) with original figures rendered via Headless Chrome.
3. Validates and auto-repairs LaTeX, Mermaid, and list-spacing hazards in memory by default
   (use --in-place / --fix to persist repairs back to the source Markdown).
4. Runs asset-existence and Headless Chromium DOM verification.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Optional
from urllib.parse import unquote

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from utils import (
    DOMRenderValidator,
    FormulaSheetHelper,
    LaTeXValidator,
    MarkdownListFormatter,
    MermaidValidator,
    find_chrome_binary,
)

try:
    from size_figures import load_manifest, plan_figures
except ImportError:  # pragma: no cover - Pillow/numpy missing
    load_manifest = None  # type: ignore[assignment]
    plan_figures = None  # type: ignore[assignment]

DEFAULT_MATHJAX_URL = "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"
DEFAULT_MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs"


def _swap_figure_paths(html_text: str, base_dir: str, target_mode: str) -> str:
    """
    Swap figure paths between original/ and inverted/ only when the target asset exists on disk.
    target_mode: 'inverted' (for HTML) or 'original' (for PDF).
    """
    if target_mode == "inverted":
        pattern = r'src=(["\'])([^"\']*/original/[^"\']+)\1'

        def repl(match: re.Match) -> str:
            quote, path = match.group(1), match.group(2)
            if path.startswith(("http://", "https://", "data:", "//")):
                return match.group(0)
            inv_path = path.replace("/original/", "/inverted/")
            inv_path = re.sub(r'_orig(\.[a-zA-Z0-9]+)$', r'_inverted\1', inv_path)
            resolved = os.path.normpath(os.path.join(base_dir, unquote(inv_path.split("#", 1)[0].split("?", 1)[0])))
            if os.path.exists(resolved):
                return f'src={quote}{inv_path}{quote}'
            return match.group(0)

        return re.sub(pattern, repl, html_text)

    pattern = r'src=(["\'])([^"\']*/inverted/[^"\']+)\1'

    def repl_orig(match: re.Match) -> str:
        quote, path = match.group(1), match.group(2)
        if path.startswith(("http://", "https://", "data:", "//")):
            return match.group(0)
        orig_path = path.replace("/inverted/", "/original/")
        orig_path = re.sub(r'_inverted(\.[a-zA-Z0-9]+)$', r'_orig\1', orig_path)
        resolved = os.path.normpath(os.path.join(base_dir, unquote(orig_path.split("#", 1)[0].split("?", 1)[0])))
        if os.path.exists(resolved):
            return f'src={quote}{orig_path}{quote}'
        return match.group(0)

    return re.sub(pattern, repl_orig, html_text)


def _wrap_tables(html_text: str) -> str:
    """Wrap Pandoc <table> elements in <div class='table-wrap'> for horizontal-only scroll."""
    return re.sub(
        r'(<table\b[^>]*>.*?</table>)',
        r'<div class="table-wrap">\1</div>',
        html_text,
        flags=re.DOTALL,
    )


def compile_notes(
    input_md: str,
    output_html: str = "",
    output_pdf: str = "",
    header_file: str = "",
    doc_title: str = "Academic Study Guide",
    skip_pdf: bool = False,
    in_place: bool = False,
    skip_dom: bool = False,
    allow_dom_errors: bool = False,
    include_toc: bool = False,
    mathjax_url: str = DEFAULT_MATHJAX_URL,
    mermaid_url: str = DEFAULT_MERMAID_URL,
    dump_formulas: str = "",
    size_figures: bool = False,
    resize_figures: bool = False,
    figure_manifest: str = "",
) -> int:
    input_path = os.path.abspath(input_md)
    if not os.path.exists(input_path):
        print(f"❌ Error: Input file not found: {input_path}", file=sys.stderr)
        return 1

    if not shutil.which("pandoc"):
        print("❌ Error: 'pandoc' executable not found on PATH. Install pandoc to compile notes.", file=sys.stderr)
        return 1

    work_dir = os.path.dirname(input_path)
    base_name = os.path.splitext(os.path.basename(input_path))[0]

    output_html = os.path.abspath(output_html) if output_html else os.path.join(work_dir, f"{base_name}.html")
    output_pdf = os.path.abspath(output_pdf) if output_pdf else os.path.join(work_dir, f"{base_name}.pdf")

    with open(input_path, "r", encoding="utf-8") as f:
        md_content = f.read()

    total_repairs = 0

    # Step 0A: Validate & repair LaTeX syntax & control bytes
    latex_warnings = LaTeXValidator.validate(md_content)
    if latex_warnings:
        print("⚠️ LaTeX Syntax Warnings:")
        for w in latex_warnings:
            print(f"   • {w}")
        md_content, l_fixes = LaTeXValidator.repair_math(md_content)
        if l_fixes > 0:
            total_repairs += l_fixes
            print(f"   • Applied {l_fixes} LaTeX repairs ({'written' if in_place else 'in-memory'}).")
    else:
        print("[✓] LaTeX math syntax validated cleanly.")

    # Step 0B: Validate & repair Mermaid diagram syntax
    mermaid_warnings = MermaidValidator.validate(md_content)
    if mermaid_warnings:
        print("⚠️ Mermaid Syntax Warnings:")
        for w in mermaid_warnings:
            print(f"   • {w}")
        md_content, m_fixes = MermaidValidator.repair_diagrams(md_content)
        if m_fixes > 0:
            total_repairs += m_fixes
            print(f"   • Applied {m_fixes} Mermaid diagram repairs ({'written' if in_place else 'in-memory'}).")
    else:
        print("[✓] Mermaid diagram syntax validated cleanly.")

    # Step 0C: Validate & format list spacing
    md_content, list_fixes = MarkdownListFormatter.format_lists(md_content)
    if list_fixes > 0:
        total_repairs += list_fixes
        print(f"[✓] Formatted {list_fixes} list items with blank-line spacing ({'written' if in_place else 'in-memory'}).")

    # Step 0D: Optional per-figure custom sizing (aspect ratio + visual density)
    sizing_changes = 0
    if resize_figures:
        size_figures = True
    if size_figures:
        if plan_figures is None or load_manifest is None:
            print("❌ Error: --size-figures requires Pillow and numpy.", file=sys.stderr)
            return 1
        try:
            manifest = load_manifest(figure_manifest) if figure_manifest else {}
        except Exception as exc:
            print(f"❌ Error: could not read figure manifest: {exc}", file=sys.stderr)
            return 1
        md_content, size_rows = plan_figures(
            md_content,
            os.path.dirname(input_path),
            manifest=manifest,
            force=resize_figures,
        )
        if size_rows:
            sizing_changes = sum(1 for row in size_rows if row["applied"])
            tallest = max(float(row["height_in"]) for row in size_rows)
            print(
                f"[✓] Sized {len(size_rows)} figures ({sizing_changes} updated) | "
                f"tallest {tallest:.2f} in ({'in-memory' if not in_place else 'written'})."
            )
        else:
            print("[i] No local figure references found to size.")

    if in_place and (total_repairs > 0 or sizing_changes > 0):
        with open(input_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        print(f"[✓] Persisted {total_repairs} repair(s) and {sizing_changes} figure size(s) to {input_path}")

    # Optional: dump extracted formulas
    if dump_formulas:
        eqs = FormulaSheetHelper.extract_equations(md_content)
        dump_path = os.path.abspath(dump_formulas)
        with open(dump_path, "w", encoding="utf-8") as f:
            f.write(f"# Extracted Formula Matrix ({len(eqs)} equations)\n\n")
            f.write("| Section | Equation |\n| :--- | :--- |\n")
            for eq in eqs:
                sec = eq["section"].replace("|", "\\|")
                lat = " ".join(eq["latex"].splitlines()).replace("|", "\\|")
                f.write(f"| {sec} | $${lat}$$ |\n")
        print(f"[✓] Extracted {len(eqs)} formulas to {dump_path}")

    # Locate HTML header template
    if not header_file or not os.path.exists(header_file):
        default_header = os.path.join(SCRIPT_DIR, "..", "templates", "html_header.html")
        if os.path.exists(default_header):
            header_file = os.path.abspath(default_header)
        else:
            print(f"❌ Error: Header template not found: {header_file}", file=sys.stderr)
            return 1

    # Prepare header (allowing custom Mermaid CDN override if specified)
    header_to_use = header_file
    tmp_header_path: Optional[str] = None
    if mermaid_url != DEFAULT_MERMAID_URL:
        with open(header_file, "r", encoding="utf-8") as f:
            hdr_txt = f.read().replace(DEFAULT_MERMAID_URL, mermaid_url)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".html", delete=False) as tf_hdr:
            tf_hdr.write(hdr_txt)
            tmp_header_path = tf_hdr.name
            header_to_use = tmp_header_path

    print(f"📄 Source Notes: {os.path.basename(input_path)}")
    print(f"🎨 HTML Header Template: {header_file}")

    # Step 1: Single-pass Pandoc compilation (MD -> base HTML5)
    base_html = ""
    tmp_md_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=work_dir, prefix="_tmp_build_", suffix=".md", delete=False) as tf_md:
            tf_md.write(md_content)
            tmp_md_path = tf_md.name

        cmd_pandoc = [
            "pandoc", tmp_md_path,
            "-f", "markdown-yaml_metadata_block",
            "-t", "html5",
            "--standalone",
            f"--mathjax={mathjax_url}",
            "-H", header_to_use,
            "--metadata", f"title={doc_title}",
        ]
        if include_toc:
            cmd_pandoc.append("--table-of-contents")

        print("[+] Compiling Markdown to base HTML5 via single Pandoc pass...")
        res = subprocess.run(cmd_pandoc, check=True, capture_output=True, text=True)
        base_html = _wrap_tables(res.stdout)
    finally:
        if tmp_md_path and os.path.exists(tmp_md_path):
            os.remove(tmp_md_path)
        if tmp_header_path and os.path.exists(tmp_header_path):
            os.remove(tmp_header_path)

    # Step 2: Write Interactive HTML (swapping original/ -> inverted/ where present on disk)
    html_dir = os.path.dirname(output_html)
    os.makedirs(html_dir, exist_ok=True)
    html_updated = _swap_figure_paths(base_html, html_dir, "inverted")
    with open(output_html, "w", encoding="utf-8") as f:
        f.write(html_updated)

    html_size_kb = round(os.path.getsize(output_html) / 1024, 1)
    print(f"[✓] Successfully generated HTML: {output_html} ({html_size_kb} KB)")

    # Step 3: Render Print PDF using strictly original light-mode figures
    if not skip_pdf:
        chrome_bin = find_chrome_binary()
        if not chrome_bin:
            print("❌ Error: Chrome/Chromium not found for PDF rendering. Pass --skip-pdf or set CHROME_BIN.", file=sys.stderr)
            return 1

        print(f"[+] Rendering print-ready PDF using Headless Chrome ({os.path.basename(chrome_bin)})...")
        pdf_html = _swap_figure_paths(base_html, work_dir, "original")
        tmp_pdf_html: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=work_dir, prefix="_tmp_pdf_", suffix=".html", delete=False) as tf_pdf:
                tf_pdf.write(pdf_html)
                tmp_pdf_html = tf_pdf.name

            os.makedirs(os.path.dirname(output_pdf), exist_ok=True)
            cmd_chrome = [
                chrome_bin, "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                "--disable-background-networking",
                "--disable-default-apps",
                "--disable-extensions",
                "--disable-sync",
                "--disable-translate",
                "--no-first-run",
                "--virtual-time-budget=60000",
                "--run-all-compositor-stages-before-draw",
                f"--print-to-pdf={output_pdf}",
                f"file://{tmp_pdf_html}"
            ]
            subprocess.run(cmd_chrome, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            if tmp_pdf_html and os.path.exists(tmp_pdf_html):
                os.remove(tmp_pdf_html)

        if os.path.exists(output_pdf):
            size_mb = round(os.path.getsize(output_pdf) / (1024 * 1024), 2)
            print(f"[✓] Successfully generated PDF: {output_pdf} ({size_mb} MB)")
        else:
            print(f"[-] Warning: Failed to render PDF: {output_pdf}", file=sys.stderr)
            return 1

    # Step 4: Headless DOM + Asset Verification
    if not skip_dom:
        print("[+] Running Headless Chromium DOM & asset verification...")
        expected_mermaid = len(re.findall(r'^```mermaid\b', md_content, flags=re.MULTILINE))
        dom_res = DOMRenderValidator.verify_html(output_html, expected_mermaid=expected_mermaid)
        print(f"   • MathJax: {dom_res['mathjax_rendered']} formulas rendered | {dom_res['mathjax_errors']} errors")
        print(f"   • Mermaid: {dom_res['mermaid_rendered']} diagrams rendered | {dom_res['mermaid_errors']} errors")
        print(f"   • Lists: {dom_res['collapsed_lists']} collapsed inline list paragraph(s)")
        print(f"   • Assets: {dom_res['missing_assets']} missing local image(s)")
        if dom_res["error_details"]:
            print("⚠️ DOM Verification Alerts:")
            for err in dom_res["error_details"]:
                print(f"   • {err}")
            if not allow_dom_errors:
                return 2
        else:
            print("✅ DOM Verification Passed: Zero MathJax, Mermaid, asset, or collapsed-list errors!")

    print("\n🎉 Build Pipeline Complete!")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Compile Markdown notes into interactive HTML & print-ready PDF.")
    parser.add_argument("-i", "--input", required=True, help="Input Markdown file (e.g. NOTES.md)")
    parser.add_argument("--output-html", default="", help="Custom output HTML path")
    parser.add_argument("--output-pdf", default="", help="Custom output PDF path")
    parser.add_argument("--header", default="", help="Custom HTML header template")
    parser.add_argument("--title", default="Master Study Guide", help="Document Title")
    parser.add_argument("--skip-pdf", action="store_true", help="Skip PDF generation")
    parser.add_argument("--in-place", "--fix", dest="in_place", action="store_true", help="Persist auto-repairs back to input Markdown file")
    parser.add_argument("--skip-dom", action="store_true", help="Skip Headless Chromium DOM verification")
    parser.add_argument("--allow-dom-errors", action="store_true", help="Exit 0 even if DOM verification reports errors")
    parser.add_argument("--toc", action="store_true", help="Include Pandoc table of contents")
    parser.add_argument("--mathjax-url", default=DEFAULT_MATHJAX_URL, help="Custom MathJax script URL")
    parser.add_argument("--mermaid-url", default=DEFAULT_MERMAID_URL, help="Custom Mermaid ESM URL")
    parser.add_argument("--dump-formulas", default="", help="Optional path to export extracted $$ equations table")
    parser.add_argument(
        "--size-figures",
        action="store_true",
        help="Assign per-figure widths (aspect ratio + visual density) to figures that lack one",
    )
    parser.add_argument(
        "--resize-figures",
        action="store_true",
        help="Recompute every figure width, overwriting existing width attributes",
    )
    parser.add_argument(
        "--figure-manifest",
        default="",
        help="JSON overrides for figure widths/heights (implies per-figure sizing)",
    )

    args = parser.parse_args()
    sys.exit(
        compile_notes(
            input_md=args.input,
            output_html=args.output_html,
            output_pdf=args.output_pdf,
            header_file=args.header,
            doc_title=args.title,
            skip_pdf=args.skip_pdf,
            in_place=args.in_place,
            skip_dom=args.skip_dom,
            allow_dom_errors=args.allow_dom_errors,
            include_toc=args.toc,
            mathjax_url=args.mathjax_url,
            mermaid_url=args.mermaid_url,
            dump_formulas=args.dump_formulas,
            size_figures=args.size_figures or bool(args.figure_manifest),
            resize_figures=args.resize_figures,
            figure_manifest=args.figure_manifest,
        )
    )


if __name__ == "__main__":
    main()
