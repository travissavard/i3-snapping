#!/usr/bin/env bash
set -euo pipefail

prefix="${I3_SNAPPING_PREFIX:-$HOME/.local}"
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/i3-snapping"
i3_config="${I3_CONFIG_PATH:-$HOME/.config/i3/config}"
dry_run=0
remove_config=0
remove_systemd=0
remove_i3_block=0

usage() {
    cat <<'USAGE'
usage: scripts/uninstall.sh [--dry-run] [--config] [--systemd] [--i3-config] [--prefix PATH]

Options:
  --dry-run       Print actions without changing files.
  --config        Remove ~/.config/i3-snapping.
  --systemd       Disable and remove the user systemd service.
  --i3-config     Remove the guarded i3 startup block, with backup.
  --prefix PATH   Install prefix, default ~/.local.
USAGE
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run)
            dry_run=1
            ;;
        --config)
            remove_config=1
            ;;
        --systemd)
            remove_systemd=1
            ;;
        --i3-config)
            remove_i3_block=1
            ;;
        --prefix)
            [ "$#" -ge 2 ] || { echo "--prefix requires a value" >&2; exit 2; }
            prefix="$2"
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "unknown argument: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
    shift
done

run() {
    if [ "$dry_run" -eq 1 ]; then
        printf '[dry-run] %q' "$1"
        shift
        printf ' %q' "$@"
        printf '\n'
    else
        "$@"
    fi
}

remove_path() {
    local path="$1"
    if [ -e "$path" ] || [ -L "$path" ]; then
        run rm -rf "$path"
    fi
}

backup_file() {
    local path="$1"
    local backup="${path}.bak.$(date +%Y%m%d-%H%M%S)"
    if [ "$dry_run" -eq 1 ]; then
        printf '[dry-run] cp %s %s\n' "$path" "$backup"
    else
        cp "$path" "$backup"
    fi
}

bin_dir="$prefix/bin"
lib_dir="$prefix/lib/i3-snapping"
service_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
service_file="$service_dir/i3-snapping.service"

if [ "$remove_systemd" -eq 1 ] && command -v systemctl >/dev/null 2>&1; then
    run systemctl --user disable --now i3-snapping.service || true
    run systemctl --user daemon-reload || true
fi

remove_path "$bin_dir/i3-snapctl"
remove_path "$bin_dir/i3-snap-daemon"
remove_path "$lib_dir"

if [ "$remove_systemd" -eq 1 ]; then
    remove_path "$service_file"
fi

if [ "$remove_config" -eq 1 ]; then
    remove_path "$config_dir"
else
    echo "leaving config in place: $config_dir"
fi

if [ "$remove_i3_block" -eq 1 ]; then
    if [ ! -f "$i3_config" ]; then
        echo "i3 config not found: $i3_config" >&2
        exit 1
    fi
    if grep -q '^# BEGIN i3-snapping$' "$i3_config"; then
        backup_file "$i3_config"
        if [ "$dry_run" -eq 1 ]; then
            printf '[dry-run] remove guarded i3 block from %s\n' "$i3_config"
        else
            tmp="$(mktemp)"
            awk '
                /^# BEGIN i3-snapping$/ { skip = 1; next }
                /^# END i3-snapping$/ { skip = 0; next }
                skip != 1 { print }
            ' "$i3_config" > "$tmp"
            mv "$tmp" "$i3_config"
        fi
    else
        echo "i3-snapping block not present: $i3_config"
    fi
fi

echo "i3-snapping uninstall complete."
