"""Exercise the update CLI with real Git repositories and fake system commands."""

import os
import json
import contextlib
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/config-update.py"
UPSTREAM = "https://github.com/AldogPlays/nixos-config.git"
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("config_update", SCRIPT)
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.upstream = self.root / "upstream"
        self.checkout = self.root / "checkout"
        self.git("init", "-b", "main", str(self.upstream))
        self.git("-C", str(self.upstream), "config", "user.name", "Test")
        self.git("-C", str(self.upstream), "config", "user.email", "test@example.invalid")
        (self.upstream / "flake.nix").write_text("first\n")
        (self.upstream / "flake.lock").write_text("{}\n")
        self.commit("first")
        self.git("clone", str(self.upstream), str(self.checkout))
        self.original = self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout.strip()
        (self.upstream / "flake.nix").write_text("second\n")
        self.commit("second")
        self.latest = self.git("-C", str(self.upstream), "rev-parse", "HEAD").stdout.strip()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "commands"
        for name in ("nix", "sudo", "nixos-rebuild"):
            script = self.bin / name
            script.write_text(
                "#!/bin/sh\n"
                'echo "${0##*/} $*" >> "$UPDATE_TEST_LOG"\n'
                'if [ "${UPDATE_TEST_FAIL_BUILD:-}" = 1 ] && [ "$1" = build ]; then exit 1; fi\n'
                'if [ "$1" = store ]; then echo "$UPDATE_TEST_PROJECT"; fi\n'
                'if [ "$1" = build ] && [ -n "${UPDATE_TEST_SAVE_STAGE:-}" ]; then\n'
                '  for arg; do case "$arg" in path:*#*)\n'
                '    source=${arg#path:}; source=${source%%#*}\n'
                '    cp -a "$source" "$UPDATE_TEST_SAVE_STAGE"\n'
                '  esac; done\n'
                'fi\n'
            )
            script.chmod(0o755)
        self.env = dict(
            os.environ,
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0=f"url.{self.upstream}.insteadOf",
            GIT_CONFIG_VALUE_0=UPSTREAM,
            UPDATE_TEST_LOG=str(self.log),
        )

    def git(self, *args):
        return subprocess.run(
            ["git", *args], check=True, capture_output=True, text=True,
        )

    def commit(self, message):
        self.git("-C", str(self.upstream), "add", ".")
        self.git("-C", str(self.upstream), "commit", "-m", message)

    def update(self, *args, **env):
        return subprocess.run(
            [shutil.which("python3"), str(SCRIPT), "--directory", str(self.checkout), *args],
            env=self.env | env, capture_output=True, text=True,
        )

    def test_preview_leaves_checkout_and_system_unchanged(self):
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout.strip(), self.original)
        self.assertEqual((self.checkout / "flake.nix").read_text(), "first\n")
        commands = self.log.read_text()
        self.assertIn("flake check", commands)
        self.assertIn("build", commands)
        self.assertNotIn("sudo", commands)

    def test_dirty_checkout_preserves_tracked_and_untracked_files(self):
        (self.checkout / "flake.nix").write_text("my edit\n")
        (self.checkout / "personal.nix").write_text("my file\n")
        result = self.update("--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Local changes", result.stderr)
        self.assertEqual((self.checkout / "flake.nix").read_text(), "my edit\n")
        self.assertEqual((self.checkout / "personal.nix").read_text(), "my file\n")
        self.assertFalse(self.log.exists())

    def test_unpublished_commits_are_not_merged_or_activated(self):
        self.git("-C", str(self.checkout), "-c", "user.name=Test", "-c",
                 "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "local")
        local = self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout
        result = self.update("--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unpublished or divergent", result.stderr)
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout, local)
        self.assertFalse(self.log.exists())

    def test_failed_build_never_advances_or_activates(self):
        result = self.update("--apply", UPDATE_TEST_FAIL_BUILD="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout.strip(), self.original)
        self.assertNotIn("sudo", self.log.read_text())

    def test_apply_fast_forwards_only_after_build_and_keeps_previous_source(self):
        result = self.update("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout.strip(), self.latest)
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse",
                                  "refs/nixos-config/updates/" + self.original).stdout.strip(), self.original)
        commands = self.log.read_text()
        self.assertLess(commands.index("flake check"), commands.index("build"))
        self.assertLess(commands.index("build"), commands.index("sudo"))
        self.assertIn("nixos-rebuild switch --flake path:", commands)

    def portable_host(self):
        self.host = self.root / "host"
        self.host.mkdir()
        (self.host / "flake.nix").write_text('{\n  inputs.project.url = "path:/nix/store/previous-source";\n  outputs = {};\n}\n')
        (self.host / "flake.lock").write_text('{}\n')
        (self.host / "project-host.json").write_text(json.dumps({
            "bootstrapSchema": 1, "username": "alex", "stateVersion": "25.11",
            "packetTracerEnable": False, "themeSelection": {"preset": "latte"},
        }))
        (self.host / "project-host.nix").write_text("my host module\n")
        (self.host / "project-hardware.nix").write_text("my disk UUIDs\n")
        (self.host / "extra.nix").write_text("my extra module\n")

    def test_generated_host_preview_preserves_hardware_preferences_and_custom_modules(self):
        self.portable_host()
        original = {p.name: p.read_bytes() for p in self.host.iterdir()}
        saved = self.root / "saved-stage"
        result = self.update("--directory", str(self.host),
                             UPDATE_TEST_PROJECT=str(self.upstream), UPDATE_TEST_SAVE_STAGE=str(saved))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({p.name: p.read_bytes() for p in self.host.iterdir()}, original)
        for name in ("project-host.json", "project-host.nix", "project-hardware.nix", "extra.nix"):
            self.assertEqual((saved / name).read_bytes(), original[name])
        self.assertIn("path:" + str(self.upstream), (saved / "flake.nix").read_text())
        self.assertIn("flake update project", self.log.read_text())
        self.assertNotIn("sudo", self.log.read_text())

    def test_generated_host_symlink_is_rejected_before_writing(self):
        self.portable_host()
        target = self.root / "original-flake"
        (self.host / "flake.nix").rename(target)
        (self.host / "flake.nix").symlink_to(target)
        original = target.read_bytes()
        result = self.update("--directory", str(self.host))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("symlinks", result.stderr)
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse(self.log.exists())

    def test_upstream_new_file_never_overwrites_ignored_local_content(self):
        (self.checkout / ".git/info/exclude").write_text(".env\n")
        (self.checkout / ".env").write_text("local value\n")
        (self.upstream / ".env").write_text("upstream value\n")
        self.commit("add previously ignored path")
        result = self.update("--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.checkout / ".env").read_text(), "local value\n")
        self.assertEqual(self.git("-C", str(self.checkout), "rev-parse", "HEAD").stdout.strip(), self.original)
        self.assertNotIn("sudo", self.log.read_text())

    def portable_command(self, command, *arguments):
        name = Path(command).name
        self.commands.append((name, arguments))
        if name in ("cp", "install", "mv"):
            subprocess.run([name, *map(str, arguments)], check=True)
        else:
            self.assertEqual(name, "nixos-rebuild")
            self.assertIn("/host#nixos", arguments[-1])
            self.assertNotEqual(arguments[-1], str(self.host) + "#nixos")

    def apply_portable(self, command):
        self.commands = []
        with (
            mock.patch.dict(os.environ, self.env | {"UPDATE_TEST_PROJECT": str(self.upstream)}),
            mock.patch.object(updater.bootstrap, "privileged", side_effect=command),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            updater.main(["--directory", str(self.host), "--apply"])

    def test_generated_host_apply_uses_validated_snapshot_and_preserves_backup(self):
        self.portable_host()
        original = {p.name: p.read_bytes() for p in self.host.iterdir()}
        self.apply_portable(self.portable_command)
        backup = next(self.root.glob("host.pre-project-*"))
        self.assertEqual({p.name: p.read_bytes() for p in backup.iterdir()}, original)
        for name in ("project-host.json", "project-host.nix", "project-hardware.nix", "extra.nix"):
            self.assertEqual((self.host / name).read_bytes(), original[name])
        self.assertEqual(self.commands[-1][0], "nixos-rebuild")

    def test_generated_host_edit_during_privileged_preparation_stops_publication(self):
        self.portable_host()

        def edit_while_preparing(command, *arguments):
            self.portable_command(command, *arguments)
            if Path(command).name == "cp":
                (self.host / "project-host.nix").write_text("concurrent edit\n")

        with self.assertRaisesRegex(ValueError, "changed during"):
            self.apply_portable(edit_while_preparing)
        self.assertEqual((self.host / "project-host.nix").read_text(), "concurrent edit\n")
        self.assertFalse(any(name in ("mv", "nixos-rebuild") for name, _ in self.commands))


if __name__ == "__main__":
    unittest.main()
