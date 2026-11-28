"""Build radio-app/stations.json: only stations whose stream actually answers with audio.

Run:  python radio-app/tools/build_stations.py
Optional: radio-app/tools/blocked.json = list of station ids that failed real playback
in the browser; they are skipped and the next-best station fills the slot.
"""
import json, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "stations.json"
BLOCKED = set(json.loads((Path(__file__).parent / "blocked.json").read_text("utf-8"))) \
    if (Path(__file__).parent / "blocked.json").exists() else set()
MIRRORS = ["https://de1.api.radio-browser.info", "https://de2.api.radio-browser.info",
           "https://fi1.api.radio-browser.info", "https://nl1.api.radio-browser.info"]
UA = {"User-Agent": "GalimRadio/1.0"}
Q = "hidebroken=true&order=clickcount&reverse=true"
TOP_N = 25

# Only countries whose radio is in English / Spanish (Hebrew = the Israel tab)
COUNTRIES = ["US", "GB", "AR", "ES", "MX", "CO", "CL", "CA", "AU", "IE"]
OK_LANG = re.compile(r"english|spanish|español|espanol|castellano|hebrew|עברית|ingl", re.I)
FOREIGN_SCRIPT = re.compile(r"[Ѐ-ӿ؀-ۿݐ-ݿ一-鿿Ͱ-Ͽ]")
FOREIGN_NAME = re.compile(r"japan|jazu|j-?pop|k-?pop|korea|anime|mango|anon\.?fm|retro-?ko|italo|itali|"
                          r"bellissima|vibrazioni|deutsch|french|fran[cç]ais|chanson|russ|bollywood|hindi|"
                          r"chinese|arab|turk|greek|brasil|portug|pagode|sertanej|shonan|radyo|navajo|din[eé] |eska|bulgaria|polsk|ukrain|kana[łl]|meuh|rtl 102|yojosuknam|nostalgie", re.I)
LANG_COUNTRIES = {"US", "GB", "AR", "ES", "MX", "CO", "CL", "AU", "IE", "IL", "NZ", "PE", "UY", "VE"}


def lang_ok(s):
    """Songs in English, Spanish or Hebrew only."""
    if FOREIGN_SCRIPT.search(s["name"]) or FOREIGN_NAME.search(s["name"]):
        return False
    lang = (s.get("language") or "").strip()
    if lang:
        return bool(OK_LANG.search(lang))
    return (s.get("countrycode") or "") in LANG_COUNTRIES
