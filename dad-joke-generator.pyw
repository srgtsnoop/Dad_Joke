"""
Dad Joke of the Day
===================
A small desktop app that serves one groan-worthy joke at a time.

Design notes
------------
The card is the app's icon made large: a speech bubble with a mustache.
The setup is set in a serif (the story), the punchline in a heavy sans
(the hit), and the punchline arrives a beat late — because that pause is
the whole art form.

Only the standard library is required. Jokes come from JokeAPI and
icanhazdadjoke.com; if the network is unavailable the app falls back to a
built-in set. The Topic menu narrows jokes to a subject (birthdays and the
major holidays), each with its own built-in jokes so it never runs dry.
"""

import json
import math
import os
import queue
import random
import re
import sys
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import deque
from datetime import date
from pathlib import Path

APP_NAME = "Dad Joke of the Day"
# Primary source: JokeAPI. "Pun,Misc" is the closest match to dad jokes; safe
# mode plus the blacklist flags keep it office-friendly. amount=10 is the max.
JOKEAPI_CATEGORIES = "Pun,Misc"
API_JOKEAPI = (
    "https://v2.jokeapi.dev/joke/{categories}"
    "?safe-mode&lang=en&amount=10"
    "&blacklistFlags=nsfw,religious,political,racist,sexist,explicit"
)
# Backup source: icanhazdadjoke.
API_SINGLE = "https://icanhazdadjoke.com/"
API_SEARCH = "https://icanhazdadjoke.com/search?limit=30&page={page}"
API_TERM_SEARCH = "https://icanhazdadjoke.com/search?limit=30&term={term}"
USER_AGENT = "Dad Joke of the Day (desktop app)"
BUFFER_TARGET = 6
# Batches to try before deciding every joke on offer has been seen already.
MAX_FETCH_ATTEMPTS = 4

# Words that make a joke unsuitable for an office screen. Matched on whole
# words only, so "class" no longer trips the filter for containing "ass".
BLOCKED_WORDS = {
    "ass",
    "asshole",
    "bastard",
    "bitch",
    "boob",
    "boobs",
    "breast",
    "breasts",
    "cock",
    "condom",
    "crap",
    "damn",
    "drug",
    "drugs",
    "dick",
    "dildo",
    "erection",
    "fuck",
    "fucking",
    "hell",
    "horny",
    "naked",
    "nude",
    "orgasm",
    "penis",
    "piss",
    "porn",
    "pussy",
    "rape",
    "sex",
    "sexual",
    "sexy",
    "shit",
    "slut",
    "sperm",
    "std",
    "stripper",
    "tit",
    "tits",
    "vagina",
    "whore",
    "xxx",
    "cocaine",
    "heroin",
    "meth",
    "weed",
    "stoned",
    "murder",
    "murdered",
    "suicide",
    "rapist",
    "molest",
}
_BLOCKED_RE = re.compile(r"\b(" + "|".join(sorted(BLOCKED_WORDS)) + r")\b", re.I)

FALLBACK_JOKES = [
    "I only know 25 letters of the alphabet. I don't know y.",
    "Why don't skeletons fight each other? They don't have the guts.",
    "What do you call a fake noodle? An impasta.",
    "How does a penguin build its house? Igloos it together.",
    "Why did the scarecrow win an award? He was outstanding in his field.",
    "What do you call cheese that isn't yours? Nacho cheese.",
    "I used to hate facial hair, but then it grew on me.",
    "Why can't a nose be 12 inches long? Because then it would be a foot.",
    "What did the ocean say to the beach? Nothing, it just waved.",
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Why do bees have sticky hair? Because they use honeycombs.",
    "What's brown and sticky? A stick.",
    "How do you organize a space party? You planet.",
    "I made a pencil with two erasers. It was pointless.",
    "What do you call a factory that makes okay products? A satisfactory.",
    "Why did the coffee file a police report? It got mugged.",
    "How do you throw a party in space? You planet in advance.",
    "What's orange and sounds like a parrot? A carrot.",
    "I'd tell you a construction joke, but I'm still working on it.",
    "Why don't eggs tell jokes? They'd crack each other up.",
    "What did the buffalo say when his son left? Bison.",
    "How do you make holy water? Boil the hell out of it.",
    "Why was the math book sad? It had too many problems.",
    "What do you call a bear with no teeth? A gummy bear.",
]


# --------------------------------------------------------------------------
# Subjects
# --------------------------------------------------------------------------
#
# Each subject searches the online sources with its "terms", keeps only the
# results that mention one of its "match" words, and always mixes in its own
# built-in jokes — so a subject never runs dry, even offline.

ANY_SUBJECT = "Anything"

