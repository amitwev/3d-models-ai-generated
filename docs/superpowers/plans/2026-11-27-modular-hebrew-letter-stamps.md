# Modular Hebrew Clay Letter Stamps (Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python generator that outputs 28 watertight, support-free 3D-printable STL blocks (27 Hebrew letters + 1 space) with variable per-letter widths, shared typographic baseline, sliding dovetail connectors, mirrored stamp faces, and readable unmirrored handle engravings.

**Architecture:** Split into three focused modules inside `stamps/`: `letter_metrics.py` (alphabet definition, uniform font scaling, baseline alignment, and per-letter block widths), `dovetail.py` (male/female trapezoidal dovetail 2D/3D solids with clearance and orientation offset), and `generate_letter_stamps.py` (3D block assembly, STL export, per-letter and assembled-word PNG previews, and CLI). Reuse glyph flattening and manifold extrusion helpers from `stamps/generate_stamps.py`.

**Tech Stack:** Python 3, `fonttools`, `shapely`, `manifold3d`, `trimesh`, `numpy`, `matplotlib`, `pytest`.

## Global Constraints

- Character set: 22 regular Hebrew letters (`א`–`ת`) + 5 final forms (`ך ם ן ף ץ`) + 1 Space block = 28 pieces total.
- Block dimensions (matching stamp `002`): `height_mm = 20.0` (`18.0 mm` base + `2.0 mm` raised clay relief), `depth_mm = 20.0`.
- Variable block width: `max(min_width_mm, glyph_width + 2 * side_padding_mm)` with `side_padding_mm = 1.5`, `min_width_mm = 8.0`, `space_width_mm = 7.0`.
- Uniform alphabet scale: reference letter (`ח`) height = `11.5 mm`; all letters share a true typographic baseline centered vertically within `depth_mm = 20.0`.
- Stamp face (`+Z`): raised `2.0 mm`, mirrored horizontally for clay imprinting.
- Handle end (`-Z`): recessed `0.8 mm` into the flat base, unmirrored when viewed directly at the handle end, support-free printing.
- Dovetail connector: male on `+X`, female on `-X`, `depth_mm = 2.0`, `neck_mm = 4.4`, `head_mm = 6.4`, `clearance_mm = 0.20`, `y_offset_mm = 1.5`.
- Font support: user-provided Rugatka (`.ttf`/`.otf`) in `stamps/fonts/` (excluded from git) with `stamps/fonts/Rubik-Bold.ttf` as default fallback; optional `bold_offset_mm` (default `0.0`).

---

### Task 1: Environment Setup, `.gitignore`, and `letter_metrics.py`

**Files:**
- Modify: `.gitignore` (create if absent)
- Create: `stamps/letter_metrics.py`
- Test: `stamps/tests/test_letter_stamps.py`

**Interfaces:**
- Consumes: `_FlattenPen`, `_nonzero_fill` from `stamps/generate_stamps.py`
- Produces:
  - `HEBREW_LETTERS: list[tuple[str, str, str]]` — `(index_str, char, slug)` for all 28 pieces
  - `LetterLayout` dataclass: `index: str`, `char: str`, `slug: str`, `width_mm: float`, `stamp_shape: BaseGeometry | None`, `handle_shape: BaseGeometry | None`
  - `compute_alphabet_layouts(font_path: Path, ref_height_mm: float = 11.5, depth_mm: float = 20.0, side_padding_mm: float = 1.5, min_width_mm: float = 8.0, space_width_mm: float = 7.0, bold_offset_mm: float = 0.0) -> list[LetterLayout]`
  - `resolve_font_path(font_arg: str | None = None) -> Path`

- [ ] **Step 1: Ensure Python dependencies and pytest are installed**

Run:
```bash
python3 -m pip install -r stamps/requirements.txt pytest
```
Expected: All packages (`fonttools`, `shapely`, `manifold3d`, `trimesh`, `numpy`, `scipy`, `matplotlib`, `pytest`) install or report already satisfied.

- [ ] **Step 2: Write the failing tests for `letter_metrics.py`**

