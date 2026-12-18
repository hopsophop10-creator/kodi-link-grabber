#!/usr/bin/env python3
"""Build and publish the Link Grabber Kodi repository (for automatic updates).

Usage:
    python release.py                  # Rebuild zips + GitHub Pages repo (docs/)
    python release.py --bump patch     # Bump version (e.g. 2.3.0 -> 2.3.1) and rebuild
    python release.py --bump minor     # Bump minor version (e.g. 2.3.0 -> 2.4.0) and rebuild
    python release.py --version 2.4.0  # Set an exact version and rebuild
    python release.py --push           # Also commit and push to GitHub (rolls out to all users)
    python release.py --install        # Also update the local Windows Kodi install
"""
import argparse
import glob
import hashlib
import os
import py_compile
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDONS = ["plugin.video.linkgrabber", "repository.linkgrabber"]
DOCS_DIR = os.path.join(ROOT, "docs")
ZIPS_DIR = os.path.join(DOCS_DIR, "zips")
SKIP_DIRS = {"__pycache__", ".git", ".venv"}
SKIP_EXTS = {".pyc", ".pyo"}
SKIP_FILES = {".DS_Store", "Thumbs.db"}


def read_addon_meta(addon_dir):
    xml_path = os.path.join(ROOT, addon_dir, "addon.xml")
    with open(xml_path, "r", encoding="utf-8") as f:
        text = f.read()
    root = ET.fromstring(text)
    addon_id = root.attrib["id"]
    version = root.attrib["version"]
    assets = []
    for tag in ("icon", "fanart", "banner", "clearlogo", "screenshot"):
        for node in root.findall(f".//assets/{tag}"):
            if node.text and node.text.strip():
                assets.append(node.text.strip())
    return addon_id, version, text, assets


def bump_version(current, mode):
    parts = [int(p) for p in current.split(".")]
    while len(parts) < 3:
        parts.append(0)
    if mode == "major":
        return f"{parts[0] + 1}.0.0"
    if mode == "minor":
        return f"{parts[0]}.{parts[1] + 1}.0"
    if mode == "patch":
        return f"{parts[0]}.{parts[1]}.{parts[2] + 1}"
    raise ValueError(f"Unknown bump mode: {mode}")


def set_addon_version(addon_dir, new_version):
    xml_path = os.path.join(ROOT, addon_dir, "addon.xml")
    with open(xml_path, "r", encoding="utf-8") as f:
        text = f.read()
    updated, count = re.subn(
        r'(<addon\b[^>]*\bversion=")[^"]+(")',
        rf"\g<1>{new_version}\g<2>",
        text,
        count=1,
    )
    if count != 1:
        raise RuntimeError(f"Could not update version in {xml_path}")
    with open(xml_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(updated)


def validate_addons():
    for addon_dir in ADDONS:
        full_dir = os.path.join(ROOT, addon_dir)
        for dirpath, dirnames, filenames in os.walk(full_dir):
            dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS]
            for name in sorted(filenames):
                path = os.path.join(dirpath, name)
                if name.endswith(".py"):
                    py_compile.compile(path, doraise=True)
                elif name.endswith(".xml"):
                    ET.parse(path)


def make_zip(addon_dir, dest_zip):
    os.makedirs(os.path.dirname(dest_zip), exist_ok=True)
    src_root = os.path.join(ROOT, addon_dir)
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(src_root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS]
            for name in sorted(filenames):
                if name in SKIP_FILES or os.path.splitext(name)[1].lower() in SKIP_EXTS:
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                zf.write(full, rel)


def strip_xml_decl(xml_text):
    lines = xml_text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    if lines and lines[0].lstrip().startswith("<?xml"):
        lines = lines[1:]
    return "\n".join(lines).strip()