SUBJECTS = {
    "Birthdays": {
        "terms": ["birthday", "cake", "candles"],
        "jokeapi": "Pun,Misc",
        "match": [
            "birthday", "birthdays", "cake", "cakes", "candle", "candles",
            "balloon", "balloons", "present", "presents",
        ],
        "jokes": [
            "Why did the birthday cake go to the doctor? It was feeling crumby.",
            "What did the balloon say to the pin? Hi, buster.",
            "What do you always get on your birthday? A year older.",
            "Why was the birthday cake as hard as a rock? Because it was marble cake.",
            "What did the big candle say to the little candle? I'm going out tonight.",
            "What's the best thing to put into a birthday cake? Your teeth.",
            "Why did the boy put his birthday cake in the freezer? He wanted to ice it.",
            "Why are birthdays good for you? Studies show people who have the most live the longest.",
            "What do you get a man who has everything for his birthday? A burglar alarm.",
            "Why did the ice cream skip the birthday party? It was having a meltdown.",
            "What do clocks do on their birthday? They take a little time off.",
            "I'm not saying I'm old, but my birthday candles cost more than the cake.",
            "Why did the candles go to every birthday party? They were the light of the party.",
            "What did the birthday present say to the gift bag? You're tissue-perb.",
        ],
    },
    "Easter": {
        "terms": ["easter", "bunny", "rabbit", "egg"],
        "jokeapi": "Pun,Misc",
        "match": [
            "easter", "bunny", "bunnies", "rabbit", "rabbits", "hare",
            "egg", "eggs", "chick", "chicks", "jellybean", "jellybeans",
        ],
        "jokes": [
            "Why shouldn't you tell an Easter egg a joke? It might crack up.",
            "How does the Easter Bunny stay fit? Eggs-ercise and hare-obics.",
            "Why did the Easter egg hide? He was a little chicken.",
            "What kind of jewelry does the Easter Bunny wear? 14-carrot gold.",
            "How do you know carrots are good for your eyes? Have you ever seen a rabbit wearing glasses?",
            "What's the Easter Bunny's favorite restaurant? IHOP.",
            "Where does the Easter Bunny get his eggs? From eggplants.",
            "What do you call a line of rabbits walking backwards? A receding hare line.",
            "How does the Easter Bunny keep his fur neat? With a hare brush.",
            "What do you call a sleeping Easter egg? Eggs-hausted.",
            "What's the Easter Bunny's favorite kind of music? Hip-hop.",
            "Why did the Easter Bunny cross the road? Because the chicken had his eggs.",
            "What did the egg say to the clown? You crack me up.",
        ],
    },
    "4th of July": {
        "terms": ["firework", "flag", "america"],
        "jokeapi": "Pun,Misc",
        "match": [
            "july", "independence", "firework", "fireworks", "firecracker",
            "flag", "flags", "america", "american", "patriot", "patriotic",
            "liberty", "washington", "revere", "colonists", "yankee",
        ],
        "jokes": [
            "What did one flag say to the other flag? Nothing, it just waved.",
            "Why did the firework go to school? It wanted to be a little brighter.",
            "Why did Paul Revere ride his horse from Boston to Lexington? Because the horse was too heavy to carry.",
            "What would you get if you crossed George Washington with cattle feed? The Fodder of Our Country.",
            "What did the colonists wear to the Boston Tea Party? Tea-shirts.",
            "What's the difference between a duck and George Washington? One has a bill on his face; the other has his face on a bill.",
            "What's a firecracker's favorite kind of music? Pop.",
            "Did you hear about the Liberty Bell? It's not all it's cracked up to be.",
            "What do you call an American drawing? A Yankee Doodle.",
            "Why don't fireworks ever get lonely? They always go out with a bang.",
            "Why does the Statue of Liberty stand in New York Harbor? Because she can't sit down.",
            "What did one firework say to the other? Our relationship has a lot of spark.",
        ],
    },
    "Halloween": {
        "terms": ["halloween", "ghost", "skeleton", "vampire", "pumpkin"],
        "jokeapi": "Spooky,Pun,Misc",
        "match": [
            "halloween", "ghost", "ghosts", "skeleton", "skeletons", "vampire",
            "vampires", "dracula", "witch", "witches", "zombie", "zombies",
            "pumpkin", "pumpkins", "mummy", "mummies", "monster", "monsters",
            "graveyard", "cemetery", "spooky", "boo", "costume", "werewolf",
        ],
        "jokes": [
            "What do you call a witch at the beach? A sand-witch.",
            "Why didn't the skeleton go to the party? He had no body to go with.",
            "What room does a ghost avoid? The living room.",
            "How do vampires start their letters? Tomb it may concern.",
            "What's a ghost's favorite dessert? I scream.",
            "Why did the vampire read the newspaper? He heard it had great circulation.",
            "What do you call a chubby pumpkin? A plumpkin.",
            "Why are graveyards so noisy? Because of all the coffin.",
            "What kind of music do mummies like? Wrap music.",
            "How do you fix a cracked pumpkin? With a pumpkin patch.",
            "What do monsters eat for lunch? Ghoul-ash.",
            "What did the skeleton order at the restaurant? Spare ribs.",
            "Why are ghosts bad liars? You can see right through them.",
            "What does a panda ghost eat? Bam-BOO.",
        ],
    },
    "Thanksgiving": {
        "terms": ["turkey", "thanksgiving", "pilgrim"],
        "jokeapi": "Pun,Misc",
        "match": [
            "thanksgiving", "turkey", "turkeys", "pilgrim", "pilgrims",
            "cranberry", "cranberries", "stuffing", "stuffed", "gravy",
            "pie", "drumstick", "drumsticks",
        ],
        "jokes": [
            "Why did the turkey cross the road? It was the chicken's day off.",
            "What sound does a turkey's phone make? Wing wing.",
            "Why did the turkey join the band? Because it had the drumsticks.",
            "Why was the Thanksgiving soup so expensive? It had 24 carrots.",
            "What do you call a running turkey? Fast food.",
            "Why did the cranberries turn red? Because they saw the turkey dressing.",
            "What did the turkey say before it was roasted? Boy, I'm stuffed.",
            "What's the key to a great Thanksgiving dinner? The tur-key.",
            "Can a turkey jump higher than the Empire State Building? Yes. Buildings can't jump.",
            "What's a pilgrim's favorite kind of music? Plymouth Rock.",
            "If April showers bring May flowers, what do Mayflowers bring? Pilgrims.",
            "Why did the police arrest the turkey? They suspected fowl play.",
            "What did the turkey say to the computer? Google, google, google.",
        ],
    },
    "Christmas": {
        "terms": ["christmas", "santa", "snowman", "reindeer", "elf"],
        "jokeapi": "Christmas,Pun,Misc",
        "match": [
            "christmas", "xmas", "santa", "claus", "reindeer", "rudolph",
            "elf", "elves", "snowman", "snowmen", "sleigh", "mistletoe",
            "ornament", "ornaments", "tinsel", "gingerbread", "chimney",
            "stocking", "stockings", "north pole",
        ],
        "jokes": [
            "What do you call an elf who sings? A wrapper.",
            "What do snowmen eat for breakfast? Frosted Flakes.",
            "What do you call Santa's helpers? Subordinate clauses.",
            "Why is Santa so good at karate? He has a black belt.",
            "What do you get if you eat Christmas decorations? Tinsel-itis.",
            "What did the gingerbread man put on his bed? A cookie sheet.",
            "How does Santa keep track of all the fireplaces he's visited? He keeps a chimney log.",
            "What do reindeer hang on their Christmas trees? Horn-aments.",
            "What do you call a broke Santa? Saint Nickel-less.",
            "Why was the snowman looking through the carrots? He was picking his nose.",
            "What do you call a cat on the beach at Christmas? Sandy Claws.",
            "Why did the Christmas tree go to the barber? It needed a trim.",
            "How do snowmen get around? They ride an icicle.",
            "What do elves learn in school? The elf-abet.",
        ],
    },
    "New Year's": {
        "terms": ["new year", "resolution", "calendar"],
        "jokeapi": "Pun,Misc",
        "match": [
            "new year", "new years", "new year's", "resolution", "resolutions",
            "calendar", "calendars", "midnight", "countdown", "january",
        ],
        "jokes": [
            "My New Year's resolution is to stop procrastinating. I'll start tomorrow.",
            "My New Year's resolution was to read more, so I turned on the subtitles.",
            "Why was the calendar so popular? It had a lot of dates.",
            "What's a New Year's resolution? Something that goes in one year and out the other.",
            "My New Year's resolution is 1920 by 1080.",
            "On New Year's Day I told everyone I hadn't showered since last year.",
            "Why did the calendar quit its job? Its days were numbered.",
            "Why did the man throw his calendar away at midnight? It was out of date.",
            "What's the best thing about New Year's resolutions? You only have to keep them for a week.",
            "What did the clock say on New Year's Eve? Time to party, I'm all wound up.",
            "Did you hear about the guy who kept his New Year's resolution? Neither did I.",
        ],
    },
}
SUBJECT_ORDER = [ANY_SUBJECT] + list(SUBJECTS)

