"""Preview or apply the GitHub main configuration without discarding local work."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import bootstrap


UPSTREAM = "https://github.com/AldogPlays/nixos-config.git"


def run(*args, **kwargs):
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def git(directory, *args):
    return run("git", "-C", directory, *args, capture_output=True, text=True).stdout.strip()


def require_clean(directory, revision=None):
    if Path(git(directory, "rev-parse", "--show-toplevel")).resolve() != directory or not (directory / "flake.nix").is_file():
        raise ValueError("Use the root of the nixos-config checkout.")
    if git(directory, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Local changes are present. Commit or move them before updating; nothing was stashed or discarded.")
    if git(directory, "symbolic-ref", "--short", "HEAD") != "main":
        raise ValueError("Switch to main before updating.")
    if revision is not None and git(directory, "rev-parse", "HEAD") != revision:
        raise ValueError("The checkout changed during validation; retry the update.")


def validate(reference, stage):
    run("nix", "flake", "check", "--no-update-lock-file", reference)
    run("nix", "build", "--no-update-lock-file", "--out-link", stage / "generation",
        reference + "#nixosConfigurations.nixos.config.system.build.toplevel")


def extract_revision(repository, revision, destination):
    archive = run("git", "-C", repository, "archive", revision, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(destination, filter="data")


def configuration_digest(directory):
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        digest.update(str(path.relative_to(directory)).encode() + b"\0")
        if path.is_symlink():
            digest.update(b"link:" + str(path.readlink()).encode())
        elif path.is_file():
            digest.update(b"file:" + path.read_bytes())
        else:
            digest.update(b"directory")
    return digest.digest()


def update_portable(directory, apply):
    bootstrap.check_destination(directory)
    if any((directory / name).is_symlink() for name in bootstrap.FILES):
        raise ValueError("Generated host files must be regular files; refusing to follow symlinks during an update.")
    host = json.loads((directory / "project-host.json").read_text())
    original = configuration_digest(directory)
    with tempfile.TemporaryDirectory(prefix="nixos-config-update-") as temporary:
        stage = Path(temporary)
        repository, source, configuration = stage / "git", stage / "source", stage / "host"
        run("git", "init", "--quiet", repository)
        git(repository, "fetch", "--no-tags", UPSTREAM, "refs/heads/main")
        revision = git(repository, "rev-parse", "FETCH_HEAD")
        print(f"GitHub main: {revision}", flush=True)
        extract_revision(repository, revision, source)
        # A generated host needs a durable source URL for subsequent rebuilds.
        project = run("nix", "store", "add-path", "--name", "source", source,
                      capture_output=True, text=True).stdout.strip()
        shutil.copytree(directory, configuration, symlinks=True)
        flake = configuration / "flake.nix"
        content, count = re.subn(
            r'(?m)^(\s*inputs\.project\.url\s*=\s*)"[^"\n]+";',
            lambda match: match[1] + json.dumps("path:" + project) + ";",
            flake.read_text(),
        )
        if count != 1:
            raise ValueError("Cannot identify the generated host's project input; update it explicitly.")
        flake.write_text(content)
        reference = "path:" + str(configuration)
        run("nix", "flake", "update", "project", "--flake", reference)
        run("nix", "flake", "check", "--no-update-lock-file", "path:" + project)
        validate(reference, stage)
        if not apply:
            print("Preview built successfully. Host configuration and system unchanged. Add --apply to activate.")
            return
        def check_unchanged():
            if configuration_digest(directory) != original:
                raise ValueError("The host configuration changed during validation/preparation; retry the update.")

        check_unchanged()
        # Reuse bootstrap's complete backup and atomic directory exchange, keeping
        # this host's JSON, hardware module and custom files byte-for-byte.
        bootstrap.install(
            configuration, directory, host, clear_boot_timeout=False,
            check_unchanged=check_unchanged, activation_reference=reference + "#nixos",
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true", help="Fast-forward the validated checkout and activate it")
    args = parser.parse_args(argv)
    directory = args.directory.expanduser().absolute()
    if directory.is_symlink():
        raise ValueError("Refusing a symlinked configuration directory.")
    directory = directory.resolve(strict=True)
    if (directory / "project-host.json").exists():
        update_portable(directory, args.apply)
        return
    require_clean(directory)
    previous = git(directory, "rev-parse", "HEAD")
    git(directory, "fetch", "--no-tags", UPSTREAM, "refs/heads/main")
    revision = git(directory, "rev-parse", "FETCH_HEAD")
    try:
        git(directory, "merge-base", "--is-ancestor", previous, revision)
    except subprocess.CalledProcessError:
        raise ValueError("Local main has unpublished or divergent commits. Reconcile them with GitHub before updating.") from None
    print(f"GitHub main: {revision}", flush=True)
    print(git(directory, "diff", "--stat", previous, revision), flush=True)
    with tempfile.TemporaryDirectory(prefix="nixos-config-update-") as temporary:
        stage = Path(temporary)
        source = stage / "source"
        source.mkdir()
        extract_revision(directory, revision, source)
        reference = "path:" + str(source)
        validate(reference, stage)
        if not args.apply:
            print("Preview built successfully. Checkout and system unchanged. Add --apply to activate.")
            return
        require_clean(directory, previous)
        backup = "refs/nixos-config/updates/" + previous
        git(directory, "update-ref", backup, previous)
        git(directory, "merge", "--ff-only", "--no-overwrite-ignore", revision)
        print(f"Previous source retained at {backup}", flush=True)
        # Activate the exact snapshot that passed validation, even if the checkout
        # is edited after the fast-forward. The build link keeps it rooted here.
        run("sudo", "nixos-rebuild", "switch", "--flake", reference + "#nixos")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Update stopped: {error}", file=sys.stderr)
        sys.exit(1)