Create `stamps/tests/test_letter_stamps.py`:
```python
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
STAMPS_DIR = HERE.parent
if str(STAMPS_DIR) not in sys.path:
    sys.path.insert(0, str(STAMPS_DIR))

from letter_metrics import HEBREW_LETTERS, compute_alphabet_layouts, resolve_font_path


def test_charset_has_28_pieces():
    assert len(HEBREW_LETTERS) == 28
    chars = [c for _, c, _ in HEBREW_LETTERS]
    assert "א" in chars
    assert "ת" in chars
    for sofit in ("ך", "ם", "ן", "ף", "ץ"):
        assert sofit in chars
    assert " " in chars


def test_variable_width_and_shared_baseline():
    font_path = resolve_font_path("Rubik-Bold.ttf")
    layouts = {lay.char: lay for lay in compute_alphabet_layouts(font_path)}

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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'letter_metrics'`.

- [ ] **Step 4: Implement `stamps/letter_metrics.py` and update `.gitignore`**

Create `stamps/letter_metrics.py`:
```python
"""Character set, uniform font scaling, baseline alignment, and variable widths."""

from dataclasses import dataclass
from pathlib import Path

from fontTools.ttLib import TTFont
from shapely import affinity
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from generate_stamps import _FlattenPen, _nonzero_fill

HERE = Path(__file__).resolve().parent
FONTS_DIR = HERE / "fonts"

HEBREW_LETTERS: list[tuple[str, str, str]] = [
    ("01", "א", "alef"),
    ("02", "ב", "bet"),
    ("03", "ג", "gimel"),
    ("04", "ד", "dalet"),
    ("05", "ה", "he"),
    ("06", "ו", "vav"),
    ("07", "ז", "zayin"),
    ("08", "ח", "het"),
    ("09", "ט", "tet"),
    ("10", "י", "yod"),
    ("11", "כ", "kaf"),
    ("12", "ל", "lamed"),
    ("13", "מ", "mem"),
    ("14", "נ", "nun"),
    ("15", "ס", "samekh"),
    ("16", "ע", "ayin"),
    ("17", "פ", "pe"),
    ("18", "צ", "tsadi"),
    ("19", "ק", "qof"),
    ("20", "ר", "resh"),
    ("21", "ש", "shin"),
    ("22", "ת", "tav"),
    ("23", "ך", "kaf_sofit"),
    ("24", "ם", "mem_sofit"),
    ("25", "ן", "nun_sofit"),
    ("26", "ף", "pe_sofit"),
    ("27", "ץ", "tsadi_sofit"),
    ("28", " ", "space"),
]


@dataclass(frozen=True)
class LetterLayout:
    index: str
    char: str
    slug: str
    width_mm: float
    stamp_shape: BaseGeometry | None
    handle_shape: BaseGeometry | None


def resolve_font_path(font_arg: str | None = None) -> Path:
    """Resolve font path: explicit arg, else any Rugatka font in fonts/, else Rubik-Bold.ttf."""
    if font_arg:
        p = Path(font_arg)
        if p.exists():
            return p
        in_fonts = FONTS_DIR / font_arg
        if in_fonts.exists():
            return in_fonts
        raise FileNotFoundError(f"Font not found: {font_arg}")

    for candidate in sorted(FONTS_DIR.glob("*[Rr]ugatka*")):
        if candidate.suffix.lower() in {".ttf", ".otf"}:
            return candidate
    return FONTS_DIR / "Rubik-Bold.ttf"


def _extract_glyph(font: TTFont, char: str) -> BaseGeometry:
    cmap = font.getBestCmap()
    glyph_set = font.getGlyphSet()
    name = cmap[ord(char)]
    pen = _FlattenPen(glyph_set)
    glyph_set[name].draw(pen)
    if not pen.contours:
        raise ValueError(f"Glyph for {char!r} has no contours")
    return _nonzero_fill(pen.contours)


def _space_marker(width_mm: float) -> BaseGeometry:
    """Small centered dash/bracket marker for the handle end of the space block."""
    bar_w = min(3.4, width_mm - 3.0)
    return Polygon([
        (-bar_w / 2, -0.6),
        (bar_w / 2, -0.6),
        (bar_w / 2, 0.6),
        (-bar_w / 2, 0.6),
    ])


def compute_alphabet_layouts(
    font_path: Path,
    ref_height_mm: float = 11.5,
    depth_mm: float = 20.0,
    side_padding_mm: float = 1.5,
    min_width_mm: float = 8.0,
    space_width_mm: float = 7.0,
    bold_offset_mm: float = 0.0,
) -> list[LetterLayout]:
    """Compute scaled, baseline-aligned glyph geometries and block widths."""
    font = TTFont(font_path)
    raw_glyphs: dict[str, BaseGeometry] = {
        char: _extract_glyph(font, char)
        for _, char, _ in HEBREW_LETTERS
        if char != " "
    }

    # Uniform scale so reference letter 'ח' matches ref_height_mm.
    het_bounds = raw_glyphs["ח"].bounds
    scale = ref_height_mm / (het_bounds[3] - het_bounds[1])

    scaled: dict[str, BaseGeometry] = {}
    all_miny, all_maxy = float("inf"), float("-inf")
    for char, geom in raw_glyphs.items():
        g = affinity.scale(geom, scale, scale, origin=(0, 0))
        if bold_offset_mm != 0.0:
            g = g.buffer(bold_offset_mm)
        scaled[char] = g
        all_miny = min(all_miny, g.bounds[1])
        all_maxy = max(all_maxy, g.bounds[3])

    # Shift Y so the entire alphabet's vertical span is centered in depth_mm.
    y_center_shift = -(all_miny + all_maxy) / 2.0

    layouts: list[LetterLayout] = []
    for index, char, slug in HEBREW_LETTERS:
        if char == " ":
            layouts.append(
                LetterLayout(
                    index=index,
                    char=char,
                    slug=slug,
                    width_mm=space_width_mm,
                    stamp_shape=None,
                    handle_shape=_space_marker(space_width_mm),
                )
            )
            continue

        g = scaled[char]
        minx, miny, maxx, maxy = g.bounds
        glyph_w = maxx - minx
        width_mm = max(min_width_mm, round(glyph_w + 2.0 * side_padding_mm, 2))

        # Center horizontally on X=0, keep shared baseline on Y.
        stamp_geom = affinity.translate(g, xoff=-(minx + maxx) / 2.0, yoff=y_center_shift)

        # Handle glyph: scaled slightly if needed so it never clips narrow walls.
        max_handle_w = max(3.0, width_mm - 3.2)
        max_handle_h = depth_mm - 5.0
        hw = stamp_geom.bounds[2] - stamp_geom.bounds[0]
        hh = stamp_geom.bounds[3] - stamp_geom.bounds[1]
        h_scale = min(1.0, max_handle_w / hw, max_handle_h / hh)
        if h_scale < 1.0:
            hx_mid = (stamp_geom.bounds[0] + stamp_geom.bounds[2]) / 2.0
            hy_mid = (stamp_geom.bounds[1] + stamp_geom.bounds[3]) / 2.0
            handle_geom = affinity.scale(stamp_geom, h_scale, h_scale, origin=(hx_mid, hy_mid))
        else:
            handle_geom = stamp_geom

        layouts.append(
            LetterLayout(
                index=index,
                char=char,
                slug=slug,
                width_mm=width_mm,
                stamp_shape=stamp_geom,
                handle_shape=handle_geom,
            )
        )

    return layouts
```