GEMS = [
    ("KEXP", "US", "סיאטל · אינדי ורוק אלטרנטיבי, DJ אמיתיים"),
    ("Radio Paradise Main Mix", "", "קליפורניה · מיקס אקלקטי בלי פרסומות, 320k"),
    ("KCRW Eclectic 24", "US", "לוס אנג׳לס · אקלקטי, התחנה שגילתה את Coldplay ו-Norah Jones"),
    ("WWOZ", "US", "ניו אורלינס · ג׳אז, בלוז ופאנק מהמקור"),
    ("The Current", "US", "מיניאפוליס · אינדי ורוק, רדיו ציבורי"),
    ("WXPN", "US", "פילדלפיה · רוק ופולק איכותי, רדיו ציבורי"),
    ("KUTX", "US", "אוסטין · מוזיקה חיה מבירת המוזיקה"),
    ("WFMU", "US", "ניו ג׳רזי · הרדיו העצמאי הכי אגדי שיש"),
    ("SomaFM Groove Salad", "", "סן פרנסיסקו · אמביינט ודאונטמפו, בלי פרסומות"),
    ("BBC Radio 6 Music", "GB", "לונדון · אלטרנטיב ואינדי, BBC בלי פרסומות"),
    ("NTS Radio 1", "GB", "לונדון · מחתרת ומוזיקה נדירה"),
    ("Radio Caroline", "GB", "רדיו הפיראטים האגדי · רוק קלאסי"),
    ("Triple J", "AU", "אוסטרליה · אינדי ואלטרנטיב, רדיו ציבורי בלי פרסומות"),
    ("Radio 3", "ES", "ספרד · RNE Radio 3, אינדי ופופ בספרדית ובאנגלית, בלי פרסומות"),
    ("Jazz24", "US", "ג׳אז קלאסי 24/7"),
    ("Linn Jazz", "GB", "סקוטלנד · ג׳אז באיכות סאונד גבוהה"),
    ("Radio Swiss Jazz", "CH", "שווייץ · ג׳אז רגוע, בלי פרסומות ובלי דיבורים"),
    ("Classic Vinyl HD", "US", "קלאסיקות מהוויניל, באיכות HD"),
]
# Hand-picked best US music stations: pop & rock from the 70s to today, plus calm music
US10 = [
    ("Z100", "US", "ניו יורק · הלהיטים של עכשיו, פופ"),
    ("102.7 KIIS FM", "US", "לוס אנג׳לס · פופ ולהיטים חמים"),
    ("Q104.3", "US", "ניו יורק · רוק קלאסי שנות ה-70 וה-80"),
    ("Classic Vinyl HD", "US", "קלאסיקות שנות ה-60 עד ה-80 מהוויניל"),
    (".977 80s", "US", "להיטי שנות ה-80"),
    (".977 90s", "US", "להיטי שנות ה-90"),
    ("KROQ", "US", "לוס אנג׳לס · רוק אלטרנטיבי מהניינטיז ועד היום"),
    ("Hits 2000s", "US", "להיטי שנות ה-2000"),
    ("181.FM Awesome 80s", "US", "להיטי שנות ה-80"),
    ("181.FM Star 90's", "US", "להיטי שנות ה-90"),
    ("181.FM The Buzz", "US", "רוק אלטרנטיבי"),
    ("181.FM Old School HipHop", "US", "להיטי 2000"),
    ("WCBS-FM", "US", "ניו יורק · קלאסיקות שנות ה-70 עד ה-90"),
    ("WMGK", "US", "פילדלפיה · רוק קלאסי"),
    ("KSHE 95", "US", "סנט לואיס · רוק קלאסי אגדי"),
    ("Big R Radio 90s Alternative", "US", "רוק אלטרנטיבי של הניינטיז"),
    ("Big R Radio Top 40", "US", "להיטי פופ של עכשיו"),
    ("KOST 103.5", "US", "לוס אנג׳לס · רגוע, פופ רך"),
    ("106.7 Lite FM", "US", "ניו יורק · רגוע, פופ רך"),
    ("101 SMOOTH JAZZ", "US", "רגוע · סמות׳ ג׳אז"),
    ("Radio Paradise Mellow Mix", "US", "רגוע · רוק ופופ שקט, בלי פרסומות"),
    ("SomaFM Groove Salad", "US", "רגוע · צ׳ילאאוט ודאונטמפו"),
    ("Smooth Jazz CD101.9", "US", "רגוע · סמות׳ ג׳אז"),
]
# UAE: non-stop music (no hosts talking), mostly Dubai's Exclusive Radio network. Spanish first, then dance, then pop.
UAE = [
    ("Exclusively Shakira", "", "🇪🇸 ספרדית · שאקירה, לטיני ודאנס-פופ"),
    ("Exclusively Enrique Iglesias", "AE", "🇪🇸 ספרדית · אנריקה איגלסיאס, לטיני דאנס"),
    ("Exclusively Bad Bunny", "", "🇪🇸 ספרדית · באד באני, רגאטון"),
    ("Exclusively Santana", "AE", "🇪🇸 לטיני · סנטנה, רוק לטיני"),
    ("DJ Radio Dubai", "AE", "💃 דאנס · דובאי, מוזיקה בלי הפסקה"),
    ("Dance Machine", "AE", "💃 דאנס · להיטי דאנס"),
    ("Exclusively Avicii", "", "💃 דאנס · אביצ׳י, EDM"),
    ("Exclusively Calvin Harris", "", "💃 דאנס · קלווין האריס, EDM"),
    ("Exclusively Daft Punk", "AE", "💃 דאנס · דאפט פאנק, אלקטרוני"),
    ("Exclusively Dua Lipa", "", "🎤 פופ דאנס · דואה ליפה"),
    ("Exclusively Lady Gaga", "AE", "🎤 פופ דאנס · ליידי גאגא"),
    ("Exclusively Madonna", "AE", "🎤 פופ דאנס · מדונה"),
    ("Exclusively Britney Spears", "AE", "🎤 פופ דאנס · בריטני ספירס"),
    ("Exclusively Kylie Minogue", "", "🎤 פופ דאנס · קיילי מינוג"),
    ("Exclusively Pet Shop Boys", "AE", "🎤 פופ דאנס · פט שופ בויז"),
    ("Exclusively The Weeknd", "AE", "🎤 פופ · דה וויקנד"),
    ("Exclusively Ariana Grande", "", "🎤 פופ · אריאנה גרנדה"),
    ("Exclusively Bruno Mars", "", "🎤 פופ · ברונו מארס"),
    ("Exclusively Justin Bieber", "AE", "🎤 פופ · ג׳סטין ביבר"),
    ("Exclusively Christina Aguilera", "AE", "🎤 פופ · כריסטינה אגילרה"),
    ("Exclusively George Michael", "AE", "🎤 פופ · ג׳ורג׳ מייקל"),
    ("Exclusively Whitney Houston", "AE", "🎤 פופ · וויטני יוסטון"),
    ("Exclusively Backstreet Boys", "AE", "🎤 פופ · בקסטריט בויז"),
    ("Exclusively Depeche Mode", "AE", "🎤 פופ אלקטרוני · דפש מוד"),
    ("Exclusively Coldplay", "AE", "🎤 פופ · קולדפליי"),
    ("Exclusively Adele", "AE", "🎤 פופ · אדל"),
    ("Boomerang 2000s", "AE", "🎤 להיטי שנות ה-2000"),
    ("Love Radio - 2000s", "AE", "🎤 פופ של שנות ה-2000"),
]

