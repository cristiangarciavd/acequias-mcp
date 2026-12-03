"""Box B plates (#267): one Bambu Studio project, STLs, the packing plan's SVGs and a README.

Usage (from the repo root; needs the ``cad`` extra):

    uv run python scripts/box_b_plates.py --out output/box-b-2   # a new (or empty) folder

Output folders are never overwritten: the script exits before any CAD work if ``--out``
(default ``output/box-b/``) already holds any file, hidden ones included, or is a file
(#263). Pick a new folder name each time.

Box B (``acequias.cad.box_b``) is the open base and the lid without QR frames, at the
height of its packing plan plus the bag margin. The script checks the plan and that the
base and the lid fit the ``BOX_MAX`` plate (it fails naming the part, before writing
anything), then writes:

- ``acequias-box-b.3mf``: three Bambu plates, ``box-b-base``, ``box-b-lid`` and
  ``qr-plates`` (both QR plates, white base and black modules)
- ``stl/<part>.stl``: each part on its own
- ``plan-top.svg`` and ``plan-side.svg``: where each item of the packing plan sits
- ``README.md``: the chosen height, its derivation, and grams and time for Box B and the
  current box (``acequias.cad.box``), by the ``_docs/print-budget.md`` method

The writers are ``scripts/final_plates.py``'s; nothing in ``output/final-print/`` or
``output/lifters/`` is read or written.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_plates as fp  # noqa: E402 - the project and STL writers, check_out
import print_budget as pb  # noqa: E402 - the grams model

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "box-b"
PROJECT_NAME = "acequias-box-b"
COMMAND = "uv run python scripts/box_b_plates.py"
FILAMENTS = {"box": fp.FILAMENT_COLORS["box"], "white": fp.FILAMENT_COLORS["white"],
             "black": fp.FILAMENT_COLORS["black"]}
"""The project's filament slots, in order: the box, the QR plates' base and their modules."""
QR_X = (52.0, 148.0)
"""Where the two QR plates sit on their plate (``x`` in mm, both at ``y = 100``)."""

Mesh = fp.Mesh


def slot(name: str) -> int:
    return list(FILAMENTS).index(name) + 1


def tessellate(shape) -> Mesh:
    """``shape``'s mesh as ``final_plates`` writes it (its tolerances), as it lies."""
    vertices, triangles = shape.tessellate(fp.TOLERANCE, fp.ANGULAR_TOLERANCE)
    return [(v.X, v.Y, v.Z) for v in vertices], triangles


def centered(mesh: Mesh, cx: float, cy: float, z0: float) -> Mesh:
    vertices, triangles = mesh
    return [(x - cx, y - cy, z - z0) for x, y, z in vertices], triangles


def mesh_height(mesh: Mesh) -> float:
    zs = [v[2] for v in mesh[0]]
    return max(zs) - min(zs)


def budget(solid, kind: str) -> tuple[float, float]:
    """Grams and print minutes of one part, prep excluded (``print_budget``'s method)."""
    grams = pb.grams_of(solid.volume, solid.area)
    return grams, grams * pb.MIN_PER_GRAM[pb.TIME_CLASS[kind]]


# --- SVGs (no CAD) ----------------------------------------------------------------

COLORS = {"canals": "#d9cbb0", "river": "#8a5a32", "die": "#f2e6d0", "clusters": "#b48bd6",
          "player": "#9fd39f", "debt": "#e8c96a"}


def _color(name: str) -> str:
    return next((c for k, c in COLORS.items() if name.startswith(k)), "#cccccc")


