"""Save plain-text snapshots of venue and promoter event pages.

The Claude routines that look for non-Ticketmaster shows run in a sandbox that
can't reach most venue sites, so the GitHub Action downloads the pages instead
and the routines read the snapshots from data/<site>/pages/.
"""
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/128 Safari/537.36"}
PAGES = {
    DATA / "pages": {
        "lees-palace": "https://www.leespalace.com/",
        "horseshoe-tavern": "https://www.horseshoetavern.com/",
        "garrison": "https://www.garrisontoronto.com/",
        "hard-luck": "https://www.hardluckbar.com/",
        "bovine-sex-club": "https://www.bovinesexclub.com/",
        "collective-concerts": "https://www.collectiveconcerts.com/",
        "toronto-music-listings": "https://torontomusiclistings.com/",
        "opera-house": "https://www.theoperahousetoronto.com/",
        "sneaky-dees": "https://www.sneakydees.com/events",
        "baby-g": "https://www.thebabyg.com/",
        "ink-tickets": "https://inktickets.com/",  # Rebel, DPRTMNT, NOIR, History (INK shows)
    },
    DATA / "electronic" / "pages": {
        "coda": "https://codatoronto.com/events",
        "wiggle-room": "https://wiggleroomtoronto.com/wp-json/tribe/events/v1/events?per_page=100",
        "revival": "https://www.revivaleventvenue.ca/wp-json/tribe/events/v1/events?per_page=100",
        "ink-tickets": "https://inktickets.com/",  # Rebel, DPRTMNT, NOIR, History: months ahead, unlike rebel.txt
        "rebel": "https://www.rebeltoronto.com/",
        "toybox": "https://www.toyboxtoronto.com/",
        "dprtmnt": "https://www.dprtmnt.com/",
        "lees-palace-dance-cave": "https://www.leespalace.com/",  # Dance Cave club nights
        "embrace-presents": "https://www.embracepresents.com/",
        "embrace-presents-2": "https://www.embracepresents.com/page/2/",
        "dice-toronto": "https://dice.fm/browse/toronto",
        "toronto-music-listings": "https://torontomusiclistings.com/",
        "getonthelist": "https://www.getonthelist.ca/",
    },
}


def to_text(raw):
    raw = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr|article|section)>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def tribe_events_to_text(raw):
    """The Events Calendar (WordPress) JSON feed: one block per event, with the full description."""
    blocks = []
    for ev in json.loads(raw).get("events", []):
        venue = ev.get("venue") or {}
        blocks.append("\n".join([
            f"{ev['start_date']} - {html.unescape(ev['title'])}",
            f"Venue: {venue.get('venue', '')}",
            f"URL: {ev.get('url', '')}",
            to_text(ev.get("description", "")),
        ]))
    return "\n\n---\n\n".join(blocks)


def download(url):
    """Fetch a page, retrying once after a pause (some venue hosts reset or rate-limit bursts)."""
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            if attempt:
                raise
            time.sleep(10)


def main():
    cache = {}  # the same page can feed both sites; download it once
    for out_dir, pages in PAGES.items():
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, url in pages.items():
            try:
                if url not in cache:
                    raw = download(url)
                    cache[url] = tribe_events_to_text(raw) if "/wp-json/tribe/" in url else to_text(raw)
                    time.sleep(1)
                text = cache[url]
            except Exception as e:  # noqa: BLE001 - one broken venue site shouldn't stop the rest
                print(f"{name}: failed ({e}); keeping the previous snapshot", file=sys.stderr)
                continue
            (out_dir / f"{name}.txt").write_text(f"Source: {url}\n\n{text}\n")
            print(f"{out_dir.relative_to(DATA.parent)}/{name}.txt: {len(text)} chars")