_SUBJECT_RE = {
    name: re.compile(
        r"\b(" + "|".join(re.escape(w) for w in cfg["match"]) + r")\b", re.I
    )
    for name, cfg in SUBJECTS.items()
}


def on_subject(subject, text):
    """True when a joke actually mentions the subject."""
    pattern = _SUBJECT_RE.get(subject)
    return pattern is None or pattern.search(text) is not None


def builtin_subject_jokes(subject):
    return [
        {"id": "topic:%08x" % zlib.crc32(text.encode("utf-8")), "text": text}
        for text in SUBJECTS[subject]["jokes"]
    ]


# --------------------------------------------------------------------------
# Color helpers
# --------------------------------------------------------------------------


def _rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def mix(c1, c2, t):
    """Blend two hex colors. t=0 returns c1, t=1 returns c2."""
    a, b = _rgb(c1), _rgb(c2)
    return _hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


class Theme:
    def __init__(self, **kw):
        self.__dict__.update(kw)


DARK = Theme(
    name="dark",
    bg="#0E2029",
    card="#16303B",
    edge="#22505F",
    ink="#E9F4F2",
    muted="#7FA2AC",
    accent_a="#3FBBE8",
    accent_b="#57D69A",
    punch="#6BE3A8",
    on_accent="#08222B",
    ghost="#1B3B47",
    ghost_hover="#265667",
    warn="#FFB77D",
)

LIGHT = Theme(
    name="light",
    bg="#EDF5F4",
    card="#FFFFFF",
    edge="#D2E3E3",
    ink="#0C2027",
    muted="#5B7C86",
    accent_a="#0E93C9",
    accent_b="#17A06D",
    punch="#0F8558",
    on_accent="#FFFFFF",
    ghost="#DFEDEC",
    ghost_hover="#CEE2E1",
    warn="#B25E12",
)


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------


