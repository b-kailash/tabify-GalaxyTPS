"""The Claude Code plugin files: well-formed, and no skill is allowed to run anything privileged."""
import json
import os
import re
import unittest

from test_wizard import ROOT

PLUGIN = os.path.join(ROOT, "plugins", "galaxytab")


class PluginTests(unittest.TestCase):
    def skills(self):
        base = os.path.join(PLUGIN, "skills")
        for name in sorted(os.listdir(base)):
            with open(os.path.join(base, name, "SKILL.md"), encoding="utf-8") as fh:
                yield name, fh.read()

    def test_marketplace_points_at_the_plugin(self):
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            market = json.load(fh)
        entry = market["plugins"][0]
        self.assertEqual(entry["name"], "galaxytab")
        self.assertTrue(os.path.isfile(os.path.join(ROOT, entry["source"], ".claude-plugin", "plugin.json")))

    def test_plugin_name_matches_the_command_prefix(self):
        with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["name"], "galaxytab")

    def test_every_skill_has_a_matching_name_and_a_description(self):
        found = list(self.skills())
        self.assertGreaterEqual(len(found), 3)
        for name, text in found:
            head = text.split("---")[1]
            self.assertRegex(head, r"(?m)^name: %s$" % re.escape(name))
            self.assertRegex(head, r"(?m)^description: \S")

    def test_no_skill_may_run_sudo_or_anything_that_writes(self):
        for name, text in self.skills():
            allowed = next(ln for ln in text.splitlines() if ln.startswith("allowed-tools:"))
            for banned in ("sudo", "pkexec", "dnf", "rm ", "systemctl restart", "systemctl reboot", "apply:", "revert"):
                self.assertNotIn(banned, allowed, (name, banned))

    def test_the_plugin_files_hold_no_personal_data(self):
        for dirpath, _dirs, files in os.walk(PLUGIN):
            for fn in files:
                with open(os.path.join(dirpath, fn), encoding="utf-8") as fh:
                    text = fh.read()
                for bad in ("@" + "gmail.com", "192." + "168.", "." + "casa", "/ho" + "me/"):      # not spelled out: the tree-wide privacy test
                    self.assertNotIn(bad, text, (fn, bad))


if __name__ == "__main__":
    unittest.main()
