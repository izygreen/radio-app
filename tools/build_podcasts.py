"""Build radio-app/podcasts.json: top podcasts per country with their latest episodes.
Every episode kept was checked to actually serve audio.

Run:  python radio-app/tools/build_podcasts.py
"""
import json, sys, time, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "podcasts.json"
UA = {"User-Agent": "GalimRadio/1.0"}
# chart country -> how many shows to keep (Hebrew, English, Spanish only)
CHARTS = [("il", 25), ("us", 25), ("gb", 20), ("es", 15), ("mx", 15)]
EPISODES = 12
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
POOL = ThreadPoolExecutor(24)


def get(url, timeout=20, limit=None, extra=None):
    req = urllib.request.Request(url, headers={**UA, **(extra or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit) if limit else r.read(), r.headers.get("Content-Type", ""), r.status


def jget(url, tries=4):
    for i in range(tries):
        try:
            return json.loads(get(url, timeout=30)[0])
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def plays(url):
    """True if the episode URL serves audio."""
    try:
        data, ct, status = get(url, timeout=15, limit=4096, extra={"Range": "bytes=0-4095"})
        return status in (200, 206) and len(data) > 1000 and "text/html" not in ct.lower()
    except Exception:
        return False


def dur(v):
    if not v:
        return 0
    try:
        parts = [int(float(p)) for p in v.strip().split(":")]
    except ValueError:
        return 0
    s = 0
    for p in parts:
        s = s * 60 + p
    return s


def episodes(feed_url):
    root = ET.fromstring(get(feed_url, timeout=25)[0])
    out = []
    for it in root.iter("item"):
        enc = it.find("enclosure")
        if enc is None or not enc.get("url"):
            continue
        try:
            ts = int(parsedate_to_datetime(it.findtext("pubDate")).timestamp())
        except Exception:
            ts = 0
        out.append({"title": (it.findtext("title") or "").strip(), "url": enc.get("url"), "date": ts,
                    "dur": dur(it.findtext(ITUNES + "duration"))})
        if len(out) >= EPISODES + 4:
            break
    out.sort(key=lambda e: -e["date"])
    ok = list(POOL.map(plays, [e["url"] for e in out]))
    return [e for e, good in zip(out, ok) if good][:EPISODES]


def show(entry, cc, rank):
    try:
        info = jget(f"https://itunes.apple.com/lookup?id={entry['id']}")["results"][0]
        eps = episodes(info["feedUrl"])
        if not eps:
            return None
        return {"id": entry["id"], "name": entry["name"], "author": entry.get("artistName", ""),
                "art": info.get("artworkUrl600") or entry.get("artworkUrl100", ""),
                "genre": info.get("primaryGenreName", ""), "country": cc, "rank": rank, "episodes": eps}
    except Exception:
        return None


def main():
    """Usage: build_podcasts.py [cc ...]  (default: all). Other countries keep their previous data."""
    t0 = time.time()
    only = set(sys.argv[1:])
    lists = json.loads(OUT.read_text("utf-8"))["lists"] if OUT.exists() else {}
    for cc, n in CHARTS:
        if only and cc not in only:
            continue
        try:
            chart = jget(f"https://rss.applemarketingtools.com/api/v2/{cc}/podcasts/top/{n + 10}/podcasts.json")["feed"]["results"]
        except Exception as e:
            print(f"{cc}: chart unavailable ({e}); keeping previous data")
            continue
        with ThreadPoolExecutor(8) as ex:
            shows = list(ex.map(lambda a: show(a[1], cc, a[0] + 1), enumerate(chart)))
        lists[cc] = [s for s in shows if s][:n]
        print(f"{cc}: {len(lists[cc])} shows, {sum(len(s['episodes']) for s in lists[cc])} episodes", flush=True)
        OUT.write_text(json.dumps({"generated": time.strftime("%Y-%m-%d %H:%M"), "lists": lists},
                                  ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{time.time()-t0:.0f}s -> {OUT}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
