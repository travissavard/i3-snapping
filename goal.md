# i3_Snapping Goal

Date: 2026-05-17
Owner: travis
Project path: `/home/travis/i3_Snapping`

## Project Aspect

Build a lightweight i3/X11 window snapping helper that brings Ubuntu/GNOME-style mouse edge snapping and visual snap previews into i3, while preserving i3's speed, keyboard-first workflow, and existing tiling behavior.

## Root Goal

Create a reusable, GitHub-publishable tool that lets i3 users drag a window toward a screen edge or corner, see a preview of the snap target, and release the mouse to place the focused window into that target region.

The result should be:

- Fast enough to feel native in i3.
- Safe to run as a user-level background process.
- Easy to install and uninstall.
- Configurable for thresholds, zones, modifier keys, and preview style.
- Compatible with the current local i3 snapping prototype.
- Packaged cleanly enough for other i3 users to use from GitHub.

## Current Local Prototype Evidence

The current machine already has working i3 snapping primitives:

- `/home/travis/.local/bin/i3-place-window`
  - Places the focused window into 3x3 cells, 2x2 quadrants, and side halves.
  - Uses `i3-msg` and current output geometry.
  - Makes the focused window floating before moving/resizing it.

- `/home/travis/.local/bin/i3-cycle-window-grid4`
  - Cycles the focused window through 2x2 quadrants.

- `/home/travis/.local/bin/i3-show-shortcuts`
  - Shows a toggleable shortcut menu.

- `/home/travis/.config/i3/config`
  - Contains current i3 keybindings for launcher, terminal, workspaces, 3x3 snap, 4-grid snap, and menu binding.

These should be treated as prototype behavior, not final project structure.

## User Experience Target

Mouse flow:

1. User focuses or drags a window in i3.
2. User drags the window toward a screen edge or corner.
3. A translucent preview rectangle appears showing where the window will snap.
4. User releases the mouse.
5. The window becomes floating, resizes, and moves into the previewed target.
6. If the user releases away from any snap zone, no snap is applied.

Keyboard flow:

1. Existing keyboard snapping should remain available.
2. Numpad-based placement should continue to work.
3. Future keyboard sequence features can be added after mouse snapping is stable.

## Snap Zones

Initial mouse snap zones:

- Left half
- Right half
- Top half
- Bottom half
- Top-left quadrant
- Top-right quadrant
- Bottom-left quadrant
- Bottom-right quadrant

Optional later zones:

- 3x3 grid cells
- 4x4 corner tiles
- Custom user-defined zones
- Multi-monitor per-output zones

## Preview Behavior

Preview requirements:

- Show a visible rectangle before the snap happens.
- Preview should track the output/monitor under the pointer.
- Preview should update while dragging.
- Preview should disappear when the mouse leaves snap zones.
- Preview should disappear after release, cancel, or daemon exit.
- Preview should not steal focus permanently.

Preferred preview implementation:

- Python Tkinter transparent/override-redirect window first, because Tkinter is already available on this machine.
- Use a semi-transparent filled rectangle or bordered rectangle.
- Keep the overlay topmost.
- If Tkinter input behavior interferes with dragging, upgrade to an X11 shape/input-transparent overlay using `python3-xlib` or a minimal Xlib helper.

Preview style defaults:

- Color: blue/cyan
- Opacity: 20-30%
- Border: 2-4 px
- Margin: match snap margin, default 16 px

## Technical Design

### Component 1: Snap Daemon

Name candidate: `i3-snap-daemon`

Responsibilities:

- Watch pointer movement and button release events.
- Detect active drag state.
- Detect whether a modifier key is held, if configured.
- Compute snap target from pointer position.
- Show/hide/update preview overlay.
- On release, call the placement backend.

Implementation options:

- Python + Xlib event listener.
- Python polling fallback using `xdotool getmouselocation`.
- Shell-only fallback is possible, but less clean for preview and event timing.

Preferred implementation:

- Python 3.
- Use i3 IPC through `i3-msg -t get_outputs` or a Python i3 IPC library only if dependency cost is acceptable.
- Use direct JSON parsing in Python instead of requiring `jq`.
- Use `i3-msg` for final move/resize commands.

### Component 2: Placement Backend

Name candidate: `i3-snapctl`

Responsibilities:

- Convert zone names into i3 move/resize commands.
- Determine active monitor/output geometry.
- Apply margin and per-output sizing.
- Execute final i3 command.
- Support dry-run output for tests.

Initial supported zones:

- `left`
- `right`
- `top`
- `bottom`
- `top-left`
- `top-right`
- `bottom-left`
- `bottom-right`

Later supported zones:

- `grid3:<cells>`
- `grid4:<cells>`
- custom named layouts from config.

### Component 3: Preview Overlay

Name candidate: `i3-snap-preview`

Responsibilities:

- Render preview rectangle.
- Update geometry quickly.
- Hide on no target.
- Exit cleanly.

Implementation options:

- Built into daemon for simplicity.
- Split into a helper process only if isolation is useful.

### Component 4: Config File

Default config path:

```text
~/.config/i3-snapping/config.toml
```

Configurable fields:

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

### Component 5: Installer

Installer should:

- Copy scripts into `~/.local/bin`.
- Optionally install a user systemd service.
- Optionally append a guarded i3 config block.
- Never overwrite user i3 config without backup.
- Provide uninstall instructions.

Guarded i3 config block:

```text
# BEGIN i3-snapping
exec --no-startup-id ~/.local/bin/i3-snap-daemon
# END i3-snapping
```

## Mouse Snap Detection

Initial rule:

