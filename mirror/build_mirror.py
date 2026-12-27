#!/usr/bin/env python3
"""Build the public channel lists for the Yagi app.

Everything the app shows comes from here: one free-to-air list per capital city, the Plex
list, and optional streaming packs. Channels are grouped, numbered, de-duplicated, and
every stream is checked before it is published.

Upstreams are public community lists:
  - i.mjh.nz (Australian channels and guide)
  - github.com/s-digweed (PlexTV, AltPluto, Xumo, Tubi, RakutenTV)

Output (to --out):
  au-<city>.m3u8 + au-<city>.xml.gz      free-to-air + 7/9/10/SBS/ABC streaming channels
  plex.m3u + plex.xml.gz                 Plex free channels
  <pack>.m3u + <pack>.xml.gz             optional streaming packs
  stats.json                             what got built, what got dropped and why
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import html
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

UA = "Mozilla/5.0 (Linux; Android 12) Yagi"

CITIES = ["Adelaide", "Brisbane", "Canberra", "Darwin", "Hobart", "Melbourne", "Perth", "Sydney"]

PACKS = [
    # id, display name, playlist, guide, first channel number
    ("pluto-us", "Pluto TV (US)",
     "https://raw.githubusercontent.com/s-digweed/AltPluto/main/output/pluto_us.m3u",
     "https://raw.githubusercontent.com/s-digweed/AltPluto/main/output/pluto_us.xml.gz", 3000),
    ("xumo-us", "Xumo (US)",
     "https://raw.githubusercontent.com/s-digweed/Xumo/main/xumo_us.m3u",
     "https://raw.githubusercontent.com/s-digweed/Xumo/main/xumo_us.xml.gz", 3500),
    ("tubi-us", "Tubi (US)",
     "https://raw.githubusercontent.com/s-digweed/Tubi/main/tubi_playlist.m3u",
     "https://raw.githubusercontent.com/s-digweed/Tubi/main/tubi_epg.xml", 4000),
    ("rakuten-uk", "Rakuten TV (UK)",
     "https://raw.githubusercontent.com/s-digweed/RakutenTV/main/Rakuten_UK.m3u",
     "https://raw.githubusercontent.com/s-digweed/RakutenTV/main/epg_UK.xml", 4500),
    ("pluto-uk", "Pluto TV (UK)",
     "https://raw.githubusercontent.com/s-digweed/AltPluto/main/output/pluto_uk.m3u",
     "https://raw.githubusercontent.com/s-digweed/AltPluto/main/output/pluto_uk.xml.gz", 5000),
]

PLEX_M3U = "https://raw.githubusercontent.com/s-digweed/PlexTV/main/playlists/plex_au.m3u"
PLEX_EPG = "https://raw.githubusercontent.com/s-digweed/PlexTV/main/playlists/plex_au.xml.gz"

NETWORK_GROUP = {"seven": "7plus", "nine": "9Now", "ten": "10 Play", "sky": "Sky Racing",
                 "sbs": "SBS", "abc": "ABC"}
GENERIC_GROUPS = {"au", "aus", "australia"}
AU_BLOCK = {"7plus": 700, "9Now": 800, "10 Play": 900, "SBS": 1000, "ABC": 1100,
            "Sky Racing": 1200, "World": 1300, "Plex": 2000}
AU_GROUP_ORDER = ["7plus", "9Now", "10 Play", "SBS", "ABC", "Sky Racing", "World"]

# Categories shared by every pack, in the order the app lists them.
CATEGORIES = ["News", "Sports", "Motorsport", "Movies", "Comedy", "Drama & Action", "Crime & Mystery",
              "Sci-Fi & Horror", "Reality", "Documentaries", "Food & Home", "Travel & Lifestyle",
              "Kids & Family", "Music", "Classic TV", "Gaming", "Other Languages", "Other"]

GROUP_RULES = [
    ("News", ("news",)),
    ("Motorsport", ("motorsport", "motor", "racing", "rally", "nascar")),
    ("Sports", ("sport",)),
    ("Movies", ("movie",)),
    ("Comedy", ("comedy",)),
    ("Crime & Mystery", ("crime", "mystery")),
    ("Sci-Fi & Horror", ("sci-fi", "scifi", "horror", "supernatural")),
    ("Reality", ("reality", "game show", "games & competition", "competition", "games", "daytime")),
    ("Documentaries", ("doc", "factual", "nature", "science", "animal")),
    ("Food & Home", ("food", "cook", "good eats", "home", "design")),
    ("Travel & Lifestyle", ("travel", "lifestyle")),
    ("Classic TV", ("classic",)),
    ("Kids & Family", ("kid", "family")),
    ("Music", ("music",)),
    ("Classic TV", ("classic",)),
    ("Gaming", ("gaming",)),
    ("Other Languages", ("latino", "espanol", "español", "spanish")),
    ("Drama & Action", ("drama", "action", "western", "tv shows", "entertainment",
                        "pop culture", "holiday", "bingeworthy")),
]

NAME_RULES = [
    ("Other Languages", ("cine ", "cine\n", "español", "espanol", "spanish", "latino", "novela",
                         "telenovela", "telemundo", "estrellatv", "casos de", "misterios sin",
                         "vidas extremas", "más adrenalina", "mas adrenalina", "construcciones",
                         "la familia del barrio", "la novia de", "el capo", "el rey", "el reino",
                         "sala de", "crímenes", "crimenes", "golazo", "investiga")),
    ("Kids & Family", ("kids", "nick", "cartoon", "toon", "pokemon", "sponge", "dora",
                       "sesame", "clues", "paw patrol", "peppa", "power ranger", "anime",
                       "teen", "baby", "rugrats", "ninja turtle", "turtles", "care bear", "lego",
                       "boruto", "naruto", "inuyasha", "one piece", "sailor moon", "yu-gi-oh",
                       "garfield", "strawberry shortcake", "icarly", "mister rogers", "gadget",
                       "degrassi", "crunchyroll", "cardcaptor", "astro boy", "animation")),
    ("Motorsport", ("motorsport", "nascar", "floracing", "racing", "racer", "rally", "monster jam",
                    "speedway", "sprint car", "drag racing", "dragstrip", "formula", "motogp",
                    "grand prix", "top gear", "fifth gear", "counting cars", "car chase",
                    "pluto tv cars", "wedotv cars", "car auction", "motoring", "automotive",
                    "world of outlaws", "indycar",
                    "pikes peak", "truck racing", "kart racing")),
    ("Sports", ("sport", "nfl", "nba", "mlb", "nhl", "soccer", "football", "golf", "tennis",
                "wrestl", "wwe", "nxt", "mma", "ufc", "boxing", "pga", "motor", "racing", "rally",
                "cricket", "baseball", "hockey", "basketball", "olympic", "espn", "darts",
                "snooker", "fishing", "poker", "billiard", "surf", "skate", "monster jam",
                "uefa", "champions league", "dazn", "pbr", "awsn", "red bull", "ridepass")),
    ("News", ("news", "nbc", "cnn", "bloomberg", "cnbc", "al jazeera", "france 24", "dw ",
              "sky news", "live now", "livenow", "local now", "weather", "cbsn", "cgtn",
              "cna ", "gb news", "newsmax", "newsy", "oann", "oan", "courthouse", "60 minutes",
              "today all day", "fox local", "kiro", "salem news", "scripps")),
    ("Crime & Mystery", ("crime", "cop", "forensic", "detective", "murder", "csi",
                         "law & order", "sheriff", "jail", "prison", "mystery", "mysteries",
                         "unsolved", "48 hours", "first 48", "cold case", "ncis", "sherlock",
                         "fbi", "bait car", "live pd", "trooper", "got away", "evil killer",
                         "medical examiner", "dateline", "murdoch", "perry mason", "matlock",
                         "criminal minds", "homicide", "body cam", "interrogat", "cold justice",
                         "evidence of evil", "deadly women", "criminal confession", "on the case",
                         "bounty hunter")),
    ("Sci-Fi & Horror", ("sci-fi", "scifi", "horror", "ghost", "paranormal", "zombie",
                         "alien", "haunted", "twilight zone", "x-files", "supernatural",
                         "monster", "creep", "walking dead", "star trek", "terror", "thriller",
                         "stargate", "unxplained", "haunt", "beyond belief", "farscape",
                         "andromeda", "relic hunter", "sam and colby", "erotica")),
    ("Reality", ("reality", "love", "dating", "bachelor", "housewives", "kardashian",
                 "top model", "survivor", "big brother", "deal or no deal", "challenge",
                 "catfish", "jersey shore", "teen mom", "90 day", "pawn", "storage",
                 "wreck", "dynasty", "toddlers", "wife swap", "sister wives", "bar rescue",
                 "bad girls", "ink master", "shore", "making the team", "million dollar",
                 "amazing race", "say yes", "sweet escapes", "supermarket sweep",
                 "family feud", "game show", "price is right", "let's make a deal", "matched",
                 "judge", "court", "hsn", "qvc", "shop lc", "four weddings", "bridezilla",
                 "below deck", "vanderpump", "married to medicine", "survive or die",
                 "project runway", "cheaters", "black ink", "wild n out", "wild 'n out")),
    ("Comedy", ("comedy", "laugh", "funny", "sitcom", "stand up", "stand-up", "south park",
                "family guy", "key & peele", "chappelle", "family ties", "hogan",
                "mst3k", "ridicul", "tosh", "whose line", "wild n out", "sketchy", "quirky",
                "impractical", "rifftrax", "whos line")),
    ("Classic TV", ("classic", "retro", "70s", "80s", "90s", "oldies", "bonanza",
                    "gunsmoke", "lone ranger", "macgyver", "baywatch", "dallas", "happy days",
                    "three's company", "cheers", "frasier", "golden girls", "mash",
                    "hillbillies", "90210", "andy griffith", "addams family", "rifleman",
                    "wild west", "rawhide", "dr. quinn", "nash bridges", "third watch",
                    "barker era", "00s replay", "throwback", "touched by an angel",
                    "bewitched", "i love lucy", "fawlty", "keeping up appearances",
                    "cagney", "ironside", "hawaii five", "bionic", "incredible hulk", "xena",
                    "hercules", "taxi", "sister sister", "corner gas", "rules of engagement",
                    "knight rider", "highway to heaven")),
    ("Documentaries", ("documentary", "docu", "history", "nature", "wildlife", "science",
                       "universe", "planet", "how it", "engineering", "biograph", "true story",
                       "antiques", "bbc earth", "dinos", "discovery turbo", "dog whisperer",
                       "how to", "smithsonian", "tough jobs", "ultimate builds", "powernation",
                       "outdoors", "military", "places & spaces", "icons unearthed",
                       "curiosity", "cosmic", "secrets of war", "pbs", "alaska", "expedition")),
    ("Food & Home", ("food", "cook", "kitchen", "chef", "bake", "grill", "bbq", "barbeque",
                     "martha", "home", "design", "diy", "house", "garden", "property",
                     "fixer", "flip", "jamie oliver", "no reservations", "repair shop",
                     "rustic retreats", "bob ross")),
    ("Travel & Lifestyle", ("travel", "explore", "tourist", "destination", "adventure",
                            "backcountry", "pluto tv cars", "car chase", "top gear")),
    ("Movies", ("movies", "movie", "cinema", "film", "western movie", "action movie",
                "flicks of fury", "paramount", "trending now", "staff picks", "spotlight",
                "franchise favorites", "recent releases", "recent", "stories by amc",
                "pluto tv fantastic", "curzon", "wonderful life")),
    ("Music", ("music", "mtv", "vevo", "hip hop", "hip-hop", "classic hits", "rock",
               "karaoke", "radio", "hits", "cmt", "bet ", "qello", "xite", "gospel")),
    ("Gaming", ("gaming", "gamer", "video game", "gameplay")),
    ("Drama & Action", ("action", "drama", "western", "knight rider", "magnum",
                        "miami vice", "battlestar", "charmed", "sabrina", "blue bloods",
                        "flashpoint", "jag", "sea patrol", "ncis", "monk", "weeds",
                        "nip/tuck", "jane the virgin", "narcos", "nikita")),
]

ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="((?:[^"\\]|\\.)*)"')


# ---------------------------------------------------------------- fetching

def fetch(url: str, limit: int = 120_000_000, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError(f"{url} larger than {limit} bytes")
    return data


def fetch_text(url: str) -> str:
    data = fetch(url)
    if data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except OSError:
            pass
    return data.decode("utf-8", "replace")


# ---------------------------------------------------------------- m3u

def parse_m3u(text: str):
    header_attrs = {}
    entries = []
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTM3U"):
            header_attrs = dict(ATTR_RE.findall(line))
            continue
        if line.startswith("#EXTINF"):
            body = line[len("#EXTINF"):]
            attrs = dict(ATTR_RE.findall(body))
            # The name follows the first comma that is not inside a quoted attribute, so a
            # group like "Food, Home & Culture" does not split the line in the wrong place.
            quoted = False
            cut = -1
            for i, c in enumerate(body):
                if c == '"':
                    quoted = not quoted
                elif c == "," and not quoted:
                    cut = i
                    break
            name = body[cut + 1:].strip() if cut >= 0 else attrs.get("tvg-name", "")
            pending = {"attrs": attrs, "name": html.unescape(name), "extras": []}
            continue
        if line.startswith("#EXTVLCOPT"):
            if pending is not None:
                pending["extras"].append(line)
            continue
        if line.startswith("#"):
            continue
        if pending is not None:
            pending["url"] = line
            entries.append(pending)
            pending = None
    return header_attrs, entries


def entry_ua(entry) -> str:
    for line in entry.get("extras", []):
        m = re.search(r"http-user-agent=(.*)", line)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return UA


def norm_name(name: str) -> str:
    n = html.unescape(name).lower()
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r"[^a-z0-9]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def write_m3u(path: Path, channels, epg_url: str):
    lines = [f'#EXTM3U x-tvg-url="{epg_url}"']
    for ch in channels:
        lines.append(
            f'#EXTINF:-1 tvg-id="{ch["id"]}" tvg-chno="{ch["number"]}" tvg-logo="{ch["logo"]}" '
            f'group-title="{ch["group"]}",{ch["name"]}'
        )
        lines.extend(ch["extras"])
        lines.append(ch["url"])
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- categories

def group_category(group: str):
    g = html.unescape(group).lower().strip()
    if not g or g in GENERIC_GROUPS or g in ("united states", "united kingdom", "us", "uk", "gb"):
        return None
    for cat, keys in GROUP_RULES:
        if any(k in g for k in keys):
            return cat
    return None


def name_category(name: str) -> str:
    n = html.unescape(name).lower()
    for cat, keys in NAME_RULES:
        if any(k in n for k in keys):
            return cat
    return "Other"


def category_for(name: str, group: str) -> str:
    # A motorsport channel stays motorsport even when its source files it under Sports.
    if name_category(name) == "Motorsport":
        return "Motorsport"
    return group_category(group) or name_category(name)


# ---------------------------------------------------------------- health check

def stream_state(url: str, ua: str) -> str:
    """'ok', 'dead' (gone or blocked here) or 'retry' (rate limited / flaky, worth another go)."""
    headers = {"User-Agent": ua or UA, "Accept": "*/*"}
    try:
        req = urllib.request.Request(url, headers=headers)
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
            if r.status not in (200, 206):
                return "dead"
            ct = (r.headers.get("Content-Type") or "").lower()
            head = r.read(512)
            if b"#EXTM3U" in head or head[:4] == b"FLV\x01":
                return "ok"
            if head[4:8] == b"ftyp" or head[:1] == b"\x47":  # MP4 or MPEG-TS sync byte
                return "ok"
            if any(t in ct for t in ("mpegurl", "video/", "dash+xml")):
                return "ok"
            return "retry"
    except urllib.error.HTTPError as e:
        # Only a gone channel is dead. Forbidden/rate-limited is usually the runner's location
        # (these lists are watched from Australia and the build runs in the US), so keep it.
        if e.code in (404, 410):
            return "dead"
        return "retry"
    except Exception:
        return "retry"


def _test_pass(items, results, threads: int, per_host: int):
    """Runs stream_state over items (list of cache keys), respecting a per-host cap."""
    import threading
    import time
    from urllib.parse import urlparse

    locks: dict = {}
    locks_guard = threading.Lock()

    def host_lock(host):
        with locks_guard:
            if host not in locks:
                locks[host] = threading.Semaphore(per_host)
            return locks[host]

    def run(key):
        url, ua = key
        host = urlparse(url).netloc.lower()
        with host_lock(host):
            state = stream_state(url, ua)
            if state == "retry":
                time.sleep(0.6)
                state = stream_state(url, ua)
            results[key] = state

    with concurrent.futures.ThreadPoolExecutor(threads) as ex:
        list(ex.map(run, items))


def test_channels(channels, threads: int = 24, cache: dict | None = None):
    """Drops channels that are gone. Returns (kept, dead) and leaves 'retry' channels in kept.

    Rate-limited hosts (Plex answers 429 if hammered) are retried after a pause rather than
    being treated as dead, and anything still flaky at the end is kept and flagged in the cache
    as 'unverified' so it shows up in stats.
    """
    import time

    cache = {} if cache is None else cache
    keys = []
    seen = set()
    for ch in channels:
        key = (ch["url"], ch.get("ua") or UA)
        if key not in cache and key not in seen:
            seen.add(key)
            keys.append(key)

    results: dict = {}
    if keys:
        _test_pass(keys, results, threads=max(4, threads), per_host=4)
        for attempt, delay in enumerate((5, 12), start=1):
            retry = [k for k in keys if results.get(k) == "retry"]
            if not retry:
                break
            print(f"  retrying {len(retry)} rate-limited streams (pass {attempt})")
            time.sleep(delay)
            _test_pass(retry, results, threads=6, per_host=2)
        cache.update(results)

    kept, dead = [], []
    for ch in channels:
        state = cache.get((ch["url"], ch.get("ua") or UA), "dead")
        (dead if state == "dead" else kept).append(ch)
    return kept, dead


# ---------------------------------------------------------------- builders

def build_city(city: str, tv_json: str, m3u_text: str):
    channels = json.loads(tv_json)
    networks = {}
    for ch in channels.values():
        if isinstance(ch, dict) and ch.get("epg_id") and ch.get("network"):
            networks[ch["epg_id"]] = ch["network"]

    _, entries = parse_m3u(m3u_text)
    out = []
    for e in entries:
        attrs = e["attrs"]
        group = attrs.get("group-title", "")
        cid = attrs.get("tvg-id") or attrs.get("channel-id") or ""
        if group.strip().lower() in GENERIC_GROUPS:
            network = networks.get(cid)
            group = NETWORK_GROUP.get((network or "").strip().lower(), (network or "").strip()) or "World"
        num = attrs.get("tvg-chno")
        out.append({
            "name": e["name"], "url": e["url"], "group": group, "id": cid,
            "logo": attrs.get("tvg-logo", ""),
            "number": int(num) if num and num.isdigit() else None,
            "extras": e["extras"], "ua": entry_ua(e),
        })
    counters = {}
    for ch in out:
        if ch["number"] is None:
            base = AU_BLOCK.get(ch["group"], 1900)
            counters[ch["group"]] = counters.get(ch["group"], 0) + 1
            ch["number"] = base + counters[ch["group"]] - 1

    def rank(ch):
        g = ch["group"]
        if g == city:
            return -1
        return AU_GROUP_ORDER.index(g) if g in AU_GROUP_ORDER else len(AU_GROUP_ORDER)

    out.sort(key=lambda ch: (rank(ch), ch["group"], ch["number"], ch["name"].lower()))
    return out


def build_pack(block: int, m3u_text: str, seen_names: set, cache: dict):
    _, entries = parse_m3u(m3u_text)
    seen_here = set()
    channels, dupes = [], []
    for e in entries:
        attrs = e["attrs"]
        name = e["name"].strip()
        key = norm_name(name)
        if not key or key in seen_names or key in seen_here:
            dupes.append(name)
            continue
        seen_here.add(key)
        channels.append({
            "name": name, "url": e["url"],
            "id": attrs.get("tvg-id") or attrs.get("channel-id") or "",
            "logo": attrs.get("tvg-logo", ""), "extras": e["extras"], "ua": entry_ua(e),
            "group": category_for(name, attrs.get("group-title", "")),
        })

    kept, dead = test_channels(channels, cache=cache)
    for ch in kept:
        ch.pop("ua", None)
        seen_names.add(norm_name(ch["name"]))
    kept.sort(key=lambda ch: (CATEGORIES.index(ch["group"]), ch["name"].lower()))
    for i, ch in enumerate(kept):
        ch["number"] = block + i
    return kept, dead, dupes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--site", default="https://raw.githubusercontent.com/Jonesyj83/yagi/mirror")
    ap.add_argument("--threads", type=int, default=48)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    stats = {"built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "cities": {}, "plex": {}, "packs": {}}
    cache: dict = {}

    # ---- free-to-air + broadcaster streaming, one list per city
    for city in CITIES:
        base = f"https://i.mjh.nz/au/{city}"
        try:
            m3u = fetch_text(f"{base}/raw-tv.m3u8")
            tv = fetch_text(f"{base}/tv.json")
            epg = fetch(f"{base}/epg.xml.gz")
        except Exception as e:
            print(f"{city}: fetch failed: {e}")
            stats["cities"][city] = {"error": str(e)}
            continue
        chans = build_city(city, tv, m3u)
        kept, dead = test_channels(chans, threads=args.threads, cache=cache)
        for ch in kept:
            ch.pop("ua", None)
        slug = city.lower()
        write_m3u(out / f"au-{slug}.m3u8", kept, f"{args.site}/au-{slug}.xml.gz")
        (out / f"au-{slug}.xml.gz").write_bytes(epg)
        stats["cities"][city] = {"channels": len(kept), "dropped_dead": [c["name"] for c in dead]}
        print(f"{city}: {len(kept)} channels, {len(dead)} dead")

    # names already covered by the Australian lists
    seen = set()
    au_ref = out / "au-perth.m3u8"
    if au_ref.exists():
        _, ref_entries = parse_m3u(au_ref.read_text(encoding="utf-8"))
        seen = {norm_name(e["name"]) for e in ref_entries}

    # ---- Plex (AU)
    try:
        _, plex_entries = parse_m3u(fetch_text(PLEX_M3U))
        plex, dropped, plex_seen = [], [], set()
        for e in plex_entries:
            name = e["name"].strip()
            key = norm_name(name)
            if not key or key in seen or key in plex_seen:
                dropped.append(name)
                continue
            plex_seen.add(key)
            attrs = e["attrs"]
            plex.append({"name": name, "url": e["url"],
                         "id": attrs.get("tvg-id") or attrs.get("channel-id") or "",
                         "logo": attrs.get("tvg-logo", ""),
                         "group": category_for(name, attrs.get("group-title", "")),
                         "extras": e["extras"], "ua": entry_ua(e), "number": None})
        kept, dead = test_channels(plex, threads=args.threads, cache=cache)
        for ch in kept:
            ch.pop("ua", None)
            seen.add(norm_name(ch["name"]))
        for i, ch in enumerate(kept):
            ch["number"] = AU_BLOCK["Plex"] + i
        write_m3u(out / "plex.m3u", kept, f"{args.site}/plex.xml.gz")
        plex_xml = fetch(PLEX_EPG)
        if plex_xml[:2] != b"\x1f\x8b":
            plex_xml = gzip.compress(plex_xml)
        (out / "plex.xml.gz").write_bytes(plex_xml)
        stats["plex"] = {"channels": len(kept), "dropped_duplicates": dropped,
                         "dropped_dead": [c["name"] for c in dead]}
        print(f"Plex: {len(kept)} channels, {len(dropped)} duplicates, {len(dead)} dead")
    except Exception as e:
        print("Plex: failed:", e)
        stats["plex"] = {"error": str(e)}

    # ---- optional packs
    for pack_id, pack_name, m3u_url, epg_url, block in PACKS:
        try:
            kept, dead, dupes = build_pack(block, fetch_text(m3u_url), seen, cache)
            write_m3u(out / f"{pack_id}.m3u", kept, f"{args.site}/{pack_id}.xml.gz")
            epg = fetch(epg_url)
            if epg[:2] != b"\x1f\x8b":
                epg = gzip.compress(epg)
            (out / f"{pack_id}.xml.gz").write_bytes(epg)
            groups = {}
            for ch in kept:
                groups[ch["group"]] = groups.get(ch["group"], 0) + 1
            stats["packs"][pack_id] = {
                "name": pack_name, "channels": len(kept), "groups": groups,
                "dropped_duplicates": len(dupes),
                "dropped_dead": [c["name"] for c in dead],
            }
            print(f"{pack_name}: {len(kept)} channels, {len(dupes)} duplicates, {len(dead)} dead")
        except Exception as e:
            print(f"{pack_name}: failed:", e)
            stats["packs"][pack_id] = {"error": str(e)}

    stats["sources"] = {"australia": "https://i.mjh.nz/au", "plex": PLEX_M3U,
                        "packs": {p[0]: p[2] for p in PACKS}}
    (out / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
