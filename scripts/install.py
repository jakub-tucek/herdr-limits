#!/usr/bin/env python3
"""Install Herdr limits mods with validation, backups, and receipts."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PROJECT = "herdr-limits"
MOD_FILES = {
    "openai-limits": ("probe.py", "model.js", "main.js", "mod.json"),
    "claude-limits": ("probe.py", "model.js", "main.js", "mod.json"),
    "antigravity-limits": ("probe.py", "model.js", "main.js", "mod.json"),
    "opencode-go-limits": ("probe.py", "model.js", "main.js", "mod.json"),
    "copilot-limits": ("probe.py", "model.js", "main.js", "mod.json"),
    "openai-status": ("model.js", "main.js", "mod.json"),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def validate_target(target, files, receipt, force):
    if target.is_symlink():
        raise ValueError(f"Refusing to replace a symlink: {target}")
    if not target.exists():
        return
    if not target.is_dir():
        raise ValueError(f"Not a mod directory: {target}")
    if force:
        return
    if not isinstance(receipt, dict) or receipt.get("project") != PROJECT or not receipt.get("files") or not set(receipt["files"]) <= set(files):
        raise ValueError(f"Existing mod has no matching receipt: {target}. Re-run with --force to replace (a backup is kept).")
    for name in files:
        file = target / name
        if name not in receipt["files"]:
            # A newer release may add files; never replace one we did not install.
            if file.exists() or file.is_symlink():
                raise ValueError(f"Unexpected file in installed mod: {file}. Re-run with --force to replace (a backup is kept).")
            continue
        if file.is_symlink() or not file.is_file() or digest(file) != receipt["files"][name]:
            raise ValueError(f"Installed mod changed locally: {file}. Re-run with --force to replace (a backup is kept).")


def install_one(root, app_home, data_home, mod_name, dry_run, force):
    files = MOD_FILES[mod_name]
    source = root / "mods" / mod_name
    for name in files:
        if not (source / name).is_file():
            raise ValueError(f"Missing source file: {source / name}")
    identity = hashlib.sha256(f"{app_home}:{mod_name}".encode()).hexdigest()[:20]
    receipt_path = data_home / "installations" / f"{identity}.json"
    target = app_home / "mods" / mod_name
    receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
    validate_target(target, files, receipt, force)
    if dry_run:
        print(f"Would install {target}")
        return
    subprocess.run(["herdr-app", "check", str(source)], check=True)
    validate_target(target, files, receipt, force)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = data_home / "backups" / stamp
    if target.exists() or receipt_path.exists():
        backup.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copytree(target, backup / mod_name, symlinks=True)
        if receipt_path.exists():
            shutil.copy2(receipt_path, backup / f"{mod_name}.install.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{mod_name}-", dir=target.parent) as temp:
        stage = Path(temp)
        for name in files:
            shutil.copy2(source / name, stage / name)
        target.mkdir(exist_ok=True)
        for name in files:
            os.replace(stage / name, target / name)
    record = {"project": PROJECT, "mod": str(target), "files": {name: digest(target / name) for name in files}}
    atomic_write(receipt_path, json.dumps(record, indent=2) + "\n")
    print(f"Installed {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mods", nargs="*", choices=[*MOD_FILES.keys(), []], help="Mods to install (default: all)")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print targets without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing mods without a receipt (creates backup)")
    args = parser.parse_args()
    selected = args.mods if args.mods else list(MOD_FILES.keys())
    root = Path(__file__).resolve().parents[1]
    app_home = Path(os.environ.get("HERDR_APP_HOME", Path.home() / ".config/herdr-app")).resolve()
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / PROJECT
    try:
        for mod_name in selected:
            install_one(root, app_home, data_home, mod_name, args.dry_run, args.force)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
