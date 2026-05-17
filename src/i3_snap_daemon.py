#!/usr/bin/env python3
"""Mouse-release snap daemon for i3 on X11."""

from __future__ import annotations

import argparse
import ctypes
import logging
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback only
    tomllib = None  # type: ignore[assignment]

from i3_snapctl import Point, Rect, SnapError, geometry_for_zone, resolve_output_rect


DEFAULT_CONFIG_PATH = "~/.config/i3-snapping/config.toml"
DEFAULT_CONFIG = {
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

MODIFIER_MASKS = {
    "Shift": 1 << 0,
    "Lock": 1 << 1,
    "Control": 1 << 2,
    "Mod1": 1 << 3,
    "Mod2": 1 << 4,
    "Mod3": 1 << 5,
    "Mod4": 1 << 6,
    "Mod5": 1 << 7,
}
BUTTON_MASKS = {
    1: 1 << 8,
    2: 1 << 9,
    3: 1 << 10,
    4: 1 << 11,
    5: 1 << 12,
}


@dataclass(frozen=True)
class PointerState:
    point: Point
    mask: int


def load_config(path: str | None) -> dict[str, object]:
    config = dict(DEFAULT_CONFIG)
    if not path:
        return config
    expanded = Path(path).expanduser()
    if not expanded.exists():
        return config
    if tomllib is None:
        raise SnapError("TOML config requires Python 3.11 or newer")
    with expanded.open("rb") as handle:
        loaded = tomllib.load(handle)
    if not isinstance(loaded, dict):
        raise SnapError("config root must be a TOML table")
    for key in DEFAULT_CONFIG:
        if key in loaded:
            config[key] = loaded[key]
    return validate_config(config)


def validate_config(config: dict[str, object]) -> dict[str, object]:
    int_keys = [
        "margin_px",
        "edge_threshold_px",
        "corner_threshold_px",
        "poll_interval_ms",
        "preview_border_px",
        "button",
    ]
    for key in int_keys:
        value = config[key]
        if not isinstance(value, int) or value < 0:
            raise SnapError(f"{key} must be a non-negative integer")
    if int(config["button"]) not in BUTTON_MASKS:
        raise SnapError("button must be one of 1, 2, 3, 4, or 5")
    opacity = config["preview_opacity"]
    if not isinstance(opacity, (float, int)) or not 0 <= float(opacity) <= 1:
        raise SnapError("preview_opacity must be between 0 and 1")
    for key in ["require_modifier", "snap_on_release"]:
        if not isinstance(config[key], bool):
            raise SnapError(f"{key} must be true or false")
    if config["modifier"] not in MODIFIER_MASKS:
        raise SnapError(f"modifier must be one of: {', '.join(MODIFIER_MASKS)}")
    if not isinstance(config["preview_color"], str):
        raise SnapError("preview_color must be a string")
    return config


def compute_snap_zone(
    point: Point,
    output: Rect,
    edge_threshold_px: int,
    corner_threshold_px: int,
) -> str | None:
    if not output.contains_point(point.x, point.y):
        return None

    left_dist = point.x - output.x
    right_dist = output.right - point.x - 1
    top_dist = point.y - output.y
    bottom_dist = output.bottom - point.y - 1

    near_left_corner = left_dist <= corner_threshold_px
    near_right_corner = right_dist <= corner_threshold_px
    near_top_corner = top_dist <= corner_threshold_px
    near_bottom_corner = bottom_dist <= corner_threshold_px

    if near_left_corner and near_top_corner:
        return "top-left"
    if near_right_corner and near_top_corner:
        return "top-right"
    if near_left_corner and near_bottom_corner:
        return "bottom-left"
    if near_right_corner and near_bottom_corner:
        return "bottom-right"

    near_left_edge = left_dist <= edge_threshold_px
    near_right_edge = right_dist <= edge_threshold_px
    near_top_edge = top_dist <= edge_threshold_px
    near_bottom_edge = bottom_dist <= edge_threshold_px

    if near_left_edge:
        return "left"
    if near_right_edge:
        return "right"
    if near_top_edge:
        return "top"
    if near_bottom_edge:
        return "bottom"
    return None


class X11Pointer:
    def __init__(self) -> None:
        self.x11 = ctypes.cdll.LoadLibrary("libX11.so.6")
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        self.x11.XDefaultRootWindow.restype = ctypes.c_ulong
        self.x11.XQueryPointer.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint),
        ]
        self.x11.XQueryPointer.restype = ctypes.c_int
        self.display = self.x11.XOpenDisplay(None)
        if not self.display:
            raise SnapError("cannot open X display")
        self.root = self.x11.XDefaultRootWindow(self.display)

    def poll(self) -> PointerState:
        root_return = ctypes.c_ulong()
        child_return = ctypes.c_ulong()
        root_x = ctypes.c_int()
        root_y = ctypes.c_int()
        win_x = ctypes.c_int()
        win_y = ctypes.c_int()
        mask = ctypes.c_uint()
        ok = self.x11.XQueryPointer(
            self.display,
            self.root,
            ctypes.byref(root_return),
            ctypes.byref(child_return),
            ctypes.byref(root_x),
            ctypes.byref(root_y),
            ctypes.byref(win_x),
            ctypes.byref(win_y),
            ctypes.byref(mask),
        )
        if not ok:
            raise SnapError("XQueryPointer failed")
        return PointerState(Point(root_x.value, root_y.value), int(mask.value))


