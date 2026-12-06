import importlib.util
import os
import shutil
import sys
import pymupdf
import pytest

SKILL_SCRIPTS = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "skills", "pdf-book-notes", "scripts")
)

def _load_notes_mod(name: str, filename: str):
    # Ensure notes_utils is bound as 'utils' while loading build_notes_pipeline
    u_spec = importlib.util.spec_from_file_location("utils", os.path.join(SKILL_SCRIPTS, "utils.py"))
    u_mod = importlib.util.module_from_spec(u_spec)
    sys.modules["utils"] = u_mod
    u_spec.loader.exec_module(u_mod)

    spec = importlib.util.spec_from_file_location(name, os.path.join(SKILL_SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, u_mod

build_notes_pipeline, _notes_utils = _load_notes_mod("build_notes_pipeline", "build_notes_pipeline.py")
extract_outline, _ = _load_notes_mod("extract_outline", "extract_outline.py")
size_figures, _ = _load_notes_mod("size_figures", "size_figures.py")
DOMRenderValidator = _notes_utils.DOMRenderValidator


def test_extract_outline_bookmarks_and_fallback(tmp_path):
    pdf_path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    for i in range(6):
        page = doc.new_page()
        if i == 0:
            page.insert_text((72, 72), "Table of Contents\nChapter 1: Intro ........... 2\n1.2.3 Deep Details ......... 4\n")
        else:
            page.insert_text((72, 72), f"Page {i + 1} content")
    doc.set_toc([[1, "Chapter 1: Intro", 2], [2, "1.2.3 Deep Details", 4], [1, "Chapter 2: End", 5]])
    doc.save(str(pdf_path))
    doc.close()

    doc_ro = pymupdf.open(str(pdf_path))
    toc = extract_outline.extract_toc_tree(doc_ro)
    assert len(toc) == 3
    ranges = extract_outline.compute_chapter_ranges(toc, len(doc_ro))
    assert ranges[0]["start_page"] == 2 and ranges[0]["end_page"] == 4
    assert ranges[1]["start_page"] == 5 and ranges[1]["end_page"] == 6

    fallback = extract_outline.fallback_scan_headings(doc_ro, max_pages_to_scan=2)
    assert any("1.2.3" in item["title"] and item["page"] == 4 for item in fallback)
    doc_ro.close()


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
def test_build_pipeline_in_memory_by_default_and_in_place_opt_in(tmp_path):
    md_path = tmp_path / "NOTES.md"
    raw_src = (
        "# Test Guide\n\n"
        "where:\n"
        "- \\(x = 1 + 2\\)\n\n"
        "```mermaid\n"
        "flowchart TD\n"
        "    A --> B\n"
        "```\n"
    )
    md_path.write_text(raw_src, encoding="utf-8")

    # Default run: does NOT overwrite source .md, skips PDF & Chrome for fast unit check
    rc = build_notes_pipeline.compile_notes(
        input_md=str(md_path),
        doc_title="Test Guide",
        skip_pdf=True,
        skip_dom=True,
        in_place=False,
    )
    assert rc == 0
    assert md_path.read_text(encoding="utf-8") == raw_src
    html_path = tmp_path / "NOTES.html"
    assert html_path.exists()
    assert DOMRenderValidator.verify_assets(html_path.read_text(encoding="utf-8"), str(tmp_path)) == []

    # Opt-in --in-place: persists repaired Markdown
    rc2 = build_notes_pipeline.compile_notes(
        input_md=str(md_path),
        doc_title="Test Guide",
        skip_pdf=True,
        skip_dom=True,
        in_place=True,
    )
    assert rc2 == 0
    updated_md = md_path.read_text(encoding="utf-8")
    assert "where:\n\n- $x = 1 + 2$" in updated_md


def test_verify_assets_detects_missing_local_image(tmp_path):
    html = '<img src="assets/missing.png" alt="x"><img src="https://example.com/a.png">'
    missing = DOMRenderValidator.verify_assets(html, str(tmp_path))
    assert missing == ["assets/missing.png"]


def test_size_figures_density_manifest_fences_and_contact_sheet(tmp_path):
    from PIL import Image, ImageDraw

    fig_dir = tmp_path / "assets" / "figures" / "original"
    fig_dir.mkdir(parents=True)

    wide_path = fig_dir / "p010_wide_orig.png"
    wide = Image.new("RGB", (800, 200), "white")
    draw_w = ImageDraw.Draw(wide)
    draw_w.rectangle([40, 40, 760, 160], outline="black", width=3)
    wide.save(str(wide_path))

    tall_path = fig_dir / "p278_tall_orig.png"
    tall = Image.new("RGB", (600, 820), "white")
    draw_t = ImageDraw.Draw(tall)
    for y in range(40, 780, 40):
        draw_t.rectangle([40, y, 560, y + 25], outline="black", width=2)
    tall.save(str(tall_path))

    md = (
        "# Sizing Test\n\n"
        "![Wide](assets/figures/original/p010_wide_orig.png)\n\n"
        "![Tall](assets/figures/original/p278_tall_orig.png){width=60%}\n\n"
        "```markdown\n"
        "![Inside Fence](assets/figures/original/p010_wide_orig.png)\n"
        "```\n"
    )

    # Without force, only missing width gets populated; fenced image stays untouched
    new_md, rows = size_figures.plan_figures(md, str(tmp_path), force=False)
    assert len(rows) == 2
    assert rows[0]["applied"] is True and rows[1]["applied"] is False
    assert rows[1]["current"] == 60.0
    assert rows[1]["width"] < rows[0]["width"]
    assert "{width=60%}" in new_md
    assert rows[0]["path"] == str(wide_path)
    assert "![Inside Fence](assets/figures/original/p010_wide_orig.png)\n```" in new_md

    # Manifest override applies even without force, and contact sheet finds subdir files
    manifest = {"p278_*": {"width": 35}}
    new_md2, rows2 = size_figures.plan_figures(md, str(tmp_path), manifest=manifest, force=False)
    assert "{width=35%}" in new_md2
    assert rows2[1]["source"] == "manifest"

    sheet_path = tmp_path / "sheet.png"
    size_figures._write_contact_sheet(rows2, str(sheet_path), str(tmp_path))
    assert sheet_path.exists()
    sheet_im = Image.open(str(sheet_path))
    # Verify pixels were actually pasted (not an all-white blank sheet)
    assert sheet_im.getextrema() != ((255, 255), (255, 255), (255, 255))


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
def test_build_pipeline_size_figures_and_manifest(tmp_path):
    from PIL import Image

    fig_dir = tmp_path / "assets" / "figures" / "original"
    fig_dir.mkdir(parents=True)
    Image.new("RGB", (600, 300), "white").save(str(fig_dir / "p020_fig_orig.png"))

    md_path = tmp_path / "NOTES.md"
    raw = "# Notes\n\n![Demo](assets/figures/original/p020_fig_orig.png)\n"
    md_path.write_text(raw, encoding="utf-8")

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text('{"p020_*": {"width": 68}}', encoding="utf-8")

    rc = build_notes_pipeline.compile_notes(
        input_md=str(md_path),
        doc_title="Sized Test",
        skip_pdf=True,
        skip_dom=True,
        in_place=False,
        size_figures=True,
        figure_manifest=str(manifest_path),
    )
    assert rc == 0
    assert md_path.read_text(encoding="utf-8") == raw
    html = (tmp_path / "NOTES.html").read_text(encoding="utf-8")
    assert "width:68" in html or 'width="68%' in html or "width: 68" in html


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
def test_build_pipeline_wraps_tables_and_resets_pandoc_block_table(tmp_path):
    md_path = tmp_path / "NOTES.md"
    md_path.write_text(
        "# Metrics\n\n| Metric | Formula |\n| :--- | :--- |\n| $R^2$ | $1 - \\dfrac{SS_{\\text{res}}}{SS_{\\text{tot}}}$ |\n",
        encoding="utf-8",
    )
    rc = build_notes_pipeline.compile_notes(
        input_md=str(md_path),
        doc_title="Table Scroll Test",
        skip_pdf=True,
        skip_dom=True,
    )
    assert rc == 0
    html = (tmp_path / "NOTES.html").read_text(encoding="utf-8")
    assert "display: table;" in html
    assert "overflow: visible;" in html
    assert '<div class="table-wrap"><table' in html
    assert "</table></div>" in html
