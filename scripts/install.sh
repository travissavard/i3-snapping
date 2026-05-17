#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
prefix="${I3_SNAPPING_PREFIX:-$HOME/.local}"
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/i3-snapping"
i3_config="${I3_CONFIG_PATH:-$HOME/.config/i3/config}"
dry_run=0
install_systemd=0
enable_systemd=0
append_i3_config=0

usage() {
    cat <<'USAGE'
usage: scripts/install.sh [--dry-run] [--systemd] [--enable-systemd] [--i3-config] [--prefix PATH]

Installs i3-snapping into ~/.local by default.

Options:
  --dry-run       Print actions without changing files.
  --systemd       Install the user systemd service.
  --enable-systemd
                 Enable and start the user systemd service after installing it.
  --i3-config     Append a guarded i3 startup block, with backup.
  --prefix PATH   Install prefix, default ~/.local.
USAGE
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run)
            dry_run=1
            ;;
        --systemd)
            install_systemd=1
            ;;
        --enable-systemd)
            install_systemd=1
            enable_systemd=1
            ;;
        --i3-config)
            append_i3_config=1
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

write_wrapper() {
    local target="$1"
    local module="$2"
    local lib_dir="$3"
    if [ "$dry_run" -eq 1 ]; then
        printf '[dry-run] write wrapper %s -> %s/%s\n' "$target" "$lib_dir" "$module"
        return
    fi
    cat > "$target" <<EOF
#!/usr/bin/env bash
exec python3 "$lib_dir/$module" "\$@"
EOF
    chmod 755 "$target"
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

run mkdir -p "$bin_dir" "$lib_dir" "$config_dir"
run install -m 644 "$repo_root/src/i3_snapctl.py" "$lib_dir/i3_snapctl.py"
run install -m 644 "$repo_root/src/i3_snap_daemon.py" "$lib_dir/i3_snap_daemon.py"
write_wrapper "$bin_dir/i3-snapctl" "i3_snapctl.py" "$lib_dir"
write_wrapper "$bin_dir/i3-snap-daemon" "i3_snap_daemon.py" "$lib_dir"

if [ ! -e "$config_dir/config.toml" ]; then
    run install -m 644 "$repo_root/examples/config.toml" "$config_dir/config.toml"
else
    printf 'config exists, leaving unchanged: %s\n' "$config_dir/config.toml"
fi

if [ "$install_systemd" -eq 1 ]; then
    run mkdir -p "$service_dir"
    run install -m 644 "$repo_root/packaging/systemd-user/i3-snapping.service" "$service_dir/i3-snapping.service"
    if command -v systemctl >/dev/null 2>&1; then
        run systemctl --user daemon-reload
        if [ "$enable_systemd" -eq 1 ]; then
            run systemctl --user enable --now i3-snapping.service
        fi
    else
        echo "systemctl not found; service file installed but not enabled" >&2
    fi
fi

if [ "$append_i3_config" -eq 1 ]; then
    if [ ! -f "$i3_config" ]; then
        echo "i3 config not found: $i3_config" >&2
        exit 1
    fi
    if grep -q '^# BEGIN i3-snapping$' "$i3_config"; then
        echo "i3-snapping block already present: $i3_config"
    else
        backup_file "$i3_config"
        if [ "$dry_run" -eq 1 ]; then
            printf '[dry-run] append guarded i3 block to %s\n' "$i3_config"
        else
            {
                printf '\n'
                cat "$repo_root/examples/i3-config-block"
            } >> "$i3_config"
        fi
    fi
fi

cat <<EOF
i3-snapping install complete.
Add $bin_dir to PATH if it is not already present.
Run: i3-snap-daemon
EOF
