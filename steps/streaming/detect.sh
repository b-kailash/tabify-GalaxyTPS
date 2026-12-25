#!/usr/bin/env bash
set -u
b=""; for c in google-chrome-stable google-chrome chromium chromium-browser microsoft-edge-stable brave-browser; do command -v $c >/dev/null 2>&1 && b=$c && break; done
[ -n "$b" ] || exit 2
A="$HOME/.local/share/applications"
[ -f "$A/web-netflix.desktop" ] || [ -f "$A/web-primevideo.desktop" ] && exit 0
exit 1
