# shellcheck shell=bash
# shellcheck disable=SC2034  # sourced by the fix scripts
# shared by detect/apply/revert
ATH_DIR=/lib/firmware/ath10k/QCA6174/hw3.0
ATH_FILES="board.bin firmware-4.bin"
ATH_BACKUP=/var/lib/tabify-GalaxyTPS/ath10k-backup
UPSTREAM_COMMIT=151ea1dd1f25632b04e611cf8fd77dc6c5826d7f
UPSTREAM_URL=https://raw.githubusercontent.com/infernix/samsung_tabpro_s/$UPSTREAM_COMMIT/ath10k/QCA6174/hw3.0
has_qca6174() {
    local d
    for d in /sys/bus/pci/devices/*; do
        [ "$(cat "$d/vendor" 2>/dev/null)" = 0x168c ] && [ "$(cat "$d/device" 2>/dev/null)" = 0x003e ] && return 0
    done
    return 1
}
# true when $1 (a file) already has the expected SHA-256 for its name
matches_expected() {
    local want; want=$(awk -v n="$(basename "$1")" '$2==n {print $1}' "$TABPRO_FIX_DIR/files.sha256")
    [ -f "$1" ] && [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$want" ]
}
