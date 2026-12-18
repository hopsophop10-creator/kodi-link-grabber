"""Read caption tracks declared by the player and cache timed text for Kodi."""
import hashlib
import html
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

MAX_BYTES = 3 * 1024 * 1024
LANGUAGES = {
    "English": "eng", "Arabic": "ara", "French": "fra", "Spanish": "spa",
    "German": "deu", "Italian": "ita", "Portuguese": "por", "Dutch": "nld",
    "Polish": "pol", "Turkish": "tur", "Chinese": "zho", "Japanese": "jpn",
    "Korean": "kor", "Hindi": "hin", "Russian": "rus", "Swedish": "swe",
    "Danish": "dan", "Norwegian": "nor", "Finnish": "fin", "Greek": "ell",
    "Czech": "ces",
}
FIELD = re.compile(r"""["']?\b(file|src|kind|label|srclang|language)["']?\s*:\s*(["'])(.*?)\2""", re.I)
TIME = r"((?:\d{1,3}:)?\d{2}:\d{2}[.,]\d{3})"
CUE = re.compile(r"^" + TIME + r"\s+-->\s+" + TIME + r"(?:\s+.*)?$")


class Tracks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "track":
            self.rows.append(dict(attrs))


def sources(markup, origin, language):
    parser = Tracks()
    parser.feed(markup)
    for block in re.findall(r"\{([^{}]{1,2048})\}", markup):
        if "caption" in block.lower() or "subtitle" in block.lower():
            parser.rows.append({key.lower(): val for key, _, val in FIELD.findall(block)})
    code = LANGUAGES.get(language, "und")
    accepted = {language.casefold(), code}
    if language == "English":
        accepted.add("en")
    found = {}
    for row in parser.rows:
        if (row.get("kind") or "subtitles").lower() not in ("captions", "subtitles"):
            continue
        label = (row.get("label") or row.get("srclang") or row.get("language") or "").casefold()
        if not any(re.match(re.escape(lang) + r"\b", label) for lang in accepted):
            continue
        raw = row.get("file") or row.get("src") or ""
        address = urllib.parse.urljoin(origin, html.unescape(raw.replace("\\/", "/")))
        parts = urllib.parse.urlsplit(address)
        if not raw or parts.scheme != "https" or not parts.hostname or "|" in address:
            continue
        if not parts.path.lower().endswith((".vtt", ".srt")):
            continue
        found[address] = ("forced" in label, "[cc]" in label or "sdh" in label)
    return sorted(found, key=found.get)


def to_srt(data):
    """Keep cue times, remove WebVTT positioning, styles and metadata."""
    def stamp(t):
        return ("00:" if t.count(":") == 1 else "") + t.replace(".", ",")
    text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = block.splitlines()
        if not lines or lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        for i, line in enumerate(lines[:2]):
            match = CUE.fullmatch(line.strip())
            if not match:
                continue
            body = "\n".join(lines[i + 1:]).strip()
            body = re.sub(r"<(?!/?(?:i|b|u)>)[^>\n]*>", "", body, flags=re.I)
            if body:
                cues.append("%d\n%s --> %s\n%s" % (len(cues) + 1, stamp(match[1]), stamp(match[2]), body))
            break
    if not cues:
        raise ValueError("No timed subtitle cues")
    return "\n\n".join(cues) + "\n"


def prepare(markup, origin, language, folder, opener, agent):
    for address in sources(markup, origin, language)[:2]:
        try:
            os.makedirs(folder, exist_ok=True)
            key = hashlib.sha256((origin + "\n" + address).encode()).hexdigest()
            target = os.path.join(folder, key + "." + LANGUAGES.get(language, "und") + ".srt")
            if os.path.isfile(target) and os.path.getsize(target) and time.time() - os.path.getmtime(target) < 604800:
                return target
            request = urllib.request.Request(address, headers={"User-Agent": agent, "Referer": origin})
            with opener.open(request, timeout=5) as response:
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                continue
            text = to_srt(data)
            fd, tmp = tempfile.mkstemp(dir=folder)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as out:
                    out.write(text)
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            for entry in os.scandir(folder):
                if re.fullmatch(r"[0-9a-f]{64}\.[a-z]{3}\.srt", entry.name):
                    try:
                        if time.time() - entry.stat().st_mtime > 604800:
                            os.unlink(entry.path)
                    except OSError:
                        pass
            return target
        except (OSError, ValueError):
            continue
    return ""
