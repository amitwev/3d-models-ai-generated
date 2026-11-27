"""Sliding trapezoidal dovetail connector geometry for modular stamp blocks."""

from dataclasses import dataclass

import manifold3d as m3d
from shapely.geometry import Polygon

from generate_stamps import to_cross_section


@dataclass(frozen=True)
class DovetailSpec:
    """Dimensions and clearance for the sliding trapezoidal dovetail joint."""

    depth_mm: float = 2.0
    neck_mm: float = 4.4
    head_mm: float = 6.4
    clearance_mm: float = 0.20
    y_offset_mm: float = 1.5


def _tabbed_trapezoid_prism(
    x_tab: float,
    x_wall: float,
    x_end: float,
    half_neck: float,
    half_head: float,
    cy: float,
    height: float,
    z_offset: float = 0.0,
) -> m3d.Manifold:
    """Extrude a Y-symmetric trapezoid with a straight root/mouth tab along +Z."""
    poly = Polygon([
        (x_tab, cy - half_neck),
        (x_wall, cy - half_neck),
        (x_end, cy - half_head),
        (x_end, cy + half_head),
        (x_wall, cy + half_neck),
        (x_tab, cy + half_neck),
    ])
    solid = m3d.Manifold.extrude(to_cross_section(poly), height)
    return solid.translate([0, 0, z_offset]) if z_offset else solid


def make_male_dovetail(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold:
    """Male dovetail tongue protruding +X from x_wall (with straight root tab for clean union)."""
    return _tabbed_trapezoid_prism(
        x_tab=x_wall - 0.1,
        x_wall=x_wall,
        x_end=x_wall + spec.depth_mm,
        half_neck=spec.neck_mm / 2.0,
        half_head=spec.head_mm / 2.0,
        cy=spec.y_offset_mm,
        height=base_h,
    )


def make_female_dovetail_cut(base_h: float, x_wall: float, spec: DovetailSpec) -> m3d.Manifold:
    """Female dovetail slot cut into +X direction starting from x_wall, capped at Z=base_h."""
    c = spec.clearance_mm
    return _tabbed_trapezoid_prism(
        x_tab=x_wall - 0.2,
        x_wall=x_wall,
        x_end=x_wall + spec.depth_mm + c,
        half_neck=spec.neck_mm / 2.0 + c,
        half_head=spec.head_mm / 2.0 + c,
        cy=spec.y_offset_mm,
        height=base_h + 0.1,
        z_offset=-0.1,
    )
