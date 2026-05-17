# Troubleshooting

## The daemon cannot open the display

Make sure it runs inside the same X11 session as i3:

```bash
echo "$DISPLAY"
python3 src/i3_snap_daemon.py --dry-run --no-preview
```

If running from systemd user services, import the display environment:

```bash
systemctl --user import-environment DISPLAY XAUTHORITY
```

## Dry-run works, but real snapping does nothing

Check that `i3-msg` can control i3:

```bash
i3-msg -t get_outputs
python3 src/i3_snapctl.py --dry-run left
python3 src/i3_snapctl.py left
```

## Snapping only works while holding Alt

The default config requires `Mod1`, usually Alt:

```toml
require_modifier = true
modifier = "Mod1"
```

Set `require_modifier = false` if you want every button-1 release near an edge
to snap.

## The preview gets stuck

Restart the daemon:

```bash
pkill -f i3_snap_daemon.py
i3-snap-daemon
```

If using systemd:

```bash
systemctl --user restart i3-snapping.service
```

## The preview blocks dragging

Disable the preview as a workaround:

```bash
i3-snap-daemon --no-preview
```

The planned upgrade path is an X11 input-transparent overlay.