def data_dir():
    """A writable folder that survives PyInstaller's temp extraction."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or Path.home()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    folder = Path(base) / "DadJokeOfTheDay"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        folder = Path.cwd()
    return folder


class Store:
    """Seen jokes, saved jokes, and settings, persisted as JSON."""

    def __init__(self):
        self.dir = data_dir()
        self.seen_path = self.dir / "jokes_cache.json"
        self.saved_path = self.dir / "saved_jokes.json"
        self.settings_path = self.dir / "settings.json"

        self.seen = set()
        self.saved = []
        self.settings = {"theme": "dark", "geometry": "", "beat_ms": 850}

        self._migrate()
        self._load()

    def _migrate(self):
        """Pick up a jokes_cache.json sitting next to the old script."""
        if self.seen_path.exists():
            return
        try:
            legacy = Path(sys.argv[0]).resolve().parent / "jokes_cache.json"
            if legacy.exists() and legacy != self.seen_path:
                self.seen_path.write_text(
                    legacy.read_text(encoding="utf-8"), encoding="utf-8"
                )
        except OSError:
            pass

    def _read(self, path, default):
        try:
            if path.exists():
                with open(path, "r", encoding="utf-8") as fh:
                    return json.load(fh)
        except (OSError, ValueError):
            pass
        return default

    def _write(self, path, payload):
        try:
            tmp = path.with_suffix(path.suffix + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=1)
            os.replace(tmp, path)
        except OSError:
            pass

    def _load(self):
        self.seen = set(self._read(self.seen_path, {}).get("used_jokes", []))
        self.saved = self._read(self.saved_path, [])
        self.settings.update(self._read(self.settings_path, {}))

    def mark_seen(self, joke_id):
        self.seen.add(joke_id)
        self._write(self.seen_path, {"used_jokes": sorted(self.seen)})

    def clear_seen(self):
        self.seen.clear()
        self._write(self.seen_path, {"used_jokes": []})

    def is_saved(self, joke_id):
        return any(j.get("id") == joke_id for j in self.saved)

    def toggle_saved(self, joke):
        if self.is_saved(joke["id"]):
            self.saved = [j for j in self.saved if j.get("id") != joke["id"]]
            state = False
        else:
            self.saved.insert(
                0,
                {
                    "id": joke["id"],
                    "text": joke["text"],
                    "date": date.today().isoformat(),
                },
            )
            state = True
        self._write(self.saved_path, self.saved)
        return state

    def remove_saved(self, joke_id):
        self.saved = [j for j in self.saved if j.get("id") != joke_id]
        self._write(self.saved_path, self.saved)

    def save_settings(self, **kw):
        self.settings.update(kw)
        self._write(self.settings_path, self.settings)


# --------------------------------------------------------------------------
# Joke source
# --------------------------------------------------------------------------


def work_safe(text):
    return _BLOCKED_RE.search(text) is None


def split_joke(text):
    """Separate setup from punchline on the first '?' or terminal break."""
    text = " ".join(text.split())
    if "?" in text:
        head, tail = text.split("?", 1)
        head, tail = head.strip() + "?", tail.strip()
        if tail:
            return head, tail
        return head, ""
    for mark in (" ... ", "... ", " -- ", " – ", " — "):
        if mark in text:
            head, tail = text.split(mark, 1)
            if tail.strip():
                return head.strip(), tail.strip()
    parts = re.split(r"(?<=[.!])\s+", text)
    if len(parts) > 1 and len(parts[-1]) < len(text) * 0.7:
        return " ".join(parts[:-1]).strip(), parts[-1].strip()
    return text, ""


def _get_json(url, timeout=5):
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_jokeapi(data):
    """Turn a JokeAPI response into [{"id", "text"}]. Handles both the
    'single' and 'twopart' joke types, and the one-joke vs. many-jokes shape."""
    if not isinstance(data, dict) or data.get("error"):
        return []
    items = data["jokes"] if "jokes" in data else [data]
    out = []
    for r in items or []:
        if not isinstance(r, dict) or r.get("error") or r.get("id") is None:
            continue
        if r.get("type") == "twopart":
            setup = (r.get("setup") or "").strip()
            delivery = (r.get("delivery") or "").strip()
            if not (setup and delivery):
                continue
            joiner = " " if setup.endswith("?") else " ... "
            text = setup + joiner + delivery
        else:
            text = (r.get("joke") or "").strip()
        if text:
            out.append({"id": "jokeapi:%s" % r["id"], "text": text})
    return out


class JokeSource:
    """Keeps a buffer of unseen, work-safe jokes topped up in the background."""

    def __init__(self, store, subject=ANY_SUBJECT):
        self.store = store
        self.buffer = deque()
        self.lock = threading.Lock()
        self.filling = False
        self.offline = False
        self.subject = subject if subject in SUBJECTS else ANY_SUBJECT
        # Bumped on every subject change so a fetch that was already running
        # for the old subject can't slip its jokes into the new one.
        self.generation = 0
        self._waiters = []
        self._fallback = list(FALLBACK_JOKES)
        random.shuffle(self._fallback)

    def set_subject(self, subject):
        with self.lock:
            self.subject = subject if subject in SUBJECTS else ANY_SUBJECT
            self.generation += 1
            self.buffer.clear()

    def take(self):
        with self.lock:
            if self.buffer:
                return self.buffer.popleft()
        return None

    def count(self):
        with self.lock:
            return len(self.buffer)

    def fill_async(self, on_done=None):
        """Top the buffer up in the background. on_done runs once the buffer
        holds jokes for the current subject (or the fetch has given up)."""
        with self.lock:
            if on_done:
                self._waiters.append(on_done)
            if self.filling:
                return  # the running fill will call us back
            if len(self.buffer) >= BUFFER_TARGET:
                waiters, self._waiters = self._waiters, []
            else:
                waiters = None
                self.filling = True
        if waiters is not None:
            for cb in waiters:
                cb()
            return
        threading.Thread(target=self._fill, daemon=True).start()

    def _dedup(self, candidates, require_unseen):
        with self.lock:
            pending_ids = {j["id"] for j in self.buffer}
        picked, ids = [], set()
        for j in candidates:
            jid = j["id"]
            if jid in ids or jid in pending_ids:
                continue  # already queued this batch, or already buffered
            if require_unseen and jid in self.store.seen:
                continue
            if not work_safe(j["text"]):
                continue
            picked.append(j)
            ids.add(jid)
        return picked

    def _fill(self):
        with self.lock:
            gen, subject = self.generation, self.subject
        try:
            if subject in SUBJECTS:
                fresh, offline = self._collect_subject(subject)
            else:
                fresh, offline = self._collect_any(), False
        except Exception:
            fresh, offline = None, True

        restart = False
        with self.lock:
            if gen != self.generation:
                restart = True  # subject changed mid-fetch; discard and redo
            else:
                self.offline = offline
                if fresh:
                    self.buffer.extend(fresh)
                elif not self.buffer and offline:
                    self.buffer.extend(self._offline_jokes())
                waiters, self._waiters = self._waiters, []
                self.filling = False
        if restart:
            self._fill()
            return
        for cb in waiters:
            cb()

    def _collect_any(self):
        fresh, jokes = [], []
        for _ in range(MAX_FETCH_ATTEMPTS):
            jokes = self._fetch_batch()
            fresh = self._dedup(jokes, require_unseen=True)
            if fresh:
                return fresh  # found something new; no need to ask again
        # Several batches in a row were all seen already; the pool is
        # probably exhausted, so allow repeats rather than leaving the user
        # staring at an empty card.
        return self._dedup(jokes, require_unseen=False)

    def _collect_subject(self, subject):
        """Online matches for the subject plus its built-in jokes. Returns
        (jokes, offline). Never comes back empty."""
        online, offline = [], False
        try:
            online = self._search_subject(subject)
        except (urllib.error.URLError, TimeoutError, OSError):
            offline = True
        candidates = [j for j in online if on_subject(subject, j["text"])]
        candidates += builtin_subject_jokes(subject)
        random.shuffle(candidates)
        fresh = self._dedup(candidates, require_unseen=True)
        if not fresh:
            # Every joke on this subject has been seen; start the round over.
            fresh = self._dedup(candidates, require_unseen=False)
        return fresh, offline

    def _search_subject(self, subject):
        """Ask both online sources for jokes on the subject. A source that
        answers unhelpfully is skipped; no network at all raises."""
        cfg = SUBJECTS[subject]
        found = []
        term = random.choice(cfg["terms"])
        try:
            url = API_JOKEAPI.format(categories=cfg["jokeapi"]) + (
                "&contains=" + urllib.parse.quote(term)
            )
            found += _parse_jokeapi(_get_json(url))
        except urllib.error.HTTPError:
            pass
        except (ValueError, KeyError):
            pass
        try:
            term = random.choice(cfg["terms"])
            data = _get_json(API_TERM_SEARCH.format(term=urllib.parse.quote(term)))
            found += [
                {"id": r.get("id") or r["joke"][:24], "text": r["joke"]}
                for r in data.get("results") or []
                if r.get("joke")
            ]
        except urllib.error.HTTPError:
            pass
        except (ValueError, KeyError):
            pass
        return found

    def _fetch_batch(self):
        """JokeAPI first; if it answers but not usefully, try the backup."""
        try:
            jokes = _parse_jokeapi(
                _get_json(API_JOKEAPI.format(categories=JOKEAPI_CATEGORIES))
            )
            if jokes:
                random.shuffle(jokes)
                return jokes
        except urllib.error.HTTPError:
            pass  # The API replied, just not usefully — try the backup.
        except (urllib.error.URLError, TimeoutError, OSError):
            raise  # No route to the internet; don't burn another 5s.
        except (ValueError, KeyError):
            pass
        return self._fetch_icanhaz()

    def _fetch_icanhaz(self):
        """Backup source. One request fills the buffer; a second is only worth
        trying if the server actually answered the first."""
        try:
            data = _get_json(API_SEARCH.format(page=random.randint(1, 22)))
            results = data.get("results") or []
            if results:
                random.shuffle(results)
                return [
                    {"id": r.get("id") or r["joke"][:24], "text": r["joke"]}
                    for r in results
                    if r.get("joke")
                ]
        except urllib.error.HTTPError:
            pass  # The API replied, just not usefully — worth a retry.
        except (urllib.error.URLError, TimeoutError, OSError):
            raise  # No route to the internet; don't burn another 5s.
        except (ValueError, KeyError):
            pass
        data = _get_json(API_SINGLE)
        return [{"id": data.get("id") or data["joke"][:24], "text": data["joke"]}]

    def _offline_jokes(self):
        if not self._fallback:
            self._fallback = list(FALLBACK_JOKES)
            random.shuffle(self._fallback)
        picks, out = self._fallback[:BUFFER_TARGET], []
        self._fallback = self._fallback[BUFFER_TARGET:]
        for text in picks:
            out.append({"id": "offline:" + text[:24], "text": text})
        return out


# --------------------------------------------------------------------------
# Canvas widgets
# --------------------------------------------------------------------------


def round_points(x1, y1, x2, y2, r):
    return [
        x1 + r,
        y1,
        x2 - r,
        y1,
        x2,
        y1,
        x2,
        y1 + r,
        x2,
        y2 - r,
        x2,
        y2,
        x2 - r,
        y2,
        x1 + r,
        y2,
        x1,
        y2,
        x1,
        y2 - r,
        x1,
        y1 + r,
        x1,
        y1,
    ]


def draw_mustache(canvas, cx, cy, w, h, color, tags=()):
    """A single mustache, drawn as two mirrored curves."""
    for side in (-1, 1):
        pts = [
            cx,
            cy - 0.12 * h,
            cx + side * 0.20 * w,
            cy - 0.36 * h,
            cx + side * 0.44 * w,
            cy - 0.26 * h,
            cx + side * 0.50 * w,
            cy + 0.10 * h,
            cx + side * 0.36 * w,
            cy + 0.40 * h,
            cx + side * 0.18 * w,
            cy + 0.20 * h,
            cx + side * 0.07 * w,
            cy + 0.30 * h,
            cx,
            cy + 0.16 * h,
        ]
        canvas.create_polygon(pts, fill=color, outline=color, smooth=True, tags=tags)


class PillButton(tk.Canvas):
    """A rounded button. 'primary' fills with the blue-to-green gradient."""

    def __init__(
        self,
        parent,
        text,
        command,
        theme,
        style="primary",
        width=160,
        height=42,
        font=None,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            bd=0,
            highlightthickness=0,
            bg=theme.bg,
            takefocus=0,
        )
        self.text = text
        self.command = command
        self.theme = theme
        self.style = style
        self._cw, self._ch = width, height
        self._r = height / 2
        self._font = font or ("Segoe UI", 10, "bold")
        self._hover = False
        self._down = False
        self._enabled = True

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.redraw()

    # -- state ----------------------------------------------------------
    def set_theme(self, theme):
        self.theme = theme
        self.configure(bg=theme.bg)
        self.redraw()

    def set_text(self, text):
        self.text = text
        self.redraw()

    def set_enabled(self, value):
        self._enabled = bool(value)
        self.configure(cursor="hand2" if value else "")
        self.redraw()

    # -- events ---------------------------------------------------------
    def _on_enter(self, _):
        self._hover = True
        self.redraw()

    def _on_leave(self, _):
        self._hover = self._down = False
        self.redraw()

    def _on_press(self, _):
        if self._enabled:
            self._down = True
            self.redraw()

    def _on_release(self, _):
        was_down = self._down
        self._down = False
        self.redraw()
        if was_down and self._enabled and self.command:
            self.command()

    # -- painting -------------------------------------------------------
    def redraw(self):
        self.delete("all")
        t, w, h, r = self.theme, self._cw, self._ch, self._r

        if not self._enabled:
            top = bot = mix(t.bg, t.muted, 0.25)
            label = mix(t.bg, t.muted, 0.7)
        elif self.style == "primary":
            top, bot = t.accent_a, t.accent_b
            if self._down:
                top, bot = mix(top, "#000000", 0.18), mix(bot, "#000000", 0.18)
            elif self._hover:
                top, bot = mix(top, "#ffffff", 0.14), mix(bot, "#ffffff", 0.14)
            label = t.on_accent
        else:
            base = t.ghost_hover if (self._hover or self._down) else t.ghost
            if self._down:
                base = mix(base, "#000000", 0.12)
            top = bot = base
            label = t.ink if self._hover else t.muted

        for i in range(int(h)):
            y = i + 0.5
            if y < r:
                dx = r - math.sqrt(max(r * r - (r - y) ** 2, 0))
            elif y > h - r:
                dx = r - math.sqrt(max(r * r - (y - (h - r)) ** 2, 0))
            else:
                dx = 0
            self.create_line(dx, i, w - dx, i, fill=mix(top, bot, i / max(h - 1, 1)))

        shift = 1 if self._down else 0
        self.create_text(
            w / 2, h / 2 + shift, text=self.text, fill=label, font=self._font
        )


class JokeCard(tk.Canvas):
    """The speech bubble. Owns the setup, the punchline, and the beat."""

    def __init__(self, parent, theme, on_click):
        super().__init__(parent, bd=0, highlightthickness=0, bg=theme.bg)
        self.theme = theme
        self.on_click = on_click
        self.setup_text = ""
        self.punch_text = ""
        self.revealed = False
        self.tone = "normal"  # normal | loading | error
        self._size = (0, 0)
        self._anim = None
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", lambda _e: self.on_click())
        self.configure(cursor="hand2")

    def set_theme(self, theme):
        self.theme = theme
        self.configure(bg=theme.bg)
        self.render()

    def show(self, setup, punch, tone="normal", revealed=False):
        self.setup_text, self.punch_text = setup, punch
        self.tone, self.revealed = tone, revealed
        self.render()

    def reveal(self):
        if self.revealed or not self.punch_text:
            return False
        self.revealed = True
        self.render()
        self._fade_in()
        return True

    def _on_configure(self, event):
        if (event.width, event.height) != self._size:
            self._size = (event.width, event.height)
            self.render()

    # -- painting -------------------------------------------------------
    def render(self):
        self.delete("all")
        self._punch_id = None
        t = self.theme
        w, h = self._size
        if w < 40 or h < 40:
            return

        # The bubble stops growing past a comfortable reading width.
        tail_h = 18
        bw = min(w - 2, 760)
        bx1 = (w - bw) / 2
        bx2 = bx1 + bw
        by1, by2 = 1, h - tail_h - 1
        radius = 26

        self.create_polygon(
            round_points(bx1, by1, bx2, by2, radius),
            fill=t.card,
            outline=t.edge,
            width=1,
            smooth=True,
        )
        tx = bx1 + 34
        self.create_polygon(
            tx,
            by2 - 4,
            tx,
            by2 + tail_h,
            tx + 26,
            by2 - 4,
            fill=t.card,
            outline=t.edge,
            width=1,
            smooth=False,
        )
        self.create_line(tx + 1, by2 - 5, tx + 25, by2 - 5, fill=t.card, width=3)

        pad = 34
        text_w = min(max(int(bw - pad * 2), 80), 560)
        cx = (bx1 + bx2) / 2

        mus_color = mix(t.card, t.muted, 0.55 if self.tone == "normal" else 0.35)
        mus_y = by1 + 34
        draw_mustache(self, cx, mus_y, 40, 22, mus_color, tags=("block",))

        setup_fill = (
            t.warn
            if self.tone == "error"
            else (t.muted if self.tone == "loading" else t.ink)
        )

        s_id = self.create_text(
            cx,
            mus_y + 26,
            text=self.setup_text,
            width=text_w,
            font=("Georgia", 16),
            fill=setup_fill,
            justify="center",
            anchor="n",
            tags=("block",),
        )
        block_bottom = self.bbox(s_id)[3]

        if self.punch_text:
            # Always laid out, even before the reveal — it simply starts the
            # same color as the card, so the punchline fades in without
            # nudging the setup around.
            shown = t.warn if self.tone == "error" else t.punch
            p_id = self.create_text(
                cx,
                block_bottom + 20,
                text=self.punch_text,
                width=text_w,
                font=("Segoe UI", 18, "bold"),
                fill=shown if self.revealed else t.card,
                justify="center",
                anchor="n",
                tags=("block",),
            )
            block_bottom = self.bbox(p_id)[3]
            self._punch_id = p_id

        # Center the whole block vertically inside the bubble.
        free = (by2 - by1) - (block_bottom - by1)
        dy = max((free / 2) - 12, 0)
        if dy > 1:
            self.move("block", 0, dy)

    def _fade_in(self):
        if not getattr(self, "_punch_id", None):
            return
        target = self.theme.warn if self.tone == "error" else self.theme.punch
        start = self.theme.card
        steps = 9

        def step(i):
            if i > steps or not self._punch_id or not self.find_withtag(self._punch_id):
                return
            try:
                self.itemconfig(self._punch_id, fill=mix(start, target, i / steps))
            except tk.TclError:
                return
            self._anim = self.after(22, step, i + 1)

        step(0)


# --------------------------------------------------------------------------
# Saved jokes window
# --------------------------------------------------------------------------


class SavedWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        t = app.theme
        self.title("Saved jokes")
        self.configure(bg=t.bg)
        self.geometry("460x520")
        self.minsize(360, 300)
        self.transient(app.root)
        app.apply_icon(self)

        header = tk.Label(
            self, text="Saved jokes", bg=t.bg, fg=t.ink, font=("Segoe UI", 13, "bold")
        )
        header.pack(anchor="w", padx=20, pady=(18, 2))
        self.count_label = tk.Label(
            self, text="", bg=t.bg, fg=t.muted, font=("Segoe UI", 9)
        )
        self.count_label.pack(anchor="w", padx=20, pady=(0, 12))

        wrap = tk.Frame(self, bg=t.bg)
        wrap.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 16))
        self.canvas = tk.Canvas(wrap, bg=t.bg, bd=0, highlightthickness=0)
        scroll = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=t.bg)
        self.inner.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfig(self._window, width=e.width)
        )
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.bind_all("<MouseWheel>", self._wheel)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.refresh()

    def _wheel(self, event):
        try:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except tk.TclError:
            pass

    def destroy(self):
        try:
            self.canvas.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass
        self.app.saved_window = None
        super().destroy()

    def refresh(self):
        t = self.app.theme
        for child in self.inner.winfo_children():
            child.destroy()
        saved = self.app.store.saved
        self.count_label.config(
            text=f"{len(saved)} kept" if saved else "Nothing kept yet"
        )

        if not saved:
            tk.Label(
                self.inner,
                text="Press S on a joke you like and it lands here.",
                bg=t.bg,
                fg=t.muted,
                font=("Segoe UI", 10),
                wraplength=380,
                justify="left",
            ).pack(anchor="w", padx=8, pady=20)
            return

        for entry in saved:
            row = tk.Frame(
                self.inner, bg=t.card, highlightthickness=1, highlightbackground=t.edge
            )
            row.pack(fill=tk.X, padx=6, pady=5)
            tk.Label(
                row,
                text=entry["text"],
                bg=t.card,
                fg=t.ink,
                font=("Georgia", 11),
                wraplength=340,
                justify="left",
            ).pack(anchor="w", padx=14, pady=(12, 4))
            bar = tk.Frame(row, bg=t.card)
            bar.pack(fill=tk.X, padx=14, pady=(0, 10))
            tk.Label(
                bar,
                text=entry.get("date", ""),
                bg=t.card,
                fg=t.muted,
                font=("Segoe UI", 8),
            ).pack(side=tk.LEFT)
            self._mini(bar, "Remove", lambda e=entry: self._remove(e)).pack(
                side=tk.RIGHT
            )
            self._mini(bar, "Copy", lambda e=entry: self.app.copy_text(e["text"])).pack(
                side=tk.RIGHT, padx=(0, 10)
            )

    def _mini(self, parent, text, command):
        t = self.app.theme
        label = tk.Label(
            parent,
            text=text,
            bg=t.card,
            fg=t.muted,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        label.bind("<Button-1>", lambda _e: command())
        label.bind("<Enter>", lambda _e: label.config(fg=t.ink))
        label.bind("<Leave>", lambda _e: label.config(fg=t.muted))
        return label

    def _remove(self, entry):
        self.app.store.remove_saved(entry["id"])
        self.refresh()
        self.app.sync_save_button()
        self.app.update_footer()


# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------


class App:
    def __init__(self, root):
        self.root = root
        self.store = Store()
        self.theme = DARK if self.store.settings.get("theme") == "dark" else LIGHT
        self.source = JokeSource(
            self.store, self.store.settings.get("subject", ANY_SUBJECT)
        )

        self.history = []
        self.index = -1
        self.saved_window = None
        self._toast_after = None
        self._beat_after = None
        self._alive = True
        self._events = queue.Queue()

        root.title(APP_NAME)
        root.minsize(600, 460)
        root.geometry(self.store.settings.get("geometry") or "660x560")
        root.configure(bg=self.theme.bg)
        self.apply_icon(root)

        self._build()
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.quit)

        self.card.show("Warming up the pun press…", "", tone="loading")
        self._pump_after = None
        self._pump()
        root.after(120, self.next_joke)

    def post(self, callback):
        """Hand work back to the UI thread. Safe to call from anywhere —
        tkinter is not thread-safe, so background threads queue instead of
        touching widgets."""
        self._events.put(callback)

    def _pump(self):
        while True:
            try:
                job = self._events.get_nowait()
            except queue.Empty:
                break
            try:
                job()
            except tk.TclError:
                return
        if self._alive:
            self._pump_after = self.later(self._pump, 60)

    def later(self, callback, delay=0):
        """root.after that quietly gives up once the window is gone."""
        if not self._alive:
            return None
        try:
            return self.root.after(delay, callback)
        except (tk.TclError, RuntimeError):
            return None

    def cancel(self, handle):
        if handle:
            try:
                self.root.after_cancel(handle)
            except (tk.TclError, ValueError):
                pass

    # -- chrome ---------------------------------------------------------
    def apply_icon(self, window):
        for name in ("icon.ico", "icon.png"):
            path = Path(getattr(sys, "_MEIPASS", Path(sys.argv[0]).parent)) / name
            try:
                if not path.exists():
                    continue
                if path.suffix == ".ico" and sys.platform == "win32":
                    window.iconbitmap(str(path))
                    return
                window.iconphoto(False, tk.PhotoImage(file=str(path)))
                return
            except (tk.TclError, OSError):
                continue

    def _build(self):
        t = self.theme

        self.strip = tk.Canvas(self.root, height=3, bd=0, highlightthickness=0, bg=t.bg)
        self.strip.pack(fill=tk.X, side=tk.TOP)
        self.strip.bind("<Configure>", self._paint_strip)

        header = tk.Frame(self.root, bg=t.bg)
        header.pack(fill=tk.X, padx=26, pady=(18, 6))
        self.header = header

        self.wordmark = tk.Label(
            header,
            text="Dad Joke of the Day",
            bg=t.bg,
            fg=t.ink,
            font=("Segoe UI", 15, "bold"),
        )
        self.wordmark.pack(side=tk.LEFT)

        self.theme_btn = PillButton(
            header,
            "Light",
            self.toggle_theme,
            t,
            style="ghost",
            width=64,
            height=28,
            font=("Segoe UI", 9, "bold"),
        )
        self.theme_btn.pack(side=tk.RIGHT)
        self.saved_btn = PillButton(
            header,
            "Saved",
            self.open_saved,
            t,
            style="ghost",
            width=74,
            height=28,
            font=("Segoe UI", 9, "bold"),
        )
        self.saved_btn.pack(side=tk.RIGHT, padx=(0, 8))
        self.topic_btn = PillButton(
            header,
            self._topic_label(),
            self.open_topic_menu,
            t,
            style="ghost",
            width=158,
            height=28,
            font=("Segoe UI", 9, "bold"),
        )
        self.topic_btn.pack(side=tk.RIGHT, padx=(0, 8))
        self.subject_var = tk.StringVar(value=self.source.subject)
        self.topic_menu = tk.Menu(self.root, tearoff=0)
        for i, name in enumerate(SUBJECT_ORDER):
            if i == 1:
                self.topic_menu.add_separator()
            self.topic_menu.add_radiobutton(
                label=name,
                value=name,
                variable=self.subject_var,
                command=lambda n=name: self.choose_subject(n),
            )
        self._style_menu()

        holder = tk.Frame(self.root, bg=t.bg)
        holder.pack(fill=tk.BOTH, expand=True, padx=26, pady=(6, 4))
        self.holder = holder
        self.card = JokeCard(holder, t, self.on_card_click)
        self.card.pack(fill=tk.BOTH, expand=True)

        self.toast = tk.Label(
            self.root,
            text="",
            bg=t.card,
            fg=t.ink,
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=7,
        )

        controls = tk.Frame(self.root, bg=t.bg)
        controls.pack(fill=tk.X, padx=26, pady=(6, 2))
        self.controls = controls

        self.prev_btn = PillButton(
            controls,
            "Back",
            self.prev_joke,
            t,
            style="ghost",
            width=64,
            height=38,
            font=("Segoe UI", 9, "bold"),
        )
        self.prev_btn.pack(side=tk.LEFT)
        self.save_btn = PillButton(
            controls,
            "Save",
            self.toggle_save,
            t,
            style="ghost",
            width=76,
            height=38,
            font=("Segoe UI", 9, "bold"),
        )
        self.save_btn.pack(side=tk.LEFT, padx=8)
        self.copy_btn = PillButton(
            controls,
            "Copy",
            self.copy_current,
            t,
            style="ghost",
            width=68,
            height=38,
            font=("Segoe UI", 9, "bold"),
        )
        self.copy_btn.pack(side=tk.LEFT)

        self.next_btn = PillButton(
            controls,
            "Next joke",
            self.advance,
            t,
            style="primary",
            width=150,
            height=38,
            font=("Segoe UI", 10, "bold"),
        )
        self.next_btn.pack(side=tk.RIGHT)

        self.footer = tk.Label(
            self.root, text="", bg=t.bg, fg=t.muted, font=("Segoe UI", 8)
        )
        self.footer.pack(fill=tk.X, padx=26, pady=(6, 14))
        self.footer.configure(anchor="w")

        self.theme_btn.set_text("Light" if t.name == "dark" else "Dark")
        self.update_footer()

    def _paint_strip(self, _event=None):
        t = self.theme
        self.strip.delete("all")
        w = max(self.strip.winfo_width(), 1)
        for x in range(w):
            self.strip.create_line(
                x, 0, x, 3, fill=mix(t.accent_a, t.accent_b, x / max(w - 1, 1))
            )

    def _bind_keys(self):
        r = self.root
        r.bind("<space>", lambda _e: self.advance())
        r.bind("<Return>", lambda _e: self.advance())
        r.bind("<Right>", lambda _e: self.advance())
        r.bind("<Left>", lambda _e: self.prev_joke())
        r.bind("<Key-s>", lambda _e: self.toggle_save())
        r.bind("<Key-S>", lambda _e: self.toggle_save())
        r.bind("<Control-c>", lambda _e: self.copy_current())
        r.bind("<Key-l>", lambda _e: self.open_saved())
        r.bind("<Key-t>", lambda _e: self.toggle_theme())
        r.bind("<Control-r>", lambda _e: self.reset_history())
        r.bind("<Key-o>", lambda _e: self.open_topic_menu())

    # -- theming --------------------------------------------------------
    def toggle_theme(self):
        self.theme = LIGHT if self.theme.name == "dark" else DARK
        self.store.save_settings(theme=self.theme.name)
        t = self.theme
        self.root.configure(bg=t.bg)
        for widget in (self.header, self.holder, self.controls, self.strip):
            widget.configure(bg=t.bg)
        self.wordmark.configure(bg=t.bg, fg=t.ink)
        self.footer.configure(bg=t.bg, fg=t.muted)
        self.toast.configure(bg=t.card, fg=t.ink)
        for btn in (
            self.theme_btn,
            self.saved_btn,
            self.topic_btn,
            self.prev_btn,
            self.save_btn,
            self.copy_btn,
            self.next_btn,
        ):
            btn.set_theme(t)
        self.theme_btn.set_text("Light" if t.name == "dark" else "Dark")
        self.card.set_theme(t)
        self._style_menu()
        self._paint_strip()
        if self.saved_window:
            self.saved_window.destroy()
            self.open_saved()

    # -- topics ---------------------------------------------------------
    def _topic_label(self):
        return "Topic: %s  \u25be" % self.source.subject

    def _style_menu(self):
        t = self.theme
        self.topic_menu.configure(
            bg=t.card,
            fg=t.ink,
            activebackground=t.ghost_hover,
            activeforeground=t.ink,
            selectcolor=t.punch,
            font=("Segoe UI", 10),
            bd=0,
        )

    def open_topic_menu(self):
        btn = self.topic_btn
        x = btn.winfo_rootx()
        y = btn.winfo_rooty() + btn.winfo_height() + 4
        try:
            self.topic_menu.tk_popup(x, y)
        finally:
            self.topic_menu.grab_release()

    def choose_subject(self, name):
        self.subject_var.set(name)
        if name == self.source.subject:
            return
        self.source.set_subject(name)
        self.store.save_settings(subject=self.source.subject)
        self.topic_btn.set_text(self._topic_label())
        # Forward history belongs to the old topic; Next should fetch new jokes.
        del self.history[self.index + 1 :]
        self.show_toast("Topic: %s" % self.source.subject)
        self.next_joke()

    # -- joke flow ------------------------------------------------------
    @property
    def current(self):
        if 0 <= self.index < len(self.history):
            return self.history[self.index]
        return None

    def on_card_click(self):
        self.advance()

    def advance(self):
        """One key does both jobs: reveal the punchline, then move on."""
        if self.card.punch_text and not self.card.revealed:
            self.cancel(self._beat_after)
            self._beat_after = None
            self.card.reveal()
            return
        self.next_joke()

    def next_joke(self):
        if self.index < len(self.history) - 1:
            self.index += 1
            self._present(self.current, reveal_now=True)
            return

        joke = self.source.take()
        if joke:
            self._push(joke)
            self.source.fill_async(lambda: self.post(self.update_footer))
            return

        self.next_btn.set_enabled(False)
        self.card.show("Rounding up a fresh one…", "", tone="loading")
        self.footer.config(text="Fetching…")
        self.source.fill_async(lambda: self.post(self._after_fill))

    def _after_fill(self):
        self.next_btn.set_enabled(True)
        joke = self.source.take()
        if joke:
            self._push(joke)
        else:
            self.card.show(
                "No connection, and the backup jokes are exhausted.",
                "Check the network and press Next joke.",
                tone="error",
                revealed=True,
            )
        self.update_footer()

    def _push(self, joke):
        setup, punch = split_joke(joke["text"])
        joke = dict(joke, setup=setup, punch=punch)
        self.history.append(joke)
        self.index = len(self.history) - 1
        if not joke["id"].startswith("offline:"):
            self.store.mark_seen(joke["id"])
        self._present(joke)

    def _present(self, joke, reveal_now=False):
        self.cancel(self._beat_after)
        self._beat_after = None
        self.card.show(
            joke["setup"], joke["punch"], revealed=reveal_now or not joke["punch"]
        )
        self.prev_btn.set_enabled(self.index > 0)
        self.sync_save_button()
        self.update_footer()
        if joke["punch"] and not reveal_now:
            delay = int(self.store.settings.get("beat_ms", 850))
            self._beat_after = self.later(self._beat, delay)

    def _beat(self):
        self._beat_after = None
        self.card.reveal()

    def prev_joke(self):
        if self.index > 0:
            self.index -= 1
            self._present(self.current, reveal_now=True)

    def reset_history(self):
        self.store.clear_seen()
        self.history.clear()
        self.index = -1
        self.show_toast("Seen list cleared")
        self.next_joke()

    # -- actions --------------------------------------------------------
    def toggle_save(self):
        joke = self.current
        if not joke:
            return
        added = self.store.toggle_saved(joke)
        self.sync_save_button()
        self.update_footer()
        self.show_toast("Saved" if added else "Removed from saved")
        if self.saved_window:
            self.saved_window.refresh()

    def sync_save_button(self):
        joke = self.current
        saved = bool(joke) and self.store.is_saved(joke["id"])
        self.save_btn.set_text("Saved" if saved else "Save")
        self.save_btn.set_enabled(joke is not None)

    def copy_current(self):
        joke = self.current
        if joke:
            self.copy_text(joke["text"])

    def copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()
        self.show_toast("Copied to clipboard")

    def open_saved(self):
        if self.saved_window:
            self.saved_window.lift()
            self.saved_window.focus_force()
            return
        self.saved_window = SavedWindow(self)

    # -- feedback -------------------------------------------------------
    def show_toast(self, message):
        self.cancel(self._toast_after)
        self.toast.config(text=message, bg=self.theme.card, fg=self.theme.ink)
        self.toast.place(
            relx=0.5, rely=1.0, anchor="s", y=-self.controls.winfo_height() - 46
        )
        self._toast_after = self.later(self._hide_toast, 1600)

    def _hide_toast(self, step=0):
        self._toast_after = None
        if step >= 8:
            self.toast.place_forget()
            return
        self.toast.config(
            fg=mix(self.theme.ink, self.theme.bg, step / 8),
            bg=mix(self.theme.card, self.theme.bg, step / 8),
        )
        self._toast_after = self.later(lambda: self._hide_toast(step + 1), 28)

    def update_footer(self):
        seen = len(self.store.seen)
        saved = len(self.store.saved)
        bits = [f"{seen} seen", f"{saved} saved"]
        if self.source.subject != ANY_SUBJECT:
            bits.insert(0, self.source.subject)
        if self.source.offline:
            bits.append("no connection — showing built-in jokes")
        bits.append("Space reveals, then moves on")
        bits.append("S saves")
        bits.append("L opens your saved jokes")
        self.footer.config(text="   ·   ".join(bits))
        self.saved_btn.set_text(f"Saved {saved}" if saved else "Saved")

    # -- lifecycle ------------------------------------------------------
    def quit(self):
        self._alive = False
        self.cancel(self._beat_after)
        self.cancel(self._toast_after)
        self.cancel(getattr(self, "_pump_after", None))
        try:
            self.store.save_settings(geometry=self.root.geometry())
        finally:
            self.root.destroy()


def enable_hidpi():
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    enable_hidpi()
    root = tk.Tk()
    try:
        dpi = root.winfo_fpixels("1i")
        root.tk.call("tk", "scaling", dpi / 72.0)
    except tk.TclError:
        pass
    App(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()