Also append commercial font exclusions to `.gitignore`:
```gitignore
stamps/fonts/*Rugatka*
stamps/fonts/*rugatka*
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add .gitignore stamps/letter_metrics.py stamps/tests/test_letter_stamps.py
git commit -m "feat(stamps): add Hebrew letter metrics, variable widths, and baseline alignment"
```

---

### Task 2: Sliding Dovetail Connector (`stamps/dovetail.py`)

**Files:**
- Create: `stamps/dovetail.py`
- Modify: `stamps/tests/test_letter_stamps.py`

**Interfaces:**
- Produces:
  - `DovetailSpec` dataclass: `depth_mm: float = 2.0`, `neck_mm: float = 4.4`, `head_mm: float = 6.4`, `clearance_mm: float = 0.20`, `y_offset_mm: float = 1.5`
  - `make_male_dovetail(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold`
  - `make_female_dovetail_cut(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold`

- [ ] **Step 1: Write the failing test for dovetail clearance and mating**

Append to `stamps/tests/test_letter_stamps.py`:
```python
import manifold3d as m3d
from dovetail import DovetailSpec, make_female_dovetail_cut, make_male_dovetail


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py::test_dovetail_clearance_and_non_overlap_when_mated -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'dovetail'`.

- [ ] **Step 3: Implement `stamps/dovetail.py`**

