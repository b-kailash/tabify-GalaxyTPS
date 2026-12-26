#!/usr/bin/env python3
"""Arrange the GNOME app grid: a front page plus folders. Usage: grid.py apply|revert STATE.json DRY"""
import json
import os
import sys

os.environ.setdefault("XDG_CURRENT_DESKTOP", "GNOME")   # so OnlyShowIn=GNOME apps (Settings) are listed

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

SHELL = "org.gnome.shell"
FOLDERS = "org.gnome.desktop.app-folders"
FOLDER_PATH = "/org/gnome/desktop/app-folders/folders/%s/"
FOLDER_SCHEMA = "org.gnome.desktop.app-folders.folder"

# lower-case fragments of desktop-file ids
FRONT = ["firefox", "chrome", "chromium", "nautilus", "settings", "ptyxis", "console", "terminal",
         "texteditor", "transmission", "nordvpn", "software", "edge", "brave"]
STREAMING = ["web-netflix", "web-primevideo", "vlc", "showtime", "totem", "rhythmbox", "celluloid"]
GAMES = ["sudoku", "mahjongg", "mines", "chess", "sol.desktop", "aisleriot", "lightsoff", "quadrapassel",
         "twentyfortyeight", "2048", "gnome-2048"]
ACCESSORIES = ["calculator", "papers", "evince", "loupe", "eog", "clocks", "weather", "calendar", "contacts",
               "characters", "maps", "snapshot", "cheese", "decibels", "simplescan"]


def classify(app_id):
    low = app_id.lower()
    for name, frags in (("front", FRONT), ("Streaming", STREAMING), ("Games", GAMES), ("Accessories", ACCESSORIES)):
        if any(f in low for f in frags):
            return name
    return "Utilities"


def variant_list(settings, key):
    return settings.get_value(key).unpack()


def build_layout(order):
    """One page: {app-or-folder id: <{'position': <n>}>}, the shape GNOME Shell stores (aa{sv})."""
    page = {key: GLib.Variant("a{sv}", {"position": GLib.Variant("i", n)}) for n, key in enumerate(order)}
    return GLib.Variant("aa{sv}", [page])


def settle(settings, key, value, tries=4):
    """Set a key, then check that GNOME Shell did not rewrite it in response to the folder changes."""
    ctx = GLib.MainContext.default()
    for _ in range(tries):
        settings.set_value(key, value)
        Gio.Settings.sync()
        end = GLib.get_monotonic_time() + 1_500_000
        while GLib.get_monotonic_time() < end:          # let the shell react, then look again
            while ctx.pending():
                ctx.iteration(False)
            GLib.usleep(50_000)
        if settings.get_value(key).equal(value):
            return True
    return False


def main():
    action, state, dry = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
    shell, folders = Gio.Settings.new(SHELL), Gio.Settings.new(FOLDERS)
    if action == "revert":
        if not os.path.exists(state):
            print("  no saved layout")
            return 0
        with open(state) as fh:
            saved = json.load(fh)
        if dry:
            print("  [preview] would restore the previous app grid layout")
            return 0
        folders.set_value("folder-children", GLib.Variant("as", saved["children"]))
        for fid, info in saved["folders"].items():
            f = Gio.Settings.new_with_path(FOLDER_SCHEMA, FOLDER_PATH % fid)
            f.set_value("apps", GLib.Variant("as", info["apps"]))
        ok = settle(shell, "app-picker-layout", GLib.Variant.parse(GLib.VariantType("aa{sv}"), saved["layout"]))
        os.remove(state)
        print("  previous app grid layout restored" + ("" if ok else " (GNOME Shell re-flowed it; drag icons to adjust)"))
        return 0

    apps = [a for a in Gio.AppInfo.get_all() if a.should_show()]
    groups = {"front": [], "Streaming": [], "Games": [], "Accessories": [], "Utilities": []}
    for a in apps:
        groups[classify(a.get_id())].append(a.get_id())
    for g in groups.values():
        g.sort()
    names = {"Streaming": "TV & Streaming", "Games": "Games", "Accessories": "Accessories", "Utilities": "Utilities"}
    order = []
    children = list(variant_list(folders, "folder-children"))
    plan_folders = {}
    for fid in ("Accessories", "Games", "Streaming", "Utilities"):
        ids = groups[fid]
        if len(ids) >= 2:
            plan_folders[fid] = ids
        else:
            groups["front"] += ids          # a folder for a single app is pointless
    front = sorted(groups["front"], key=lambda i: next((n for n, f in enumerate(FRONT) if f in i.lower()), 99))
    order = front + [f for f in ("Accessories", "Games", "Streaming", "Utilities") if f in plan_folders]
    print("  front page: %d apps; folders: %s" % (len(front), ", ".join("%s (%d)" % (names[f], len(i)) for f, i in plan_folders.items()) or "none"))
    if dry:
        print("  [preview] would rewrite the app grid layout (one page of %d items)" % len(order))
        return 0
    saved = {"children": children, "layout": shell.get_value("app-picker-layout").print_(True), "folders": {}}
    for fid in plan_folders:
        f = Gio.Settings.new_with_path(FOLDER_SCHEMA, FOLDER_PATH % fid)
        saved["folders"][fid] = {"apps": list(f.get_value("apps").unpack())}
    if not os.path.exists(state):
        with open(state, "w") as fh:
            json.dump(saved, fh)
    for fid, ids in plan_folders.items():
        if fid not in children:
            children.append(fid)
        f = Gio.Settings.new_with_path(FOLDER_SCHEMA, FOLDER_PATH % fid)
        f.set_string("name", names[fid])
        if f.get_user_value("translate") is not None or "translate" in f.list_keys():
            f.set_boolean("translate", False)
        f.set_value("apps", GLib.Variant("as", ids))
    folders.set_value("folder-children", GLib.Variant("as", children))
    ok = settle(shell, "app-picker-layout", build_layout(order))
    print("  app grid rearranged: %d items%s" % (len(order), "" if ok else " (GNOME Shell re-flowed them onto more than one page)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