def plan_top_svg(plan, pads: Sequence[tuple[float, float, float]]) -> str:
    """The packing plan seen from above (north up): every item, the roulette, the QR pads."""
    W, D = plan.inner
    s = 4.0
    pad = 12

    def X(x: float) -> float:
        return pad + s * x

    def Y(y: float) -> float:
        return pad + 30 + s * (D - y)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{2 * pad + s * W + 230:g}" '
           f'height="{2 * pad + 30 + s * D:g}" font-family="sans-serif" font-size="11">',
           f'<text x="{pad}" y="{pad + 12}" font-size="14">Box B packing plan, top view '
           f'(inside {W:.1f} x {D:.1f} mm, north up)</text>',
           f'<rect x="{X(0)}" y="{Y(D)}" width="{s * W:.1f}" height="{s * D:.1f}" fill="#fafafa" '
           'stroke="#333" stroke-width="2"/>']
    for x, y, side in pads:
        out.append(f'<rect x="{X(x - side / 2):.1f}" y="{Y(y + side / 2):.1f}" width="{s * side:.1f}" '
                   f'height="{s * side:.1f}" fill="none" stroke="#000" stroke-dasharray="4 3"/>')
    for item in sorted(plan.items, key=lambda i: i.z0):
        x0, y0, x1, y1 = item.rect
        out.append(f'<rect x="{X(x0):.1f}" y="{Y(y1):.1f}" width="{s * (x1 - x0):.1f}" '
                   f'height="{s * (y1 - y0):.1f}" fill="{_color(item.name)}" fill-opacity="0.75" '
                   'stroke="#333"/>')
        out.append(f'<text x="{X((x0 + x1) / 2):.1f}" y="{Y((y0 + y1) / 2):.1f}" text-anchor="middle">'
                   f'{escape(item.name)}</text>')
        out.append(f'<text x="{X((x0 + x1) / 2):.1f}" y="{Y((y0 + y1) / 2) + 12:.1f}" '
                   f'text-anchor="middle" font-size="9">z {item.z0:.1f}-{item.z1:.1f}</text>')
    rx, ry, r, under, top = plan.roulette
    out.append(f'<circle cx="{X(rx):.1f}" cy="{Y(ry):.1f}" r="{s * r:.1f}" fill="none" stroke="#c00" '
               'stroke-width="2" stroke-dasharray="8 4"/>')
    px0, py0, px1, py1 = plan.pointer
    out.append(f'<rect x="{X(px0):.1f}" y="{Y(py1):.1f}" width="{s * (px1 - px0):.1f}" '
               f'height="{s * (py1 - py0):.1f}" fill="none" stroke="#c00"/>')
    legend = [
        f"red circle: the roulette, z {under:.1f}-{top:.1f}, pushed into the south-west corner",
        "red box: its pointer (tip north)",
        "dashed squares: the QR plates in their pads, under river A",
        "on river A / B: a bag on the river stack, outside the roulette",
        "debt + floodgates: on the roulette's deck",
    ]
    for k, line in enumerate(legend):
        out.append(f'<text x="{X(W) + 10:.1f}" y="{Y(D) + 14 + 16 * k:.1f}" font-size="10">'
                   f'{escape(line)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def plan_side_svg(plan, depth: float, margin: float) -> str:
    """The packing plan from the south (x across) and from the east (y across), z up."""
    W, D = plan.inner
    s = 3.0
    pad = 12
    H = depth + 4
    rx, ry, r, under, top = plan.roulette
    panels = [("from the south (x)", 0, W, lambda i: (i.rect[0], i.rect[2]), (rx - r, rx + r)),
              ("from the east (y)", 1, D, lambda i: (i.rect[1], i.rect[3]), (ry - r, ry + r))]
    width = sum(s * w + 3 * pad for _, _, w, _, _ in panels) + pad
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}" height="{s * H + 90:g}" '
           'font-family="sans-serif" font-size="10">',
           f'<text x="{pad}" y="{pad + 12}" font-size="14">Box B packing plan, side views '
           f'(plan {plan.height:.1f} mm + bag margin {margin:g} mm = inner height {depth:g} mm)</text>']
    left = pad
    for title, _, span, extent, roulette in panels:
        def X(v: float, left=left) -> float:
            return left + s * v

        def Z(z: float) -> float:
            return 40 + s * (H - z)

        out.append(f'<text x="{left}" y="34">{title}</text>')
        out.append(f'<rect x="{X(0)}" y="{Z(depth):.1f}" width="{s * span:.1f}" height="{s * depth:.1f}" '
                   'fill="#fafafa" stroke="#333" stroke-width="2"/>')
        out.append(f'<rect x="{X(0)}" y="{Z(depth):.1f}" width="{s * span:.1f}" '
                   f'height="{s * margin:.1f}" fill="#ffe0e0" stroke="none"/>')
        for item in plan.items:
            a, b = extent(item)
            out.append(f'<rect x="{X(a):.1f}" y="{Z(item.z1):.1f}" width="{s * (b - a):.1f}" '
                       f'height="{s * (item.z1 - item.z0):.1f}" fill="{_color(item.name)}" '
                       'fill-opacity="0.45" stroke="#333" stroke-width="0.6"/>')
        a, b = roulette
        out.append(f'<rect x="{X(a):.1f}" y="{Z(top):.1f}" width="{s * (b - a):.1f}" '
                   f'height="{s * (top - under):.1f}" fill="none" stroke="#c00" stroke-width="1.5"/>')
        out.append(f'<text x="{X(span) + 4:.1f}" y="{Z(depth) + 4:.1f}">{depth:g} lid</text>')
        out.append(f'<text x="{X(span) + 4:.1f}" y="{Z(plan.height) + 4:.1f}">{plan.height:.1f}</text>')
        out.append(f'<text x="{X(span) + 4:.1f}" y="{Z(under) + 4:.1f}">{under:.1f}</text>')
        left += s * span + 3 * pad
    out.append(f'<text x="{pad}" y="{40 + s * H + 30:.1f}">Grey-brown: canals; brown: river '
               'stacks; violet: clusters; green: player bags; yellow: debt + floodgates; red: '
               'the roulette; pink band: the bag margin under the lid.</text>')
    out.append("</svg>")
    return "\n".join(out)


