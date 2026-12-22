"""HiMovies: menus, search, players, Next and resume. Offline.  python -X utf8 tests/kt/himovies_test.py"""
import atexit
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.parse
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(os.path.dirname(os.path.dirname(HERE)), "plugin.video.linkgrabber")
sys.path.insert(0, HERE)
import fake                                # noqa: E402  (it puts the real project first in the path...)
sys.path.insert(0, ADDON)                  # ...so this copy goes in front of it

PROFILE = tempfile.mkdtemp(prefix="lg-himovies-test-")
atexit.register(shutil.rmtree, PROFILE, ignore_errors=True)
sys.modules["xbmcvfs"].translatePath = lambda p: PROFILE + os.sep
fake.A.getAddonInfo = lambda self, key: ADDON

import himovies                            # noqa: E402
import lgcache                             # noqa: E402
import lghistory                           # noqa: E402
import service                             # noqa: E402

PLUGIN = "plugin://plugin.video.linkgrabber/"
ROOT = himovies.ROOT
SLUG = "the-walking-dead-2010-watch-online"
SERIES = ROOT + "watch-series/" + SLUG + "/"
MOVIE = ROOT + "watch-movie/the-shawshank-redemption-1994-watch-online/"
POSTER = "https://img.example/twd.jpg"
PLAYER, PLAYER2 = "https://one.example/embed/1", "https://two.example/embed/2"


def ep(season, number, slug=SLUG):
    return ROOT + "episode/%s/s%02d-e%02d/" % (slug, season, number)


CATALOGUE = """<title>HiMovies</title><nav><a href="/genre/action/">Action</a></nav>
<div data-url="%(movie)s"><a href="%(movie)s"><img src="https://img.example/shaw.jpg"
 alt="The Shawshank Redemption Online with English Subtitels"> HD Play Two imprisoned men bond over many years.</a></div>
<a href="/watch-movie/blade-runner-2049-2017-watch-online/">Play</a>
<a href="%(series)s"><img src="%(poster)s" alt="The Walking Dead Online with English Subtitels"> HD Play</a>
<a href="%(e1)s">The Walking Dead Season 2 Episode 11 Play</a>
<a href="%(e2)s">Other Show Season 1 Episode 1 Play</a>
<iframe src="https://ads.example/frame"></iframe>
""" % {"movie": MOVIE, "series": SERIES, "poster": POSTER, "e1": ep(2, 11), "e2": ep(1, 1, "other-show-watch-online")}

SERIES_PAGE = ('<title>The Walking Dead - Watch Online streaming in HD for free | HiMovies</title>'
               '<meta property="og:image" content="%s">' % POSTER
               + "".join('<a href="%s">The Walking Dead Season %d Episode %d %s</a>' % (ep(s, e), s, e, name)
                         for s, e, name in ((1, 1, "Days Gone Bye"), (2, 11, "Judge"), (2, 12, "McGregor"),
                                            (2, 13, "Beside")))
               + '<a href="%s">Other Season 2 Episode 12</a>' % ep(2, 12, "other-show-watch-online"))

EPISODE_PAGE = """<title>The Walking Dead Season 2 Episode 11 - Watch Online streaming in HD for free | HiMovies</title>
<meta property="og:image" content="%s"><section data-token="abc"></section>
<a href="/watch-series/other-show-watch-online/">Other</a><a href="%s">The Walking Dead</a>
<a href="%s">Other</a><a href="%s">Episode 10</a><a href="%s">Next episode</a><a href="%s">Episode 13</a>
""" % (POSTER, SERIES, ep(2, 12, "other-show-watch-online"), ep(2, 10), ep(2, 12), ep(2, 13))


class Reply:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, size=-1):
        return self.body[:size] if size >= 0 else self.body


