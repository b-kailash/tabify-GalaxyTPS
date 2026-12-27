"""The one window: welcome, a card per step, a step list on the right, an All set page and a finish page.

Design: docs/design/ui-redesign.md. GTK is imported when the window is built (`build_window_class`), so this file can be
imported anywhere; the logic that needs no GTK lives in step_model.py.

Threading rule: workers (threads) never touch a widget. They call run_step and detect_step, then hand the result to the
main loop with GLib.idle_add.
"""
import os
import subprocess
import sys
import threading
import time

import elevate
import step_model
import wizard
from detect_pool import DetectPool
from dialogs import ask_dialog, password_dialog
from textutil import esc

APP_ID = "io.github.tabify_GalaxyTPS"

# Seams for the tests: replace these (the window looks them up when it needs them).
run_step_hook = None                       # same signature as wizard.run_step
reboot_command = ["systemctl", "reboot"]
REBOOT_TIMEOUT = 120                       # seconds, for the reboot command itself (not for typing a password); tests shorten it
quit_hook = None                           # tests replace this; the default quits the application
gate_enabled = None                        # None: ask for sudo rights before a root step unless run_step_hook replaces the run
boot_id_hook = None                        # returns this boot's id (tests)
install_times_hook = None                  # returns the install times of the kernel packages, or None (tests)
boot_time_hook = None                      # returns when this boot started (tests)
now_hook = None                            # returns a monotonic time in seconds (tests)
MAX_WRONG_PASSWORDS = 2                    # pam_faillock locks after 3; stay below it, for the whole window
LOCK_SECONDS = 600                         # the window offers the password dialog again this long after it stopped offering it


def current_boot_id():
    return (boot_id_hook or step_model.read_boot_id)()


def now():
    return (now_hook or time.monotonic)()


def kernel_after_boot():
    """True: a kernel was installed after this boot started; False: none; None: unknown (counts as needed).
    Runs rpm, so only call it from a worker thread."""
    try:
        times = (install_times_hook or step_model.kernel_install_times)()
        boot = (boot_time_hook or step_model.boot_time)()
        return step_model.kernel_after_boot(times, boot)
    except Exception:                                  # noqa: BLE001  never let the check stop a step from finishing
        return None


def is_dry_run(step, preview):
    """Only a hardware fix is really dry-run by a preview; any other step's script runs for real with TABPRO_DRY_RUN=1
    (wizard.run_step), so it needs the same root rights as an apply."""
    return bool(preview) and step.kind == "fix"


def gate_on():
    """Whether the window must make sure sudo works before a root step or the reboot."""
    on = gate_enabled if gate_enabled is not None else run_step_hook is None
    return bool(on) and os.geteuid() != 0 and isinstance(elevate.elevator(), list)

CSS = """
@define-color accent_bg_color #1c7c8c;
@define-color accent_color #2a9db0;
/* rounded corners: the window itself (when the desktop lets the app draw them), the cards and the buttons */
window.csd, window.csd.background { border-radius: 18px; }
window.csd.tiled, window.csd.maximized, window.csd.fullscreen { border-radius: 0; }
.step-card list.boxed-list, .step-card preferencesgroup > box > list { border-radius: 18px; }
.step-title { font-size: 1.6em; font-weight: 800; }
.step-summary { font-size: 1.1em; }
.step-card { padding: 24px 12px 12px 12px; }
.reboot-note { color: @warning_color; font-weight: bold; }
button.big { min-height: 52px; font-weight: bold; }
button.act { min-width: 112px; }
row.step-row { min-height: 56px; }
textview.log { font-family: monospace; font-size: 10pt; }
"""

PRESETS = (("recommended", "Recommended"), ("minimal", "Minimal"), ("custom", "I will choose"))
_classes = {}


class GuiUnavailable(Exception):
    pass


