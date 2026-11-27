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
        assert minx >= -lay.width_mm / 2.0 + 0.8 - 1e-6
        assert maxx <= lay.width_mm / 2.0 - (2.0 + 0.20 + 0.6) + 1e-6
        assert (maxy - miny) <= (20.0 - 5.0) + 1e-6

    assert bold["א"].stamp_shape.area > normal["א"].stamp_shape.area


def test_invalid_bold_offset_and_space_width_raise():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    with pytest.raises(ValueError):
        compute_alphabet_layouts(font_path, bold_offset_mm=-5.0)
    with pytest.raises(ValueError):
        compute_alphabet_layouts(font_path, space_width_mm=3.0)


def test_dovetail_clearance_and_non_overlap_when_mated():
    spec = DovetailSpec()
    base_h = 18.0
    x_wall = 5.0
    # Left block ends at x=+5.0; right block starts at x=+5.0.
    male = make_male_dovetail(base_h, x_wall=x_wall, spec=spec)
    # Female cut on neighbor's -X wall at x=5.0
    female_cut = make_female_dovetail_cut(base_h, x_wall=x_wall, spec=spec)

    clip_box = m3d.Manifold.cube([20.0, 40.0, base_h], center=False).translate([x_wall, -20.0, 0.0])
    protruding_male = male ^ clip_box
    clipped_female = female_cut ^ clip_box

    # Male must be strictly inside female_cut (zero volume outside female_cut in X >= x_wall, Z in [0, base_h])
    leftover = protruding_male - clipped_female
    assert leftover.volume() < 1e-4

    # Clearance gap must exist overall and at both x_wall and x_wall + depth
    assert clipped_female.volume() > protruding_male.volume()

    for x_slice in (x_wall, x_wall + spec.depth_mm - 0.01):
        slab = m3d.Manifold.cube([0.01, 40.0, base_h], center=False).translate([x_slice, -20.0, 0.0])
        m_bbox = (protruding_male ^ slab).bounding_box()
        f_bbox = (clipped_female ^ slab).bounding_box()
        assert f_bbox[1] < m_bbox[1] - 0.05
        assert f_bbox[4] > m_bbox[4] + 0.05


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


def test_all_28_blocks_single_component_watertight_and_safe_handle():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    spec = DovetailSpec()
    layouts = compute_alphabet_layouts(
        font_path,
        dovetail_clearance_mm=spec.clearance_mm,
        dovetail_depth_mm=spec.depth_mm,
    )
    assert len(layouts) == 28

    for lay in layouts:
        solid, tm = build_letter_block(lay, dovetail_spec=spec)
        assert tm.is_watertight, f"{lay.slug} is not watertight"
        assert len(tm.split(only_watertight=False)) == 1, f"{lay.slug} has multiple components"

        # Handle recess (Z in [0, 0.8]) must stay >= 0.6 mm away from -X female dovetail slot
        # and >= 0.8 mm away from +X wall in world coordinates.
        from shapely import affinity
        handle_world = affinity.scale(lay.handle_shape, -1, 1, origin=(0, 0))
        minx, _, maxx, _ = handle_world.bounds
        slot_max_x = -lay.width_mm / 2.0 + spec.depth_mm + spec.clearance_mm
        assert minx >= slot_max_x + 0.6 - 1e-6, f"{lay.slug} handle breaches -X dovetail wall"
        assert maxx <= lay.width_mm / 2.0 - 0.8 + 1e-6, f"{lay.slug} handle breaches +X wall"

        # Also verify in 3D that the handle recess zone at Z in [0, 0.8] does not touch the female slot
        female_slot = make_female_dovetail_cut(18.0, x_wall=-lay.width_mm / 2.0, spec=spec)
        handle_box = m3d.Manifold.cube([maxx - minx, 20.0, 0.8], center=False).translate([minx, -10.0, 0.0])
        assert (female_slot ^ handle_box).volume() < 1e-6, f"{lay.slug} 3D handle overlaps female slot"


def test_mated_word_has_zero_3d_overlap():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    spec = DovetailSpec()
    layouts_by_char = {
        lay.char: lay
        for lay in compute_alphabet_layouts(
            font_path,
            dovetail_clearance_mm=spec.clearance_mm,
            dovetail_depth_mm=spec.depth_mm,
        )
    }
    word = "שלום אבא"
    blocks = [layouts_by_char[ch] for ch in word]
    solids = [build_letter_block(b, dovetail_spec=spec)[0] for b in blocks]

    # RTL placement: first letter on +X, subsequent letters to -X
    x_cursor = sum(b.width_mm for b in blocks) / 2.0
    placed = []
    for b, s in zip(blocks, solids):
        cx = x_cursor - b.width_mm / 2.0
        placed.append(s.translate([cx, 0.0, 0.0]))
        x_cursor -= b.width_mm

    for i in range(len(placed) - 1):
        overlap = placed[i] ^ placed[i + 1]
        assert overlap.volume() < 1e-4, f"Overlap between {blocks[i].slug} and {blocks[i+1].slug}: {overlap.volume()}"
