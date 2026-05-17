from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from i3_snap_daemon import compute_snap_zone, validate_config
from i3_snapctl import Point, Rect


def test_corner_priority_over_edges() -> None:
    output = Rect(100, 50, 800, 600)
    assert compute_snap_zone(Point(120, 70), output, 64, 96) == "top-left"
    assert compute_snap_zone(Point(880, 70), output, 64, 96) == "top-right"
    assert compute_snap_zone(Point(120, 630), output, 64, 96) == "bottom-left"
    assert compute_snap_zone(Point(880, 630), output, 64, 96) == "bottom-right"


def test_side_zones_and_center_no_target() -> None:
    output = Rect(100, 50, 800, 600)
    assert compute_snap_zone(Point(110, 250), output, 64, 96) == "left"
    assert compute_snap_zone(Point(890, 250), output, 64, 96) == "right"
    assert compute_snap_zone(Point(500, 60), output, 64, 96) == "top"
    assert compute_snap_zone(Point(500, 640), output, 64, 96) == "bottom"
    assert compute_snap_zone(Point(500, 350), output, 64, 96) is None


def test_outside_output_no_target() -> None:
    output = Rect(100, 50, 800, 600)
    assert compute_snap_zone(Point(99, 60), output, 64, 96) is None
    assert compute_snap_zone(Point(1000, 60), output, 64, 96) is None


def test_config_validation_accepts_defaults_shape() -> None:
    config = {
        "margin_px": 16,
        "edge_threshold_px": 64,
        "corner_threshold_px": 96,
        "poll_interval_ms": 16,
        "require_modifier": True,
        "modifier": "Mod1",
        "preview_opacity": 0.25,
        "preview_border_px": 3,
        "preview_color": "#00a6ff",
        "snap_on_release": True,
        "button": 1,
    }
    assert validate_config(config)["modifier"] == "Mod1"
