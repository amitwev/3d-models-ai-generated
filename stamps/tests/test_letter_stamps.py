from pathlib import Path
import sys

import manifold3d as m3d
import pytest

HERE = Path(__file__).resolve().parent
STAMPS_DIR = HERE.parent
if str(STAMPS_DIR) not in sys.path:
    sys.path.insert(0, str(STAMPS_DIR))

from dovetail import DovetailSpec, make_female_dovetail_cut, make_male_dovetail
from letter_metrics import (
    HEBREW_LETTERS,
    LetterLayout,
    compute_alphabet_layouts,
    resolve_font_path,
)


def test_charset_has_28_pieces():
    assert len(HEBREW_LETTERS) == 28
    chars = [c for _, c, _ in HEBREW_LETTERS]
    assert "א" in chars
    assert "ת" in chars
    for sofit in ("ך", "ם", "ן", "ף", "ץ"):
        assert sofit in chars
    assert " " in chars
    indices = [idx for idx, _, _ in HEBREW_LETTERS]
    slugs = [slug for _, _, slug in HEBREW_LETTERS]
    assert len(set(indices)) == 28
    assert len(set(slugs)) == 28


def test_variable_width_and_shared_baseline():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    layouts = {lay.char: lay for lay in compute_alphabet_layouts(font_path)}

    assert isinstance(layouts["א"], LetterLayout)
    assert layouts["י"].width_mm < layouts["ח"].width_mm
    assert layouts["י"].width_mm >= 8.0
    assert layouts[" "].width_mm == 7.0
    assert layouts[" "].stamp_shape is None
    assert layouts[" "].handle_shape is not None

    # Shared baseline: bottom of א and ח should align within 0.5 mm,
    # while descender ך extends noticeably lower than א.
    alef_miny = layouts["א"].stamp_shape.bounds[1]
    het_miny = layouts["ח"].stamp_shape.bounds[1]
    kaf_sofit_miny = layouts["ך"].stamp_shape.bounds[1]
    assert abs(alef_miny - het_miny) < 0.5
    assert kaf_sofit_miny < alef_miny - 1.0


def test_resolve_font_path_defaults_and_errors(tmp_path):
    default_path = resolve_font_path()
    assert default_path.exists()

    explicit = resolve_font_path("Alef-Bold.ttf")
    assert explicit.name == "Alef-Bold.ttf"
    assert explicit.exists()

    custom_font = tmp_path / "Custom.ttf"
    custom_font.write_bytes(b"")
    assert resolve_font_path(str(custom_font)) == custom_font

    with pytest.raises(FileNotFoundError):
        resolve_font_path("NonExistentFont-999.ttf")


def test_handle_fits_within_block_and_bold_offset_widens():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    normal = {lay.char: lay for lay in compute_alphabet_layouts(font_path)}
    bold = {lay.char: lay for lay in compute_alphabet_layouts(font_path, bold_offset_mm=0.2)}

    for lay in normal.values():
        assert lay.handle_shape is not None
        minx, miny, maxx, maxy = lay.handle_shape.bounds
        assert (maxx - minx) <= max(3.0, lay.width_mm - 3.2) + 1e-6
        assert (maxy - miny) <= (20.0 - 5.0) + 1e-6

    assert bold["א"].stamp_shape.area > normal["א"].stamp_shape.area


def test_dovetail_clearance_and_non_overlap_when_mated():
    spec = DovetailSpec()
    base_h = 18.0
    # Left block ends at x=+5.0; right block starts at x=+5.0.
    male = make_male_dovetail(base_h, x_wall=5.0, spec=spec)
    # Female cut on neighbor's -X wall at x=5.0
    female_cut = make_female_dovetail_cut(base_h, x_wall=5.0, spec=spec)

    # Male must be strictly inside female_cut (zero volume outside female_cut in X > 5.0)
    protruding_male = male - m3d.Manifold.cube([10, 40, 40], center=True).translate([0, 0, 10])
    leftover = protruding_male - female_cut
    assert leftover.volume() < 1e-4

    # Clearance gap must exist (female_cut is strictly larger than male)
    assert female_cut.volume() > protruding_male.volume()


from generate_letter_stamps import build_letter_block, main as cli_main


def test_build_letter_block_is_watertight_and_correct_height():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    layouts = {lay.char: lay for lay in compute_alphabet_layouts(font_path)}

    _, tm_alef = build_letter_block(layouts["א"])
    assert tm_alef.is_watertight
    assert abs(tm_alef.bounds[0][2] - 0.0) < 1e-3
    assert abs(tm_alef.bounds[1][2] - 20.0) < 1e-3

    _, tm_space = build_letter_block(layouts[" "])
    assert tm_space.is_watertight
    assert abs(tm_space.bounds[1][2] - 18.0) < 1e-3


def test_cli_generates_test_pair_and_preview(tmp_path):
    rc = cli_main(["--letters", "אב", "--out-dir", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "01_alef.stl").exists()
    assert (tmp_path / "02_bet.stl").exists()
    assert (tmp_path / "01_alef_preview.png").exists()
    assert (tmp_path / "word_preview.png").exists()