class Web:
    """The whole internet: pages by address, streams by address. Anything else is a 404."""
    def __init__(self, pages=None, streams=None, players=()):
        self.pages, self.streams, self.players = pages or {}, streams or {}, players
        self.read, self.checked = [], []

    def download(self, address, referer=""):
        self.read.append(address)
        if address not in self.pages:
            raise urllib.error.HTTPError(address, 404, "missing", {}, None)
        return self.pages[address], address

    def open(self, request, timeout=None):
        address = request.full_url
        if address.endswith("/ajax/ajax.php"):
            return Reply(json.dumps([{"link": p} for p in self.players]).encode())
        assert timeout and timeout <= 8, "stream checks must be short"
        self.checked.append(request)
        body = self.streams.get(address, 403)
        if isinstance(body, int):
            raise urllib.error.HTTPError(address, body, "refused", {}, None)
        return Reply(body)


class Case(unittest.TestCase):
    def setUp(self):
        lgcache.clear()
        lghistory.save({})
        fake.STATE.update(input="", props={})
        self.resolved = []
        keep = mock.patch.object(sys.modules["xbmcplugin"], "setResolvedUrl",
                                 lambda handle, ok, item: self.resolved.append((ok, item)))
        keep.start()
        self.addCleanup(keep.stop)

    def click(self, address, web, autoplay=True, resolver=False, progress=None, off=()):
        """One click in Kodi. Returns the list items it made."""
        sys.argv = [PLUGIN, "1", address[len(PLUGIN):]]
        fake.out.clear()
        self.resolved.clear()
        sys.modules.pop("default", None)
        lg = self.lg = importlib.import_module("default")
        self.assertTrue(os.path.samefile(os.path.dirname(lg.__file__), ADDON))
        lg.setting_on = lambda name, default=True: (autoplay if name == "autoplay"
                                                    else name != "auto_captions" and name not in off)
        lg.download, lg.opener, lg.resolver = web.download, lambda: web, lambda: resolver
        if progress:
            lg.xbmcgui = types.SimpleNamespace(**dict(vars(lg.xbmcgui), DialogProgress=progress))
        lg.router(sys.argv[2][1:])
        return [row for row in fake.out if row[0] == "ITEM"]

    @staticmethod
    def link(**query):
        return PLUGIN + "?" + urllib.parse.urlencode(query)

    @staticmethod
    def query(row):
        return dict(urllib.parse.parse_qsl(row[3].partition("?")[2]))

    def by_target(self, rows, address):
        found = [row for row in rows if self.query(row).get("url") == address]
        self.assertEqual(len(found), 1, address)
        return found[0]

    def updates(self):
        return [row[1][len("Container.Update("):-1] for row in fake.out
                if row[0] == "BUILTIN" and row[1].startswith("Container.Update(")]


