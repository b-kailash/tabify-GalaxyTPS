"""Small text helpers with no GTK dependency (so tests can import them anywhere)."""


def esc(text):
    """Escape text for a libadwaita title, subtitle or description, which all parse markup.

    Apply it once, at the widget, to text that comes from data (step.conf files, system strings).
    Plain `Gtk.Label(label=...)` and AlertDialog heading/body do not parse markup: do not escape those.
    """
    if text is None:
        return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
