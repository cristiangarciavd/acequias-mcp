"""Score track (#270): the segments cover -20 to 60, fit the bed and both boxes."""

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

from acequias.cad import score_track_dims as d

CAD = all(importlib.util.find_spec(name) for name in ("build123d", "trimesh"))
cad = pytest.mark.skipif(
    not CAD, reason="needs the optional 'cad' extra (build123d, trimesh): uv sync --extra cad"
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
stp = importlib.import_module("score_track_plates")


def test_segments_cover_the_track_exactly():
    scores = [s for i in range(d.SEGMENT_COUNT) for s in d.segment_scores(i)]
    assert scores == list(range(-20, 61))
    assert len(d.LETTERS) >= d.SEGMENT_COUNT


def test_a_segment_fits_the_bed_and_holes_keep_their_walls():
    assert d.SEGMENT_LENGTH <= 200 and d.SEGMENT_WIDTH <= 200
    assert d.EDGE_WALL >= 0.8
    assert d.SPACE_PITCH - d.HOLE_DIAMETER >= 0.8
    assert d.MARKER_CAP_DIAMETER < d.SPACE_PITCH


def test_deck_layout_fits_the_roulette_and_both_boxes():
    checks = d.deck_checks()
    assert checks["rim_gap"] >= 1.0
    assert checks["under_pointer"] >= 0
    assert all(room >= 1.0 for room in d.box_headroom().values())
    rects = d.deck_layout()
    for i, (a, la) in enumerate(rects):
        assert a[2] <= -d.POINTER_WIDTH / 2
        for b, lb in rects[i + 1:]:
            if la == lb:
                assert a[3] <= b[1] or b[3] <= a[1]


def test_box_constants_match_the_boxes():
    from acequias.cad.box_b import DEFAULT_DEPTH_B
    from acequias.cad.box_dims import DEFAULT_DEPTH
    from acequias.cad.roulette_dims import BASE_FLOOR, POCKET_DEPTH

    assert d.BOX_B_INSIDE == DEFAULT_DEPTH_B
    assert d.CURRENT_INSIDE == DEFAULT_DEPTH
    assert d.ROULETTE_DECK == BASE_FLOOR + POCKET_DEPTH


@pytest.mark.parametrize("name", [".hidden", "README.md"])
def test_non_empty_out_is_refused_and_untouched(name, tmp_path):
    (tmp_path / name).write_bytes(b"owner edit")
    with pytest.raises(SystemExit):
        stp.main(["--out", str(tmp_path)])
    assert [p.name for p in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"owner edit"


@cad
def test_segment_and_marker_are_single_solids_of_the_stated_size():
    from acequias.cad.score_track import score_marker, score_track_segment

    for i in (0, d.SEGMENT_COUNT - 1):
        b = score_track_segment(i).bounding_box()
        assert b.size.X == pytest.approx(d.SEGMENT_LENGTH, abs=1e-3)
        assert b.size.Y == pytest.approx(d.SEGMENT_WIDTH, abs=1e-3)
        assert b.size.Z == pytest.approx(d.SEGMENT_THICKNESS, abs=1e-3)
    assert score_marker().bounding_box().size.X == pytest.approx(d.MARKER_CAP_DIAMETER, abs=1e-3)
    with pytest.raises(ValueError):
        score_track_segment(d.SEGMENT_COUNT)


def test_markers_stack_in_one_space():
    from acequias.cad.channel import HOLE_DEPTH, PEG_GAP

    assert d.MARKER_CAP_HEIGHT >= HOLE_DEPTH + 0.8  # floor over the cap's hole
    assert d.STACK_HEIGHT == d.PLAYERS * d.MARKER_CAP_HEIGHT == 15.0


@cad
def test_marker_cap_takes_another_markers_peg():
    from acequias.cad.score_track import score_marker

    m = score_marker()
    b = m.bounding_box()
    assert b.size.X == pytest.approx(d.MARKER_CAP_DIAMETER, abs=1e-3)
    # the hole (track-size) is cut in the underside, so the peg (3.6 mm) of another marker fits
    assert m.volume < 97.58 - 25  # hole volume pi * 2.15^2 * 2 = 29 mm3 removed