def build_window_class():
    """Import GTK and define the window class (once)."""
    if "Window" in _classes:
        return _classes["Window"]
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk
    except (ImportError, ValueError) as exc:
        raise GuiUnavailable(str(exc)) from exc

    def install_css():
        provider = Gtk.CssProvider()
        if hasattr(provider, "load_from_string"):
            provider.load_from_string(CSS)
        else:
            provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def label(text, css=(), **kw):
        lb = Gtk.Label(label=text, wrap=True, xalign=0, **kw)
        for c in css:
            lb.add_css_class(c)
        return lb

    class Window(Adw.ApplicationWindow):
        def __init__(self, app, core, args, fixes, steps, state, start=None, size=(1100, 760)):
            super().__init__(application=app, title="Galaxy TabPro S setup")
            self.core, self.args, self.fixes, self.steps, self.state = core, args, fixes, steps, state
            self.app = app                          # kept: a destroyed window can no longer reach its application
            self.set_default_size(*size)
            self.set_size_request(320, 360)
            self.info = wizard.system_summary(core)
            self.hw_ok, self.hw_desc = core.hardware_check()
            self.left_out = list(getattr(args, "left_out", []) or [])
            self.values = {s.id: wizard.clean_values(s, wizard.saved_options(state, s.id)) for s in steps}
            self.saved_done = step_model.saved_done_ids(state)
            self.detected, self.results = {}, {}
            self.reboot = step_model.pending_from_state(state, {s.id for s in steps}, current_boot_id())   # survives a relaunch, not a reboot
            self.new_kernel = False                       # a system-update of this window installed a kernel after this boot started
            self.wrong_passwords, self.locked_at, self.authing, self.auth_id = 0, None, False, 0
            self.password_entry = None
            self.close_dialog_open = False
            self.relogin = False
            self.logs = {}
            self.preset = "recommended"
            self.risk_ok = False
            self.busy, self.running_id = False, None
            self.current_step_id = "welcome"
            self.opened_a_step = False
            self.warn_dialog = None
            self.rebooting = False
            self.held = False
            self.lock_widgets, self.action_buttons, self.page_locks = [], [], []
            self.close_confirmed = False
            self.pool = DetectPool(self._detect, lambda key, status, error: GLib.idle_add(self.on_detected, key, status, error),
                                   on_idle=lambda: GLib.idle_add(self.on_detect_idle))
            self.connect("close-request", self.on_close_request)
            self.connect("destroy", lambda *_: self.pool.close())
            self.build_chrome()
            self.add_actions()
            for s in steps:
                self.pool.request(s.id, s)
            self.start_page = start
            self.open_initial_page()

        # ---- structure ------------------------------------------------------------------------
        def build_chrome(self):
            self.back_btn = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Previous step")
            self.back_btn.connect("clicked", lambda _b: self.go_relative(-1))
            self.title_widget = Adw.WindowTitle(title="Galaxy TabPro S setup", subtitle="")
            self.list_btn = Gtk.ToggleButton(icon_name="view-list-symbolic", tooltip_text="Show the steps")
            menu = Gio.Menu()
            menu.append("Known limitations", "win.limits")
            menu.append("About", "win.about")
            menu.append("Quit", "win.quit")
            self.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="Menu")
            header = Adw.HeaderBar()
            header.set_title_widget(self.title_widget)
            header.pack_start(self.back_btn)
            header.pack_end(self.menu_btn)
            header.pack_end(self.list_btn)

            self.split_view = Adw.OverlaySplitView(sidebar_position=Gtk.PackType.END, min_sidebar_width=260,
                                                   max_sidebar_width=340, show_sidebar=False)
            self.list_btn.bind_property("active", self.split_view, "show-sidebar", GObject_BIDIRECTIONAL())
            self.split_view.connect("notify::collapsed", lambda *_: (self.on_collapsed_changed(self.split_view.get_collapsed()), self.update_chrome()))
            bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 760sp"))
            bp.add_setter(self.split_view, "collapsed", True)
            self.add_breakpoint(bp)

            self.dots = label("", ["dim-label"], halign=Gtk.Align.CENTER, margin_top=6)
            self.scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
            # a flow box, so the buttons wrap on a narrow window instead of forcing the window wide
            self.bar = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False, halign=Gtk.Align.CENTER,
                                   max_children_per_line=5, row_spacing=8, column_spacing=12,
                                   margin_top=10, margin_bottom=16, margin_start=12, margin_end=12)
            main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            main.append(self.dots)
            main.append(self.scroller)
            main.append(self.bar)
            self.split_view.set_content(main)

            self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
            self.listbox.add_css_class("navigation-sidebar")
            self.listbox.set_header_func(self.list_header)
            self.listbox.connect("row-activated", self.on_list_activated)
            self.row_widgets = {}
            for s in self.steps:
                row = Adw.ActionRow(title=esc(s.title), subtitle=esc(step_model.LABELS[step_model.CHECKING]), activatable=True)
                row.add_css_class("step-row")
                icon = Gtk.Image(icon_name=step_model.ICONS[step_model.CHECKING])
                row.add_prefix(icon)
                row.step = s
                self.listbox.append(row)
                self.row_widgets[s.id] = (row, icon)
            side = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            side.set_child(self.listbox)
            self.split_view.set_sidebar(side)

            toolbar = Adw.ToolbarView()
            toolbar.add_top_bar(header)
            toolbar.set_content(self.split_view)
            self.nav = Adw.NavigationView()
            self.main_page = Adw.NavigationPage(title="Setup", tag="main")
            self.main_page.set_child(toolbar)
            self.nav.add(self.main_page)
            self.toasts = Adw.ToastOverlay()
            self.toasts.set_child(self.nav)
            self.set_content(self.toasts)

        def add_actions(self):
            for name, cb in (("limits", self.show_limitations), ("about", self.show_about), ("quit", lambda *_: self.request_close())):
                act = Gio.SimpleAction.new(name, None)
                act.connect("activate", cb)
                self.add_action(act)
            self.act_limits = self.lookup_action("limits")

        @staticmethod
        def list_header(row, before):
            if before is None or before.step.phase != row.step.phase:
                lb = label(wizard.PHASE_NAMES.get(row.step.phase, row.step.phase), ["heading"], margin_top=12, margin_bottom=4,
                           margin_start=12)
                row.set_header(lb)
            else:
                row.set_header(None)

        def on_collapsed_changed(self, collapsed):
            """Narrowing closes the list overlay; widening shows it again on pages that have a list."""
            if collapsed:
                self.split_view.set_show_sidebar(False)
            else:
                self.show_sidebar_if_wide()

        def show_sidebar_if_wide(self):
            page = self.current_step_id
            has_list = page in self.row_widgets or page in ("all-set", "finish")
            if page != "welcome" and has_list and not self.split_view.get_collapsed() and not self.split_view.get_show_sidebar():
                self.split_view.set_show_sidebar(True)

        # ---- dialogs and seams for tests -------------------------------------------------------
        def ask(self, heading, body, choices, default, destructive=None, on_response=None):
            """Show a dialog; `warn_dialog` is the dialog showing now and is None again once it is answered or dismissed."""
            def responded(response_id):
                self.warn_dialog = None
                if on_response is not None:
                    on_response(response_id)
            self.warn_dialog = ask_dialog(Adw, self, heading, body, choices, default, destructive=destructive, on_response=responded)

        def dialog_open(self):
            return self.warn_dialog is not None

        def answer_dialog(self, response_id):
            """Answer the dialog that is showing (tests). Returns False when none is."""
            dlg = self.warn_dialog
            if dlg is None:
                return False
            dlg.emit("response", response_id)           # the handler in ask() clears warn_dialog
            if self.warn_dialog is dlg:                 # (a handler may have opened the next dialog already)
                self.warn_dialog = None
            (getattr(dlg, "force_close", None) or dlg.close)()      # a hand-made response does not close the dialog by itself
            return True

        def request_close(self):
            self.close()

        # ---- detection ------------------------------------------------------------------------
        def _detect(self, step):
            return wizard.detect_step(self.core, step)

        def on_detected(self, key, status, error):
            if self.pool.closed:
                return False
            self.detected[key] = "error" if error is not None or status is None else status
            self.refresh_list()
            return False

        def on_detect_idle(self):
            if self.pool.closed:
                return False
            self.refresh_list()
            if self.current_step_id == "all-set":
                self.show_all_set()                 # the summary counts change when detection arrives
            elif not self.busy and self.current_step_id in self.row_widgets:
                self.show_step(self.step_by_id(self.current_step_id))
            self.update_chrome()
            return False

        def step_by_id(self, step_id):
            return next(s for s in self.steps if s.id == step_id)

        def rows(self):
            return step_model.rows(self.steps, self.detected, self.results, self.reboot)

        def refresh_list(self):
            for r in self.rows():
                row, icon = self.row_widgets[r.step_id]
                suggested = self.is_suggested(self.step_by_id(r.step_id)) and r.key == step_model.NOT_APPLIED
                row.set_subtitle(esc(r.label + ("  \u00b7  suggested" if suggested else "")))
                icon.set_from_icon_name(r.icon)

        def is_suggested(self, step):
            return (self.preset == "recommended" and step.recommended) or (self.preset == "minimal" and step.minimal)

        def resume_step(self):
            i = step_model.resume_index(self.steps, self.detected, self.results, self.saved_done, self.reboot)
            return None if i is None else self.steps[i]

        # ---- page chrome -----------------------------------------------------------------------
        def update_chrome(self):
            page = self.current_step_id
            collapsed = self.split_view.get_collapsed()
            in_steps = page in self.row_widgets or page in ("all-set", "finish")
            self.list_btn.set_visible(collapsed and in_steps)
            if page == "welcome":
                self.split_view.set_show_sidebar(False)
            else:
                self.show_sidebar_if_wide()
            if page in self.row_widgets:
                n = step_model.position(self.steps, self.detected, page)
                m = step_model.shown_count(self.steps, self.detected)
                if not self.busy:                  # while a step runs the header keeps naming it
                    self.title_widget.set_subtitle(f"Step {n} of {m}" if n is not None else "Not applicable")
                if n is None:
                    self.dots.set_visible(False)
                else:
                    self.dots.set_text(" ".join("\u25cf" if i < n else "\u25cb" for i in range(m)))
                    self.dots.set_visible(not collapsed)
                self.listbox.select_row(self.row_widgets[page][0])
            else:
                if not self.busy:
                    self.title_widget.set_subtitle({"welcome": "Welcome", "all-set": "All set", "finish": "All done"}.get(page, ""))
                self.dots.set_visible(False)
                self.listbox.unselect_all()
            self.apply_busy_state()

        def apply_busy_state(self):
            idle = not (self.busy or self.rebooting)
            can_back = page_index(self) is not None and page_index(self) > 0
            self.back_btn.set_sensitive(idle and (can_back or self.current_step_id == "finish"))
            self.listbox.set_sensitive(idle)
            self.menu_btn.set_sensitive(True)
            self.act_limits.set_enabled(idle)
            for b in self.action_buttons:
                b.set_sensitive(idle and b.can_act)
            for w in self.lock_widgets:
                w.set_sensitive(idle)
            if hasattr(self, "spinner"):
                self.spinner.set_visible(self.busy and self.running_id == self.current_step_id)
                self.spinner.set_spinning(self.busy)

        def set_page(self, page_id, widget, actions):
            """Show a page. Widgets the page builder put in `page_locks` (options, the Manual button) lock while busy."""
            self.current_step_id = page_id
            self.lock_widgets, self.action_buttons = self.page_locks, []
            self.page_locks = []
            clamp = Adw.Clamp(maximum_size=640, tightening_threshold=480, margin_start=12, margin_end=12)
            clamp.set_child(widget)
            self.scroller.set_child(clamp)
            child = self.bar.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.bar.remove(child)
                child = nxt
            self.bar_count = 0
            for text, cb, style, can_act in actions:
                b = Gtk.Button(label=text)
                b.add_css_class("big")
                b.add_css_class("act")
                b.add_css_class("pill")
                if style:
                    b.add_css_class(style)
                b.can_act = can_act
                b.connect("clicked", lambda _b, cb=cb: cb())
                self.bar.insert(b, -1)
                self.bar.get_child_at_index(self.bar_count).set_focusable(False)
                self.bar_count += 1
                self.action_buttons.append(b)
            self.update_chrome()

        def open_initial_page(self):
            if self.start_page == "hardware":
                first = next((s for s in self.steps if s.phase == wizard.HARDWARE_PHASE), self.steps[0])
                self.show_step(first)
            elif step_model.is_first_run(self.state):
                self.show_welcome()
            else:
                self.show_all_set()

        # ---- pages ----------------------------------------------------------------------------
        def card(self):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.add_css_class("step-card")
            return box

        def show_welcome(self):
            box = self.card()
            box.append(label("Set up your Galaxy TabPro S", ["step-title"]))
            box.append(label("This takes a fresh Fedora install through the steps that make the tablet usable: hardware fixes, "
                             "speed-ups, optional cleanup, apps and touch settings. Every step explains itself, offers options, "
                             "can be previewed and can be skipped.", ["step-summary"]))
            box.append(label(f"{self.hw_desc}\n{self.info['os']}  \u00b7  {self.info['pm']}  \u00b7  {self.info['session']}", ["dim-label"]))
            if self.left_out or not self.hw_ok:
                note = "This is not a Galaxy TabPro S, so the hardware fixes are left out."
                box.append(label(note, ["reboot-note"]))
            if self.info["atomic"]:
                box.append(label("Image-based Fedora detected: steps that need packages, a kernel module or a writable /usr are skipped.", ["dim-label"]))
            box.append(label("Which steps should be suggested?", ["heading"], margin_top=12))
            presets = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=3,
                                  row_spacing=8, column_spacing=8)
            group, preset_buttons = None, []
            for key, text in PRESETS:
                tb = Gtk.ToggleButton(label=text)
                tb.add_css_class("big")
                if group is None:
                    group = tb
                else:
                    tb.set_group(group)
                tb.set_active(key == self.preset)
                tb.connect("toggled", lambda b, k=key: b.get_active() and self.set_preset(k))
                presets.insert(tb, -1)
                presets.get_child_at_index(len(preset_buttons)).set_focusable(False)
                preset_buttons.append(tb)
            box.append(presets)
            box.append(label("A preset only marks suggested steps; nothing runs until you press Apply on a step.", ["dim-label"]))
            self.set_page("welcome", box, [("Start", self.start_steps, "suggested-action", True)])
            self.lock_widgets.extend(preset_buttons)
            self.apply_busy_state()

        def set_preset(self, key):
            self.preset = key
            self.refresh_list()

        def start_steps(self):
            target = self.resume_step() or self.steps[0]
            self.show_step(target)

        def show_all_set(self):
            keys = [r.key for r in self.rows()]
            total = step_model.shown_count(self.steps, self.detected)
            done = keys.count(step_model.DONE) + keys.count(step_model.NEEDS_REBOOT)
            box = self.card()
            box.append(label("All set" if not self.resume_step() else "Welcome back", ["step-title"]))
            nxt = self.resume_step()
            if nxt is None:
                box.append(label("Everything is applied. Open any step in the list to re-apply or undo it.", ["step-summary"]))
            else:
                box.append(label(f"{done} of {total} steps are in place. Next up: {nxt.title}.", ["step-summary"]))
            if self.reboot:
                box.append(label("Reboot to finish: a step changed something that needs a restart.", ["reboot-note"]))
            box.append(label("The list on the right shows every step; tap one to open it.", ["dim-label"]))
            actions = []
            if self.reboot:
                actions.append(("Reboot now", self.reboot_now, "suggested-action", True))
            if nxt is not None:
                actions.append(("Continue", lambda: self.show_step(self.resume_step() or self.steps[0]), "suggested-action", True))
            self.set_page("all-set", box, actions)

        def show_finish(self):
            lines = []
            for r in self.rows():
                result = self.results.get(r.step_id)
                lines.append(f"{r.title}: {result or r.label.lower()}")
            page = Adw.StatusPage(title="All done", icon_name="object-select-symbolic",
                                  description=esc("\n".join(lines)))
            tips = []
            if self.reboot:
                tips.append("Reboot to finish: kernel, boot options or firmware changed.")
            if self.relogin:
                tips.append("Log out and back in so GNOME Shell loads the on-screen keyboard.")
            tips.append("Undo a step from a terminal with: tabify-GalaxyTPS wizard --revert STEP-ID")
            tips.append("Other tools: tabify-GalaxyTPS menu (text menu), list (status of each fix)")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.append(page)
            box.append(label("\n".join(tips), ["dim-label"]))
            actions = [("Reboot now", self.reboot_now, "suggested-action", True)] if self.reboot else []
            actions.append(("Close", self.request_close, None if self.reboot else "suggested-action", True))
            self.set_page("finish", box, actions)

        def show_step(self, step):
            self.opened_a_step = True
            self.page_locks = []
            status = self.detected.get(step.id)
            key = step_model.step_key(step.id, self.detected, self.results, self.reboot)
            usable = status in ("applied", "not applied") and (self.hw_ok or step.kind != "fix" or self.args.force)
            box = self.card()
            if self.left_out and self.start_page == "hardware" and step.id == (self.first_hardware_id() or self.steps[0].id):
                box.append(label("This is not a Galaxy TabPro S: other hardware steps were left out.", ["reboot-note"]))
            box.append(label(step.title, ["step-title"]))
            box.append(label(step.summary, ["step-summary"]))
            note = step_model.LABELS[key] + ("  (reboot needed afterwards)" if step.reboot and key != step_model.NEEDS_REBOOT else "")
            if key == step_model.NEEDS_REBOOT:
                note = {wizard.DONE: "Applied. Reboot to finish.", "reverted": "Reverted. Reboot to finish.",
                        wizard.FAILED: "Failed (see the log). The reboot is still needed for the earlier change."
                        }.get(self.results.get(step.id), "Reboot to finish.")
            status_row = Gtk.Box(spacing=8)
            status_row.append(Gtk.Image(icon_name=step_model.ICONS[key]))
            status_row.append(label(note, ["dim-label"]))
            self.spinner = Gtk.Spinner(visible=False)
            status_row.append(self.spinner)
            box.append(status_row)
            if step.id == "system-update" and step.id in self.reboot and self.new_kernel:
                box.append(label("A new kernel was installed. Rebooting before the hardware fixes is safest.", ["reboot-note"]))
            elif self.kernel_unbooted() and step.phase == wizard.HARDWARE_PHASE:
                box.append(label("A new kernel was installed but not started yet. Rebooting before this fix is safest.", ["reboot-note"]))
            if step.options:
                box.append(self.options_group(step))
            more = Adw.PreferencesGroup()
            ex = Adw.ExpanderRow(title="More about this step")
            ex.add_row(Adw.ActionRow(title=esc(step.description or step.summary), title_lines=0))
            manual = Gtk.Button(label="Manual page", valign=Gtk.Align.CENTER)
            manual.connect("clicked", lambda _b, st=step: self.show_manual(st))
            self.page_locks.append(manual)
            mrow = Adw.ActionRow(title="Documentation")
            mrow.add_suffix(manual)
            ex.add_row(mrow)
            log = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, buffer=self.log_for(step.id),
                               top_margin=6, bottom_margin=6, left_margin=10, right_margin=10)
            log.add_css_class("log")
            sc = Gtk.ScrolledWindow(min_content_height=170)
            sc.set_child(log)
            ex.add_row(sc)
            self.log_view = log
            more.add(ex)
            box.append(more)
            ex.set_expanded(bool(self.log_for(step.id).get_char_count()))
            nxt = lambda st=step: self.go_next(st)      # noqa: E731
            actions = []
            # The buttons follow detection only (the session result words the status line, nothing more):
            #   checking -> Next, insensitive      error -> Check again, Skip, Next      n/a or gated off -> Next
            #   applied -> Next, Revert (if it has a revert script), Run again (oneshot or options)
            #   not applied -> Skip, Preview, Apply
            #   waiting for a reboot (any detection except n/a and error) -> Reboot now, Reboot later (or Continue without
            #   rebooting after a new kernel), Revert (if it has a revert script), Run again (oneshot or options), and
            #   Apply again when the last run failed and there is no Run again
            pending = step.id in self.reboot and status in (None, "applied", "not applied")
            if pending:
                actions.append(("Reboot now", self.reboot_now, "suggested-action", True))
                actions.append(("Continue without rebooting" if self.kernel_unbooted() else "Reboot later", nxt, None, True))
                if self.has_script(step, "revert"):
                    actions.append(("Revert", lambda st=step: self.confirm_revert(st), "destructive-action", True))
                if step.oneshot or step.options:
                    actions.append(("Run again", lambda st=step: self.run_with_risk(st, False), None, True))
                elif self.results.get(step.id) == wizard.FAILED:
                    actions.append(("Apply", lambda st=step: self.run_with_risk(st, False), None, True))
            elif status is None:
                actions.append(("Next", nxt, "suggested-action", False))
            elif status == "error":
                actions.append(("Check again", lambda st=step: self.recheck(st), "suggested-action", True))
                actions.append(("Skip", lambda st=step: self.skip(st), None, True))
                actions.append(("Next", nxt, None, True))
            elif not usable:
                actions.append(("Next", nxt, "suggested-action", True))
            elif status == "applied":
                actions.append(("Next", nxt, "suggested-action", True))
                if self.has_script(step, "revert"):
                    actions.append(("Revert", lambda st=step: self.confirm_revert(st), "destructive-action", True))
                if step.oneshot or step.options:
                    actions.append(("Run again", lambda st=step: self.run_with_risk(st, False), None, True))
            else:
                actions.append(("Skip", lambda st=step: self.skip(st), None, True))
                actions.append(("Preview", lambda st=step: self.run_with_risk(st, True, need_risk=False), None, True))
                actions.append(("Apply", lambda st=step: self.run_with_risk(st, False), "suggested-action" if self.is_suggested(step) else None, True))
            self.set_page(step.id, box, actions)

        def kernel_unbooted(self):
            """A kernel was installed by this session's update and the tablet has not restarted since."""
            return self.new_kernel and "system-update" in self.reboot

        def first_hardware_id(self):
            return next((s.id for s in self.steps if s.phase == wizard.HARDWARE_PHASE), None)

        @staticmethod
        def has_script(step, name):
            return os.path.isfile(step.script(name))

        def log_for(self, step_id):
            if step_id not in self.logs:
                self.logs[step_id] = Gtk.TextBuffer()
            return self.logs[step_id]

        def options_group(self, step):
            og = Adw.PreferencesGroup(title="Options")
            for opt in step.options:
                cur = self.values[step.id].get(opt.name, opt.default)
                if opt.kind == "multi":
                    ex = Adw.ExpanderRow(title=esc(opt.label), subtitle=esc(opt.describe(cur)), expanded=True)
                    sw_map = {}
                    for val, text in opt.choices:
                        sw = Adw.SwitchRow(title=esc(text))
                        sw.set_active(val in cur.split(","))
                        sw.connect("notify::active", lambda _s, _p, st=step, o=opt, m=sw_map, e=ex: self.multi_changed(st, o, m, e))
                        ex.add_row(sw)
                        sw_map[val] = sw
                        self.page_locks.append(sw)
                    og.add(ex)
                else:
                    combo = Adw.ComboRow(title=esc(opt.label))
                    combo.set_model(Gtk.StringList.new([text for _v, text in opt.choices]))
                    vals = [v for v, _t in opt.choices]
                    combo.set_selected(vals.index(cur) if cur in vals else 0)
                    combo.connect("notify::selected", lambda c, _p, st=step, o=opt, vs=vals: self.values[st.id].__setitem__(o.name, vs[c.get_selected()]))
                    og.add(combo)
                    self.page_locks.append(combo)
            return og

        def multi_changed(self, step, opt, sw_map, expander):
            picked = [v for v, sw in sw_map.items() if sw.get_active()]
            self.values[step.id][opt.name] = ",".join(picked)
            expander.set_subtitle(esc(opt.describe(",".join(picked))))

        # ---- navigation -----------------------------------------------------------------------
        def on_list_activated(self, _lb, row):
            if self.busy:
                return
            self.show_step(row.step)
            if self.split_view.get_collapsed():
                self.split_view.set_show_sidebar(False)

        def go_relative(self, delta):
            if self.busy:
                return
            if self.current_step_id == "finish":
                target = self.neighbour(self.steps[-1], 0, include_self=True)
            elif self.current_step_id in self.row_widgets:
                target = self.neighbour(self.step_by_id(self.current_step_id), delta)
            else:
                target = None
            if target is not None:
                self.show_step(target)

        def neighbour(self, step, delta, include_self=False):
            """The next (delta 1) or previous (-1) step that is not known to be not applicable, or None."""
            i = self.steps.index(step) + (0 if include_self else delta)
            while 0 <= i < len(self.steps):
                if self.detected.get(self.steps[i].id) != "n/a":
                    return self.steps[i]
                i += delta if delta else -1
            return None

        def go_next(self, step):
            target = self.neighbour(step, 1)
            if target is None:
                self.show_finish()
            else:
                self.show_step(target)

        def skip(self, step):
            if not self.busy:
                if self.results.get(step.id) != wizard.DONE:
                    self.results[step.id] = step_model.SKIPPED       # also replaces an earlier failed or reverted
                self.go_next(step)

        def recheck(self, step):
            if not self.busy:
                self.detected.pop(step.id, None)
                self.pool.request(step.id, step)
                self.refresh_list()
                self.show_step(step)

        # ---- docs viewer ----------------------------------------------------------------------
        def show_manual(self, step):
            topics = self.core.doc_topics(self.fixes)
            own = next((t for t in topics if t[0] == step.id), None)
            if own is not None:
                self.push_doc(own[1], own[2], own[3])
            else:
                wiz = next(t for t in topics if t[0] == "wizard")
                self.push_doc(step.title, wiz[2], wiz[3], find=f"{step.id} - {step.title}")   # the step's heading in WIZARD.md

        def show_limitations(self, *_):
            topic = self.core.find_topic(self.fixes, "limitations")
            self.push_doc("Known limitations", topic[2], topic[3])

        def push_doc(self, title, path, url, find=None):
            text = self.core.read_doc(path)
            if text is None:
                text = f"# Not found\n\n{os.path.relpath(path, self.core.ROOT)} is missing. The page is online:\n\n{url}\n"
            tv = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD,
                              left_margin=20, right_margin=20, top_margin=16, bottom_margin=24)
            self.fill_doc(tv.get_buffer(), text)
            sc = Gtk.ScrolledWindow()
            sc.set_child(tv)
            target = None
            if find:
                found = tv.get_buffer().get_start_iter().forward_search(find, 0, None)
                if found:
                    target = tv.get_buffer().create_mark(None, found[0], True)
            if target is not None:
                GLib.idle_add(lambda: (tv.scroll_to_mark(target, 0.0, True, 0.0, 0.0), False)[1])
            hb = Adw.HeaderBar()
            hb.pack_end(Gtk.LinkButton.new_with_label(url, "Open on GitHub"))
            tb = Adw.ToolbarView()
            tb.add_top_bar(hb)
            tb.set_content(sc)
            page = Adw.NavigationPage(title=title)      # no tag: a second page may open while the first is still closing
            page.set_child(tb)
            self.nav.push(page)

        def fill_doc(self, buf, text):
            """Show the Markdown blocks in a TextBuffer with headings, bold, code and bullets."""
            buf.create_tag("h1", weight=700, scale=1.45, pixels_below_lines=8)
            buf.create_tag("h2", weight=700, scale=1.2, pixels_above_lines=18, pixels_below_lines=4)
            buf.create_tag("bold", weight=700)
            buf.create_tag("code", family="monospace", background="#00000040")
            buf.create_tag("codeblock", family="monospace", left_margin=24, pixels_above_lines=2, wrap_mode=Gtk.WrapMode.NONE)
            buf.create_tag("item", left_margin=26, indent=-14, pixels_above_lines=3)
            buf.create_tag("para", pixels_above_lines=6)

            def put(txt, *tags):
                buf.insert_with_tags_by_name(buf.get_end_iter(), txt, *tags)

            def inline(txt, *base):
                for seg, st in self.core.inline_segments(txt):
                    put(seg, *(base + ((st,) if st else ())))

            for kind, body in self.core.md_blocks(text):
                if kind in ("h1", "h2", "h3"):
                    put(body.replace("`", "") + "\n", "h1" if kind == "h1" else "h2")
                elif kind == "bullet":
                    put("\u2022  ", "item")
                    inline(body, "item")
                    put("\n", "item")
                elif kind.startswith("number:"):
                    put(kind.split(":")[1] + ".  ", "item")
                    inline(body, "item")
                    put("\n", "item")
                elif kind == "code":
                    put(body + "\n", "codeblock")
                else:
                    inline(body, "para")
                    put("\n", "para")

        def show_about(self, *_):
            if hasattr(Adw, "AboutDialog"):
                dlg = Adw.AboutDialog(application_name="tabify-GalaxyTPS", developer_name="b-kailash",
                                      comments="Setup and fixes for the Samsung Galaxy TabPro S on Fedora.",
                                      website="https://github.com/b-kailash/tabify-GalaxyTPS")
                dlg.present(self)
            else:
                dlg = Adw.AboutWindow(transient_for=self, application_name="tabify-GalaxyTPS", developer_name="b-kailash",
                                      comments="Setup and fixes for the Samsung Galaxy TabPro S on Fedora.",
                                      website="https://github.com/b-kailash/tabify-GalaxyTPS")
                dlg.present()

        # ---- running a step -------------------------------------------------------------------
        def run_with_risk(self, step, preview, need_risk=True):
            if self.busy:
                return
            if preview or not need_risk or self.risk_ok:
                self.run(step, "apply", preview)
                return

            def go(response):
                if response == "go":
                    self.risk_ok = True
                    self.run(step, "apply", False)
            self.ask(self.core.WARNING_TITLE, self.core.WARNING_BODY,
                     [("cancel", "Cancel"), ("go", "I understand - continue")], "cancel", destructive="go", on_response=go)

        def confirm_revert(self, step):
            if self.busy:
                return

            def go(response):
                if response == "go":
                    self.run(step, "revert", False)
            self.ask(f"Undo \"{step.title}\"?",
                     "This runs the step's undo with its default options. Settings you changed in the step are not kept.",
                     [("cancel", "Cancel"), ("go", "Undo")], "cancel", destructive="go", on_response=go)

        def run(self, step, action, preview):
            """A dry-run preview and non-root steps start at once; any other root run first makes sure sudo works
            (asking once, in this window)."""
            if self.busy:
                return
            if not is_dry_run(step, preview) and step.root and gate_on():
                self.authorise(lambda: self.start_run(step, action, preview))
            else:
                self.start_run(step, action, preview)

        # ---- getting root (Phase 6) -------------------------------------------------------------
        def auth_live(self, token):
            return self.authing and token == self.auth_id and not self.pool.closed

        def end_auth(self):
            self.authing, self.busy = False, False
            self.apply_busy_state()
            self.update_chrome()

        def authorise(self, on_ready, on_abort=None):
            """check() in a worker; ok runs on_ready, a password is asked for in a dialog. Everything in between is busy."""
            self.busy, self.authing = True, True
            self.auth_id += 1
            token = self.auth_id
            self.title_widget.set_subtitle("Checking permission")
            self.apply_busy_state()

            def work():
                try:
                    res = elevate.check()
                except Exception:                      # noqa: BLE001  fixed text only: an exception's own text is never shown
                    res = elevate.Result(elevate.UNUSABLE, elevate.INTERNAL_ERROR)
                GLib.idle_add(self.auth_checked, token, res, on_ready, on_abort)
            threading.Thread(target=work, daemon=True).start()

        def auth_stop(self, message, on_abort):
            """Leave the authorisation with a message; nothing runs."""
            self.end_auth()
            self.ask("Cannot get administrator rights", message, [("ok", "OK")], "ok",
                     on_response=lambda _r: on_abort() if on_abort else None)

        def auth_checked(self, token, res, on_ready, on_abort):
            if not self.auth_live(token):
                return False
            if res.code == elevate.OK:
                self.end_auth()
                on_ready()
            elif res.code == elevate.NEEDS_PASSWORD:
                if self.locked_at is not None and now() - self.locked_at >= LOCK_SECONDS:
                    self.wrong_passwords, self.locked_at = 0, None      # the wait is over: offer the dialog again
                if self.wrong_passwords >= MAX_WRONG_PASSWORDS:
                    self.auth_stop("Two wrong passwords were already entered. More could lock the account. "
                                   "Use a terminal, or wait at least 10 minutes and try again.", on_abort)
                else:
                    self.ask_password(token, on_ready, on_abort)
            else:
                self.auth_refused(res, on_abort)
            return False

        def lock_out(self):
            """No more password offers for a while: the counter is at its limit and the time is stamped, so it decays."""
            self.wrong_passwords, self.locked_at = MAX_WRONG_PASSWORDS, now()

        def auth_refused(self, res, on_abort):
            if res.text == elevate.INTERNAL_ERROR:
                self.auth_stop("Something went wrong while checking sudo. Nothing was changed. Run the steps from a terminal instead.",
                               on_abort)
            elif res.code == elevate.LOCKED:
                self.lock_out()
                self.auth_stop("The account is locked after too many wrong passwords. Wait at least 10 minutes and try again, or use a terminal."
                               + (f"\n\n{res.text}" if res.text else ""), on_abort)
            elif res.code == elevate.NOT_ALLOWED:
                self.auth_stop("This account may not run administrator commands with sudo."
                               + (f"\n\n{res.text}" if res.text else ""), on_abort)
            elif res.code == elevate.TIMEOUT:
                self.auth_stop("sudo did not answer in time. Nothing was changed.", on_abort)
            else:
                self.auth_stop("sudo gave an answer this window does not understand. Nothing was changed."
                               + (f"\n\n{res.text}" if res.text else ""), on_abort)

        def ask_password(self, token, on_ready, on_abort, note=""):
            body = ("Enter your password to let this step change the system. It is given to sudo once and is not kept."
                    + (f"\n\n{note}" if note else ""))

            def got(rid, password):
                self.warn_dialog = None
                if not self.auth_live(token):
                    return
                if rid != "ok":
                    self.end_auth()
                    if on_abort:
                        on_abort()
                    return
                if not password:                              # an empty password is never a try
                    self.ask_password(token, on_ready, on_abort, note)
                    return
                self.title_widget.set_subtitle("Checking the password")

                def work():
                    try:
                        res = elevate.prime(password)
                        if res.code == elevate.OK:
                            after = elevate.check()           # prime ok but sudo still asks: say so, no retry loop
                            if after.code != elevate.OK:
                                res = elevate.Result(elevate.UNUSABLE, "sudo accepted the password but still asks for it before each "
                                                     "command (timestamp_timeout=0, requiretty or !visiblepw in the sudoers "
                                                     "settings?). " + after.text)
                    except Exception:                         # noqa: BLE001  fixed text only: it could name a password character
                        res = elevate.Result(elevate.UNUSABLE, elevate.INTERNAL_ERROR)
                    GLib.idle_add(self.prime_done, token, res, on_ready, on_abort)
                threading.Thread(target=work, daemon=True).start()
            dlg, entry = password_dialog(Adw, Gtk, self, "Administrator password", body, got)
            self.warn_dialog, self.password_entry = dlg, entry

        def prime_done(self, token, res, on_ready, on_abort):
            if not self.auth_live(token):
                return False
            if res.code == elevate.OK:
                self.wrong_passwords, self.locked_at = 0, None
                self.end_auth()
                on_ready()
            elif res.code == elevate.WRONG_PASSWORD:
                self.wrong_passwords += 1
                if self.wrong_passwords >= MAX_WRONG_PASSWORDS:
                    self.lock_out()
                    self.auth_stop("That password was wrong again. No more tries are offered, because repeated wrong "
                                   "passwords can lock the account. Use a terminal, or wait at least 10 minutes and try again.", on_abort)
                else:
                    self.ask_password(token, on_ready, on_abort,
                                      "That password was wrong. Repeated wrong passwords can lock the account.")
            else:
                self.auth_refused(res, on_abort)
            return False

        def start_run(self, step, action, preview):
            self.busy, self.running_id = True, step.id
            self.log_for(step.id).set_text("")
            self.apply_busy_state()
            self.title_widget.set_subtitle(f"Running: {step.title}")
            values = dict(self.values[step.id]) if action == "apply" else step.defaults()
            threading.Thread(target=self.worker, args=(step, values, action, preview), daemon=True).start()

        def append(self, step_id, text):
            def _do():
                buf = self.log_for(step_id)
                buf.insert(buf.get_end_iter(), text)
                mark = buf.get_mark("end")
                if mark is None:
                    mark = buf.create_mark("end", buf.get_end_iter(), False)
                else:
                    buf.move_mark(mark, buf.get_end_iter())
                if self.current_step_id == step_id and getattr(self, "log_view", None) is not None:
                    self.log_view.scroll_to_mark(mark, 0, False, 0, 0)
                return False
            GLib.idle_add(_do)

        def worker(self, step, values, action, preview):
            """Runs in a thread: no widget calls here, only GLib.idle_add. finish_run is always posted."""
            rc, expired, kernel, head = -1, False, None, elevate.OutputHead()
            say = lambda text: self.append(step.id, text)    # noqa: E731  (append hands over to the main loop)

            def collect(text):
                head.add(text)
                say(text)
            try:
                say("-- {}: {} --\n".format("preview" if preview else ("applying" if action == "apply" else "undoing"), step.title))
                elev = elevate.elevator() if gate_on() else "pkexec"
                rc = (run_step_hook or wizard.run_step)(self.core, step, values, action, preview=preview,
                                                        elevator=elev or "pkexec", on_output=collect)
                expired = (isinstance(elev, list) and step.root and not is_dry_run(step, preview)
                           and elevate.is_expiry(rc, head.text()))
                if rc == 0 and not expired and not preview and action == "apply" and step.id == "system-update":
                    kernel = kernel_after_boot()               # rpm runs here, on the worker, never on the UI thread
            except BaseException as exc:                      # never leave the window stuck in "busy" (a SystemExit in a hook too)
                say(f"!! unexpected error: {exc}\n")
                rc = -1
            finally:
                GLib.idle_add(self.finish_run, step, values, action, preview, rc, expired, kernel)

        def finish_run(self, step, values, action, preview, rc, expired=False, kernel=None):
            """Main loop. Resets busy first. After "Close anyway" (pool closed) only the saved progress is updated:
            a step that finishes later must still be recorded, or the next launch would show the wrong page."""
            self.busy, self.running_id = False, None
            gone = self.pool.closed
            say = (lambda text: None) if gone else (lambda text: self.append(step.id, text))
            if expired:
                say("!! Your authorisation expired before the step started. Nothing was changed. Try again. --\n")
            elif preview:
                say("-- preview finished; nothing was changed --\n" if rc == 0 else f"!! preview failed (exit code {rc}) --\n")
            elif action == "apply":
                self.results[step.id] = wizard.DONE if rc == 0 else wizard.FAILED
                if rc == 0:
                    if step.reboot and self.reboot_needed_after_apply(step, kernel):
                        self.mark_pending(step)
                    self.relogin = self.relogin or step.id == "on-screen-keyboard"
                    self.state.setdefault("steps", {})[step.id] = {"options": values, "time": time.strftime("%Y-%m-%d %H:%M"),
                                                                   "result": wizard.DONE}
                    self.saved_done.add(step.id)
                    self.save(gone)
                    say("-- finished OK --\n")
                else:
                    say(f"!! failed (exit code {rc}). You can fix the problem and apply again, or skip. --\n")
            else:
                if rc == 0:
                    self.results[step.id] = "reverted"
                    if step.reboot:
                        self.mark_pending(step)
                    self.state.get("steps", {}).pop(step.id, None)
                    self.saved_done.discard(step.id)
                    self.save(gone)
                    say("-- undone --\n")
                else:
                    self.results[step.id] = wizard.FAILED
                    say(f"!! undo failed (exit code {rc}) --\n")
            if self.held:
                self.held = False
                self.app.release()
            if gone:
                return False
            if not preview:
                self.detected.pop(step.id, None)
                self.pool.request(step.id, step)
            self.show_step(step)
            return False

        def reboot_needed_after_apply(self, step, kernel):
            """Only `system-update` can finish without needing a reboot: no kernel was installed after this boot started
            (`kernel` is the worker's answer: True, False, or None for unknown, and unknown counts as needed). The answer
            is recorded here, so the card does not change while it is open."""
            if step.id != "system-update":
                return True
            if kernel:
                self.new_kernel = True
            return kernel is not False or self.new_kernel

        def mark_pending(self, step):
            """This step waits for a reboot: remember it for the session and, with this boot's id, for a relaunch."""
            self.reboot.add(step.id)
            boot = current_boot_id()
            if boot:
                self.state.setdefault("reboot_pending", {})[step.id] = boot

        def save(self, quiet=False):
            """quiet is for a window that is already closed (no widget may be touched): the failure goes to stderr then."""
            if not wizard.save_state(self.core, self.state):
                if quiet:
                    print("warning: could not save the wizard's progress after the window was closed", file=sys.stderr)
                else:
                    self.toasts.add_toast(Adw.Toast(title="Could not save the wizard's progress"))

        def reboot_now(self):
            """Probe `systemctl reboot --no-ask-password`; only an authorisation failure leads to the sudo dialog and
            a `sudo -n` retry. `rebooting` stays set for the whole path, so the close and second-launch guards hold."""
            if self.rebooting or self.busy:
                return
            self.rebooting = True
            self.save(False)                                    # the marker and progress are on disk first; a failure shows a toast
            self.apply_busy_state()
            self.run_reboot(False)

        def run_reboot(self, elevated):
            sudo = elevated and gate_on()
            cmd = (list(elevate.elevator()) + reboot_command) if sudo else (reboot_command + ([] if elevated else ["--no-ask-password"]))

            def work():
                ok, msg, text = False, "", ""
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=REBOOT_TIMEOUT, check=False,
                                       env=dict(os.environ, LC_ALL="C", LANGUAGE="C"))
                    text = ((r.stderr or "") + (r.stdout or "")).strip()
                    ok, msg = r.returncode == 0, (r.stderr or "").strip()
                except subprocess.TimeoutExpired:
                    msg = "Reboot timed out"
                except OSError as exc:
                    msg = str(exc)
                GLib.idle_add(self.reboot_tried, ok, msg, text, elevated)
            threading.Thread(target=work, daemon=True).start()

        def reboot_tried(self, ok, msg, text, elevated):
            if not ok and not elevated and not self.pool.closed and elevate.is_auth_error(text):
                if gate_on():
                    self.authorise(lambda: self.run_reboot(True), on_abort=self.reboot_aborted)
                else:
                    self.run_reboot(True)                       # no sudo: the plain command, as before (polkit may ask)
                return False
            return self.reboot_done(ok, msg)

        def reboot_aborted(self):
            self.rebooting = False
            if not self.pool.closed:
                self.apply_busy_state()

        def reboot_done(self, ok, msg):
            self.rebooting = False
            if self.pool.closed:
                return False
            if ok:
                (quit_hook or self.app.quit)()
                return False
            self.apply_busy_state()
            text = ("Could not reboot: " + msg) if msg and msg != "Reboot timed out" else (msg or "Could not reboot")
            self.toasts.add_toast(Adw.Toast(title=esc(text)))
            return False

        def on_close_request(self, _w):
            """Closing while a root step runs (or a reboot is starting) would leave it unattended."""
            if self.authing:                                    # nothing has changed yet: stop the prime and close
                self.auth_id += 1
                self.authing, self.busy, self.rebooting = False, False, False
                elevate.cancel()
                return False
            if not (self.busy or self.rebooting) or self.close_confirmed:
                return False
            if self.rebooting:
                self.ask("The reboot is starting", "Wait a moment: the system is about to restart.", [("wait", "Keep waiting")], "wait")
                return True

            def respond(response):
                self.close_dialog_open = False
                if response == "close":
                    self.close_confirmed = True
                    if self.busy and not self.held:
                        self.held = True                      # keep the process alive until finish_run has saved the result
                        self.app.hold()
                    self.close()
            if self.close_dialog_open:                           # a second close request while the question is showing
                return True
            self.close_dialog_open = True
            self.ask("A step is still running",
                     "Closing now leaves the running change unattended. It will carry on in the background "
                     "and you will not see whether it finishes. Wait for it unless you must stop.",
                     [("wait", "Keep waiting"), ("close", "Close anyway")], "wait", destructive="close", on_response=respond)
            return True

        # ---- screenshots ----------------------------------------------------------------------
        @staticmethod
        def snap(widget, path, scale=2):
            w, h = widget.get_width(), widget.get_height()
            snapshot = Gtk.Snapshot.new()
            snapshot.scale(scale, scale)
            Gtk.WidgetPaintable.new(widget).snapshot(snapshot, w, h)
            node = snapshot.to_node()
            area = Graphene.Rect().init(0, 0, w * scale, h * scale)
            widget.get_native().get_renderer().render_texture(node, area).save_to_png(path)

        def run_shots(self, outdir):
            os.makedirs(outdir, exist_ok=True)
            by_id = {s.id: s for s in self.steps}
            pick = lambda *ids: next((by_id[i] for i in ids if i in by_id), self.steps[0])   # noqa: E731
            shot = lambda name: self.snap(self, os.path.join(outdir, name))                  # noqa: E731

            def ready():
                if self.pool.busy:
                    raise RuntimeError("the steps are still being checked in the background; retrying")

            def close_docs():
                self.nav.pop()

            seq = [
                (lambda: (ready(), self.show_welcome()), True), (lambda: shot("window-welcome.png"), True),
                (lambda: self.show_step(pick("repos")), False), (lambda: shot("window-step.png"), True),
                (lambda: self.show_step(pick("audio-speakers", "accel-rotation")), False), (lambda: shot("window-hardware.png"), True),
                (lambda: self.show_step(pick("remove-software")), False), (lambda: shot("window-options.png"), True),
                (lambda: self.show_manual(pick("audio-speakers", "accel-rotation")), False), (lambda: shot("window-manual.png"), True),
                (close_docs, False),
                (lambda: self.show_limitations(), False), (lambda: shot("window-limitations.png"), True), (close_docs, False),
                (lambda: self.show_all_set(), False), (lambda: shot("window-all-set.png"), True),
                (lambda: self.show_finish(), False), (lambda: shot("window-finish.png"), True),
                (lambda: self.app.quit(), False),
            ]
            delay = int(os.environ.get("TABPRO_SHOT_DELAY_MS", "2500"))
            tries = {}

            def run(i):
                try:
                    seq[i][0]()
                except Exception as exc:                  # a page not rendered yet: look again a few times
                    tries[i] = tries.get(i, 0) + 1
                    if tries[i] < 4:
                        GLib.timeout_add(delay, run, i)
                        return False
                    import sys
                    print(f"screenshot step {i} failed: {exc}", file=sys.stderr)
                if i + 1 < len(seq):
                    GLib.timeout_add(delay, run, i + 1)
                return False
            run(0)

    def GObject_BIDIRECTIONAL():                  # noqa: N802  (a flag, named like the GObject constant)
        from gi.repository import GObject
        return GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE

    def page_index(win):
        ids = [s.id for s in win.steps]
        return ids.index(win.current_step_id) if win.current_step_id in ids else None

    Window.install_css = staticmethod(install_css)
    _classes["Window"] = Window
    _classes["modules"] = (Adw, Gio, GLib, Gtk)
    return Window


