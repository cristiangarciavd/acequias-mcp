"""Final score tracker (#275): tens + units, 0..60, one per player, in a NEW folder.

Usage (from the repo root; needs the ``cad`` extra):

    uv run --no-active python scripts/score_tracker_plates.py [--clearance 0.3] --out output/score-tracker

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/score-tracker/``) already holds any file, or is another print's folder (#263).

The tracker counts a player's positive points (watered thirds, cortes, bodega): a tens rail
0..6 and a units rail 0..9, each with a captive slider (``acequias.cad.score_slider``). The
sliding clearance per side is ``--clearance`` (default 0.3 mm): print the ``coupon`` plate
first, then rerun with 0.2 or 0.4 if the coupon says so. Writes:

- ``acequias-score-tracker.3mf``: plate ``trackers`` (5 bases and their 10 sliders and 10
  plugs, all in slot 1 or split in two if they do not fit the bed) and plate ``coupon``
- ``stl/<plate>/<part>.stl``, ``README.md`` (grams and time)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402
import score_slider_plates as ssp  # noqa: E402 - tessellate, grams_minutes, hm, protected

from acequias.cad.score_slider_dims import (  # noqa: E402
    BED,
    COUPON_CLEARANCES,
    GROOVE,
    GrooveSpec,
    tens_units_concept,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "score-tracker"
PROJECT_NAME = "acequias-score-tracker"
COMMAND = "uv run --no-active python scripts/score_tracker_plates.py"
PLAYERS = 5
GAP = 4.0
SMALL_STEP = 12.0
MARGIN = 5.0


def tracker_spec(clearance: float = GROOVE.clearance) -> GrooveSpec:
    return GrooveSpec(clearance=clearance)


def layout(w: float, d: float, n: int = PLAYERS) -> list[list[tuple[float, float]]]:
    """Base centers per plate: ``n`` bases of ``w`` x ``d`` (rows of what fits), with 4 rows of
    small parts reserved at the bottom; split over as many plates as needed."""
    small_h = 2 * SMALL_STEP + GAP  # two rows of sliders / plugs
    cols = max(1, int((BED - 2 * MARGIN + GAP) // (w + GAP)))
    rows = max(1, int((BED - 2 * MARGIN - small_h + GAP) // (d + GAP)))
    per = cols * rows
    plates = []
    for start in range(0, n, per):
        count = min(per, n - start)
        centers = []
        for i in range(count):
            r, c = divmod(i, cols)
            centers.append((MARGIN + w / 2 + c * (w + GAP), MARGIN + small_h + d / 2 + r * (d + GAP)))
        plates.append(centers)
    return plates


def build(out: Path, clearance: float) -> None:
    from acequias.cad.score_slider import coupon_parts, tracker_parts

    spec = tracker_spec(clearance)
    parts = tracker_parts(tens_units_concept(0, 60, spec), spec)
    size = parts["base"].bounding_box().size
    meshes, plates, rows = {}, [], []

    def mesh(key, solid):
        meshes[key] = ssp.tessellate(solid)
        return key

    base_key = mesh("base", parts["base"])
    g_base, m_base = ssp.grams_minutes(parts["base"], "bulk")
    small = {k: v for k, v in parts.items() if k != "base"}
    g_small = m_small = 0.0
    for name, solid in small.items():
        mesh(name, solid)
        g, m = ssp.grams_minutes(solid, "tiny")
        g_small, m_small = g_small + g, m_small + m
    for pi, centers in enumerate(layout(size.X, size.Y), 1):
        objects = []
        for i, c in enumerate(centers, 1):
            objects.append((f"base-p{i}", [("body", base_key, 1)], c))
            for name in small:
                col = int(name.split("-")[1]) - 1
                objects.append((f"{name}-p{i}", [("body", name, 1)],
                                (MARGIN + 6 + (i - 1) * 2 * SMALL_STEP + col * SMALL_STEP,
                                 MARGIN + 6 + (SMALL_STEP if name.startswith("plug") else 0.0))))
        plates.append((f"trackers-{pi}" if len(layout(size.X, size.Y)) > 1 else "trackers", objects))
        n = len(centers)
        rows.append((plates[-1][0], n, n * (g_base + g_small), n * (m_base + m_small) + ssp.pb.PREP_MINUTES))
    for p, objects in plates:
        for _, _, (x, y) in objects:
            if not (0 <= x <= BED and 0 <= y <= BED):
                raise SystemExit(f"{p}: a part is off the bed")

    coupon_objects, coupon_rows = [], []
    for k, cl in enumerate(COUPON_CLEARANCES):
        for name, solid in coupon_parts(cl).items():
            key = mesh(f"coupon-{name}-{cl:.1f}", solid)
            if name == "base":
                pos = (100.0, 55.0 + k * 45.0)
            else:
                pos = (20.0 + k * 30.0 + (12.0 if name == "plug" else 0.0), 20.0)
            coupon_objects.append((key, [("body", key, 1)], pos))
            g, m = ssp.grams_minutes(solid, "bulk" if name == "base" else "tiny")
            coupon_rows.append((key, g, m))
    plates.append(("coupon", coupon_objects))

    for key, ms in meshes.items():
        fp.write_stl(out / "stl" / f"{key}.stl", [ms], title=key)
    fp.write_bambu_project(out / f"{PROJECT_NAME}.3mf", plates, meshes,
                           [fp.FILAMENT_COLORS["player1"]], title="Acequias score tracker")
    lines = [
        "# Score tracker, tens + units 0..60 (#275)", "",
        f"Made by `{COMMAND} --clearance {clearance:g} --out {fp.out_label(out, OUT_DIR)}`. "
        "Output folders are never overwritten: the next run needs a new `--out` folder.", "",
        f"One tracker per player ({PLAYERS}): a base with a tens rail 0..6 and a units rail 0..9, "
        "two sliders and two plugs. Slider in through the keyhole past the last score, then the "
        "plug (a drop of glue if loose). Print each player's in their color (the project has slot 1 "
        "only: recolor per plate).", "",
        f"Sliding clearance: {clearance:g} mm per side. **Print the `coupon` plate first** "
        f"(0.2, 0.3, 0.4) and rerun with `--clearance` to change it.", "",
        f"Base {size.X:.0f} x {size.Y:.0f} x {spec.tracker_height:.1f} mm (with the slider on it).", "",
        "| Plate | Trackers | Grams | Time |", "| --- | ---: | ---: | ---: |",
    ]
    for p, n, g, m in rows:
        lines.append(f"| `{p}` | {n} | {g:.0f} | {ssp.hm(m)} |")
    lines += ["", f"Total for {PLAYERS}: {sum(r[2] for r in rows):.0f} g, "
              f"{ssp.hm(sum(r[3] for r in rows))} (`_docs/print-budget.md` method, {ssp.pb.PREP_MINUTES:g} min prep per plate).",
              "", "| Coupon part | Grams | Time |", "| --- | ---: | ---: |"]
    lines += [f"| `{k}` | {g:.1f} | {ssp.hm(m)} |" for k, g, m in coupon_rows]
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(plates)} plates to {out}; base {size.X:.0f} x {size.Y:.0f}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--clearance", type=float, default=GROOVE.clearance)
    args = parser.parse_args(argv)
    if ssp.protected(args.out) or "score-slider" in [p.lower() for p in args.out.resolve().parts]:
        raise SystemExit(f"{args.out} is another print's folder: pick a new one")
    fp.check_out(args.out, COMMAND)
    build(args.out, args.clearance)
    return 0


if __name__ == "__main__":
    sys.exit(main())
