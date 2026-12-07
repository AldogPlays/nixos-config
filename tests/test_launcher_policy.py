"""Writable launcher edits through the command's file interface."""

import configparser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).parents[1] / "scripts/launcher-policy.py"


class LauncherPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.entries = self.root / "applications"
        self.entries.mkdir()
        self.policy = self.root / "policy.json"
        self.policy.write_text(json.dumps({
            "net.lutris.ea-app-1.desktop": {
                "settings": {"GenericName": "EA games"},
                "backupSuffix": ".before-launcher-policy",
            },
        }))

    def apply(self):
        subprocess.run([
            sys.executable, str(SCRIPT), "--policy", str(self.policy),
            str(self.entries),
        ], check=True)

    def test_description_preserves_launch_fields_and_first_edit_backup(self):
        entry = self.entries / "net.lutris.ea-app-1.desktop"
        original = (
            "[Desktop Entry]\nType=Application\nName=EA App\n"
            "Exec=lutris lutris:rungameid/1 %U\nMimeType=x-scheme-handler/lutris;\n"
            "X-User-Preference=keep me\nActions=Configure;\n\n"
            "[Desktop Action Configure]\nName=Configure\nExec=lutris -c\n"
        )
        entry.write_text(original)
        self.apply()
        result = configparser.ConfigParser(interpolation=None)
        result.optionxform = str
        result.read(entry)
        self.assertEqual(result["Desktop Entry"]["GenericName"], "EA games")
        self.assertEqual(result["Desktop Entry"]["Exec"], "lutris lutris:rungameid/1 %U")
        self.assertEqual(result["Desktop Entry"]["MimeType"], "x-scheme-handler/lutris;")
        self.assertEqual(result["Desktop Entry"]["X-User-Preference"], "keep me")
        self.assertEqual(result["Desktop Action Configure"]["Exec"], "lutris -c")
        self.assertEqual(entry.with_name(entry.name + ".before-launcher-policy").read_text(), original)

    def test_repeated_application_keeps_backup_and_leaves_matching_entry_untouched(self):
        entry = self.entries / "net.lutris.ea-app-1.desktop"
        original = "[Desktop Entry]\nName=EA App\nExec=lutris\n"
        entry.write_text(original)
        self.apply()
        changed = entry.read_bytes()
        modified = entry.stat().st_mtime_ns
        self.apply()
        self.assertEqual(entry.read_bytes(), changed)
        self.assertEqual(entry.stat().st_mtime_ns, modified)
        # A later export can replace its description without replacing my backup.
        entry.write_text(original + "GenericName=Updated by Lutris\n")
        self.apply()
        self.assertEqual(entry.with_name(entry.name + ".before-launcher-policy").read_text(), original)
        self.assertIn("GenericName=EA games", entry.read_text())

    def test_missing_exports_are_skipped_without_creating_launchers(self):
        unrelated = self.entries / "personal.desktop"
        unrelated.write_text("[Desktop Entry]\nName=Personal\n")
        self.apply()
        self.assertEqual(list(self.entries.iterdir()), [unrelated])
        self.assertEqual(unrelated.read_text(), "[Desktop Entry]\nName=Personal\n")
        self.entries.rename(self.root / "old-applications")
        self.apply()
        self.assertFalse(self.entries.exists())


@unittest.skipUnless(os.environ.get("LAUNCHER_POLICY"), "packaged policy tested by flake check")
class PackagedLauncherTests(unittest.TestCase):
    def test_android_and_lutris_exports_share_the_declared_policy(self):
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            for name in [
                "waydroid.com.instagram.android", "waydroid.com.aurora.store",
                "waydroid.com.instagram.android.piko", "net.lutris.ea-app-1",
            ]:
                (directory / (name + ".desktop")).write_text(
                    "[Desktop Entry]\nType=Application\nName=App\nExec=app %U\n"
                )
            subprocess.run([os.environ["LAUNCHER_POLICY"], str(directory)], check=True)
            for name, key, value, suffix in [
                ("waydroid.com.instagram.android", "NoDisplay", "true", ".before-instagram-policy"),
                ("waydroid.com.aurora.store", "NoDisplay", "true", ".before-launcher-policy"),
                ("waydroid.com.instagram.android.piko", "GenericName", "Messages and photos", ".before-launcher-policy"),
                ("net.lutris.ea-app-1", "GenericName", "EA games", ".before-launcher-policy"),
            ]:
                with self.subTest(entry=name):
                    entry = directory / (name + ".desktop")
                    self.assertIn(f"{key}={value}", entry.read_text())
                    self.assertIn("Exec=app %U", entry.read_text())
                    self.assertTrue(entry.with_name(entry.name + suffix).is_file())


@unittest.skipUnless(os.environ.get("LAUNCHER_ENTRIES"), "store entries tested by flake check")
class StoreLauncherTests(unittest.TestCase):
    def read_entry(self, path):
        entry = configparser.ConfigParser(interpolation=None)
        entry.optionxform = str
        with Path(path).open() as source:
            entry.read_file(source)
        return {section: dict(entry[section]) for section in entry.sections()}

    def test_descriptions_and_hiding_preserve_upstream_launch_contract(self):
        directory = Path(os.environ["LAUNCHER_ENTRIES"]) / "share/applications"
        for filename, source, changes in [
            ("Alacritty.desktop", os.environ["ALACRITTY_ENTRY"], {"GenericName": "Terminal"}),
            ("org.kde.ark.desktop", os.environ["ARK_ENTRY"], {"GenericName": "", "NoDisplay": "true"}),
        ]:
            with self.subTest(entry=filename):
                expected = self.read_entry(source)
                # Native desktop-file-edit replaces translated descriptions too.
                for key in list(expected["Desktop Entry"]):
                    if key.startswith("GenericName["):
                        del expected["Desktop Entry"][key]
                expected["Desktop Entry"].update(changes)
                actual = self.read_entry(directory / filename)
                # The native editor records its version as extra metadata.
                for entry in (actual, expected):
                    entry["Desktop Entry"].pop("X-Desktop-File-Install-Version", None)
                self.assertEqual(actual, expected)

    def test_theme_selector_and_document_mime_advertisement(self):
        directory = Path(os.environ["LAUNCHER_ENTRIES"]) / "share/applications"
        selector = self.read_entry(directory / "rofi-theme-selector.desktop")["Desktop Entry"]
        self.assertEqual(selector["Exec"], "theme-menu")
        self.assertEqual(selector["Name"], "Theme Selector")
        self.assertEqual(selector["GenericName"], "Change system theme")
        office = self.read_entry(directory / "onlyoffice-desktopeditors.desktop")["Desktop Entry"]
        self.assertEqual(office["GenericName"], "Document editor")
        self.assertIn("text/rtf", office["MimeType"].split(";"))


if __name__ == "__main__":
    unittest.main()