def run(core, args, fixes, steps, state, start=None):
    """Open the window and run the application. Raises GuiUnavailable when GTK or libadwaita is missing."""
    Window = build_window_class()
    Adw, Gio, GLib, _Gtk = _classes["modules"]
    shots = getattr(args, "screenshot_dir", None)
    flags = Gio.ApplicationFlags.DEFAULT_FLAGS
    app = Adw.Application(application_id=APP_ID + (".screenshots" if shots else ""), flags=flags)

    main_window = []

    def on_start_page(_action, param):
        win = main_window[0] if main_window else None
        if win is None or win.pool.closed:                  # no window, or it was closed: nothing to show
            return
        win.present()
        if win.busy or win.rebooting or win.dialog_open():
            win.toasts.add_toast(Adw.Toast(title="Finish the current step first"))
            return
        if param.get_string() == "hardware":
            first = next((s for s in win.steps if s.phase == wizard.HARDWARE_PHASE), win.steps[0])
            win.show_step(first)

    def on_activate(application):
        if main_window:                                    # a second launch handed over to this window
            main_window[0].present()
            return
        Window.install_css()
        win = Window(application, core, args, fixes, steps, state, start=start)
        main_window.append(win)
        win.present()
        if shots:
            GLib.timeout_add(2500, lambda: (win.run_shots(shots), False)[1])

    act = Gio.SimpleAction.new("start-page", GLib.VariantType.new("s"))
    act.connect("activate", on_start_page)
    app.add_action(act)
    app.connect("activate", on_activate)
    if not shots:
        app.register()
        if app.get_is_remote():                            # a window is already open: hand over, change nothing in it
            if getattr(args, "only", None) or getattr(args, "skip", None) or getattr(args, "force", False):
                print("A setup window is already open; its step selection was kept.", flush=True)
            app.activate_action("start-page", GLib.Variant.new_string(start or "welcome"))
            conn = app.get_dbus_connection()
            if conn is not None:                           # the request is queued: send it before this process exits
                conn.flush_sync(None)
            return 0
    return app.run([])
