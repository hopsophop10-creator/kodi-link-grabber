"""HiMovies catalogue and player form. No Kodi dependencies."""
import json
import re
import unicodedata
import urllib.parse as url
import urllib.request
from html.parser import HTMLParser
from difflib import SequenceMatcher

ROOT = "https://www1.himovies.stream/"
YEAR = re.compile(r"-(19\d{2}|20\d{2})-watch-online/?$")
EP = re.compile(r"^/episode/([^/]+)/s(\d+)-e(\d+)/?$", re.I)
TITLE = re.compile(r"^/watch-(movie|series)/([^/]+)/?$")


def is_site(address):
    p = url.urlsplit(address)
    return (p.scheme in ("http", "https") and
            re.fullmatch(r"(?:www\d*\.)?himovies\.stream", p.netloc.lower()) is not None)


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("&", " and "))
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c))))


def clean(text):
    return re.sub(r"\s*(?:\|\s*HiMovies|[-–—]\s*Watch Online\b.*)$", "", " ".join(text.split()), flags=re.I).strip()


def query_parts(text):
    year = re.search(r"\s+\(?(19\d{2}|20\d{2})\)?$", text.strip())
    return (text[:year.start()].strip(), year[1]) if year else (text.strip(), "")


class Results(HTMLParser):
    def __init__(self, base):
        super().__init__()
        self.base, self.rows = base, {}
        self.page = self.capture = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            address = url.urljoin(self.base, a.get("href") or "")
            match = TITLE.fullmatch(url.urlsplit(address).path)
            self.page = address if match and is_site(address) else None
            self.text, self.poster, self.capture = [], "", None
        elif self.page:
            if "film-name" in (a.get("class") or "").split():
                self.capture = tag
            elif tag == "img":
                poster = url.urljoin(self.base, a.get("src") or a.get("data-src") or "")
                if poster.startswith("https://") and poster != self.base:
                    self.poster = poster

    def handle_data(self, text):
        if self.page and self.capture:
            self.text.append(text)

    def handle_endtag(self, tag):
        if tag == self.capture:
            self.capture = None
        if tag == "a" and self.page:
            name = clean("".join(self.text))
            path = url.urlsplit(self.page).path
            year = YEAR.search(path)
            kind = TITLE.fullmatch(path)[1]
            year = year[1] if year else ""
            if name:
                key = (normalize(name), year, kind)
                self.rows.setdefault(key, (name, year, kind, self.page, self.poster))
            self.page = None


def ranked(html, base, query):
    parser = Results(base)
    parser.feed(html)
    words, year = query_parts(query)
    key = normalize(words)
    tokens = set(key.split())
    def score(row):
        title = normalize(row[0])
        coverage = len(tokens.intersection(title.split())) / max(1, len(tokens))
        return (title == key, bool(year and year == row[1]), coverage,
                title.startswith(key + " "), SequenceMatcher(None, key, title).ratio())
    return sorted(parser.rows.values(), key=score, reverse=True)


def episodes(series, pages):
    slug = url.urlsplit(series).path.strip("/").split("/")[-1]
    result = {}
    for address, label in pages:
        match = EP.fullmatch(url.urlsplit(address).path)
        if match and is_site(address) and match[1] == slug:
            season, number = int(match[2]), int(match[3])
            suffix = re.split(r"\bSeason\s+\d+\s+Episode\s+\d+\b", label, flags=re.I)
            name = clean(suffix[-1]).strip(" -:–—|") if len(suffix) > 1 else ""
            result.setdefault((season, number), (address, name))
    return result


def servers(page, html, opener, agent):
    path = url.urlsplit(page).path
    if not is_site(page) or not page.startswith("https://"):
        return []
    if EP.fullmatch(path):
        field = "players_show"
    elif path.startswith("/watch-movie/"):
        field = "players"
    else:
        return []
    form = re.search(r"""<section\b[^>]*\bdata-token=["']([^"']+)["']""", html, re.I)
    if not form:
        return []
    request = urllib.request.Request(url.urljoin(page, "/ajax/ajax.php"),
        data=url.urlencode({field: form[1]}).encode(),
        headers={"Referer": page, "User-Agent": agent, "Accept": "application/json"})
    with opener.open(request, timeout=12) as response:
        payload = json.loads(response.read(256 * 1024))
    rows = payload if isinstance(payload, list) else [payload]
    links = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("link"), str):
            continue
        address = url.urljoin(page, row["link"].strip())
        if address.startswith("https://") and address != page and "|" not in address and address not in links:
            links.append(address)
    return sorted(links, key=lambda x: url.urlsplit(x).hostname != "kaembed.net")
