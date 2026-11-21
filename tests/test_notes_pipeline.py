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