- Only snap on mouse release near a monitor edge or corner.
- Use the pointer location at release time.
- Snap target is calculated relative to the monitor/output containing the pointer.

Corner priority:

1. If pointer is within both edge and corner thresholds, choose corner.
2. Else if pointer is near one edge, choose side.
3. Else no snap.

Example:

- Near left edge only: left half.
- Near top edge only: top half.
- Near top and left: top-left quadrant.
- Center of screen: no snap.

## Keeping i3 Behavior Intact

Important constraints:

- Do not replace i3's native tiling engine.
- Do not force every window into floating mode automatically.
- Only make a window floating when applying mouse snap.
- Keep `Alt+Shift+Space` available to return a window to normal i3 tiling.
- Keep current keyboard snap helpers optional.
- Do not require GNOME, KDE, or a compositor.

## GitHub Publishing Goal

Repository name candidate:

```text
i3-snapping
```

Repository structure:

```text
i3_Snapping/
  goal.md
  README.md
  LICENSE
  src/
    i3_snap_daemon.py
    i3_snapctl.py
  scripts/
    install.sh
    uninstall.sh
  docs/
    design.md
    troubleshooting.md
  examples/
    i3-config-block
    config.toml
  packaging/
    systemd-user/i3-snapping.service
  tests/
    test_geometry.py
```

Preferred license:

- MIT, unless a dependency forces a different compatible license.

GitHub readiness checklist:

- README explains the problem and shows a GIF/screenshot plan.
- Install and uninstall scripts exist.
- Default config is documented.
- No hard-coded `/home/travis` paths in publishable code.
- Local user config edits are guarded and backed up.
- Tests cover geometry math.
- Dry-run mode exists for placement commands.
- No secrets, tokens, or machine-specific state included.
- MIT license added.

## Milestones

### Milestone 1: Extract Current Placement Logic

Goal:

- Move current local placement behavior into project code under `src/`.

Tasks:

- Convert `/home/travis/.local/bin/i3-place-window` into project-owned code.
- Remove hard-coded user paths.
- Add dry-run test mode.
- Add geometry unit tests.

Validation:

```bash
python3 -m pytest tests
python3 src/i3_snapctl.py --dry-run left
python3 src/i3_snapctl.py --dry-run top-left
```

### Milestone 2: Mouse Release Snapping

Goal:

- Run a background daemon that detects mouse release near edge/corner and snaps the active window.

Tasks:

- Implement event listener or polling fallback.
- Detect active output geometry.
- Compute target zone.
- Call placement backend.
- Add logging.

Validation:

- Drag/release near each edge.
- Drag/release near each corner.
- Release in center does nothing.
- Works after i3 reload.

### Milestone 3: Preview Overlay

Goal:

- Show a preview rectangle before release.

Tasks:

- Implement preview overlay.
- Update overlay while pointer moves.
- Hide overlay outside snap zones.
- Ensure overlay does not block dragging.

Validation:

- Preview appears near edges/corners.
- Preview matches final snap area.
- Preview disappears after release.
- Preview does not remain stuck after daemon restart.

### Milestone 4: Config And Installer

Goal:

- Make the tool easy to install for other users.

Tasks:

- Add config file support.
- Add installer.
- Add uninstall path.
- Add user systemd service.
- Add i3 config block example.

Validation:

```bash
scripts/install.sh --dry-run
scripts/uninstall.sh --dry-run
systemctl --user cat i3-snapping.service
```

### Milestone 5: GitHub Publish

Goal:

- Publish a clean repo other i3 users can install.

Tasks:

- Add README.
- Add license.
- Add screenshots or demo GIF plan.
- Add troubleshooting docs.
- Initialize git repo.
- Commit initial version.
- Create GitHub repo when approved.
- Push.

Validation:

```bash
git status --short
git log --oneline -5
```

## Risks And Decisions

### Risk: Preview Overlay Intercepts Mouse

Mitigation:

- Start with small/no-focus override-redirect window.
- If it interferes, implement X11 input-shape transparency.

### Risk: Mouse Drag Detection Is Flaky

Mitigation:

- Prefer XInput/Xlib event handling over shell polling.
- Provide polling fallback.
- Keep thresholds configurable.

### Risk: Tiled Windows Do Not Behave Like Floating Windows

Mitigation:

- Snap only converts the focused window to floating on release.
- User can return to tiling with `Alt+Shift+Space`.
- Document this clearly.

### Risk: Multi-Monitor Geometry

Mitigation:

- Always compute target based on pointer output, not global screen only.
- Add tests for non-zero output offsets.

### Risk: Too Much Background Overhead

Mitigation:

- Use event-driven XInput/Xlib when possible.
- If polling is used, only poll during drag or at a conservative interval.
- Keep CPU target near 0% at idle.

## Success Criteria

The project is successful when:

- The daemon starts in i3 without breaking existing keybindings.
- Dragging to screen edges shows a preview.
- Releasing applies the same region that was previewed.
- Corners, sides, and no-target zones behave correctly.
- It works after i3 reload and after logout/login.
- Install/uninstall is documented and reversible.
- The code is free of `/home/travis` hard-coding.
- The repo can be published to GitHub as a useful standalone i3 tool.

## Current Next Action

Implement Milestone 1 in `/home/travis/i3_Snapping`:

1. Create `src/i3_snapctl.py`.
2. Port geometry logic from `/home/travis/.local/bin/i3-place-window`.
3. Add tests for side, corner, 3x3, and 4-grid geometry.
4. Validate dry-run behavior.

After that, implement Milestone 2: the mouse release snap daemon.
