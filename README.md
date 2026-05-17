# i3 Snapping

`i3-snapping` adds mouse edge snapping and visual snap previews to i3 while
leaving i3's normal tiling behavior intact. It is a small user-level helper:
drag a window toward a monitor edge or corner, see the target region, and
release to move the focused window into that region.

The project also includes `i3-snapctl`, a command-line placement backend for
keyboard bindings and tests.

## Features

- Edge snapping: left, right, top, and bottom halves.
- Corner snapping: top-left, top-right, bottom-left, and bottom-right quadrants.
- Legacy/grid placement modes for 3x3 cells and 2x2 grid helpers.
- Dry-run output for testing generated `i3-msg` commands.
- Configurable margins, thresholds, modifier key, polling interval, and preview
  style.
- User-level install and uninstall scripts.
- Optional user systemd service and guarded i3 config block.

## Requirements

- i3 on X11.
- Python 3.11 or newer.
- `i3-msg`.
- `xdotool` is recommended as a fallback for display geometry.
- Tkinter is recommended for the preview overlay.

No compositor, GNOME, or KDE dependency is required.

## Quick Start

Run a dry-run placement command:

```bash
python3 src/i3_snapctl.py --dry-run left
python3 src/i3_snapctl.py --dry-run top-left
```

Start the daemon from the repository:

```bash
python3 src/i3_snap_daemon.py
```

Install into `~/.local`:

```bash
scripts/install.sh
```

Preview the install without changing files:

```bash
scripts/install.sh --dry-run
```

Uninstall:

```bash
scripts/uninstall.sh
```

## i3 Config

Add this block to `~/.config/i3/config`, or let the installer append it with
`scripts/install.sh --i3-config`:

```text
# BEGIN i3-snapping
exec --no-startup-id ~/.local/bin/i3-snap-daemon
# END i3-snapping
```

The installer backs up the i3 config before modifying it and will not duplicate
an existing managed block.

## Configuration

Default config path:

```text
~/.config/i3-snapping/config.toml
```

Example:

```toml
margin_px = 16
edge_threshold_px = 64
corner_threshold_px = 96
poll_interval_ms = 16
require_modifier = true
modifier = "Mod1"
preview_opacity = 0.25
preview_border_px = 3
snap_on_release = true
```

See [examples/config.toml](examples/config.toml).

## Placement Modes

The default mode is `snap`, where `left`, `right`, `top`, and `bottom` are
halves and corner names are quadrants.

Use `--mode grid3` for 3x3 keyboard placement:

```bash
python3 src/i3_snapctl.py --dry-run --mode grid3 top-left
```

Use `--mode legacy` for compatibility with the earlier helper aliases:

```bash
python3 src/i3_snapctl.py --dry-run --mode legacy quad-top-left
python3 src/i3_snapctl.py --dry-run --mode legacy side-left
```

## Demo GIF Plan

A publish-ready README should include a short capture showing:

1. Dragging a floating window to the left edge.
2. The blue preview rectangle appearing.
3. Releasing the mouse and the window moving into the previewed region.
4. Releasing in the center with no snap.

## Development

Run tests:

```bash
python3 -m pytest tests
```

Run shell syntax checks:

```bash
bash -n scripts/install.sh scripts/uninstall.sh
```

Run daemon snap-zone dry runs without an X session:

```bash
python3 src/i3_snap_daemon.py --test-zone 5,5 --output-rect 0,0,1920,1080 --dry-run
```
