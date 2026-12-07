#!/usr/bin/env python3
"""Apply menu policy while preserving writable exported launchers."""

import argparse
import configparser
import json
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    for filename, policy in json.loads(args.policy.read_text()).items():
        entry = args.directory / filename
        if not entry.is_file():
            continue
        desktop = configparser.ConfigParser(interpolation=None)
        desktop.optionxform = str
        desktop.read(entry)
        settings = policy["settings"]
        if any(
            desktop.get("Desktop Entry", key, fallback="") != value
            for key, value in settings.items()
        ):
            backup = entry.with_name(entry.name + policy["backupSuffix"])
            if not backup.exists():
                shutil.copy2(entry, backup)
            for key, value in settings.items():
                desktop.set("Desktop Entry", key, value)
            with entry.open("w") as output:
                desktop.write(output, space_around_delimiters=False)


if __name__ == "__main__":
    main()