# --- README (no CAD) ----------------------------------------------------------------


def readme(plan, depth: float, floor: float, sizes: dict[str, tuple[float, float, float]],
           rows: Sequence[tuple[str, float, float, float, float]], qr: tuple[float, float],
           out: Path | None = None) -> str:
    """``rows``: ``(part, B grams, B minutes, current grams, current minutes)``, prep excluded."""
    from acequias.cad.box_b import (
        BAG_FILL,
        BAG_MARGIN,
        CANAL_STACK,
        PLAN_GAP,
        QR_PAD_RISE,
        QR_RECESS_DEPTH,
        qr_pad_size,
        qr_recess_size,
    )
    from acequias.cad.box_dims import DEFAULT_DEPTH, DEFAULT_FLOOR, DEFAULT_SKIRT

    rx, ry, r, under, top = plan.roulette
    base = sizes["box-b-base"]
    lid = sizes["box-b-lid"]
    prep = pb.PREP_MINUTES
    b_g = sum(row[1] for row in rows)
    b_min = sum(row[2] for row in rows) + prep * len(rows)
    c_g = sum(row[3] for row in rows)
    c_min = sum(row[4] for row in rows) + prep * len(rows)

    def hm(minutes: float) -> str:
        return f"{minutes // 60:.0f} h {minutes % 60:02.0f} min"

    lines = [
        "# Box B (#267)",
        "",
        f"Made by `{COMMAND} --out {fp.out_label(out, OUT_DIR)}`. Output folders are never "
        "overwritten: the next run needs a new `--out` folder.",
        "",
        f"**Chosen height: {depth:g} mm** inside (the outer wall over the floor), so the base is "
        f"{base[0]:.1f} x {base[1]:.1f} x {base[2]:.1f} mm ({floor:g} mm floor). The lid is "
        f"{lid[0]:.1f} x {lid[1]:.1f} x {lid[2]:.1f} mm, the same as the current lid. The current "
        f"base is {DEFAULT_DEPTH:g} mm inside ({DEFAULT_DEPTH + DEFAULT_FLOOR:.1f} mm tall).",
        "",
        "## Derivation",
        "",
        f"- Packing plan height: **{plan.height:.1f} mm** = the canal stacks under the roulette "
        f"({CANAL_STACK} hexes x 4.0 mm = {under:.1f} mm) + the assembled roulette ({top - under:.1f} mm)",
        f"- Bag margin (`BAG_MARGIN`): **{BAG_MARGIN:g} mm** for the bags' film, pieces that do not "
        "lie quite flat, and print tolerance",
        f"- Inner height: {plan.height:.1f} + {BAG_MARGIN:g} = **{depth:g} mm**, rounded up to 0.1 mm",
        "",
        "Every size comes from the built pieces (`box.piece_boxes()`, `box_b.piece_volumes()`). A bag "
        f"holds at least its pieces' bounding boxes and their solid volume over {BAG_FILL:g} "
        f"(`BAG_FILL`); items are {PLAN_GAP:g} mm apart. Lower does not fit this layout: canal "
        "stacks of 4 (16 mm) need 16 stacks, and no honeycomb of 16 fits beside the two river "
        "stacks; river A on the QR pads (18.2 mm) would set the floor layer anyway.",
        "",
        "## Packing plan",
        "",
        "Inner frame: x east, y north, mm from the inside's south-west corner; z over the floor. "
        "See `plan-top.svg` and `plan-side.svg`.",
        "",
        "| Item | Holds | x | y | z | On |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in plan.items:
        x0, y0, x1, y1 = item.rect
        lines.append(f"| {item.name} | {item.holds} | {x0:.1f}-{x1:.1f} | {y0:.1f}-{y1:.1f} | "
                     f"{item.z0:.1f}-{item.z1:.1f} | {item.on} |")
    lines += [
        f"| roulette | assembled, loose, pointer north | {rx - r:.1f}-{rx + r:.1f} | "
        f"{ry - r:.1f}-{ry + r:.1f} | {under:.1f}-{top:.1f} | canals, clusters, player 3 |",
        "",
        "Bags: one per player (22 owner pegs and the bodega), the vineyard clusters, the debt "
        "tokens with the floodgates, and the 64 canal hexes stacked in a honeycomb. The roulette "
        f"(Ø{2 * r:.0f} mm, {top - under:.1f} mm tall) lies flat over the floor layer, 1 mm from "
        "the west and south walls; the die (21 mm) and the bags on the river stacks sit in "
        "corners it does not cover. Every check of `box_b.packing_plan()` passes.",
        "",
        "## Base and lid",
        "",
        "- Base: no walls inside, no compartments, no lifter seats. The QR plates lie in two "
        f"recesses {qr_recess_size():.1f} mm square and {QR_RECESS_DEPTH:g} mm deep, facing up, "
        f"their tops flush with two pads {qr_pad_size():.1f} mm square and {QR_PAD_RISE:g} mm high "
        f"on the floor (0.8 mm of floor under each plate). The pads lie under river A, so the "
        "plates do not show through the lid",
        f"- Lid: the current lid without the QR frames: leaf and title, the 1.2 mm skirt reaching "
        f"{DEFAULT_SKIRT:g} mm down over the {base[2]:.1f} mm base wall with a 0.2 mm friction "
        "fit, the 1.2 mm top, printed top down without supports",
        "",
        "## Grams and time",
        "",
        "By the `_docs/print-budget.md` method (`scripts/print_budget.py`: Bambu Lab A1, PLA, "
        f"0.2 mm layers, 2 walls, 15% infill; bulk {pb.MIN_PER_GRAM['bulk']:g} min/g), with "
        f"{prep:g} min of prep per plate.",
        "",
        "| Part | Box B grams | Box B time | Current grams | Current time |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for part, bg, bm, cg, cm in rows:
        lines.append(f"| {part} | {bg:.1f} | {hm(bm + prep)} | {cg:.1f} | {hm(cm + prep)} |")
    lines += [
        f"| **Box** | **{b_g:.1f}** | **{hm(b_min)}** | **{c_g:.1f}** | **{hm(c_min)}** |",
        "",
        f"Box B saves {c_g - b_g:.1f} g ({(c_g - b_g) / c_g:.0%}) and {hm(c_min - b_min)}. The "
        f"two QR plates are the same for both boxes: {qr[0]:.1f} g, {hm(qr[1] + prep)} on one plate.",
        "",
        "## Files",
        "",
        f"- `{PROJECT_NAME}.3mf`: one Bambu Studio project (Bambu Lab A1), three plates: "
        "`box-b-base`, `box-b-lid`, `qr-plates`. Slots: 1 box, 2 white (QR base), 3 black (QR modules)",
        "- `stl/`: each part on its own",
        "- `plan-top.svg`, `plan-side.svg`: the packing plan",
        "",
    ]
    return "\n".join(lines)


# --- Build (CAD) --------------------------------------------------------------------


def build(out: Path) -> None:
    from acequias.cad.box import box_base, box_lid
    from acequias.cad.box_b import (
        DEFAULT_DEPTH_B,
        box_b_base,
        box_b_lid,
        check_bed,
        packing_plan,
        plan_depth,
        qr_pad_size,
        qr_recess_centers,
    )
    from acequias.cad.box_dims import DEFAULT_FLOOR, box_layout
    from acequias.cad.qr_plate import QR_LANGUAGES, qr_plate, qr_plate_parts

    plan = packing_plan(DEFAULT_DEPTH_B)
    bad = [r for r in plan.rows if not r.fits]
    if bad:
        raise SystemExit("the packing plan does not fit: " + "; ".join(
            f"{r.space} {r.measure} {r.need:.1f} > {r.room:.1f}" for r in bad))
    if plan_depth(plan) != DEFAULT_DEPTH_B:
        raise SystemExit(f"the plan needs {plan_depth(plan):g} mm, DEFAULT_DEPTH_B is {DEFAULT_DEPTH_B:g}")
    base, lid = box_b_base(DEFAULT_DEPTH_B), box_b_lid()
    for name, solid in (("box_b_base", base), ("box_b_lid", lid)):
        try:
            check_bed(name, solid)
        except ValueError as err:
            raise SystemExit(str(err)) from None
    print("built box B", flush=True)

    meshes: dict[str, Mesh] = {}
    for key, solid in (("box-b-base", base), ("box-b-lid", lid)):
        b = solid.bounding_box()
        meshes[key] = centered(tessellate(solid), b.center().X, b.center().Y, b.min.Z)
    qr_grams = qr_minutes = 0.0
    for lang in QR_LANGUAGES:
        plate_base, code = qr_plate_parts(lang)
        meshes[f"qr-{lang}-base"] = tessellate(plate_base)
        meshes[f"qr-{lang}-modules"] = tessellate(code)
        g, m = budget(qr_plate(lang), "qr_plate")
        qr_grams, qr_minutes = qr_grams + g, qr_minutes + m
    print("built qr plates", flush=True)

    for key, mesh in meshes.items():
        fp.write_stl(out / "stl" / f"{key}.stl", [mesh], title=key)
    plates = [
        ("box-b-base", [("box-b-base", [("body", "box-b-base", slot("box"))], (100.0, 100.0))]),
        ("box-b-lid", [("box-b-lid", [("body", "box-b-lid", slot("box"))], (100.0, 100.0))]),
        ("qr-plates", [(f"qr-{lang}", [("base", f"qr-{lang}-base", slot("white")),
                                       ("modules", f"qr-{lang}-modules", slot("black"))], (x, 100.0))
                       for lang, x in zip(QR_LANGUAGES, QR_X)]),
    ]
    fp.write_bambu_project(out / f"{PROJECT_NAME}.3mf", plates, meshes, list(FILAMENTS.values()),
                           title="Acequias Box B")

    layout = box_layout()
    w, d = layout.inner
    pads = [(x + w / 2, y + d / 2, qr_pad_size()) for x, y in qr_recess_centers(layout).values()]
    (out / "plan-top.svg").write_text(plan_top_svg(plan, pads), encoding="utf-8")
    from acequias.cad.box_b import BAG_MARGIN
    (out / "plan-side.svg").write_text(plan_side_svg(plan, DEFAULT_DEPTH_B, BAG_MARGIN), encoding="utf-8")

    cur_base, cur_lid = box_base(), box_lid()
    rows = [("base", *budget(base, "box_base"), *budget(cur_base, "box_base")),
            ("lid", *budget(lid, "box_lid"), *budget(cur_lid, "box_lid"))]
    sizes = {}
    for key, solid in (("box-b-base", base), ("box-b-lid", lid)):
        size = solid.bounding_box().size
        sizes[key] = (size.X, size.Y, size.Z)
    if abs(mesh_height(meshes["box-b-base"]) - sizes["box-b-base"][2]) > 1e-3:
        raise SystemExit("the base mesh's height differs from the base's")
    (out / "README.md").write_text(
        readme(plan, DEFAULT_DEPTH_B, DEFAULT_FLOOR, sizes, rows, (qr_grams, qr_minutes), out),
        encoding="utf-8")
    for part, bg, bm, cg, cm in rows:
        print(f"{part}: box B {bg:.1f} g {bm:.0f} min, current {cg:.1f} g {cm:.0f} min", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    fp.check_out(args.out, COMMAND)
    build(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
