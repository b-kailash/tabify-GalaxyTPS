"""One confirmation dialog for both windows: Adw.AlertDialog where it exists, Adw.MessageDialog before.

Takes the Adw module as an argument so this file needs no GTK to import. AlertDialog heading and body
are plain text, so they must not be escaped.
"""


def ask_dialog(Adw, parent, heading, body, choices, default, destructive=None, on_response=None):
    """Show a dialog with `choices` [(response_id, label), ...]; call on_response(response_id). Returns the dialog."""
    modern = hasattr(Adw, "AlertDialog")
    dlg = Adw.AlertDialog(heading=heading, body=body) if modern else Adw.MessageDialog(transient_for=parent, heading=heading, body=body)
    for rid, label in choices:
        dlg.add_response(rid, label)
    if destructive:
        dlg.set_response_appearance(destructive, Adw.ResponseAppearance.DESTRUCTIVE)
    dlg.set_default_response(default)
    dlg.set_close_response(default)
    if on_response is not None:
        answered = []

        def once(_d, rid):                        # closing a dialog after an answer sends a second, "close" response
            if not answered:
                answered.append(rid)
                on_response(rid)
        dlg.connect("response", once)
    if modern:
        dlg.present(parent)
    else:
        dlg.present()
    return dlg


def password_dialog(Adw, Gtk, parent, heading, body, on_response):
    """A password prompt: a plain Gtk.PasswordEntry (with the reveal icon) under the body text.

    Calls on_response(response_id, password) with response_id "ok" or "cancel". The entry is emptied before the call, so
    the dialog never keeps the text. Confirm stays disabled while the entry is empty. Returns (dialog, entry)."""
    modern = hasattr(Adw, "AlertDialog")
    dlg = Adw.AlertDialog(heading=heading, body=body) if modern else Adw.MessageDialog(transient_for=parent, heading=heading, body=body)
    entry = Gtk.PasswordEntry(show_peek_icon=True, activates_default=True)
    dlg.set_extra_child(entry)
    dlg.add_response("cancel", "Cancel")
    dlg.add_response("ok", "Continue")
    dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
    dlg.set_response_enabled("ok", False)
    dlg.set_default_response("ok")
    dlg.set_close_response("cancel")
    entry.connect("notify::text", lambda e, _p: dlg.set_response_enabled("ok", bool(e.get_text())))

    answered = []

    def responded(_d, rid):
        text = entry.get_text() if rid == "ok" else ""
        entry.set_text("")
        if not answered:                          # the later "close" response of a dialog already answered is ignored
            answered.append(rid)
            on_response(rid, text)
    dlg.connect("response", responded)
    if modern:
        dlg.present(parent)
    else:
        dlg.present()
    return dlg, entry
