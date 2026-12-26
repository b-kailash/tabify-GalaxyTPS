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
        dlg.connect("response", lambda _d, rid: on_response(rid))
    if modern:
        dlg.present(parent)
    else:
        dlg.present()
    return dlg