Create `stamps/dovetail.py`:
```python
"""Sliding trapezoidal dovetail connector geometry for modular stamp blocks."""

from dataclasses import dataclass

import manifold3d as m3d
from shapely.geometry import Polygon

from generate_stamps import to_cross_section


@dataclass(frozen=True)
class DovetailSpec:
    depth_mm: float = 2.0
    neck_mm: float = 4.4
    head_mm: float = 6.4
    clearance_mm: float = 0.20
    y_offset_mm: float = 1.5


def make_male_dovetail(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold:
    """Male dovetail tongue protruding +X from x_wall (with small root overlap for clean union)."""
    cy = spec.y_offset_mm
    half_neck = spec.neck_mm / 2.0
    half_head = spec.head_mm / 2.0
    poly = Polygon([
        (x_wall - 0.1, cy - half_neck),
        (x_wall + spec.depth_mm, cy - half_head),
        (x_wall + spec.depth_mm, cy + half_head),
        (x_wall - 0.1, cy + half_neck),
    ])
    return m3d.Manifold.extrude(to_cross_section(poly), base_h)


def make_female_dovetail_cut(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold:
    """Female dovetail slot cut into +X direction starting from x_wall."""
    cy = spec.y_offset_mm
    c = spec.clearance_mm
    half_neck = spec.neck_mm / 2.0 + c
    half_head = spec.head_mm / 2.0 + c
    poly = Polygon([
        (x_wall - 0.2, cy - half_neck),
        (x_wall + spec.depth_mm + c, cy - half_head),
        (x_wall + spec.depth_mm + c, cy + half_head),
        (x_wall - 0.2, cy + half_neck),
    ])
    return m3d.Manifold.extrude(to_cross_section(poly), base_h + 0.2).translate([0, 0, -0.1])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add stamps/dovetail.py stamps/tests/test_letter_stamps.py
git commit -m "feat(stamps): add sliding dovetail connector geometry with clearance"
```

---

### Task 3: Block Builder, STL Export & Previews (`stamps/generate_letter_stamps.py`)

**Files:**
- Create: `stamps/generate_letter_stamps.py`
- Modify: `stamps/tests/test_letter_stamps.py`

**Interfaces:**
- Consumes: `compute_alphabet_layouts`, `resolve_font_path`, `LetterLayout` from `stamps/letter_metrics.py`; `DovetailSpec`, `make_male_dovetail`, `make_female_dovetail_cut` from `stamps/dovetail.py`; `to_cross_section`, `_fill` from `stamps/generate_stamps.py`
- Produces:
  - `build_letter_block(layout: LetterLayout, depth_mm: float = 20.0, height_mm: float = 20.0, relief_mm: float = 2.0, handle_depth_mm: float = 0.8, dovetail_spec: DovetailSpec = DovetailSpec()) -> tuple[m3d.Manifold, trimesh.Trimesh]`
  - `render_word_preview(layouts_by_char: dict[str, LetterLayout], word: str, out_path: Path, depth_mm: float = 20.0) -> None`
  - CLI entrypoint `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write failing tests for 3D block generation and CLI**

Append to `stamps/tests/test_letter_stamps.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'generate_letter_stamps'`.

- [ ] **Step 3: Implement `stamps/generate_letter_stamps.py`**

Create `stamps/generate_letter_stamps.py`:
```python
#!/usr/bin/env python3
"""Generate modular, connectable Hebrew clay letter stamps (STL + previews).

Usage:
    python3 stamps/generate_letter_stamps.py                  # all 28 pieces
    python3 stamps/generate_letter_stamps.py --letters אב     # tolerance test pair
    python3 stamps/generate_letter_stamps.py --font Rugatka.otf --bold-offset 0.1
"""

import argparse
from pathlib import Path

import manifold3d as m3d
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import trimesh
from shapely import affinity

from dovetail import DovetailSpec, make_female_dovetail_cut, make_male_dovetail
from generate_stamps import _fill, to_cross_section
from letter_metrics import LetterLayout, compute_alphabet_layouts, resolve_font_path

HERE = Path(__file__).resolve().parent


