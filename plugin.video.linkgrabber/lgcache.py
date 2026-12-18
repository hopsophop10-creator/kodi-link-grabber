# Link Grabber's short-term memory of the web pages it has just read.
# Kodi starts the add-on afresh for every click, so going Back, or opening a page that was looked at
# a moment ago, used to download (and read) it all over again. Copies are now kept on disk for a few
# minutes. They're compressed, the folder never holds more than a couple of hundred of them, and
# failed downloads are never kept.
import hashlib
import ipaddress
import json
import os
import threading
import time
import urllib.parse
import zlib

import lghistory

FOLDER = os.path.join(lghistory.FOLDER, "cache")
PAGE_SECONDS = 10 * 60            # a web page is reused for 10 minutes (no copy is ever used after that)
PLAY_SECONDS = 2 * 60             # ...but only for 2 when looking for the video to play (its links can expire)
MAX_FILES = 200                   # copies kept on disk (the oldest go first)
MAX_FILE_BYTES = 1024 * 1024      # anything bigger than this (compressed) isn't kept
MAX_TOTAL_BYTES = 30 * 1024 * 1024  # and the whole folder stays under this (phones and TV sticks are small)
MEMORY_ITEMS = 32                 # copies also held in memory while this click runs
MEMORY_BYTES = 8 * 1024 * 1024    # (the home screen runs for longer, so this is kept small)

_memory = {}                      # key -> (saved at, value, size), oldest first
_lock = threading.Lock()
_writes = 0


def cacheable(url):
    """Pages on this device or the home network are quick to read and can change at any moment: never kept."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if not host or host == "localhost" or host.endswith((".local", ".lan", ".home", ".localhost")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (ip.is_private or ip.is_loopback or ip.is_link_local)


def worth_keeping(text):
    """Never keep a failure, such as an empty page."""
    return bool(text and text.strip())


# ---------- web pages: (text, final address after redirects) ----------
def page(url, max_age):
    """A copy of the page read at most max_age seconds ago, as (text, final address), or None."""
    saved = get("page:" + url, max_age)
    try:
        if saved and isinstance(saved[0], str) and isinstance(saved[1], str):
            return saved[0], saved[1]
    except (TypeError, KeyError, IndexError):
        pass
    return None


def save_page(url, text, final):
    if not (cacheable(url) and worth_keeping(text)):
        return
    put("page:" + url, [text, final])
    # Lists link to where the page really ended up, so remember it under that address too.
    if final and final != url and cacheable(final):
        put("page:" + final, [text, final])


# ---------- anything JSON can hold ----------
def _path(key):
    name = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return os.path.join(FOLDER, name + ".lgc")


def _remember(key, saved, value, size):
    with _lock:
        _memory.pop(key, None)
        if size > MEMORY_BYTES // 4:          # a huge page: the disk copy will do
            return
        _memory[key] = (saved, value, size)
        while len(_memory) > 1 and (len(_memory) > MEMORY_ITEMS or
                                    sum(v[2] for v in _memory.values()) > MEMORY_BYTES):
            del _memory[next(iter(_memory))]


def get(key, max_age):
    """What was saved under key, if it's at most max_age seconds old; otherwise None."""
    if not max_age or max_age <= 0:
        return None
    now = time.time()
    with _lock:
        hit = _memory.get(key)
    if hit and 0 <= now - hit[0] <= max_age:
        return hit[1]
    try:
        with open(_path(key), "rb") as f:
            raw = zlib.decompress(f.read())
        record = json.loads(raw.decode("utf-8"))
        saved = float(record.get("time", 0))
        same_key = record.get("key") == key
        value = record.get("value")
    except Exception:            # not saved yet, or damaged: just read the page afresh
        return None
    if not same_key or not (0 <= now - saved <= max_age):
        return None
    _remember(key, saved, value, len(raw))
    return value


def put(key, value):
    """Saves value under key. Never fails loudly: the cache is only there to save time."""
    global _writes
    now = time.time()
    path = _path(key)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        raw = json.dumps({"key": key, "time": now, "value": value}, ensure_ascii=False).encode("utf-8")
        _remember(key, now, value, len(raw))
        data = zlib.compress(raw, 6)
        if len(data) > MAX_FILE_BYTES:
            return
        os.makedirs(FOLDER, exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)    # all at once, so a reader never sees half a file
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return
    with _lock:
        _writes += 1
        due = _writes % 40 == 1  # tidy up on the first save of each click, then every 40 saves
    if due:
        tidy()


def tidy():
    """Keeps the folder small: drops copies too old to be used again (and anything else left in the
    folder, such as files from older versions of the add-on), then the oldest beyond the limits."""
    now = time.time()
    kept = []
    try:
        with os.scandir(FOLDER) as entries:
            for entry in entries:
                try:
                    info = entry.stat()
                except OSError:
                    continue
                modified = info.st_mtime
                if entry.name.endswith(".tmp"):
                    if now - modified > 3600:        # left behind by a crash
                        _delete(entry.path)
                elif not entry.name.endswith(".lgc") or now - modified > PAGE_SECONDS:
                    _delete(entry.path)
                else:
                    kept.append((modified, entry.path, info.st_size))
    except OSError:
        return
    kept.sort()
    if len(kept) > MAX_FILES:
        # Go a quarter below the limit, so this doesn't have to happen on every save.
        cut = len(kept) - MAX_FILES + MAX_FILES // 4
        for _, path, _ in kept[:cut]:
            _delete(path)
        kept = kept[cut:]
    total = sum(size for _, _, size in kept)
    if total > MAX_TOTAL_BYTES:
        for _, path, size in kept:                   # oldest first, down to three quarters of the limit
            if total <= MAX_TOTAL_BYTES * 3 // 4:
                break
            _delete(path)
            total -= size


def _delete(path):
    try:
        os.remove(path)
    except OSError:
        pass


def clear():
    """Forgets every saved copy."""
    with _lock:
        _memory.clear()
    try:
        names = os.listdir(FOLDER)
    except OSError:
        return
    for name in names:
        _delete(os.path.join(FOLDER, name))
