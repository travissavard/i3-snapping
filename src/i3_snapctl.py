#!/usr/bin/env python3
"""Placement backend for i3 mouse and keyboard snapping."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_MARGIN_PX = 16
DEFAULT_DRY_RUN_RECT = "0,0,1920,1080"
MIN_WORK_AREA_PX = 100


class SnapError(RuntimeError):
    """Raised when snap geometry or i3 execution cannot be completed."""


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def inset(self, margin: int) -> "Rect":
        return Rect(
            self.x + margin,
            self.y + margin,
            self.width - (margin * 2),
            self.height - (margin * 2),
        )

    def contains_point(self, px: int, py: int) -> bool:
        return self.x <= px < self.right and self.y <= py < self.bottom

    @classmethod
    def parse(cls, value: str) -> "Rect":
        parts = value.replace(",", " ").split()
        if len(parts) != 4:
            raise argparse.ArgumentTypeError("rect must be x,y,width,height")
        try:
            x, y, width, height = (int(part) for part in parts)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("rect values must be integers") from exc
        if width <= 0 or height <= 0:
            raise argparse.ArgumentTypeError("rect width and height must be positive")
        return cls(x, y, width, height)


@dataclass(frozen=True)
class Point:
    x: int
    y: int

    @classmethod
    def parse(cls, value: str) -> "Point":
        parts = value.replace(",", " ").split()
        if len(parts) != 2:
            raise argparse.ArgumentTypeError("point must be x,y")
        try:
            x, y = (int(part) for part in parts)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("point values must be integers") from exc
        return cls(x, y)


GRID3_ZONES = {
    "top-left": (0, 0),
    "top": (1, 0),
    "top-center": (1, 0),
    "top-right": (2, 0),
    "left": (0, 1),
    "center-left": (0, 1),
    "center": (1, 1),
    "right": (2, 1),
    "center-right": (2, 1),
    "bottom-left": (0, 2),
    "bottom": (1, 2),
    "bottom-center": (1, 2),
    "bottom-right": (2, 2),
}

SNAP_ZONES = {
    "left",
    "right",
    "top",
    "bottom",
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
}

GRID4_ALIASES = {
    "top-left": "top-left",
    "top-right": "top-right",
    "bottom-left": "bottom-left",
    "bottom-right": "bottom-right",
    "quad-top-left": "top-left",
    "quadrant-top-left": "top-left",
    "quad-top-right": "top-right",
    "quadrant-top-right": "top-right",
    "quad-bottom-left": "bottom-left",
    "quadrant-bottom-left": "bottom-left",
    "quad-bottom-right": "bottom-right",
    "quadrant-bottom-right": "bottom-right",
    "side-top": "top",
    "half-top": "top",
    "side-bottom": "bottom",
    "half-bottom": "bottom",
    "side-left": "left",
    "half-left": "left",
    "side-right": "right",
    "half-right": "right",
}


def positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("value must be an integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be zero or greater")
    return parsed


def work_area(output: Rect, margin: int) -> Rect:
    if margin < 0:
        raise SnapError("margin must be zero or greater")
    area = output.inset(margin)
    if area.width <= MIN_WORK_AREA_PX or area.height <= MIN_WORK_AREA_PX:
        raise SnapError("output geometry is too small after margins")
    return area


def split_dimension(total: int, parts: int, index: int) -> tuple[int, int]:
    base = total // parts
    start = base * index
    if index == parts - 1:
        size = total - start
    else:
        size = base
    return start, size


def snap_geometry(zone: str, output: Rect, margin: int = DEFAULT_MARGIN_PX) -> Rect:
    zone = normalize_zone(zone)
    if zone not in SNAP_ZONES:
        raise SnapError(f"unsupported snap zone: {zone}")

    area = work_area(output, margin)
    half_w = area.width // 2
    half_h = area.height // 2

    if zone == "left":
        return Rect(area.x, area.y, half_w, area.height)
    if zone == "right":
        return Rect(area.x + half_w, area.y, area.width - half_w, area.height)
    if zone == "top":
        return Rect(area.x, area.y, area.width, half_h)
    if zone == "bottom":
        return Rect(area.x, area.y + half_h, area.width, area.height - half_h)
    if zone == "top-left":
        return Rect(area.x, area.y, half_w, half_h)
    if zone == "top-right":
        return Rect(area.x + half_w, area.y, area.width - half_w, half_h)
    if zone == "bottom-left":
        return Rect(area.x, area.y + half_h, half_w, area.height - half_h)
    if zone == "bottom-right":
        return Rect(
            area.x + half_w,
            area.y + half_h,
            area.width - half_w,
            area.height - half_h,
        )
    raise AssertionError(f"unhandled snap zone: {zone}")


def grid3_geometry(zone: str, output: Rect, margin: int = DEFAULT_MARGIN_PX) -> Rect:
    zone = normalize_zone(zone)
    if zone not in GRID3_ZONES:
        raise SnapError(f"unsupported grid3 zone: {zone}")

    col, row = GRID3_ZONES[zone]
    area = work_area(output, margin)
    offset_x, width = split_dimension(area.width, 3, col)
    offset_y, height = split_dimension(area.height, 3, row)
    return Rect(area.x + offset_x, area.y + offset_y, width, height)


def grid4_geometry(zone: str, output: Rect, margin: int = DEFAULT_MARGIN_PX) -> Rect:
    zone = normalize_zone(zone)
    if zone not in GRID4_ALIASES:
        raise SnapError(f"unsupported grid4 zone: {zone}")
    return snap_geometry(GRID4_ALIASES[zone], output, margin)


def normalize_zone(zone: str) -> str:
    return zone.strip().lower().replace("_", "-")


def split_mode_prefix(zone: str, mode: str) -> tuple[str, str]:
    normalized = normalize_zone(zone)
    if ":" in normalized:
        prefix, suffix = normalized.split(":", 1)
        if prefix in {"snap", "grid3", "grid4", "legacy"}:
            return prefix, suffix
    return mode, normalized


def geometry_for_zone(
    zone: str,
    output: Rect,
    margin: int = DEFAULT_MARGIN_PX,
    mode: str = "snap",
) -> Rect:
    mode, zone = split_mode_prefix(zone, mode)
    if mode == "snap":
        return snap_geometry(zone, output, margin)
    if mode == "grid3":
        return grid3_geometry(zone, output, margin)
    if mode == "grid4":
        return grid4_geometry(zone, output, margin)
    if mode == "legacy":
        if zone in GRID4_ALIASES and (
            zone.startswith(("quad-", "quadrant-", "side-", "half-"))
        ):
            return grid4_geometry(zone, output, margin)
        return grid3_geometry(zone, output, margin)
    raise SnapError(f"unsupported mode: {mode}")


def build_i3_command(rect: Rect) -> str:
    return (
        f"floating enable, resize set {rect.width} px {rect.height} px, "
        f"move position {rect.x} px {rect.y} px"
    )


def run_json(command: list[str]) -> object | None:
    try:
        result = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def focused_workspace_output() -> str | None:
    workspaces = run_json(["i3-msg", "-t", "get_workspaces"])
    if not isinstance(workspaces, list):
        return None
    for workspace in workspaces:
        if isinstance(workspace, dict) and workspace.get("focused"):
            output = workspace.get("output")
            if isinstance(output, str) and output:
                return output
    return None


def i3_outputs() -> list[tuple[str, Rect, bool]]:
    payload = run_json(["i3-msg", "-t", "get_outputs"])
    if not isinstance(payload, list):
        return []

    outputs: list[tuple[str, Rect, bool]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        rect_payload = item.get("rect")
        name = item.get("name")
        if not isinstance(name, str) or not isinstance(rect_payload, dict):
            continue
        try:
            rect = Rect(
                int(rect_payload["x"]),
                int(rect_payload["y"]),
                int(rect_payload["width"]),
                int(rect_payload["height"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        active = bool(item.get("active", True))
        outputs.append((name, rect, active))
    return outputs


def display_geometry_from_xdotool() -> Rect | None:
    if not shutil.which("xdotool"):
        return None
    try:
        result = subprocess.run(
            ["xdotool", "getdisplaygeometry"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    parts = result.stdout.split()
    if len(parts) != 2:
        return None
    try:
        width, height = (int(part) for part in parts)
    except ValueError:
        return None
    if width <= 0 or height <= 0:
        return None
    return Rect(0, 0, width, height)


def select_output_rect(point: Point | None = None) -> Rect | None:
    outputs = i3_outputs()
    if point is not None:
        for _name, rect, active in outputs:
            if active and rect.contains_point(point.x, point.y):
                return rect

    focused_output = focused_workspace_output()
    if focused_output:
        for name, rect, active in outputs:
            if active and name == focused_output:
                return rect

    for _name, rect, active in outputs:
        if active:
            return rect

    return display_geometry_from_xdotool()


def resolve_output_rect(
    explicit_rect: Rect | None,
    point: Point | None,
    dry_run: bool,
    allow_dry_run_default: bool,
) -> Rect:
    if explicit_rect is not None:
        return explicit_rect
    detected = select_output_rect(point)
    if detected is not None:
        return detected
    if dry_run and allow_dry_run_default:
        return Rect.parse(DEFAULT_DRY_RUN_RECT)
    raise SnapError("cannot determine output geometry")


def is_grid4_direct(zone: str, mode: str) -> bool:
    mode, normalized = split_mode_prefix(zone, mode)
    if mode == "grid4":
        return True
    return mode == "legacy" and normalized in GRID4_ALIASES and (
        normalized.startswith(("quad-", "quadrant-", "side-", "half-"))
    )


def record_grid4_direct_marker() -> None:
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    marker_dir = runtime_dir / "i3-grid4-cycle"
    marker_dir.mkdir(parents=True, exist_ok=True)
    (marker_dir / "direct-quad-ms").write_text(str(int(time.time() * 1000)), encoding="utf-8")


def apply_i3_command(command: str) -> None:
    try:
        result = subprocess.run(
            ["i3-msg", command],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        raise SnapError(f"failed to run i3-msg: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise SnapError(f"i3-msg failed: {detail}")


def json_payload(zone: str, mode: str, output: Rect, target: Rect, command: str) -> str:
    payload = {
        "zone": normalize_zone(zone),
        "mode": mode,
        "output": asdict(output),
        "target": asdict(target),
        "command": command,
    }
    return json.dumps(payload, sort_keys=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Move the focused i3 window into a snap, grid3, or grid4 region.",
    )
    parser.add_argument("zone", help="snap zone, grid zone, or prefixed mode:zone")
    parser.add_argument(
        "--mode",
        choices=("snap", "grid3", "grid4", "legacy"),
        default=os.environ.get("I3_SNAPPING_MODE", "snap"),
        help="zone interpretation mode (default: snap)",
    )
    parser.add_argument(
        "--margin",
        type=positive_int,
        default=positive_int(os.environ.get("I3_PLACE_MARGIN", str(DEFAULT_MARGIN_PX))),
        help="margin in pixels around the output work area",
    )
    parser.add_argument(
        "--output-rect",
        type=Rect.parse,
        help="explicit output geometry as x,y,width,height",
    )
    parser.add_argument(
        "--point",
        type=Point.parse,
        help="pointer coordinate as x,y for selecting the output under the pointer",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=os.environ.get("I3_PLACE_WINDOW_DRY_RUN") == "1",
        help="print the i3 command instead of running it",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print dry-run details as JSON",
    )
    parser.add_argument(
        "--no-dry-run-default-output",
        action="store_true",
        help="do not use a 1920x1080 default when dry-run geometry cannot be detected",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        output = resolve_output_rect(
            args.output_rect,
            args.point,
            args.dry_run,
            allow_dry_run_default=not args.no_dry_run_default_output,
        )
        target = geometry_for_zone(args.zone, output, args.margin, args.mode)
        command = build_i3_command(target)
    except (SnapError, argparse.ArgumentTypeError) as exc:
        print(f"i3-snapctl: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        if args.json:
            print(json_payload(args.zone, args.mode, output, target, command))
        else:
            print(command)
        return 0

    if is_grid4_direct(args.zone, args.mode):
        record_grid4_direct_marker()

    try:
        apply_i3_command(command)
    except SnapError as exc:
        print(f"i3-snapctl: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
