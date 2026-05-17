from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from i3_snapctl import Rect, build_i3_command, geometry_for_zone


def test_side_half_geometry_uses_margin() -> None:
    output = Rect(0, 0, 1920, 1080)
    assert geometry_for_zone("left", output, 16, "snap") == Rect(16, 16, 944, 1048)
    assert geometry_for_zone("right", output, 16, "snap") == Rect(960, 16, 944, 1048)
    assert geometry_for_zone("top", output, 16, "snap") == Rect(16, 16, 1888, 524)
    assert geometry_for_zone("bottom", output, 16, "snap") == Rect(16, 540, 1888, 524)


def test_corner_quadrant_geometry() -> None:
    output = Rect(0, 0, 1920, 1080)
    assert geometry_for_zone("top-left", output, 16, "snap") == Rect(16, 16, 944, 524)
    assert geometry_for_zone("bottom-right", output, 16, "snap") == Rect(960, 540, 944, 524)


def test_grid3_geometry_matches_legacy_cells() -> None:
    output = Rect(0, 0, 1920, 1080)
    assert geometry_for_zone("top-left", output, 16, "grid3") == Rect(16, 16, 629, 349)
    assert geometry_for_zone("center", output, 16, "grid3") == Rect(645, 365, 629, 349)
    assert geometry_for_zone("bottom-right", output, 16, "grid3") == Rect(1274, 714, 630, 350)


def test_grid4_aliases_match_half_and_quadrant_helpers() -> None:
    output = Rect(0, 0, 1920, 1080)
    assert geometry_for_zone("quad-top-left", output, 16, "legacy") == Rect(16, 16, 944, 524)
    assert geometry_for_zone("side-left", output, 16, "legacy") == Rect(16, 16, 944, 1048)
    assert geometry_for_zone("half-bottom", output, 16, "grid4") == Rect(16, 540, 1888, 524)


def test_non_zero_output_offsets_are_preserved() -> None:
    output = Rect(1920, 0, 1280, 1024)
    assert geometry_for_zone("top-right", output, 10, "snap") == Rect(2560, 10, 630, 502)


def test_i3_command_format() -> None:
    assert (
        build_i3_command(Rect(16, 16, 944, 1048))
        == "floating enable, resize set 944 px 1048 px, move position 16 px 16 px"
    )
