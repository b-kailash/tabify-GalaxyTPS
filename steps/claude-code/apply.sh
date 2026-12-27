#!/usr/bin/env bash
# Installs Claude Code with the vendor's installer, as the user who started the wizard. This step refuses root; the
# installer itself refuses root reached through sudo (plain root is allowed there) and installs under the home folder. Everything is built from $H, never from ~ or $HOME.
. "$TABPRO_LIB/common.sh"
[ "$(id -u)" -ne 0 ] || die "this step installs into your home folder: run the wizard as your normal user"
H=${TABPRO_HOME:-${HOME:-}}
{ [ -n "$H" ] && [ "$H" != / ]; } || die "cannot tell which home folder to use"
BIN="$H/.local/bin/claude"
MARKS=$(user_state_dir)
T=${TABPRO_CLAUDE_TIMEOUT:-120}
SRC=b-kailash/tabify-GalaxyTPS
PLUGIN=galaxytab@tabify-galaxytps
INSTALLER=https://claude.ai/install.sh

# The installer and every claude call: no sudo variables and the user's own HOME.
cenv() { env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND HOME="$H" "$@"; }

existed=0; [ -x "$BIN" ] && existed=1
if [ "$existed" = 0 ] && [ "$DRY" != 1 ]; then rm -f "$MARKS/claude-code.installed" "$MARKS/claude-plugin.installed"; fi   # stale
if [ "$existed" = 0 ] && ! have curl; then      # curl is only needed to download the installer
    if [ "$DRY" = 1 ]; then warn "curl is not installed; the real run needs it"; else die "curl is needed to download the installer"; fi
fi

if [ "$existed" = 1 ]; then
    log "Claude Code is already installed; leaving it as it is"
elif [ "$DRY" = 1 ]; then
    printf '  [preview] curl -fsSL -o <temporary folder>/install.sh %s\n' "$INSTALLER"
    printf '  [preview] bash <temporary folder>/install.sh stable   (as you, in %s)\n' "$H"
else
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    log "downloading the installer from $INSTALLER"
    curl -fsSL --retry 3 --connect-timeout 15 --max-time 120 -o "$tmp/install.sh" "$INSTALLER" || die "could not download the installer"
    [ "$(head -c 2 "$tmp/install.sh")" = '#!' ] || die "what was downloaded is not a script (a captive portal or an error page?)"
    rc=0
    cenv timeout -k 5 900 bash "$tmp/install.sh" stable </dev/null || rc=$?
    if [ -x "$BIN" ]; then mkdir -p "$MARKS"; : > "$MARKS/claude-code.installed"; fi    # follows what is on disk, not the exit code
    [ "$rc" = 0 ] || die "the installer failed (exit code $rc)"
    [ -x "$BIN" ] || die "the installer finished but $BIN is missing"
fi

want=$(opt plugin yes)
case "$want" in
    yes) ;;
    no) ;;
    *) log "unknown plugin option '$want'; the plugin is skipped"; want=no ;;
esac
if [ "$want" = yes ]; then
    if [ "$DRY" = 1 ]; then
        after=""; [ "$existed" = 1 ] || after="after the install: "
        printf '  [preview] %sclaude plugin marketplace add %s\n' "$after" "$SRC"
        printf '  [preview] %sclaude plugin install %s\n' "$after" "$PLUGIN"
    else
        ok=1
        cenv timeout -k 5 "$T" "$BIN" plugin marketplace add "$SRC" </dev/null || ok=0
        if [ "$ok" = 1 ]; then cenv timeout -k 5 "$T" "$BIN" plugin install "$PLUGIN" </dev/null || ok=0; fi
        if [ "$ok" = 0 ]; then
            warn "could not add the plugin; run these by hand: claude plugin marketplace add $SRC ; claude plugin install $PLUGIN"
        elif [ -e "$MARKS/claude-code.installed" ]; then
            mkdir -p "$MARKS"; : > "$MARKS/claude-plugin.installed"
        else
            log "the plugin was added to the Claude Code that was already here; Revert will leave it"
        fi
    fi
fi
log "done. Run claude once to sign in."
