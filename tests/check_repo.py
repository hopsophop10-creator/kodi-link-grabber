"""Verify the generated Kodi repository in docs/ matches Kodi 21 requirements."""
import hashlib
import os
import re
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://hopsophop10-creator.github.io/kodi-link-grabber/"


def main():
    ax_path = os.path.join(ROOT, "docs", "zips", "addons.xml")
    md5_path = os.path.join(ROOT, "docs", "zips", "addons.xml.md5")
    ax = open(ax_path, "rb").read()
    assert b"\r" not in ax, "CRLF found in addons.xml (would break MD5 on GitHub)"
    md5 = open(md5_path, "rb").read().decode("ascii").strip()
    assert md5 == hashlib.md5(ax).hexdigest(), "addons.xml.md5 mismatch"

    root = ET.fromstring(ax)
    assert root.tag == "addons"
    ids = {}
    for addon in root.findall("addon"):
        aid, ver = addon.attrib["id"], addon.attrib["version"]
        ids[aid] = ver
        zp = os.path.join(ROOT, "docs", "zips", aid, f"{aid}-{ver}.zip")
        assert os.path.isfile(zp), f"Missing {zp}"
        with zipfile.ZipFile(zp) as zf:
            names = zf.namelist()
            assert f"{aid}/addon.xml" in names, f"Missing addon.xml in {zp}"
            assert not any("__pycache__" in n or n.endswith(".pyc") for n in names), f"Junk in {zp}"
        for tag in ("icon", "fanart"):
            node = addon.find(f".//assets/{tag}")
            if node is not None and node.text:
                ap = os.path.join(ROOT, "docs", "zips", aid, *node.text.strip().split("/"))
                assert os.path.isfile(ap), f"Missing asset {ap}"

    assert "plugin.video.linkgrabber" in ids, ids
    assert "repository.linkgrabber" in ids, ids

    repo_xml = ET.fromstring(open(os.path.join(ROOT, "repository.linkgrabber", "addon.xml"), encoding="utf-8").read())
    dir_el = repo_xml.find('.//extension[@point="xbmc.addon.repository"]/dir')
    assert dir_el is not None, "Missing <dir> inside xbmc.addon.repository"
    assert dir_el.find("info").text == BASE + "zips/addons.xml"
    assert dir_el.find("checksum").text == BASE + "zips/addons.xml.md5"
    assert dir_el.find("datadir").text == BASE + "zips/"
    assert dir_el.find("datadir").attrib.get("zip") == "true"

    repo_zip = f"repository.linkgrabber-{ids['repository.linkgrabber']}.zip"
    idx = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
    links = re.findall(r'href="([^"]+)"', idx)
    assert links == [repo_zip], links
    assert os.path.isfile(os.path.join(ROOT, "docs", repo_zip))
    assert os.path.isfile(os.path.join(ROOT, "docs", ".nojekyll"))
    print("ALL REPO CHECKS PASSED:", ids)


if __name__ == "__main__":
    main()