def build_repo():
    validate_addons()
    os.makedirs(ZIPS_DIR, exist_ok=True)

    # Clear old top-level repo zips in docs/
    for old in glob.glob(os.path.join(DOCS_DIR, "repository.linkgrabber*.zip")):
        os.remove(old)

    addon_blocks = []
    repo_zip_name = None
    summary = {}

    for addon_dir in ADDONS:
        addon_id, version, xml_text, assets = read_addon_meta(addon_dir)
        summary[addon_id] = version

        # Prepare docs/zips/<addon_id>/
        target_dir = os.path.join(ZIPS_DIR, addon_id)
        if os.path.exists(target_dir):
            shutil.rmtree(target_dir)
        os.makedirs(target_dir, exist_ok=True)

        # Build versioned zip inside docs/zips/<addon_id>/
        zip_name = f"{addon_id}-{version}.zip"
        versioned_zip = os.path.join(target_dir, zip_name)
        make_zip(addon_dir, versioned_zip)

        # Also copy convenience zip at workspace root
        shutil.copy2(versioned_zip, os.path.join(ROOT, f"{addon_id}.zip"))

        # Copy addon.xml + asset files (icon/fanart) so Kodi shows art before installing
        shutil.copy2(os.path.join(ROOT, addon_dir, "addon.xml"), os.path.join(target_dir, "addon.xml"))
        for asset in assets:
            src_asset = os.path.join(ROOT, addon_dir, *asset.split("/"))
            if os.path.isfile(src_asset):
                dst_asset = os.path.join(target_dir, *asset.split("/"))
                os.makedirs(os.path.dirname(dst_asset), exist_ok=True)
                shutil.copy2(src_asset, dst_asset)

        if addon_id == "repository.linkgrabber":
            repo_zip_name = zip_name
            shutil.copy2(versioned_zip, os.path.join(DOCS_DIR, zip_name))

        addon_blocks.append(strip_xml_decl(xml_text))

    # Write docs/zips/addons.xml (strictly LF + UTF-8 so Git never alters bytes/MD5)
    addons_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        "<addons>\n"
        + "\n\n".join(addon_blocks)
        + "\n</addons>\n"
    )
    addons_xml_bytes = addons_xml.encode("utf-8")
    addons_xml_path = os.path.join(ZIPS_DIR, "addons.xml")
    with open(addons_xml_path, "wb") as f:
        f.write(addons_xml_bytes)

    md5_hex = hashlib.md5(addons_xml_bytes).hexdigest()
    md5_path = os.path.join(ZIPS_DIR, "addons.xml.md5")
    with open(md5_path, "wb") as f:
        f.write(md5_hex.encode("ascii"))

    # Write docs/.nojekyll so GitHub Pages serves everything untouched
    with open(os.path.join(DOCS_DIR, ".nojekyll"), "wb") as f:
        f.write(b"")

    # Write docs/index.html compatible with Kodi File Manager ("Install from zip file")
    lg_ver = summary["plugin.video.linkgrabber"]
    index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Link Grabber Kodi Repository</title>
</head>
<body>
  <h1>Link Grabber Kodi Repository</h1>
  <p>Latest Link Grabber version: <strong>{lg_ver}</strong></p>
  <p>In Kodi: <strong>Settings &rarr; File Manager &rarr; Add source</strong> using this URL, then <strong>Add-ons &rarr; Install from zip file</strong>:</p>
  <p><a href="{repo_zip_name}">{repo_zip_name}</a></p>
</body>
</html>
"""
    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_html)

    print(f"Built repository successfully:")
    for aid, ver in summary.items():
        print(f"  - {aid} v{ver}")
    print(f"  - addons.xml MD5: {md5_hex}")
    print(f"  - File Manager zip: docs/{repo_zip_name}")
    return summary


def find_local_kodi_addons():
    candidates = [
        os.path.join(os.environ.get("APPDATA", ""), "Kodi", "addons"),
    ]
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidates.extend(
            glob.glob(
                os.path.join(
                    local_app, "Packages", "XBMCFoundation.Kodi_*", "LocalCache", "Roaming", "Kodi", "addons"
                )
            )
        )
    for path in candidates:
        if path and os.path.isdir(path):
            return path
    return None


def install_local():
    kodi_addons = find_local_kodi_addons()
    if not kodi_addons:
        print("Could not find a local Kodi addons folder to install into.", file=sys.stderr)
        sys.exit(1)
    for addon_id in ADDONS:
        zip_path = os.path.join(ROOT, f"{addon_id}.zip")
        target = os.path.join(kodi_addons, addon_id)
        if os.path.exists(target):
            shutil.rmtree(target)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(kodi_addons)
        print(f"Installed {addon_id} -> {target}")


def git_push(version):
    subprocess.run(["git", "add", "plugin.video.linkgrabber", "repository.linkgrabber", "docs", "release.py", ".gitignore", ".gitattributes"], cwd=ROOT, check=True)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if status:
        subprocess.run(["git", "commit", "-m", f"Release Link Grabber v{version}"], cwd=ROOT, check=True)
    subprocess.run(["git", "push"], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description="Build and publish the Link Grabber Kodi repository.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--bump", choices=("patch", "minor", "major"), help="Bump plugin.video.linkgrabber version")
    group.add_argument("--version", help="Set plugin.video.linkgrabber version explicitly (e.g. 2.4.0)")
    parser.add_argument("--install", action="store_true", help="Install both add-ons into local Kodi")
    parser.add_argument("--push", action="store_true", help="Commit and push the release to GitHub")
    args = parser.parse_args()

    if args.bump:
        _, cur, _, _ = read_addon_meta("plugin.video.linkgrabber")
        new_ver = bump_version(cur, args.bump)
        set_addon_version("plugin.video.linkgrabber", new_ver)
        print(f"Bumped plugin.video.linkgrabber: {cur} -> {new_ver}")
    elif args.version:
        set_addon_version("plugin.video.linkgrabber", args.version)
        print(f"Set plugin.video.linkgrabber version to {args.version}")

    summary = build_repo()
    if args.install:
        install_local()
    if args.push:
        git_push(summary["plugin.video.linkgrabber"])


if __name__ == "__main__":
    main()
