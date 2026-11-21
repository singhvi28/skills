import importlib.util
import os
import sys
import pymupdf
from PIL import Image, ImageDraw

DIAG_SCRIPTS = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "skills", "extract-textbook-diagrams", "scripts")
)

def _load_diag_mods():
    u_spec = importlib.util.spec_from_file_location("utils", os.path.join(DIAG_SCRIPTS, "utils.py"))
    u_mod = importlib.util.module_from_spec(u_spec)
    sys.modules["utils"] = u_mod
    u_spec.loader.exec_module(u_mod)

    v_spec = importlib.util.spec_from_file_location("pdf_vector_extractor", os.path.join(DIAG_SCRIPTS, "pdf_vector_extractor.py"))
    v_mod = importlib.util.module_from_spec(v_spec)
    v_spec.loader.exec_module(v_mod)
    return u_mod, v_mod

_diag_utils, _vec_mod = _load_diag_mods()
PDFVectorExtractor = _vec_mod.PDFVectorExtractor
CaptionHelper = _diag_utils.CaptionHelper
CatalogHelper = _diag_utils.CatalogHelper
ContactSheetHelper = _diag_utils.ContactSheetHelper
ImageHelper = _diag_utils.ImageHelper


def test_alpha_safe_trim_and_inversion_and_dual_mode_save(tmp_path):
    # Transparent RGBA image with a black circle in the center
    img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((60, 60, 140, 140), fill=(0, 0, 0, 255))

    trimmed = ImageHelper.trim_whitespace(img, margin=10)
    assert trimmed.mode == "RGB"
    # Background corners must be white (255, 255, 255), NOT black
    assert trimmed.getpixel((0, 0)) == (255, 255, 255)

    inverted = ImageHelper.invert_colors(trimmed)
    # Inverted white background becomes black (0, 0, 0), black circle becomes white
    assert inverted.getpixel((0, 0)) == (0, 0, 0)
    cx, cy = inverted.width // 2, inverted.height // 2
    assert inverted.getpixel((cx, cy)) == (255, 255, 255)

    orig_path, inv_path = ImageHelper.save_asset(
        trimmed, str(tmp_path), page_num=3, index=1, dual_mode=True
    )
    assert os.path.exists(orig_path)
    assert inv_path and os.path.exists(inv_path)
    assert "/original/" in orig_path.replace(os.sep, "/")
    assert "/inverted/" in inv_path.replace(os.sep, "/")

    catalog_path = tmp_path / "diagrams_catalog.md"
    CatalogHelper.write_markdown_catalog(
        str(catalog_path),
        [{"page_number": 3, "figure_number": "1.1", "caption_text": "Circle", "output_path": orig_path, "width": trimmed.width, "height": trimmed.height}],
        "book.pdf",
    )
    cat_txt = catalog_path.read_text(encoding="utf-8")
    assert "original/p003_diagram_01_orig.png" in cat_txt


def test_vector_extractor_dual_mode_and_contact_sheet(tmp_path):
    pdf_path = tmp_path / "vec.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    shape = page.new_shape()
    shape.draw_rect(pymupdf.Rect(80, 60, 320, 220))
    shape.draw_line((80, 60), (320, 220))
    shape.finish(color=(0, 0, 0), width=2)
    shape.commit()
    page.insert_text((80, 240), "Figure 1.1: Sample vector block diagram.")
    doc.save(str(pdf_path))
    doc.close()

    doc_ro = pymupdf.open(str(pdf_path))
    ext = PDFVectorExtractor(doc_ro, str(tmp_path / "figs"), dpi=150, dual_mode=True)
    items = ext.extract_from_page(0)
    assert len(items) == 1
    assert os.path.exists(items[0]["output_path"])
    assert os.path.exists(items[0]["inverted_path"])

    sheets = ContactSheetHelper.render_contact_sheets(doc_ro, [0], str(tmp_path / "figs"), dpi=100)
    assert len(sheets) == 1 and os.path.exists(sheets[0])

    crop_item = ContactSheetHelper.crop_manual(
        doc_ro, 1, (0.15, 0.1, 0.85, 0.65), str(tmp_path / "figs"), dpi=150, dual_mode=True
    )
    assert os.path.exists(crop_item["output_path"])
    assert os.path.exists(crop_item["inverted_path"])
    doc_ro.close()


def test_caption_helper_and_perceptual_dedup():
    parsed = CaptionHelper.parse_caption("Figure 2.1: Cache Hierarchy")
    assert parsed and parsed["figure_id"] == "fig_2_1"

    img1 = Image.new("RGB", (64, 64), (255, 255, 255))
    ImageDraw.Draw(img1).rectangle((10, 10, 50, 50), fill=(0, 0, 0))
    seen = set()
    assert ImageHelper.is_duplicate(img1, seen) is False
    assert ImageHelper.is_duplicate(img1, seen) is True
