"""Score track plates (#270): one Bambu Studio project, STLs, the deck-fit SVG and a README.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/score_track_plates.py --out output/score-track   # a new (or empty) folder

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/score-track/``) already holds any file, hidden ones included, or is a file
(#263). Pick a new folder name each time.

The track runs from -20 to 60 in 9 segments of 9 spaces (``acequias.cad.score_track``), and
each of the 5 players has a marker. The script writes:

- ``acequias-score-track.3mf``: two Bambu plates, ``score-track`` (the 9 segments, one
  filament) and ``score-markers`` (5 markers, one filament slot per player color)
- ``stl/<part>.stl``: each segment and each marker on its own
- ``deck-fit.svg``: the segments on the roulette's deck, seen from above
- ``README.md``: sizes, grams and time (the ``_docs/print-budget.md`` method), where it fits

The writers are ``scripts/final_plates.py``'s; nothing in ``output/final-print/``,
``output/lifters/`` or ``output/box-b/`` is read or written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402 - the project and STL writers, check_out
import print_budget as pb  # noqa: E402 - the grams model

from acequias.cad.roulette_dims import DEFAULT_ROULETTE_DIAMETER  # noqa: E402
from acequias.cad.score_track_dims import (  # noqa: E402
    LETTERS,
    PLAYERS,
    POINTER_WIDTH,
    SEGMENT_COUNT,
    SEGMENT_LENGTH,
    SEGMENT_SPACES,
    SEGMENT_THICKNESS,
    SEGMENT_WIDTH,
    TRACK_MAX,
    TRACK_MIN,
    TRACK_SPACES,
    box_headroom,
    deck_checks,
    deck_layout,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "score-track"
PROJECT_NAME = "acequias-score-track"
COMMAND = "uv run python scripts/score_track_plates.py"
FILAMENTS = {"neutral": fp.FILAMENT_COLORS["neutral"],
             **{f"player{k}": fp.FILAMENT_COLORS[f"player{k}"] for k in range(1, PLAYERS + 1)}}
"""The project's filament slots, in order: the track, then one per player."""
COLUMN_X, ROW_Y = (40.0, 100.0, 160.0), (75.0, 100.0, 125.0)
"""Where the 9 segments' centers sit on their plate (3 x 3, each 54 x 14 mm)."""
MARKER_X = (60.0, 80.0, 100.0, 120.0, 140.0)
"""Where the markers sit on theirs (``y = 100``)."""

Mesh = fp.Mesh


def slot(name: str) -> int:
    return list(FILAMENTS).index(name) + 1


def tessellate(shape) -> Mesh:
    """``shape``'s mesh as ``final_plates`` writes it (its tolerances), as it lies."""
    vertices, triangles = shape.tessellate(fp.TOLERANCE, fp.ANGULAR_TOLERANCE)
    return [(v.X, v.Y, v.Z) for v in vertices], triangles


def budget(solid, kind: str) -> tuple[float, float]:
    """Grams and print minutes of one part, prep excluded (``print_budget``'s method)."""
    grams = pb.grams_of(solid.volume, solid.area)
    return grams, grams * pb.MIN_PER_GRAM[pb.TIME_CLASS[kind]]


def hm(minutes: float) -> str:
    return f"{minutes // 60:.0f} h {minutes % 60:02.0f} min"


# --- SVG (no CAD) ------------------------------------------------------------------


