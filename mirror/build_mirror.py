#!/usr/bin/env python3
"""Build the public channel lists for the Yagi app.

Pulls two community playlists (the Australian Freeview/broadcaster feed and Plex's free
channels), then tidies them:

  * the broadcaster list drops everything streaming-only into one "Au" group; the network
    names come from the tv.json published beside it, so each channel lands under 7plus,
    9Now, 10 Play, SBS, ABC, Sky Racing or World
  * channel numbers: free-to-air keeps the LCN, the rest are numbered in blocks
  * Plex channels that duplicate a broadcaster channel by name are dropped

Writes au.m3u8, au.xml.gz, plex.m3u, plex.xml.gz and stats.json to --out.
No credentials, no secrets; the upstream URLs are public.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MJH = "https://i.mjh.nz/au/Perth"
MJH_M3U = f"{MJH}/raw-tv.m3u8"
MJH_TV = f"{MJH}/tv.json"
MJH_EPG = f"{MJH}/epg.xml.gz"
PLEX_M3U = "https://raw.githubusercontent.com/s-digweed/PlexTV/main/playlists/plex_au.m3u"
PLEX_EPG = "https://raw.githubusercontent.com/s-digweed/PlexTV/main/playlists/plex_au.xml.gz"
UA = "Mozilla/5.0 (Linux; Android 12) Yagi"

NETWORK_GROUP = {"seven": "7plus", "nine": "9Now", "ten": "10 Play", "sky": "Sky Racing",
                 "sbs": "SBS", "abc": "ABC"}
GENERIC_GROUPS = {"au", "aus", "australia"}
# Blocks for numbering the streaming channels. Free-to-air keeps its own LCN (under 100).
BLOCK = {"7plus": 700, "9Now": 800, "10 Play": 900, "SBS": 1000, "ABC": 1100,
         "Sky Racing": 1200, "World": 1300, "Plex": 2000}
GROUP_ORDER = ["Perth", "7plus", "9Now", "10 Play", "SBS", "ABC", "Sky Racing", "World"]

ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="((?:[^"\\]|\\.)*)"')


def fetch(url: str, limit: int = 60_000_000) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError(f"{url} larger than {limit} bytes")
    return data


def parse_m3u(text: str):
    """Returns (header attributes, list of entries). Entry = dict of attrs + url + duration."""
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
            name = body.split(",", 1)[1].strip() if "," in body else attrs.get("tvg-name", "")
            pending = {"attrs": attrs, "name": name, "extras": []}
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


def norm_name(name: str) -> str:
    n = name.lower()
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r"[^a-z0-9+]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def build_au(tv_json: str, m3u_text: str):
    channels = json.loads(tv_json)
    networks = {}
    for ch in channels.values():
        if isinstance(ch, dict) and ch.get("epg_id") and ch.get("network"):
            networks[ch["epg_id"]] = ch["network"]

    header, entries = parse_m3u(m3u_text)
    out = []
    for e in entries:
        attrs = e["attrs"]
        group = attrs.get("group-title", "")
        cid = attrs.get("tvg-id") or attrs.get("channel-id") or ""
        if group.strip().lower() in GENERIC_GROUPS:
            network = networks.get(cid)
            group = NETWORK_GROUP.get((network or "").strip().lower(), (network or "").strip()) or "World"
        number = attrs.get("tvg-chno")
        out.append({
            "name": e["name"], "url": e["url"], "group": group, "id": cid,
            "logo": attrs.get("tvg-logo", ""), "number": int(number) if number and number.isdigit() else None,
            "extras": e["extras"],
        })

    # Number anything without an LCN inside its group's block, in list order.
    counters = {g: 0 for g in BLOCK}
    for ch in out:
        if ch["number"] is None:
            base = BLOCK.get(ch["group"], 1900)
            counters[ch["group"]] = counters.get(ch["group"], 0) + 1
            ch["number"] = base + counters[ch["group"]] - 1

    def sort_key(ch):
        g = ch["group"]
        rank = GROUP_ORDER.index(g) if g in GROUP_ORDER else len(GROUP_ORDER)
        return (rank, g, ch["number"], ch["name"].lower())

    out.sort(key=sort_key)
    return header, out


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--site", default="https://raw.githubusercontent.com/Jonesyj83/yagi/mirror",
                    help="public base URL where the output will be served from")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print("fetching broadcaster list")
    m3u_text = fetch(MJH_M3U).decode("utf-8", "replace")
    tv_json = fetch(MJH_TV).decode("utf-8", "replace")
    epg_gz = fetch(MJH_EPG)
    header, au = build_au(tv_json, m3u_text)
    print(f"broadcaster channels: {len(au)}")

    print("fetching Plex list")
    plex_header, plex_entries = parse_m3u(fetch(PLEX_M3U).decode("utf-8", "replace"))
    taken = {norm_name(c["name"]) for c in au}
    plex = []
    dropped = []
    for e in plex_entries:
        n = norm_name(e["name"])
        if not n or n in taken:
            dropped.append(e["name"])
            continue
        taken.add(n)
        attrs = e["attrs"]
        plex.append({
            "name": e["name"], "url": e["url"], "group": attrs.get("group-title", "Plex"),
            "id": attrs.get("tvg-id") or attrs.get("channel-id") or "",
            "logo": attrs.get("tvg-logo", ""), "number": None, "extras": e["extras"],
        })
    for i, ch in enumerate(plex, start=1):
        ch["number"] = BLOCK["Plex"] + i - 1
    print(f"plex channels: {len(plex)} (dropped {len(dropped)} duplicates)")

    write_m3u(out / "au.m3u8", au, f"{args.site}/au.xml.gz")
    write_m3u(out / "plex.m3u", plex, f"{args.site}/plex.xml.gz")
    (out / "au.xml.gz").write_bytes(epg_gz)
    plex_xml = fetch(PLEX_EPG)
    if not plex_xml[:2] == b"\x1f\x8b":
        plex_xml = gzip.compress(plex_xml)
    (out / "plex.xml.gz").write_bytes(plex_xml)

    groups = {}
    for c in au + plex:
        groups[c["group"]] = groups.get(c["group"], 0) + 1
    stats = {
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "broadcaster": len(au),
        "plex": len(plex),
        "dropped_plex_duplicates": dropped,
        "groups": groups,
        "sources": {"broadcaster": MJH, "plex": PLEX_M3U},
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps(groups, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
