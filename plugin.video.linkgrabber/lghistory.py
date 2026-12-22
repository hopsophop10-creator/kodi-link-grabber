# Remembers what you watched in Link Grabber and how far you got.
import json
import os
import threading
import time

import xbmcgui
import xbmcvfs

FOLDER = xbmcvfs.translatePath("special://profile/addon_data/plugin.video.linkgrabber/")
FILE = os.path.join(FOLDER, "history.json")
NOW_PLAYING = "LinkGrabber.now"      # message from the add-on to the background helper
KEEP = 100                           # how many videos to remember
FINISHED = 0.92                      # watched this much = finished


def load(strict=False):
    """The saved history. On Windows the file can be busy for a moment (being replaced by another
    part of Link Grabber): it tries again. strict: raise instead of returning an empty history, so
    a busy file is never mistaken for an empty one and saved over (which would wipe the history)."""
    for attempt in range(5):
        try:
            with open(FILE, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as err:
            if attempt == 4:
                # Busy file: raise when strict. Damaged file (can't come from a half-written save, as
                # saves are done in one go): start again with an empty history.
                if strict and isinstance(err, OSError):
                    raise
                return {}
            time.sleep(0.1)


def write_json(path, data):
    """Writes the whole file in one go (never half-written), with a temporary name of its own."""
    os.makedirs(FOLDER, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            if attempt == 4:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            time.sleep(0.1)


def save(data):
    newest = sorted(data.items(), key=lambda kv: kv[1].get("updated", 0), reverse=True)[:KEEP]
    write_json(FILE, dict(newest))


def update(key, **fields):
    data = load(strict=True)
    entry = data.get(key, {})
    entry.update(fields)
    entry["updated"] = time.time()
    data[key] = entry
    save(data)


def forget(key):
    data = load(strict=True)
    data.pop(key, None)
    save(data)


def is_finished(entry):
    total = entry.get("total") or 0
    return bool(entry.get("done")) or (total > 0 and entry.get("pos", 0) >= total * FINISHED)


def clock(seconds):
    seconds = int(seconds or 0)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def tell_helper(info):
    xbmcgui.Window(10000).setProperty(NOW_PLAYING, json.dumps(info))


# ---------- web addresses you typed in ----------
SITES_FILE = os.path.join(FOLDER, "my_sites.json")


def load_sites(strict=False):
    """Your saved web addresses. strict: as in load() - a busy file is never mistaken for an empty list."""
    for attempt in range(5):
        try:
            with open(SITES_FILE, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as err:
            if attempt == 4:
                if strict and isinstance(err, OSError):
                    raise
                return []
            time.sleep(0.1)


def save_sites(sites):
    write_json(SITES_FILE, sites[:30])


def remember_site(url, name="", image=""):
    """Saves the address. Failing to (a locked file) must never stop the website itself from opening."""
    try:
        _remember_site(url, name, image)
    except OSError:
        pass


def _remember_site(url, name, image):
    """Adds the address to the top of the list, or fills in its name and picture if it's already there."""
    sites = load_sites(strict=True)
    old = next((s for s in sites if s["url"] == url), None)
    if old:
        changed = False
        if name and not old.get("name"):
            old["name"] = name
            changed = True
        if image and not old.get("image"):
            old["image"] = image
            changed = True
        if changed:
            save_sites(sites)
        return
    sites.insert(0, {"url": url, "name": name, "image": image})
    save_sites(sites)


def forget_site(url):
    save_sites([s for s in load_sites(strict=True) if s["url"] != url])