def build_letter_block(
    layout: LetterLayout,
    depth_mm: float = 20.0,
    height_mm: float = 20.0,
    relief_mm: float = 2.0,
    handle_depth_mm: float = 0.8,
    dovetail_spec: DovetailSpec = DovetailSpec(),
) -> tuple[m3d.Manifold, trimesh.Trimesh]:
    """Build a single watertight letter or space stamp block."""
    w = layout.width_mm
    base_h = height_mm - relief_mm

    # Base block centered at X=0, Y=0, Z in [0, base_h]
    base = m3d.Manifold.cube([w, depth_mm, base_h], center=False).translate([-w / 2.0, -depth_mm / 2.0, 0.0])

    # Add male dovetail on +X wall, cut female dovetail on -X wall
    male = make_male_dovetail(base_h, x_wall=w / 2.0, spec=dovetail_spec)
    female_cut = make_female_dovetail_cut(base_h, x_wall=-w / 2.0, spec=dovetail_spec)
    solid = base + male - female_cut

    # Stamp face (+Z): mirrored horizontally so clay imprint reads correctly
    if layout.stamp_shape is not None:
        mirrored = affinity.scale(layout.stamp_shape, -1, 1, origin=(0, 0))
        relief = m3d.Manifold.extrude(to_cross_section(mirrored), relief_mm + 0.01)
        relief = relief.translate([0.0, 0.0, base_h - 0.01])
        solid = solid + relief

    # Handle end (-Z): recessed unmirrored when viewed directly from -Z.
    # Looking from -Z flips X relative to +Z, so in world XY it is mirrored along X.
    if layout.handle_shape is not None:
        handle_world = affinity.scale(layout.handle_shape, -1, 1, origin=(0, 0))
        cut = m3d.Manifold.extrude(to_cross_section(handle_world), handle_depth_mm + 0.1)
        cut = cut.translate([0.0, 0.0, -0.1])
        solid = solid - cut

    mesh = solid.to_mesh()
    tm = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
    assert tm.is_watertight, f"Letter {layout.slug} mesh is not watertight"
    return solid, tm


