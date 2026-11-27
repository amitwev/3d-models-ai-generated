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
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import trimesh
from shapely import affinity
from shapely.geometry import box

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
    base = m3d.Manifold.extrude(
        to_cross_section(box(-w / 2.0, -depth_mm / 2.0, w / 2.0, depth_mm / 2.0)),
        base_h,
    )

    # Add male dovetail on +X wall; subtract female dovetail after relief union
    # so the 0.01 mm relief overlap never protrudes into the -X slot.
    male = make_male_dovetail(base_h, x_wall=w / 2.0, spec=dovetail_spec)
    female_cut = make_female_dovetail_cut(base_h, x_wall=-w / 2.0, spec=dovetail_spec)
    solid = base + male

    # Stamp face (+Z): mirrored horizontally so clay imprint reads correctly
    if layout.stamp_shape is not None:
        mirrored = affinity.scale(layout.stamp_shape, -1, 1, origin=(0, 0))
        relief = m3d.Manifold.extrude(to_cross_section(mirrored), relief_mm + 0.01)
        relief = relief.translate([0.0, 0.0, base_h - 0.01])
        solid = solid + relief

    solid = solid - female_cut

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
    """Render side-by-side PNG preview of a single block's stamp face and handle end."""
    fig, axes = plt.subplots(1, 2, figsize=(7, 3.6))
    w = layout.width_mm

    ax0, ax1 = axes
    ax0.add_patch(mpatches.Rectangle((-w / 2, -depth_mm / 2), w, depth_mm, color="#d9d9d9"))
    if layout.stamp_shape is not None:
        _fill(ax0, affinity.scale(layout.stamp_shape, -1, 1, origin=(0, 0)), color="#333333", lw=0)
    ax0.set_title("Stamp face (mirrored)")

    ax1.add_patch(mpatches.Rectangle((-w / 2, -depth_mm / 2), w, depth_mm, color="#8fb3d9"))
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
            mpatches.Rectangle(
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
    """CLI entrypoint to generate Hebrew letter stamp STLs and PNG previews."""
    parser = argparse.ArgumentParser(description="Generate modular Hebrew clay letter stamps.")
    parser.add_argument("--font", default=None, help="Font filename in stamps/fonts/ or path")
    parser.add_argument("--letters", default=None, help="Subset of characters to generate (e.g. אב)")
    parser.add_argument("--clearance", type=float, default=0.20, help="Dovetail clearance (mm)")
    parser.add_argument("--bold-offset", type=float, default=0.0, help="Glyph stroke offset (mm)")
    parser.add_argument("--out-dir", type=Path, default=HERE / "stl" / "letters", help="Output directory")
    args = parser.parse_args(argv)

    font_path = resolve_font_path(args.font)
    dovetail_spec = DovetailSpec(clearance_mm=args.clearance)
    layouts = compute_alphabet_layouts(
        font_path,
        bold_offset_mm=args.bold_offset,
        dovetail_clearance_mm=dovetail_spec.clearance_mm,
        dovetail_depth_mm=dovetail_spec.depth_mm,
    )
    layouts_by_char = {lay.char: lay for lay in layouts}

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