class Lists(Case):
    web = Web({ROOT: CATALOGUE, SERIES: SERIES_PAGE})

    def test_catalogue(self):
        rows = self.click(self.link(mode="browse", url=ROOT, mine="1"), self.web)
        self.assertFalse([row for row in rows if "Play video on this page" in row[1] or "ads.example" in row[3]])
        category = self.by_target(rows, ROOT + "genre/action/")
        self.assertEqual((category[2], self.query(category)["mode"]), ("folder", "browse"))
        series = self.by_target(rows, SERIES)
        self.assertEqual((series[1], series[2], self.query(series)["mode"], series[4]),
                         ("The Walking Dead (2010)", "folder", "episodes", POSTER))
        movie = self.by_target(rows, MOVIE)
        self.assertEqual((movie[1], movie[2], movie[4]),
                         ("The Shawshank Redemption (1994)", "play", "https://img.example/shaw.jpg"))
        self.assertEqual(self.query(movie)["poster"], "https://img.example/shaw.jpg")
        plain = self.by_target(rows, ROOT + "watch-movie/blade-runner-2049-2017-watch-online/")
        self.assertEqual(plain[1], "Blade Runner 2049 (2017)")
        latest = self.by_target(rows, ep(2, 11))
        self.assertEqual((latest[1], latest[2]), ("The Walking Dead Season 2 Episode 11", "play"))

    def test_cards_keep_their_order(self):
        # The Shawshank card comes first on the page, and has a data-url as well as a link.
        wanted = [MOVIE, ROOT + "watch-movie/blade-runner-2049-2017-watch-online/", SERIES, ep(2, 11),
                  ep(1, 1, "other-show-watch-online")]
        for off in ((), ("show_pages",)):
            rows = self.click(self.link(mode="browse", url=ROOT), self.web, off=off)
            self.assertEqual([self.query(row)["url"] for row in rows
                              if self.query(row).get("mode") in ("auto", "episodes")], wanted)
            categories = [row for row in rows if self.query(row).get("url") == ROOT + "genre/action/"]
            self.assertEqual(len(categories), 0 if off else 1)

    def test_autoplay_off(self):
        rows = self.click(self.link(mode="browse", url=ROOT), self.web, autoplay=False)
        for address in (MOVIE, ep(2, 11)):
            folder = self.by_target(rows, address)
            self.assertEqual(folder[2], "folder")
            item = self.by_target(self.click(folder[3], self.web, autoplay=False), address)
            self.assertEqual((item[1], item[2], item[4]), (folder[1], "play", folder[4]))
            self.assertEqual(self.query(item)["mode"], "auto")

    def test_season_opens_its_episodes(self):
        rows = self.click(self.link(mode="episodes", url=SERIES), self.web)
        season = next(row for row in rows if "Season 2" in row[1])
        self.assertEqual(season[2], "folder")
        rows = [row for row in self.click(season[3], self.web) if self.query(row).get("mode") == "auto"]
        self.assertEqual([(self.query(row)["url"], row[2]) for row in rows],
                         [(ep(2, n), "play") for n in (11, 12, 13)])
        self.assertEqual(self.query(rows[0])["poster"], POSTER)

    def test_old_links_to_catalogue_and_series(self):
        self.click(self.link(mode="auto", url=ROOT, title="Explore"), self.web)
        self.assertEqual([ok for ok, _ in self.resolved], [False])
        self.assertEqual(self.query((0, 0, 0, self.updates()[0])), {"mode": "browse", "url": ROOT})
        rows = self.click(self.link(mode="episodes", url=ROOT, show="Explore"), self.web)
        self.by_target(rows, SERIES)

    def test_labels(self):
        self.assertEqual(himovies.catalogue_title("up-2009-watch-online", "Up HD Play 8.3 A long description of it all"),
                         "Up (2009)")
        self.assertEqual(himovies.catalogue_title("childs-play-1988-watch-online", "Child's Play"), "Child's Play (1988)")
        self.assertEqual(himovies.catalogue_title("up-2009-watch-online", "HD Play"), "Up (2009)")
        for label in ("S02-E11", "Play", "HD Play"):
            self.assertEqual(himovies.episode_title(ep(2, 11), label), "The Walking Dead (2010) S02E11")


def results(*rows):
    return "".join('<a href="/watch-%s/%s/"><h3 class="film-name">%s</h3></a>' % row for row in rows)


class Search(Case):
    @staticmethod
    def address(words):
        return ROOT + "livesearch?q=" + urllib.parse.quote(words)

    def first(self, words, web):
        rows = self.click(self.link(mode="hi_search", q=words), web)
        return next(row[1] for row in rows if self.query(row)["mode"] == "auto")

    def test_prompt_once_then_a_lasting_address(self):
        web = Web({self.address("walking dead"): results(("series", SLUG, "The Walking Dead"))})
        for mode in ("hi_search", "hi_find"):
            fake.STATE["input"] = "walking dead"
            self.click(self.link(mode=mode), web)
            target = self.updates()[0]
            self.assertEqual(self.query((0, 0, 0, target)), {"mode": "hi_search", "q": "walking dead"})
            fake.STATE["input"] = ""                       # a second question would now find nothing
            for _ in range(2):
                self.assertEqual(self.by_target(self.click(target, web), SERIES)[2], "folder")

    def test_number_in_title(self):
        web = Web({self.address("Blade Runner 2049"): results(
            ("movie", "blade-runner-1982-watch-online", "Blade Runner"),
            ("movie", "blade-runner-2049-2017-watch-online", "Blade Runner 2049"))})
        self.assertIn("Blade Runner 2049 (2017)", self.first("Blade Runner 2049", web))
        self.assertEqual(len(web.read), 1)

    def test_release_year(self):
        old, new = ("movie", "dune-1984-watch-online", "Dune"), ("movie", "dune-2021-watch-online", "Dune")
        web = Web({self.address("Dune 1984"): "", self.address("Dune"): results(new, old)})
        self.assertIn("Dune (1984)", self.first("Dune 1984", web))

    def test_second_search_failing_keeps_the_first(self):
        web = Web({self.address("Dune 1984"): results(("movie", "dune-1984-watch-online", "Dune"))})
        self.assertIn("Dune (1984)", self.first("Dune 1984", web))