# Stations not in the open directory: stream taken from the station's own site
MANUAL_IL = [
    {"id": "manual-995", "name": "רדיו 99.5 חם אש", "url": "https://995.livecdn.biz/995fm", "hls": False,
     "icon": "https://995.co.il/logo.png", "country": "IL", "tags": "חיפה והצפון · מזרחית ולהיטים",
     "bitrate": 0, "clicks": 0},
]
GENRES = ["pop", "rock", "dance", "80s", "90s", "oldies", "hip hop", "reggaeton", "latin", "mizrahi",
          "chillout", "lounge", "jazz", "blues", "country", "reggae", "classical"]
CLEAN = [("Kan 88", "IL"), ("Kan Gimel", "IL"), ("Kan Bet", "IL"), ("Kan Kol HaMusica", "IL"),
         ("Kan Moreshet", "IL"), ("Radio Paradise Main Mix", ""), ("Radio Paradise Mellow Mix", ""),
         ("Radio Paradise Rock Mix", ""), ("SomaFM Groove Salad", ""), ("SomaFM Drone Zone", ""),
         ("SomaFM Indie Pop Rocks", ""), ("SomaFM Secret Agent", ""), ("Triple J", "AU"), ("BBC Radio 2", "GB"),
         ("BBC Radio 6 Music", "GB"), ("KEXP", "US"), ("Jazz24", "US"), ("Radio Swiss Jazz", "CH"),
         ("Radio Swiss Classic", "CH"), ("Radio 3", "ES"), ("Linn Jazz", ""),
         ("Venice Classic Radio", ""), ("Mother Earth Radio", ""), ("BBC Radio 3", "GB")]

NOT_RADIO = re.compile(r"\b(720p|1080p|tv)\b|📺|\bnews hd\b", re.I)
AUDIO_CT = re.compile(r"audio/|application/ogg|video/mp2t|octet-stream|mpegurl|aacp|mpeg", re.I)


def api(path):
    for base in MIRRORS:
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, headers=UA), timeout=20) as r:
                return json.load(r)
        except Exception:
            continue
    raise RuntimeError("radio-browser API unreachable: " + path)


