#!/usr/bin/env bash
# Removes only what this step installed (its markers say what that is); never the rest of ~/.claude.
. "$TABPRO_LIB/common.sh"
[ "$(id -u)" -ne 0 ] || die "this step works in your home folder: run the wizard as your normal user"
H=${TABPRO_HOME:-${HOME:-}}
{ [ -n "$H" ] && [ "$H" != / ]; } || die "cannot tell which home folder to use"
BIN="$H/.local/bin/claude"
MARKS=$(user_state_dir)
T=${TABPRO_CLAUDE_TIMEOUT:-120}
PLUGIN=galaxytab@tabify-galaxytps
MARKET=tabify-galaxytps
cenv() { env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND HOME="$H" "$@"; }

if [ ! -e "$MARKS/claude-code.installed" ] && [ ! -e "$MARKS/claude-plugin.installed" ]; then
    log "this step did not install anything here, so there is nothing to undo"
    exit 0
fi

if [ -e "$MARKS/claude-plugin.installed" ]; then
    if [ "$DRY" = 1 ]; then
        printf '  [preview] claude plugin uninstall %s\n  [preview] claude plugin marketplace remove %s\n' "$PLUGIN" "$MARKET"
    elif [ -x "$BIN" ]; then
        cenv timeout -k 5 "$T" "$BIN" plugin uninstall "$PLUGIN" </dev/null ||
            warn "plugin left in place; run by hand: claude plugin uninstall $PLUGIN"
        cenv timeout -k 5 "$T" "$BIN" plugin marketplace remove "$MARKET" </dev/null ||
            warn "marketplace left in place; run by hand: claude plugin marketplace remove $MARKET"
    else
        warn "claude is already gone, so the plugin could not be removed through it"
    fi
fi
if [ -e "$MARKS/claude-code.installed" ]; then
    run rm -f "$BIN"
    run rm -rf "$H/.local/share/claude" "$H/.claude/downloads"
fi
if [ "$DRY" != 1 ]; then rm -f "$MARKS/claude-code.installed" "$MARKS/claude-plugin.installed"; fi
log "done"