class Streams(Case):
    page = '<title>Shawshank</title><section data-token="abc"></section>'

    def play(self, players, pages, streams, **options):
        web = self.web = Web(dict(pages, **{MOVIE: options.pop("page", self.page)}), streams, players)
        self.click(self.link(mode="auto", url=MOVIE, here="1", title="Shawshank"), web, **options)
        self.assertEqual(len(self.resolved), 1)
        ok, item = self.resolved[0]
        return item.path.partition("|")[0] if ok else None

    def test_next_stream_after_an_error(self):
        page = '<script>file:"https://cdn.example/a.m3u8"; file:"https://cdn.example/b.m3u8"</script>'
        good = "https://cdn.example/b.m3u8"
        self.assertEqual(self.play([PLAYER], {PLAYER: page}, {good: b"#EXTM3U\n"}), good)

    def test_dead_mp4_moves_on_to_the_next_player(self):
        pages = {PLAYER: '<video src="https://cdn.example/dead.mp4"></video>',
                 PLAYER2: '<video src="https://cdn.example/good.mp4"></video>'}
        good = "https://cdn.example/good.mp4"
        streams = {"https://cdn.example/dead.mp4": b"<html>gone</html>", good: b"\0\0\0\x18ftypmp42"}
        self.assertEqual(self.play([PLAYER, PLAYER2], pages, streams), good)
        self.assertEqual(self.web.checked[-1].get_header("Range"), "bytes=0-1023")
        self.assertEqual(self.web.checked[-1].get_header("Referer"), PLAYER2)

    def test_resolveurl_after_a_broken_player_page(self):
        good = "https://cdn.example/resolved.mp4"
        helper = types.SimpleNamespace(resolve=lambda address: good, HostedMediaFile=lambda url: types.SimpleNamespace(
            valid_url=lambda: url == PLAYER))
        self.assertEqual(self.play([PLAYER], {}, {good: b"\0\0\0\x18ftyp"}, resolver=helper), good)

    def test_trailers_are_never_played(self):
        trailer = "https://cdn.example/trailer.mp4"
        pages = {PLAYER: '<video src="%s"></video>' % trailer}
        players = ["https://www.youtube.com/embed/x", PLAYER]
        self.assertIsNone(self.play(players, pages, {trailer: b"\0\0\0\x18ftyp"}))
        self.assertEqual(self.web.checked, [])
        self.assertFalse(himovies.is_trailer(trailer, page="/watch-movie/trailer-park-boys/"))
        self.assertFalse(himovies.is_trailer(PLAYER + "?trailer=0"))

    def test_checks_are_bounded(self):
        page = "".join('<video src="https://cdn.example/%d.mp4"></video>' % n for n in range(30))
        self.assertIsNone(self.play([PLAYER], {PLAYER: page}, {}))
        self.assertEqual(len(self.web.checked), self.lg.HI_STREAMS)

    def test_cancel(self):
        test = self

        class Progress(fake.DP):
            def iscanceled(self):
                return bool(test.web.checked)              # Cancel is pressed during the first check
        page = "".join('<video src="https://cdn.example/%d.mp4"></video>' % n for n in range(3))
        self.assertIsNone(self.play([PLAYER], {PLAYER: page}, {}, progress=Progress))
        self.assertEqual(len(self.web.checked), 1)
        self.assertFalse([row for row in fake.out if row[0] == "NOTE"])


