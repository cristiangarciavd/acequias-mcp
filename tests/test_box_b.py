"""Box B (#267): an open base sized by a packing plan, and the lid without QR frames."""

import importlib
import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

CAD = all(importlib.util.find_spec(name) for name in ("build123d", "trimesh"))
cad = pytest.mark.skipif(
    not CAD, reason="needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
bb = importlib.import_module("box_b_plates")


# --- never overwrite (#263): no CAD needed, the check runs before any build ---


@pytest.mark.parametrize("name", ["acequias-box-b.3mf", ".hidden", "README.md"])
def test_non_empty_out_is_refused_and_untouched(name, tmp_path):
    (tmp_path / name).write_bytes(b"owner edit")
    before = (tmp_path / name).stat().st_mtime_ns
    with pytest.raises(SystemExit) as err:
        bb.main(["--out", str(tmp_path)])
    assert str(tmp_path) in str(err.value) and "--out" in str(err.value)
    assert [p.name for p in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"owner edit"
    assert (tmp_path / name).stat().st_mtime_ns == before


def test_out_that_is_a_file_is_refused(tmp_path):
    target = tmp_path / "file.txt"
    target.write_text("x")
    with pytest.raises(SystemExit) as err:
        bb.main(["--out", str(target)])
    assert "is a file" in str(err.value)


def test_default_out_is_box_b():
    assert bb.OUT_DIR.parts[-2:] == ("output", "box-b")


# --- CAD ---------------------------------------------------------------------------


@pytest.fixture(autouse=True, scope="module")
def _cached_builds():
    # The parts and the plan the tests build are built once, also when the
    # script builds them again (#288).
    from build_cache import cached_builds_if

    with cached_builds_if(CAD, lambda: [
        ("acequias.cad.box_b", "box_b_base"), ("acequias.cad.box_b", "box_b_lid"),
        ("acequias.cad.box_b", "packing_plan"), ("acequias.cad.box", "box_base"),
        ("acequias.cad.box", "box_lid"), ("acequias.cad.qr_plate", "qr_plate_parts"),
    ]):
        yield


@pytest.fixture(scope="module")
def b():
    if not CAD:
        pytest.skip("cad extra")
    return importlib.import_module("acequias.cad.box_b")


@pytest.fixture(scope="module")
def parts(b):
    from acequias.cad.box import box_base, box_lid

    return {"base": b.box_b_base(), "lid": b.box_b_lid(), "cur_base": box_base(), "cur_lid": box_lid()}


@pytest.fixture(scope="module")
def plan(b):
    return b.packing_plan()


@cad
def test_bag_margin_is_3_to_5_mm(b):
    assert 3.0 <= b.BAG_MARGIN <= 8.0


@cad
def test_same_x_y_as_the_current_box_only_the_base_height_differs(b, parts):
    from acequias.cad.box_dims import DEFAULT_FLOOR

    size = {k: s.bounding_box().size for k, s in parts.items()}
    assert (size["base"].X, size["base"].Y) == pytest.approx((173.9, 181.8), abs=1e-6)
    assert (size["lid"].X, size["lid"].Y) == pytest.approx((176.7, 184.6), abs=1e-6)
    for new, cur in (("base", "cur_base"), ("lid", "cur_lid")):
        assert (size[new].X, size[new].Y) == pytest.approx((size[cur].X, size[cur].Y), abs=1e-6)
    assert size["lid"].Z == pytest.approx(size["cur_lid"].Z)
    assert size["base"].Z == pytest.approx(DEFAULT_FLOOR + b.DEFAULT_DEPTH_B)
    assert size["base"].Z < size["cur_base"].Z


@cad
def test_lid_is_the_current_lid_without_the_qr_frames(b, parts):
    from acequias.cad.box import _qr_frames
    from acequias.cad.box_dims import QR_SPOT_RIM, box_layout

    frames = _qr_frames(box_layout()).area * QR_SPOT_RIM
    assert parts["cur_lid"].volume - parts["lid"].volume == pytest.approx(frames, rel=1e-3)
    # printed top down: the engraved top on the bed, the skirt up
    lid = parts["lid"]
    assert lid.bounding_box().min.Z == pytest.approx(0.0)


def _common(a, b) -> float:
    """Volume of what ``a`` and ``b`` share."""
    shared = a.intersect(b)
    if shared is None:
        return 0.0
    return sum(s.volume for s in shared) if isinstance(shared, list) else shared.volume


def _section(solid, z: float, t: float = 0.1) -> float:
    """Area of ``solid`` cut by a slab ``t`` thick at height ``z``."""
    from build123d import Pos, Solid

    box = solid.bounding_box()
    slab = Pos(box.min.X - 1, box.min.Y - 1, z) * Solid.make_box(box.size.X + 2, box.size.Y + 2, t)
    return _common(solid, slab) / t


@cad
def test_base_has_no_walls_compartments_or_seats_inside(b, parts):
    from acequias.cad.box_dims import DEFAULT_FLOOR, box_layout

    layout = box_layout()
    ring = layout.size[0] * layout.size[1] - layout.inner[0] * layout.inner[1]
    base = parts["base"]
    pads = 2 * (b.qr_pad_size() ** 2 - b.qr_recess_size() ** 2)
    assert _section(base, DEFAULT_FLOOR + 0.1) == pytest.approx(ring + pads, rel=1e-4)
    for z in (DEFAULT_FLOOR + b.QR_PAD_RISE + 0.1, DEFAULT_FLOOR + b.DEFAULT_DEPTH_B / 2,
              DEFAULT_FLOOR + b.DEFAULT_DEPTH_B - 0.2):
        assert _section(base, z) == pytest.approx(ring, rel=1e-4)


@cad
def test_qr_recesses_fit_their_plates_flush_and_facing_up(b, parts):
    from build123d import Pos, Solid

    from acequias.cad.box_dims import DEFAULT_FLOOR, MIN_WALL, box_layout
    from acequias.cad.qr_plate import QR_LANGUAGES, qr_plate_parts

    centers = b.qr_recess_centers(box_layout())
    assert set(centers) == set(QR_LANGUAGES)
    pad_top = DEFAULT_FLOOR + b.QR_PAD_RISE
    bottom = pad_top - b.QR_RECESS_DEPTH
    assert bottom >= MIN_WALL - 1e-9
    for lang, (cx, cy) in centers.items():
        plate_base, code = qr_plate_parts(lang)
        size = plate_base.fuse(code).bounding_box().size
        assert size.X <= b.qr_recess_size() and size.Y <= b.qr_recess_size()
        assert size.Z <= b.QR_RECESS_DEPTH + 1e-9  # top flush with (or below) the pad's top
        assert bottom + size.Z <= pad_top + 1e-9
        placed = Pos(cx, cy, bottom) * plate_base.fuse(code)
        assert _common(parts["base"], placed) == pytest.approx(0.0, abs=1e-3)
        # the recess is empty: nothing of the base inside it
        recess = Pos(cx - b.qr_recess_size() / 2, cy - b.qr_recess_size() / 2, bottom) * \
            __import__("build123d").Solid.make_box(b.qr_recess_size(), b.qr_recess_size(), b.QR_RECESS_DEPTH)
        assert _common(parts["base"], recess) == pytest.approx(0.0, abs=1e-3)


@cad
def test_packing_plan_fits_and_sets_the_height(b, plan):
    bad = [r for r in plan.rows if not r.fits]
    assert not bad, bad
    assert plan.height + b.BAG_MARGIN <= b.DEFAULT_DEPTH_B + 1e-9
    assert b.plan_depth(plan) == b.DEFAULT_DEPTH_B  # the smallest height (to 0.1 mm) of the plan


@cad
def test_packing_plan_holds_the_whole_set(plan):
    from acequias.cad.box_dims import PLAYERS

    names = {i.name for i in plan.items}
    assert {"canals", "river A", "river B", "die", "clusters", "debt + floodgates"} <= names
    assert {f"player {k}" for k in range(1, PLAYERS + 1)} <= names
    assert plan.item("canals").holds.startswith("64 ")


@cad
def test_roulette_measured_and_inside(plan):
    rx, ry, r, under, top = plan.roulette
    assert 2 * r == pytest.approx(160.0) and top - under == pytest.approx(13.9)
    assert plan.height == pytest.approx(top)


@cad
def test_qr_pads_lie_under_river_a(b, plan):
    from acequias.cad.box_dims import box_layout

    layout = box_layout()
    w, d = layout.inner
    x0, y0, x1, y1 = plan.item("river A").rect
    half = b.qr_pad_size() / 2
    for cx, cy in b.qr_recess_centers(layout).values():
        x, y = cx + w / 2, cy + d / 2
        assert x0 <= x - half and x + half <= x1 and y0 <= y - half and y + half <= y1
    assert plan.item("river A").z0 == pytest.approx(b.QR_PAD_RISE)


@cad
def test_lid_skirt_fits_over_the_lower_base(b, parts):
    from acequias.cad.box_dims import DEFAULT_SKIRT

    assert DEFAULT_SKIRT < parts["base"].bounding_box().size.Z


@cad
def test_check_bed_names_the_part(b, parts):
    b.check_bed("box_b_base", parts["base"])
    with pytest.raises(ValueError, match="box_b_lid"):
        b.check_bed("box_b_lid", parts["lid"], limit=150.0)


@cad
def test_script_fails_naming_the_part_over_the_plate(b, tmp_path, monkeypatch):
    real = b.check_bed
    monkeypatch.setattr(b, "check_bed", lambda name, solid: real(name, solid, limit=170.0))
    with pytest.raises(SystemExit, match="box_b_base"):
        bb.main(["--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


@cad
def test_script_writes_box_b(b, tmp_path):
    from acequias.cad.box_dims import DEFAULT_FLOOR

    out = tmp_path / "box-b"
    assert bb.main(["--out", str(out)]) == 0
    names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {"README.md", "acequias-box-b.3mf", "plan-top.svg", "plan-side.svg",
            "stl/box-b-base.stl", "stl/box-b-lid.stl"} <= names
    assert {f"stl/qr-{lang}-{part}.stl" for lang in ("reglas", "rules")
            for part in ("base", "modules")} <= names
    text = (out / "README.md").read_text(encoding="utf-8")
    assert f"**Chosen height: {b.DEFAULT_DEPTH_B:g} mm**" in text
    assert text.count("Chosen height") == 1
    assert f"**{b.BAG_MARGIN:g} mm**" in text
    with zipfile.ZipFile(out / "acequias-box-b.3mf") as z:
        settings = z.read("Metadata/model_settings.config").decode()
        model = z.read(next(n for n in z.namelist() if n.startswith("3D/Objects/"))).decode()
    for plate in ("box-b-base", "box-b-lid", "qr-plates"):
        assert f'value="{plate}"' in settings
    # the first mesh (sorted keys) is the base: its height is the chosen one
    first = model.split("</object>")[0]
    zs = [float(v.split('z="')[1].split('"')[0]) for v in first.split("<vertex ")[1:]]
    assert max(zs) - min(zs) == pytest.approx(DEFAULT_FLOOR + b.DEFAULT_DEPTH_B, abs=1e-3)
    with pytest.raises(SystemExit):
        bb.main(["--out", str(out)])