def render_letter_preview(layout: LetterLayout, out_path: Path, depth_mm: float = 20.0) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7, 3.6))
    w = layout.width_mm

    ax0, ax1 = axes
    ax0.add_patch(matplotlib.patches.Rectangle((-w / 2, -depth_mm / 2), w, depth_mm, color="#d9d9d9"))
    if layout.stamp_shape is not None:
        _fill(ax0, affinity.scale(layout.stamp_shape, -1, 1, origin=(0, 0)), color="#333333", lw=0)
    ax0.set_title("Stamp face (mirrored)")

    ax1.add_patch(matplotlib.patches.Rectangle((-w / 2, -depth_mm / 2), w, depth_mm, color="#8fb3d9"))
    if layout.handle_shape is not None:
        _fill(ax1, layout.handle_shape, color="#23456b", lw=0)
    ax1.set_title("Handle end (readable)")

    for ax in axes:
        ax.set_xlim(-w / 2 - 2.5, w / 2 + 2.5)
        ax.set_ylim(-depth_mm / 2 - 1, depth_mm / 2 + 1)
        ax.set_aspect("equal")
        ax.set_xlabel("mm")

    fig.suptitle(f"{layout.index}_{layout.slug} ({w:.1f} x {depth_mm:.1f} mm)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def render_word_preview(
    layouts_by_char: dict[str, LetterLayout],
    word: str,
    out_path: Path,
    depth_mm: float = 20.0,
) -> None:
    """Render an assembled RTL word as it will imprint in clay."""
    blocks = [layouts_by_char[ch] for ch in word if ch in layouts_by_char]
    if not blocks:
        return
    total_w = sum(b.width_mm for b in blocks)
    fig, ax = plt.subplots(figsize=(max(6, total_w * 0.14), 3.6))

    # RTL: first letter on the right (+X), subsequent letters to the left (-X)
    x_cursor = total_w / 2.0
    for b in blocks:
        cx = x_cursor - b.width_mm / 2.0
        ax.add_patch(
            matplotlib.patches.Rectangle(
                (cx - b.width_mm / 2.0, -depth_mm / 2.0),
                b.width_mm,
                depth_mm,
                facecolor="#c98b5e",
                edgecolor="#8a5a36",
                lw=0.8,
            )
        )
        if b.stamp_shape is not None:
            _fill(ax, affinity.translate(b.stamp_shape, xoff=cx), color="#5a3217", lw=0)
        x_cursor -= b.width_mm

    ax.set_xlim(-total_w / 2.0 - 2, total_w / 2.0 + 2)
    ax.set_ylim(-depth_mm / 2.0 - 2, depth_mm / 2.0 + 2)
    ax.set_aspect("equal")
    ax.set_title(f"Assembled clay imprint preview: {word}")
    ax.set_xlabel("mm")
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate modular Hebrew clay letter stamps.")
    parser.add_argument("--font", default=None, help="Font filename in stamps/fonts/ or path")
    parser.add_argument("--letters", default=None, help="Subset of characters to generate (e.g. אב)")
    parser.add_argument("--clearance", type=float, default=0.20, help="Dovetail clearance (mm)")
    parser.add_argument("--bold-offset", type=float, default=0.0, help="Glyph stroke offset (mm)")
    parser.add_argument("--out-dir", type=Path, default=HERE / "stl" / "letters", help="Output directory")
    args = parser.parse_args(argv)

    font_path = resolve_font_path(args.font)
    layouts = compute_alphabet_layouts(font_path, bold_offset_mm=args.bold_offset)
    layouts_by_char = {lay.char: lay for lay in layouts}
    dovetail_spec = DovetailSpec(clearance_mm=args.clearance)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    wanted = set(args.letters) if args.letters else None

    for lay in layouts:
        if wanted is not None and lay.char not in wanted:
            continue
        _, tm = build_letter_block(lay, dovetail_spec=dovetail_spec)
        stem = f"{lay.index}_{lay.slug}"
        stl_path = args.out_dir / f"{stem}.stl"
        tm.export(stl_path)
        render_letter_preview(lay, args.out_dir / f"{stem}_preview.png")
        ext = tm.extents
        print(f"{stem}: {ext[0]:.2f} x {ext[1]:.2f} x {ext[2]:.2f} mm, {len(tm.faces)} faces")

    sample_word = args.letters if args.letters and len(args.letters) > 1 else "שלום אבא"
    render_word_preview(layouts_by_char, sample_word, args.out_dir / "word_preview.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run all tests to verify they pass**

Run: `python3 -m pytest stamps/tests/test_letter_stamps.py -v`
Expected: PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add stamps/generate_letter_stamps.py stamps/tests/test_letter_stamps.py
git commit -m "feat(stamps): add modular Hebrew letter stamp generator and word preview"
```

---

### Task 4: Generate Full 28-Piece Set & Document in `stamps/README.md`

**Files:**
- Modify: `stamps/README.md`

**Interfaces:**
- Consumes: `stamps/generate_letter_stamps.py` CLI

- [ ] **Step 1: Run full generation for all 28 pieces**

Run:
```bash
python3 stamps/generate_letter_stamps.py
```
Expected: Prints 28 lines (`01_alef` through `28_space`), each watertight, and writes STLs + previews to `stamps/stl/letters/`.

- [ ] **Step 2: Document the modular letter generator in `stamps/README.md`**

Append a section to `stamps/README.md`:
```markdown
## אותיות מודולריות לחיבור מילים / Modular Letter Stamps (Phase 1)

סט של 28 בלוקים (22 אותיות + 5 סופיות + רווח) עם חיבור זנב-יונה (Dovetail) משני הצדדים ואות קריאה חרוטה בצד הידית:

```bash
python3 stamps/generate_letter_stamps.py                    # כל 28 החלקים
python3 stamps/generate_letter_stamps.py --letters אב       # זוג בדיקה להתאמת חיבורים
python3 stamps/generate_letter_stamps.py --font Rugatka.otf # שימוש בפונט מותאם אישית
```
```

- [ ] **Step 3: Run full test suite and verify git status**

Run:
```bash
python3 -m pytest stamps/tests/test_letter_stamps.py -v
```
Expected: PASS (all 5 tests pass).

- [ ] **Step 4: Commit**

```bash
git add stamps/README.md stamps/stl/letters/
git commit -m "feat(stamps): generate 28 modular Hebrew letter STLs and document usage"
```