class NextEpisode(Case):
    stream = "https://cdn.example/a.m3u8"

    def web(self, page=EPISODE_PAGE):
        return Web({ep(2, 11): page, ep(2, 12): page, SERIES: SERIES_PAGE,
                    PLAYER: '<script>file:"%s"</script>' % self.stream}, {self.stream: b"#EXTM3U\n"}, [PLAYER])

    def told(self):
        self.assertTrue(self.resolved[0][0])
        return json.loads(fake.STATE["props"][lghistory.NOW_PLAYING])

    def test_direct_episode(self):
        web = self.web()
        self.click(self.link(mode="auto", url=ep(2, 11), here="1"), web)
        info = self.told()
        self.assertEqual((info["title"], info["image"], info["next_title"]),
                         ("The Walking Dead S02E11", POSTER, "The Walking Dead S02E12"))
        self.assertEqual(web.read, [ep(2, 11), PLAYER])    # nothing extra was read for this
        following = self.query((0, 0, 0, info["next"]))
        self.assertEqual((following["mode"], following["showpage"], following["se"]), ("nextep", SERIES, "2,11"))
        self.click(info["next"], self.web())
        info = self.told()
        self.assertEqual((info["key"], info["title"], info["next_title"]),
                         (ep(2, 12), "The Walking Dead S02E12 · McGregor", "The Walking Dead S02E13 · Beside"))

    def test_nothing_but_a_player(self):
        self.click(self.link(mode="auto", url=ep(2, 11), here="1", title="Mine"),
                   self.web('<section data-token="abc"></section>'))
        info = self.told()
        self.assertEqual((info["title"], info["next"], info["image"]), ("Mine", "", ""))

    def test_other_series_are_ignored(self):
        links = [ROOT + "watch-series/other-show-watch-online/", ep(2, 12, "other-show-watch-online"), SERIES]
        self.assertNotIn("next_title", himovies.details(ep(2, 11), "", "", links))

    def test_series_list_wins(self):
        self.click(self.link(mode="auto", url=ep(2, 11), showpage=SERIES, show="TWD", se="2,11", title="Mine",
                             next_title="From the list"), self.web())
        info = self.told()
        self.assertEqual((info["title"], info["next_title"], info["image"]), ("Mine", "From the list", POSTER))


class Film:
    """A video that plays one second a second, and may ignore the first few seeks.
    skip: (when, where to), or a list of them. pause: (from, until)."""
    def __init__(self, ignored=0, stop_after=30, skip=(), flash=False, pause=(0, 0)):
        self.pos, self.clock, self.seeks = 0.0, 1000.0, []
        self.ignored, self.stop_after, self.flash, self.pause = ignored, stop_after, flash, pause
        self.skips = [skip] if isinstance(skip, tuple) and skip else list(skip)
        self.ended, self.stopped, self.shown = False, True, None

    def waitForAbort(self, seconds=0):
        if not self.pause[0] <= self.clock - 1000 < self.pause[1]:
            self.pos += seconds
        self.clock += seconds
        self.shown = None
        if self.skips and self.clock - 1000 >= self.skips[0][0]:
            self.pos = self.skips.pop(0)[1]
        return False

    def seekTime(self, target):
        self.seeks.append(target)
        if len(self.seeks) > self.ignored:
            self.pos = target
        elif self.flash:
            self.shown = target             # Kodi names the new time, then carries on from the old one

    def getTime(self):
        return self.pos if self.shown is None else self.shown

    def isPlaying(self):
        return self.clock - 1000 < self.stop_after

    abortRequested = reset = lambda self: None
    getTotalTime = lambda self: 5000.0
    getPlayingFile = lambda self: "film"


