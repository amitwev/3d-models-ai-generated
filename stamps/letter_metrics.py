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
    """Layout dimensions and 2D geometries for a single Hebrew letter block."""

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
        if candidate.suffix.lower() in {".ttf", ".otf", ".woff2"}:
            return candidate
    return FONTS_DIR / "Rubik-Bold.ttf"


def _extract_glyph(font: TTFont, char: str) -> BaseGeometry:
    """Extract a single character's filled 2D polygon in font units."""
    cmap = font.getBestCmap()
    glyph_set = font.getGlyphSet()
    name = cmap[ord(char)]
    pen = _FlattenPen(glyph_set)
    glyph_set[name].draw(pen)
    if not pen.contours:
        raise ValueError(f"Glyph for {char!r} has no contours")
    return _nonzero_fill(pen.contours)


def _safe_handle_x_zone(
    width_mm: float,
    dovetail_clearance_mm: float,
    dovetail_depth_mm: float,
) -> tuple[float, float]:
    """Return (safe_cx, safe_w) in handle_shape coordinates.

    Because build_letter_block mirrors handle_shape along X, world -X (female
    dovetail slot) corresponds to +X in handle_shape. Leave >= 0.6 mm solid
    wall from the female slot and >= 0.8 mm from the +X wall.
    """
    safe_min_x = -width_mm / 2.0 + 0.8
    safe_max_x = width_mm / 2.0 - (dovetail_depth_mm + dovetail_clearance_mm + 0.6)
    safe_w = safe_max_x - safe_min_x
    if safe_w <= 0.0:
        raise ValueError(
            f"Block width {width_mm:.2f} mm is too narrow for handle recess with "
            f"dovetail depth {dovetail_depth_mm:.2f} mm and clearance {dovetail_clearance_mm:.2f} mm"
        )
    safe_cx = (safe_min_x + safe_max_x) / 2.0
    return safe_cx, safe_w


def _space_marker(
    width_mm: float,
    dovetail_clearance_mm: float = 0.20,
    dovetail_depth_mm: float = 2.0,
) -> BaseGeometry:
    """Small dash marker centered in the safe handle zone of the space block."""
    safe_cx, safe_w = _safe_handle_x_zone(width_mm, dovetail_clearance_mm, dovetail_depth_mm)
    bar_w = min(3.4, safe_w)
    return Polygon([
        (safe_cx - bar_w / 2, -0.6),
        (safe_cx + bar_w / 2, -0.6),
        (safe_cx + bar_w / 2, 0.6),
        (safe_cx - bar_w / 2, 0.6),
    ])


def compute_alphabet_layouts(
    font_path: Path,
    ref_height_mm: float = 11.5,
    depth_mm: float = 20.0,
    side_padding_mm: float = 1.5,
    min_width_mm: float = 8.0,
    space_width_mm: float = 7.0,
    bold_offset_mm: float = 0.0,
    dovetail_clearance_mm: float = 0.20,
    dovetail_depth_mm: float = 2.0,
) -> list[LetterLayout]:
    """Compute scaled, baseline-aligned glyph geometries and block widths."""
    if space_width_mm <= 3.0:
        raise ValueError(f"space_width_mm must be > 3.0, got {space_width_mm}")

    with TTFont(font_path) as font:
        raw_glyphs: dict[str, BaseGeometry] = {
            char: _extract_glyph(font, char)
            for _, char, _ in HEBREW_LETTERS
            if char != " "
        }

    # Uniform scale so reference letter 'ח' matches ref_height_mm,
    # capped so the full alphabet (ascenders + descenders) fits within depth_mm.
    het_bounds = raw_glyphs["ח"].bounds
    raw_miny = min(g.bounds[1] for g in raw_glyphs.values())
    raw_maxy = max(g.bounds[3] for g in raw_glyphs.values())
    max_span = depth_mm - 2.4  # 1.2 mm margin top & bottom
    scale = min(
        ref_height_mm / (het_bounds[3] - het_bounds[1]),
        max_span / (raw_maxy - raw_miny),
    )

    scaled: dict[str, BaseGeometry] = {}
    all_miny, all_maxy = float("inf"), float("-inf")
    for char, geom in raw_glyphs.items():
        g = affinity.scale(geom, scale, scale, origin=(0, 0))
        if bold_offset_mm != 0.0:
            g = g.buffer(bold_offset_mm)
            if g.is_empty:
                raise ValueError(f"bold_offset_mm={bold_offset_mm} eroded glyph {char!r} to empty")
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
                    handle_shape=_space_marker(
                        space_width_mm,
                        dovetail_clearance_mm=dovetail_clearance_mm,
                        dovetail_depth_mm=dovetail_depth_mm,
                    ),
                )
            )
            continue

        g = scaled[char]
        minx, miny, maxx, maxy = g.bounds
        glyph_w = maxx - minx
        width_mm = max(min_width_mm, round(glyph_w + 2.0 * side_padding_mm, 2))

        # Center horizontally on X=0, keep shared baseline on Y.
        stamp_geom = affinity.translate(g, xoff=-(minx + maxx) / 2.0, yoff=y_center_shift)

        # Handle glyph: scaled and shifted into the safe handle zone.
        safe_cx, max_handle_w = _safe_handle_x_zone(
            width_mm, dovetail_clearance_mm, dovetail_depth_mm
        )
        max_handle_h = depth_mm - 5.0
        hw = stamp_geom.bounds[2] - stamp_geom.bounds[0]
        hh = stamp_geom.bounds[3] - stamp_geom.bounds[1]
        h_scale = min(1.0, max_handle_w / hw, max_handle_h / hh)
        hx_mid = (stamp_geom.bounds[0] + stamp_geom.bounds[2]) / 2.0
        hy_mid = (stamp_geom.bounds[1] + stamp_geom.bounds[3]) / 2.0
        handle_geom = (
            affinity.scale(stamp_geom, h_scale, h_scale, origin=(hx_mid, hy_mid))
            if h_scale < 1.0
            else stamp_geom
        )
        handle_geom = affinity.translate(handle_geom, xoff=safe_cx - hx_mid)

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