class PreviewOverlay:
    def __init__(self, color: str, opacity: float, border_px: int, enabled: bool = True) -> None:
        self.enabled = enabled
        self.color = color
        self.opacity = opacity
        self.border_px = border_px
        self.root = None
        self.window = None
        self.canvas = None
        self.current: Rect | None = None
        if enabled:
            self._init_tk()

    def _init_tk(self) -> None:
        try:
            import tkinter as tk
        except Exception as exc:  # pragma: no cover - environment dependent
            logging.warning("preview disabled: cannot import tkinter: %s", exc)
            self.enabled = False
            return
        try:
            self.root = tk.Tk()
            self.root.withdraw()
            self.window = tk.Toplevel(self.root)
            self.window.withdraw()
            self.window.overrideredirect(True)
            self.window.attributes("-topmost", True)
            self.window.attributes("-alpha", self.opacity)
            self.canvas = tk.Canvas(
                self.window,
                highlightthickness=0,
                bd=0,
                bg=self.color,
            )
            self.canvas.pack(fill="both", expand=True)
        except Exception as exc:  # pragma: no cover - environment dependent
            logging.warning("preview disabled: cannot create overlay: %s", exc)
            self.enabled = False

    def show(self, rect: Rect) -> None:
        if not self.enabled or self.window is None or self.canvas is None:
            return
        if self.current != rect:
            self.window.geometry(f"{rect.width}x{rect.height}+{rect.x}+{rect.y}")
            self.canvas.configure(width=rect.width, height=rect.height)
            self.canvas.delete("all")
            inset = max(0, self.border_px // 2)
            self.canvas.create_rectangle(
                inset,
                inset,
                max(inset, rect.width - inset),
                max(inset, rect.height - inset),
                outline=self.color,
                width=self.border_px,
                fill=self.color,
            )
            self.current = rect
        self.window.deiconify()
        self.window.lift()
        self.tick()

    def hide(self) -> None:
        if self.window is not None:
            self.window.withdraw()
        self.current = None
        self.tick()

    def tick(self) -> None:
        if not self.enabled or self.root is None:
            return
        try:
            self.root.update_idletasks()
            self.root.update()
        except Exception as exc:  # pragma: no cover - environment dependent
            logging.warning("preview disabled after Tk update failure: %s", exc)
            self.enabled = False

    def close(self) -> None:
        if self.window is not None:
            self.window.destroy()
        if self.root is not None:
            self.root.destroy()


def modifier_required_and_missing(mask: int, config: dict[str, object]) -> bool:
    if not bool(config["require_modifier"]):
        return False
    modifier = str(config["modifier"])
    return not bool(mask & MODIFIER_MASKS[modifier])


def button_is_pressed(mask: int, config: dict[str, object]) -> bool:
    return bool(mask & BUTTON_MASKS[int(config["button"])])


def snap_command(
    zone: str,
    point: Point,
    config: dict[str, object],
    dry_run: bool,
) -> list[str]:
    script = Path(__file__).with_name("i3_snapctl.py")
    command = [
        sys.executable,
        str(script),
        "--mode",
        "snap",
        "--margin",
        str(config["margin_px"]),
        "--point",
        f"{point.x},{point.y}",
    ]
    if dry_run:
        command.append("--dry-run")
    command.append(zone)
    return command


def apply_snap(zone: str, point: Point, config: dict[str, object], dry_run: bool) -> None:
    command = snap_command(zone, point, config, dry_run)
    result = subprocess.run(
        command,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if dry_run and result.stdout.strip():
        logging.info("dry-run snap command: %s", result.stdout.strip())
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise SnapError(f"snap command failed: {detail}")


def zone_and_target_for_point(
    point: Point,
    config: dict[str, object],
    output_rect: Rect | None = None,
    dry_run: bool = False,
) -> tuple[str | None, Rect | None, Rect | None]:
    output = resolve_output_rect(
        output_rect,
        point,
        dry_run=dry_run,
        allow_dry_run_default=True,
    )
    zone = compute_snap_zone(
        point,
        output,
        int(config["edge_threshold_px"]),
        int(config["corner_threshold_px"]),
    )
    if zone is None:
        return None, None, output
    target = geometry_for_zone(zone, output, int(config["margin_px"]), "snap")
    return zone, target, output


def run_loop(config: dict[str, object], dry_run: bool, no_preview: bool) -> int:
    pointer = X11Pointer()
    preview = PreviewOverlay(
        str(config["preview_color"]),
        float(config["preview_opacity"]),
        int(config["preview_border_px"]),
        enabled=not no_preview,
    )
    interval = max(1, int(config["poll_interval_ms"])) / 1000
    was_pressed = False
    last_zone: str | None = None
    last_point: Point | None = None

    logging.info("i3-snap-daemon started")
    try:
        while True:
            state = pointer.poll()
            pressed = button_is_pressed(state.mask, config)

            if pressed:
                if modifier_required_and_missing(state.mask, config):
                    preview.hide()
                    last_zone = None
                    last_point = None
                else:
                    zone, target, _output = zone_and_target_for_point(
                        state.point,
                        config,
                        dry_run=dry_run,
                    )
                    if zone is not None and target is not None:
                        preview.show(target)
                        last_zone = zone
                        last_point = state.point
                    else:
                        preview.hide()
                        last_zone = None
                        last_point = None
            elif was_pressed:
                preview.hide()
                if bool(config["snap_on_release"]) and last_zone and last_point:
                    logging.info("applying snap zone %s at %s,%s", last_zone, last_point.x, last_point.y)
                    apply_snap(last_zone, last_point, config, dry_run)
                last_zone = None
                last_point = None
            else:
                preview.tick()

            was_pressed = pressed
            time.sleep(interval)
    except KeyboardInterrupt:
        logging.info("i3-snap-daemon interrupted")
        return 0
    finally:
        preview.hide()
        preview.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mouse-release snap daemon for i3/X11.")
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_PATH,
        help=f"config file path (default: {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="log snap commands instead of applying them",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="disable Tk preview overlay",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
    )
    parser.add_argument(
        "--print-config",
        action="store_true",
        help="print effective config and exit",
    )
    parser.add_argument(
        "--test-zone",
        type=Point.parse,
        help="compute one snap zone for x,y and exit",
    )
    parser.add_argument(
        "--output-rect",
        type=Rect.parse,
        help="test output geometry as x,y,width,height",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s: %(message)s")

    try:
        config = load_config(args.config)
        if args.print_config:
            for key in sorted(config):
                print(f"{key}={config[key]}")
            return 0
        if args.test_zone is not None:
            zone, target, output = zone_and_target_for_point(
                args.test_zone,
                config,
                output_rect=args.output_rect,
                dry_run=True,
            )
            if zone is None:
                print("zone=none")
                return 0
            print(
                f"zone={zone} output={output.x},{output.y},{output.width},{output.height} "
                f"target={target.x},{target.y},{target.width},{target.height}"
            )
            if args.dry_run:
                apply_snap(zone, args.test_zone, config, dry_run=True)
            return 0
        return run_loop(config, dry_run=args.dry_run, no_preview=args.no_preview)
    except SnapError as exc:
        print(f"i3-snap-daemon: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
