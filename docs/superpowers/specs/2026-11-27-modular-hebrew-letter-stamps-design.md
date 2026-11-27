# Design Spec: Modular Connectable Hebrew Clay Letter Stamps (Phase 1)

**Date:** 2026-11-27  
**Scope:** Phase 1 — Standalone, connectable Hebrew letter stamps and space block.  
*(Phase 2 — hard-hold storage box — is intentionally deferred to a separate design & implementation cycle.)*

---

## 1. Overview & Goals

Build a 28-piece modular Hebrew clay stamp set where each letter (and space) is a standalone 3D-printable block that slides together left-to-right/right-to-left to form any Hebrew word, presses cleanly into clay without shifting, and shows a readable (unmirrored) letter on the handle end.

Proportions and printability match existing stamp `002` in `stamps/catalog.json` (`20.0 mm` total height, `2.0 mm` raised clay relief, `20.0 mm` front-to-back depth, support-free printing on a Bambu Lab P2S).

---

## 2. Character Set (28 Pieces)

- **22 regular Hebrew letters:** `א ב ג ד ה ו ז ח ט י כ ל מ נ ס ע פ צ ק ר ש ת`
- **5 final forms (מנצפ"ך):** `ך ם ן ף ץ`
- **1 Space block:** blank stamp face (`0.0 mm` relief), with a small recessed indicator (e.g., `␣` or centered `–`) on the handle end.

---

## 3. Dimensions, Variable Width & Baseline Alignment

- **Total height (`Z`):** `20.0 mm` (`18.0 mm` base + `2.0 mm` raised letter relief).
- **Depth (`Y`, front-to-back):** `20.0 mm` (matches stamp `002`).
- **Font scale:** A single uniform scale factor is computed for the entire alphabet so that the reference letter height (e.g., `ח` / `מ` cap-to-baseline height) is `11.5 mm`, matching stamp `002`'s letter scale.
- **Shared typographic baseline (`Y`):** All letters are positioned vertically relative to the font's true baseline (centered as a whole line within the `20.0 mm` depth, using the alphabet's overall vertical bounds). Descenders (`ך`, `ן`, `ף`, `ץ`, `ק`) naturally extend below the baseline so connected words form a straight, even line.
- **Variable block width (`X`):** Each letter's block width is computed from its scaled glyph bounding box width plus side padding:
  - `side_padding_mm = 1.5 mm` on each side (`3.0 mm` total)
  - `min_width_mm = 8.0 mm` (ensures narrow letters like `י` and `ו` remain sturdy and accommodate the dovetail connector without weakening the wall, while staying noticeably narrower than wide letters like `ח`, `מ`, or `ש`)
  - `space_width_mm = 7.0 mm`

---

## 4. Dual-Ended Letters & RTL Orientation

Each block is printed **stamp-face up** (flat handle face on the build plate, zero supports required):

- **Stamp face (`+Z`, top when printing):**
  - Raised `2.0 mm` (`Z = 18.0` to `20.0 mm`).
  - **Mirrored** horizontally so that pressing straight down into clay produces a readable imprint.
- **Handle end (`-Z`, bottom on build plate when printing):**
  - **Recessed (`0.8 mm` deep, `Z = 0.0` to `0.8 mm`)** into the flat base.
  - **Unmirrored** when viewed directly at the handle end (i.e., when holding the stamp face-down over clay, the readable letter faces straight up at the user).
  - Sized to fit cleanly inside the block's `width × depth` (scaled down slightly if needed for narrow blocks so it never clips the dovetail walls).

### RTL Assembly Semantics
When holding a row of connected blocks **handle-up** (reading the handle letters from right to left, e.g., `א` on the right, `ב` to its left) and pressing straight down into clay, the resulting clay imprint reads `א` on the right and `ב` on the left (correct Hebrew RTL).

---

## 5. Sliding Dovetail Connector

Every block has a **male dovetail** on its `+X` wall and a **female dovetail** on its `-X` wall, running vertically along the full `18.0 mm` base (`Z = 0.0` to `18.0 mm`):

- **Profile (trapezoidal):**
  - Depth (protrusion into neighboring block): `2.0 mm`
  - Neck width: `4.4 mm`
  - Head width: `6.4 mm`
  - **Clearance:** `0.20 mm` per side (`0.40 mm` total width difference and `0.20 mm` depth clearance between male and female) for smooth hand-assembly and a firm, wobble-free hold on a Bambu Lab P2S (PLA/PETG).
- **Orientation key (anti-upside-down):**
  - The dovetail center is offset `+1.5 mm` in `Y` from the block's centerline. Because it is asymmetric front-to-back, blocks can only slide together right-side-up, guaranteeing all letters share the same baseline and orientation.
- **Flush alignment:**
  - Because `width_mm` is the pitch between adjacent block centers (the male dovetail protrudes outside `+X` and seats into the neighbor's `-X` female groove), connected blocks sit flush side-by-side with zero gap between block bodies.

---

## 6. Font Support

- Primary target font: **Rugatka** (user-provided `.ttf` or `.otf` placed in `stamps/fonts/`). Commercial font files must be excluded from git via `.gitignore`.
- Default fallback font: `stamps/fonts/Rubik-Bold.ttf` (already in the repository).
- Optional `--bold-offset` parameter (in `mm`, default `0.0`) using Shapely `.buffer(offset)` on the stamp-face glyph polygon in case calligraphic strokes in Rugatka need slight thickening for clean clay release.

---

## 7. Generator Architecture & Outputs

- **Script:** `stamps/generate_letter_stamps.py` (reusing font contour flattening and manifold extrusion helpers from `stamps/generate_stamps.py` via a shared module or direct import).
- **CLI options:**
  - `--font <path-or-name>` (defaults to Rugatka if present in `stamps/fonts/`, else `Rubik-Bold.ttf`)
  - `--letters <chars>` (optional subset, e.g. `אב` for a quick tolerance test pair)
  - `--clearance <mm>` (default `0.20`)
  - `--bold-offset <mm>` (default `0.0`)
- **Outputs (in `stamps/stl/letters/`):**
  - 28 individual STL files named with index + Hebrew/ASCII slug (e.g., `01_alef.stl`, ..., `27_tsadi_sofit.stl`, `28_space.stl`).
  - Per-letter PNG previews + a **connected test-word PNG preview** (e.g., `שלום` or `דינה אבא`) showing assembled blocks side-by-side to visually verify kerning, baseline alignment, and dovetail mating.

---

## 8. Verification Plan

1. **Geometry & manifold check:** Every generated STL must be a single watertight (`is_watertight == True`) manifold mesh with positive volume and expected `Z = 20.0 mm` (or `18.0 mm` for Space).
2. **Clearance & assembly check:** Verify mathematically and visually (in the assembled test-word preview) that male and female dovetails mate with exact `0.20 mm` clearance and zero unintended body overlap.
3. **Physical tolerance test:** Print a 2-letter test pair (`--letters אב`) on the Bambu Lab P2S first to confirm sliding fit and clay imprint readability before printing all 28 pieces.