class ResumeTest(Case):
    def follow(self, film, offset=2400):
        lghistory.save({"film": {"pos": offset, "total": 5000, "title": "Film"}})
        options = {"button": False, "lead": 40, "autoplay": False, "countdown": 10, "skip": False, "step": 10}
        with mock.patch.multiple(service, player=film, monitor=film, options=lambda: options,
                                 wait_for_start=lambda sent: "film",
                                 time=types.SimpleNamespace(time=lambda: film.clock)):
            service.follow({"key": "film", "title": "Film", "offset": offset})
        return lghistory.load()["film"]["pos"]

    def test_works_first_time(self):
        film = Film()
        self.assertGreater(self.follow(film), 2420)
        self.assertEqual(len(film.seeks), 1)

    def test_one_retry(self):
        for flash in (False, True):
            film = Film(ignored=1, flash=flash)
            self.assertGreater(self.follow(film), 2410)
            self.assertEqual(len(film.seeks), 2)

    def test_old_position_survives(self):
        for flash in (False, True):
            film = Film(ignored=9, stop_after=120, flash=flash)
            self.assertEqual(self.follow(film), 2400)
            self.assertEqual(len(film.seeks), 2)

    def test_going_back_after_resuming(self):
        film = Film(skip=(10, 60.0))
        self.assertLess(self.follow(film), 100)
        self.assertEqual(len(film.seeks), 1)

    def test_skipping_before_the_retry(self):
        film = Film(ignored=1, skip=(3, 600.0))
        self.assertEqual(self.follow(film), 2400)
        self.assertEqual(len(film.seeks), 1)

    def test_watching_on_after_a_skip(self):
        for flash in (False, True):
            film = Film(ignored=9, skip=(3, 600.0), stop_after=1203, flash=flash)      # from 10 to 30 minutes
            self.assertAlmostEqual(self.follow(film), 1800, delta=2)
            self.assertEqual(len(film.seeks), 1)

    def test_skip_after_both_tries_failed(self):
        self.assertAlmostEqual(self.follow(Film(ignored=9, skip=(20, 600.0), stop_after=120)), 700, delta=2)

    def test_skip_after_a_long_pause(self):
        film = Film(ignored=9, pause=(6, 800), skip=(801, 600.0), stop_after=901)
        self.assertAlmostEqual(self.follow(film), 700, delta=2)

    def test_a_short_look_elsewhere_changes_nothing(self):
        self.assertEqual(self.follow(Film(ignored=9, skip=(3, 600.0), stop_after=60)), 2400)

    def test_a_pause_is_not_watching(self):
        film = Film(ignored=9, skip=(3, 600.0), pause=(10, 500), stop_after=520)
        self.assertEqual(self.follow(film), 2400)

    def test_skipping_about_is_not_watching(self):
        film = Film(ignored=9, skip=[(3, 600.0), (33, 900.0), (63, 300.0), (93, 1500.0)], stop_after=130)
        self.assertEqual(self.follow(film), 2400)

    def test_long_failure_without_a_skip(self):
        for restart in ((), (4, 0.0)):         # (a stream can also start over by itself)
            self.assertEqual(self.follow(Film(ignored=9, skip=restart, stop_after=600)), 2400)

    def test_naming_the_target_then_starting_over(self):
        film = Film(ignored=9, skip=(1, 0.0), flash=True, stop_after=30)
        film.pos = 5.0
        self.assertEqual(self.follow(film), 2400)

    def test_landing_short_is_not_a_skip(self):
        for flash in (False, True):
            film = Film(ignored=9, skip=(1, 2200.0), flash=flash, stop_after=90)
            self.assertEqual(self.follow(film), 2400)

    def test_skip_while_paused_at_the_target(self):
        film = Film(pause=(0, 20), skip=(20, 600.0), stop_after=120)
        self.assertAlmostEqual(self.follow(film), 700, delta=2)

    def test_from_the_start(self):
        film = Film()
        self.assertLess(self.follow(film, offset=0), 40)
        self.assertEqual(film.seeks, [])


if __name__ == "__main__":
    unittest.main()