def probe(url):
    """True if the URL streams audio (or a valid HLS playlist with a reachable segment)."""
    try:
        req = urllib.request.Request(url, headers={**UA, "Icy-MetaData": "0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            ct = r.headers.get("Content-Type", "")
            data = r.read(16384)
            final = r.geturl()
        if data.lstrip().startswith(b"#EXTM3U"):
            lines = [l.strip() for l in data.decode("utf-8", "ignore").splitlines()
                     if l.strip() and not l.startswith("#")]
            if not lines:
                return False
            nxt = urllib.parse.urljoin(final, lines[0])
            return nxt != url and probe(nxt)
        if "text/html" in ct.lower() or len(data) < 4096:
            return False
        return bool(AUDIO_CT.search(ct)) or ct == ""
    except Exception:
        return False


def to_app(s, desc=None):
    return {"id": s["stationuuid"], "name": s["name"].strip(), "url": s.get("url_resolved") or s["url"],
            "hls": bool(s.get("hls")), "icon": s.get("favicon") or "", "country": s.get("countrycode") or "",
            "tags": desc or " · ".join((s.get("tags") or "").split(",")[:3]),
            "bitrate": s.get("bitrate") or 0, "clicks": s.get("clickcount") or 0}


# Same station listed under several names -> keep only the most popular copy
BRANDS = [(r"glglz|galgalatz|גלגלצ", "glglz"), (r"galei ?zahal|galatz|גלי ?צה|^גלצ", "galatz"),
          (r"eco ?99|אקו", "eco99"), (r"103 ?fm", "103fm"), (r"radios ?100|100 ?fm.*radios|רדיוס 100", "radios100"),
          (r"kan ?gimel|כאן גימל", "kangimel"), (r"kan ?bet|כאן ב", "kanbet"), (r"kan ?88|כאן 88", "kan88"),
          (r"\b88 ?fm\b", "kan88"), (r"tel ?aviv 102|102 ?fm|רדיו תל אביב", "tlv102"),
          (r"heart 80s", "heart80s"), (r"heart 90s", "heart90s"), (r"bbc radio 1\b|bbc radio one", "bbc1"),
          (r"bbc radio 2", "bbc2"), (r"bbc radio 4\b", "bbc4"), (r"bbc world service", "bbcws"),
          (r"\bfm4\b", "fm4"), (r"chocolate fm", "chocolate"), (r"los ?40 classic", "los40c"),
          (r"cbc radio (1|one) toronto", "cbc1to"), (r"capital dance", "capdance"),
          (r"tomorrowland", "tomorrowland"), (r"dance wave!", "dancewave"), (r"radio fg", "radiofg")]


def brand(name):
    n = name.strip().lower()
    for rx, key in BRANDS:
        if re.search(rx, n):
            return key
    return re.sub(r"[^\w]+", "", n)


def candidates(raw, lang_filter=True):
    seen, out = set(), []
    for s in raw:
        u = s.get("url_resolved") or s.get("url")
        k = u  # same-station copies are merged after probing (see verified)
        if not u or k in seen or s["stationuuid"] in BLOCKED or NOT_RADIO.search(s["name"]) \
                or (lang_filter and not lang_ok(s)):
            continue
        seen.add(k)
        out.append(s)
    return out


POOL = ThreadPoolExecutor(32)
_cache = {}


def probe_best(u):
    """Working URL for a stream, preferring https (needed when the app is served over https)."""
    if u.startswith("http:"):
        s = "https:" + u[5:]
        if probe(s):
            return s
    return u if probe(u) else None


def verified(cands, n):
    """Probe candidates in parallel, keep popularity order, return first n that work.
    Prefers an https copy of the same station when there is one."""
    urls = [c.get("url_resolved") or c["url"] for c in cands]
    todo = [u for u in urls if u not in _cache]
    for u, best in zip(todo, POOL.map(probe_best, todo)):
        _cache[u] = best
    out, slot = [], {}
    for c, u in zip(cands, urls):
        best = _cache[u]
        if not best:
            continue
        c, k = dict(c, url_resolved=best), brand(c["name"])
        if k in slot:  # same station again: swap in this copy only if it adds https
            i = slot[k]
            if best.startswith("https") and not out[i]["url_resolved"].startswith("https"):
                out[i] = dict(c, clickcount=max(c.get("clickcount") or 0, out[i].get("clickcount") or 0))
            continue
        slot[k] = len(out)
        out.append(c)
    return out[:n]


def named(items):
    def one(item):
        name, cc, *desc = item
        raw = api(f"/json/stations/search?name={urllib.parse.quote(name)}"
                  + (f"&countrycode={cc}" if cc else "") + f"&{Q}&limit=6")
        ok = verified(candidates(raw, lang_filter=False), 1)  # hand-picked: English/Spanish/Hebrew or instrumental
        return to_app(ok[0], desc[0] if desc else None) if ok else None
    return [s for s in POOL.map(one, items) if s]


def top(path, n=TOP_N, fetch=80):
    return [to_app(s) for s in verified(candidates(api(f"{path}{'&' if '?' in path else '?'}limit={fetch}")), n)]


# Line party: hand-picked progressive / melodic / psy channels (name, country, description)
LINE_PARTY = [
    ("Frisky", "US", "Progressive House עמוק, סטים ארוכים"),
    ("ah.fm", "", "Progressive Trance, ASOT"),
    ("ETN.fm", "CA", "טראנס ופרוגרסיב"),
    ("Pure fm berlin", "DE", "Progressive House ו-Trance"),
    ("Ibiza Global Radio", "ES", "Melodic, Deep ו-Afro House"),
    ("Sunshine Live", "DE", "טכנו ומלודי טכנו"),
    ("sunshine live - Melodic Techno", "DE", "מלודי טכנו"),
    ("TranceBase.FM", "DE", "Progressive ו-Uplifting Trance"),
    ("InsomniaFM", "IE", "Progressive ו-Trance"),
    ("Trance Athena", "GR", "טראנס מלודי ופרוגרסיבי"),
    ("Club FM GR", "GR", "Dark Progressive, Techno"),
    ("ProgressiveUA", "UA", "Deep ו-Progressive House"),
    ("Radio Ozora", "HU", "פסייטראנס מפסטיבל אוזורה"),
    ("Psyndora Psytrance", "GR", "פסייטראנס"),
    ("Bluffphonica", "AT", "Forest ו-Psytrance"),
    ("joint radio Beat", "IL", "טראנס ואלקטרוני"),
]
MANUAL_LINE_PARTY = [
    {"id": "manual-psystation", "name": "PsyStation - Classic Goa Psy Trance",
     "url": "https://play.adtonos.com/psystation-classic-goa-psy-trance", "hls": False, "icon": "",
     "country": "DE", "tags": "גואה ופסייטראנס קלאסי", "bitrate": 0, "clicks": 0},
]

PARTY_TAGS = ["trance", "psytrance", "dance", "edm", "house", "techno", "club", "electronic", "progressive trance"]
PARTY_PICKS = ["Intense Radio", "Ibiza Global Radio", "Pure Ibiza Radio", "Ibiza Live Radio", "Capital Dance",
               "Kiss FM Ibiza", "1.FM Amsterdam Trance", "Trance.FM", "Psyndora Psytrance", "Radio Schizoid",
               "Party Vibe Radio", "Dance Wave", "Deep House Lounge", "Afterhours.FM", "DiscoverTranceRadio",
               "Los 40 Dance", "Chocolate FM", "Heart Dance", "Ministry of Sound", "Tomorrowland One World Radio",
               "Defected Radio", "Radio FG", "Sunshine Live", "Q-Dance Radio", "Trance World Radio"]


def party(n=40):
    """Trance / dance / party: hand-picked favourites first, then the most-listened by tag."""
    raw = []
    for name in PARTY_PICKS:
        raw += api(f"/json/stations/search?name={urllib.parse.quote(name)}&{Q}&limit=2")
    picks = len(raw)
    for t in PARTY_TAGS:
        raw += api(f"/json/stations/bytagexact/{urllib.parse.quote(t)}?{Q}&limit=60")
    party_tag = re.compile(r"trance|dance|edm|house|techno|club|psy|drum|electro", re.I)
    not_party = re.compile(r"indie|alternative|rock|80s|90s|oldies|news|talk|pop rock", re.I)
    head = [s for s in raw[:picks] if party_tag.search((s.get("tags") or "") + " " + s["name"])]
    tail = sorted((s for s in raw[picks:] if party_tag.search(s.get("tags") or "")
                   and not not_party.search(s.get("tags") or "")), key=lambda s: -(s.get("clickcount") or 0))
    cands = [s for s in candidates(head + tail, lang_filter=False)
             if not FOREIGN_SCRIPT.search(s["name"]) and not FOREIGN_NAME.search(s["name"])]
    return [to_app(s) for s in verified(cands, n)]


def by_tags(tags, n=30, lang_filter=True):
    raw = []
    for t in tags:
        raw += api(f"/json/stations/bytagexact/{urllib.parse.quote(t)}?{Q}&limit=80")
    raw.sort(key=lambda s: -(s.get("clickcount") or 0))
    cands = [s for s in candidates(raw, lang_filter=lang_filter)
             if not FOREIGN_SCRIPT.search(s["name"]) and not FOREIGN_NAME.search(s["name"])]
    return [to_app(s) for s in verified(cands, n)]


def party_more():
    """Sub-lists for the party tab."""
    return {"p_trance": by_tags(["trance", "psytrance", "progressive trance", "goa", "uplifting trance"], lang_filter=False),
            "p_house": by_tags(["house", "deep house", "techno", "tech house", "edm"], lang_filter=False),
            "p_hits": [s for s in by_tags(["top 40", "hits", "charts", "top40", "hot ac"], n=45)
                       if not re.search(r"classic|oldies|70s|rock|retro|casablanca|aswat|serbia|indi[ae]\b", s["name"], re.I)][:30]}


def main():
    t0 = time.time()
    lists = {}
    lists["il_top"] = top(f"/json/stations/bycountrycodeexact/IL?{Q}")
    lists["il_all"] = top(f"/json/stations/bycountrycodeexact/IL?{Q}", n=80, fetch=160)
    lists["world_top"] = top("/json/stations/topclick?hidebroken=true", fetch=400)
    for cc in COUNTRIES:
        lists[cc] = top(f"/json/stations/bycountrycodeexact/{cc}?{Q}")
    for g in GENRES:
        if g == "mizrahi":  # Israeli: match by tag/name substring inside Israel
            raw = api(f"/json/stations/search?countrycode=IL&tag=mizra&{Q}&limit=60") + \
                  api(f"/json/stations/search?countrycode=IL&name={urllib.parse.quote('מזרחי')}&{Q}&limit=60") + \
                  api(f"/json/stations/search?countrycode=IL&name=mizra&{Q}&limit=60")
            raw.sort(key=lambda s: -(s.get("clickcount") or 0))
            lists["genre_" + g] = [to_app(s) for s in verified(candidates(raw), TOP_N)]
            continue
        lists["genre_" + g] = top(f"/json/stations/bytagexact/{urllib.parse.quote(g)}?{Q}", fetch=120)
    manual = [m for m in MANUAL_IL if probe(m["url"])]
    lists["il_top"] = lists["il_top"][:TOP_N - len(manual)] + manual  # requested stations always in the top 25
    lists["il_all"] = manual + lists["il_all"]
    lists["genre_mizrahi"] = manual + lists["genre_mizrahi"]
    lists["party"] = party()
    lists.update(party_more())
    lists["p_line"] = named(LINE_PARTY) + [m for m in MANUAL_LINE_PARTY if probe(m["url"])]
    lists["us10"] = named(US10)
    lists["UAE"] = [dict(s, name=s["name"].lstrip("+ ").strip(), country="AE") for s in named(UAE)]
    lists["AZ"] = top(f"/json/stations/search?countrycode=US&state=Arizona&{Q}", fetch=100)
    lists["gems"] = named(GEMS)
    lists["clean"] = named(CLEAN)
    OUT.write_text(json.dumps({"generated": time.strftime("%Y-%m-%d %H:%M"), "lists": lists},
                              ensure_ascii=False, indent=0), "utf-8")
    for k, v in lists.items():
        print(f"{k:10} {len(v):3}")
    good = [v for v in _cache.values() if v]
    print(f"probed {len(_cache)} streams, {len(good)} OK ({sum(v.startswith('https') for v in good)} https), "
          f"{time.time()-t0:.0f}s -> {OUT}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
