# Design

`i3-snapping` is split into two runtime pieces:

- `i3-snapctl`: computes a target rectangle and sends the final `i3-msg`.
- `i3-snap-daemon`: watches mouse state, previews the target, and calls
  `i3-snapctl` on release.

This keeps geometry math testable without an X session and keeps the daemon
small.

## Geometry

Output rectangles are selected in this order:

1. Explicit `--output-rect`, mainly for tests and dry runs.
2. The active i3 output under `--point`.
3. The output for the focused i3 workspace.
4. The first active i3 output.
5. `xdotool getdisplaygeometry` as a fallback.
6. A 1920x1080 default only for dry-run commands.

Margins are applied before zones are calculated. Remainder pixels from integer
division are assigned to the final row or column so the full work area is used.

## Modes

- `snap`: halves and quadrants for mouse snapping.
- `grid3`: 3x3 cells for keyboard placement.
- `grid4`: 2x2 quadrants and side halves.
- `legacy`: compatibility aliases for the earlier helper behavior.

## Mouse State

The daemon uses `ctypes` and `libX11` to call `XQueryPointer`. This avoids a
runtime Python Xlib dependency while still reading pointer coordinates, button
state, and modifier masks.

The first implementation uses a polling loop. The default interval is 16 ms,
which is responsive enough for drag previews. Event-driven XInput support can be
added later if idle CPU usage becomes an issue.

## Preview

The preview is a Tkinter `override-redirect` top-level window with configurable
opacity, color, and border. It is hidden when the pointer leaves snap zones and
destroyed on daemon exit.

Tkinter overlays are simple and dependency-free on many desktops, but they may
intercept pointer input on some X setups. If that happens, the next step is an
X11 input-transparent overlay using the Shape/InputShape extension.
