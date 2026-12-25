#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"; need_root; pm_require
[ "$(uname -m)" = x86_64 ] || [ "$(opt chrome yes)" = no ] || die "Google Chrome is only published for x86_64"
ensure_state
if [ "$(opt chrome yes)" = yes ] && ! pkg_installed google-chrome-stable; then
    have curl || pkg_install curl
    tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
    log "downloading Google Chrome from dl.google.com"
    run curl -fSL --retry 3 -o "$tmp/chrome.rpm" https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm
    run rpm --import https://dl.google.com/linux/linux_signing_key.pub
    run "$PM" install -y "$tmp/chrome.rpm"
    [ "$DRY" = 1 ] || touch "$SYS_STATE/chrome.installed"     # revert removes Chrome only if the wizard installed it
fi
if [ "$(opt firefox keep)" = remove ]; then
    if pkg_installed google-chrome-stable || [ "$DRY" = 1 ]; then
        if plan_remove firefox >/dev/null 2>&1; then
            run "$PM" remove -y firefox; [ "$DRY" = 1 ] || touch "$SYS_STATE/firefox.removed"
        else warn "removing Firefox would remove protected software; keeping it"; fi
    else warn "Chrome is not installed, so Firefox is kept (you need one browser)"; fi
fi
log "done"