def deck_svg() -> str:
    """The roulette's deck from above with the segments of ``deck_layout()`` (layer 0 darkest)."""
    r = DEFAULT_ROULETTE_DIAMETER / 2
    pad = 5
    size = 2 * r + 2 * pad
    shade = ("#9ab", "#7a9", "#587")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size:g} {size:g}" '
             f'width="{size * 3:g}" height="{size * 3:g}">',
             f'<circle cx="{r + pad:g}" cy="{r + pad:g}" r="{r:g}" fill="#eee" stroke="#333"/>',
             f'<rect x="{r + pad - POINTER_WIDTH / 2:g}" y="{pad:g}" width="{POINTER_WIDTH:g}" '
             f'height="{2 * r:g}" fill="#d9c8a0" stroke="#963"/>',
             f'<text x="{r + pad:g}" y="{r + pad:g}" font-size="6" text-anchor="middle">pointer</text>']
    for i, ((x0, y0, x1, y1), layer) in enumerate(deck_layout()):
        parts.append(f'<rect x="{x0 + r + pad:g}" y="{r + pad - y1:g}" width="{x1 - x0:g}" '
                     f'height="{y1 - y0:g}" fill="{shade[layer]}" fill-opacity="0.8" stroke="#123"/>')
        parts.append(f'<text x="{(x0 + x1) / 2 + r + pad:g}" y="{r + pad - (y0 + y1) / 2 + 2:g}" '
                     f'font-size="6" text-anchor="middle">{LETTERS[i]} (layer {layer + 1})</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def readme(out: Path, rows, marker_row) -> str:
    checks, room = deck_checks(), box_headroom()
    seg_g = sum(g for g, _ in rows)
    seg_min = sum(m for _, m in rows)
    mg, mm = marker_row
    prep = pb.PREP_MINUTES
    return "\n".join([
        "# Score track (#270)",
        "",
        f"Made by `{COMMAND} --out {fp.out_label(out, OUT_DIR)}`. Output folders are never "
        "overwritten: the next run needs a new `--out` folder.",
        "",
        "## The track",
        "",
        f"- Scores {TRACK_MIN} to {TRACK_MAX}: {TRACK_SPACES} spaces, one hole each "
        "(4.3 mm across, 2 mm deep: the owner peg's hole), 6 mm apart",
        f"- {SEGMENT_COUNT} segments (`{LETTERS[:SEGMENT_COUNT]}`) of {SEGMENT_SPACES} spaces, "
        f"{SEGMENT_LENGTH:g} x {SEGMENT_WIDTH:g} x {SEGMENT_THICKNESS:g} mm each; the 6 mm pitch "
        "carries on across a joint, so they butt end to end. Ends are marked: the segment's "
        "letter at its left end and the next one (with an arrow) at its right end",
        "- Numbers engraved 0.4 mm on every multiple of 5, the 0 larger and ringed; a dot on "
        "every other space",
        f"- {PLAYERS} markers, one per player: the owner peg's peg (3.6 mm) on a 5.8 mm cap, "
        "3 mm high, printed cap down; the cap is narrower than the 6 mm pitch, so markers on "
        "neighbouring scores both sit. Its underside has a track-size hole, so markers on the same "
        "space stack (5 stacked: 15 mm); in play only, they are stored loose in a bag. Print one in each player color",
        "",
        "## Files",
        "",
        f"- `{PROJECT_NAME}.3mf`: one Bambu Studio project (Bambu Lab A1), two plates: "
        "`score-track` (slot 1 neutral) and `score-markers` (slots 2 to 6: player 1 to 5)",
        "- `stl/`: each segment and each marker on its own",
        "- `deck-fit.svg`: where the segments lie in the boxes",
        "",
        "## Grams and time",
        "",
        "By the `_docs/print-budget.md` method (`scripts/print_budget.py`), "
        f"with {prep:g} min of prep per plate.",
        "",
        "| Plate | Grams | Time |",
        "| --- | ---: | ---: |",
        f"| `score-track` (9 segments) | {seg_g:.1f} | {hm(seg_min + prep)} |",
        f"| `score-markers` (5 markers) | {mg * PLAYERS:.1f} | {hm(mm * PLAYERS + prep)} |",
        f"| **Total** | **{seg_g + mg * PLAYERS:.1f}** | **{hm(seg_min + mm * PLAYERS + 2 * prep)}** |",
        "",
        f"One segment is {seg_g / SEGMENT_COUNT:.1f} g; one marker {mg:.1f} g.",
        "",
        "## Where it fits",
        "",
        "Both boxes keep the assembled roulette flat, its deck (the rim and pockets, "
        f"{4:g} mm over its bottom) free beside the pointer's bar ({POINTER_WIDTH:g} mm wide, "
        "tip north). The 9 segments lie on the deck west of the bar, 3 side by side and 3 "
        f"layers high ({checks['stack']:.1f} mm), clear of the roulette's rim by "
        f"{checks['rim_gap']:.1f} mm (see `deck-fit.svg`); the 5 markers go in any bag.",
        "",
        f"- Box B (39.9 mm inside, roulette bottom 20 mm up): {room['box_b']:.1f} mm free over the "
        "stack, and the stack is under the pointer's top, so the 6 mm bag margin is untouched",
        f"- Current box (51.5 mm inside, roulette on the 35 mm walls, QR plates 1.6 mm under the "
        f"lid): {room['current']:.1f} mm free under the QR plates",
        "",
    ])


# --- Build (CAD) --------------------------------------------------------------------


def build(out: Path) -> None:
    from acequias.cad.score_track import score_marker, score_track_segment

    checks = deck_checks()
    if checks["rim_gap"] < 1.0 or checks["under_pointer"] < 0 or min(box_headroom().values()) < 1.0:
        raise SystemExit(f"the segments do not fit the boxes: {checks} {box_headroom()}")

    meshes: dict[str, Mesh] = {}
    rows = []
    for i in range(SEGMENT_COUNT):
        solid = score_track_segment(i)
        size = solid.bounding_box().size
        if size.X > fp.BED[0] or size.Y > fp.BED[1]:
            raise SystemExit(f"segment {LETTERS[i]} is {size.X:.1f} x {size.Y:.1f} mm, over the bed")
        b = solid.bounding_box()
        vertices, triangles = tessellate(solid)
        meshes[f"segment-{LETTERS[i]}"] = (
            [(x - b.center().X, y - b.center().Y, z - b.min.Z) for x, y, z in vertices], triangles)
        rows.append(budget(solid, "river_segment"))
    marker = score_marker()
    for k in range(1, PLAYERS + 1):
        meshes[f"marker-player{k}"] = tessellate(marker)
    marker_row = budget(marker, "owner_token")
    print("built the track and the marker", flush=True)

    for key, mesh in meshes.items():
        fp.write_stl(out / "stl" / f"{key}.stl", [mesh], title=key)
    cells = [(x, y) for y in ROW_Y for x in COLUMN_X]
    plates = [
        ("score-track", [(f"segment-{LETTERS[i]}", [("body", f"segment-{LETTERS[i]}", slot("neutral"))],
                          cells[i]) for i in range(SEGMENT_COUNT)]),
        ("score-markers", [(f"marker-player{k}", [("body", f"marker-player{k}", slot(f"player{k}"))],
                            (MARKER_X[k - 1], 100.0)) for k in range(1, PLAYERS + 1)]),
    ]
    fp.write_bambu_project(out / f"{PROJECT_NAME}.3mf", plates, meshes, list(FILAMENTS.values()),
                           title="Acequias score track")
    (out / "deck-fit.svg").write_text(deck_svg(), encoding="utf-8")
    (out / "README.md").write_text(readme(out, rows, marker_row), encoding="utf-8")
    print(f"track {sum(g for g, _ in rows):.1f} g, markers {marker_row[0] * PLAYERS:.1f} g", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    fp.check_out(args.out, COMMAND)
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
