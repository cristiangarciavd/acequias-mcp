"""Board picture (#39): the SVG of a Rules v3.1 board."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
import dataclasses
from pathlib import Path

import pytest

from acequias import render
from acequias.flow import wet_canals
from acequias.hex import Direction, Hex
from acequias.model import (
    Board, BodegaBuilding, Floodgate, Mode, PieceKind, PlacedCanal, PlantedVineyard, Varietal,
)
from acequias.render import board_svg
from acequias.sim import SimRules, play_one

NS = "{http://www.w3.org/2000/svg}"
GOLDEN = Path(__file__).parent / "data" / "board_shipped.svg"


@pytest.fixture(scope="module")
def record():
    return play_one(SimRules(Mode.NORMAL, 4, ("score_aware", "greedy", "random", "saboteur")), 7)


def _board(record, **items) -> Board:
    return dataclasses.replace(record.start.board, **items)


def _root(svg: str) -> ET.Element:
    return ET.fromstring(svg)


def test_empty_board_renders_with_one_polygon_per_river_hex(record):
    empty = _board(record)
    root = _root(board_svg(empty))
    assert len(root.findall(f".//{NS}polygon")) == len(empty.strip.river)
    assert "Mountain" in board_svg(empty) and "Open table" in board_svg(empty)


def test_finished_game_parses_and_has_all_items(record):
    board = record.final.board
    root = _root(board_svg(board))
    assert len(root.findall(f".//{NS}polygon")) == len(board.strip.river)
    assert len(root.findall(f".//*[@class='vineyard']")) == len(board.planted)
    assert len(root.findall(f".//*[@class='bodega']")) == len(board.bodegas)
    assert len(root.findall(f".//*[@class='floodgate']")) == len(board.floodgates)
    canals = root.findall(".//*[@class='canal wet']") + root.findall(".//*[@class='canal dry']")
    assert len(canals) == len(board.canals)
    assert len(root.findall(".//*[@class='canal wet']")) == len(wet_canals(board))


def test_same_state_same_svg(record):
    assert board_svg(record.final.board) == board_svg(record.final.board)


def test_owner_color_is_the_same_in_every_picture(record):
    assert render._player_color("p2") == render._player_color("p2") != render._player_color("p3")


def test_golden_svg(record):
    svg = board_svg(record.final.board)
    if os.environ.get("RECORD_GOLDEN"):
        GOLDEN.write_text(svg, encoding="utf-8", newline="\n")
    assert svg == GOLDEN.read_text(encoding="utf-8")


def test_unknown_varietal_color_names_the_item(monkeypatch, record):
    vertex = Hex(1, 0).vertex(0)
    board = _board(record, planted=(PlantedVineyard(vertex, "p1", Varietal.MALBEC),))
    monkeypatch.delitem(render.VARIETAL_COLORS, Varietal.MALBEC)
    with pytest.raises(ValueError, match="Malbec"):
        board_svg(board)


def test_canal_off_the_table_and_no_strip_raise(record):
    strip = record.start.board.strip
    with pytest.raises(ValueError, match="canal"):
        board_svg(_board(record, canals=(PlacedCanal(strip.river[0], PieceKind.STRAIGHT, 0, "p1"),)))
    with pytest.raises(ValueError, match="strip"):
        board_svg(Board())


def test_floodgate_and_bodega_are_drawn(record):
    strip = record.start.board.strip
    h = Hex(strip.river[0].q + 1, 0)
    board = _board(
        record,
        canals=(PlacedCanal(h, PieceKind.STRAIGHT, 0, "p1"),),
        floodgates=(Floodgate(h, Direction.E),),
        bodegas=(BodegaBuilding(h.vertex(2), "p1"),),
    )
    root = _root(board_svg(board))
    assert len(root.findall(".//*[@class='floodgate']")) == 1
    assert len(root.findall(".//*[@class='bodega']")) == 1
