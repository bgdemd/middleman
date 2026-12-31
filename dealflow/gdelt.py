"""Headlines of plant and hospital closings from GDELT, a free public index of the world's news, refreshed every 15 minutes (https://www.gdeltproject.org).

It needs no key and has no search limit: whole files are read and filtered here, so nothing about us or our leads is sent out.
"""
import datetime as dt
import html
import io
import re
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import leads

FILES = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/{:%Y%m%d%H%M%S}.gkg.csv.zip"
STEP = dt.timedelta(minutes=15)
MAX_ZIP, MAX_TEXT = 40 * 1024 * 1024, 200 * 1024 * 1024
LONGEST = dt.timedelta(days=14)
CLOSES = re.compile(r"\b(?:clos(?:e|es|ed|ing|ures?)|shut(?:s|ting|ter\w*)?(?: ?down)?|winding down|ceas(?:e|es|ing)|end(?:s|ing)? (?:production|manufacturing|operations)|consolidat\w+|layoffs?|lay(?:ing|s)? off|"
                    r"(?:cut|cuts|cutting|eliminat\w+) [^.]{0,20}\bjobs|(?:mov|relocat|transfer|shift)\w* (?:\w+ )?(?:production|manufacturing|operations)|WARN notice|jobs? (?:loss|losses|cuts))\b", re.I)
SITE = re.compile(r"\b(?:plants?|factory|factories|manufactur\w+|mills?|foundry|foundries|production facility|processing|assembly|smelter|cannery|brewery|tannery|sawmill|bottling|packaging|meatpack\w+|makers?|machine shop)\b", re.I)
NOT = re.compile(r"\b(?:power|nuclear|coal|water|treatment|sewage|wastewater|electric\w*|solar|asbestos|gas|desalination|invasive|vaccine|fire|crash|police|stocks?|shares|traffic|parks?|parkways?|road|street|bridge|school|church|"
                 r"restaurant|storefront|cafe|taproom|deal|loans?|loophole|gap|sale from|acquisition)\b|treadmill|plants?-based", re.I)
CARE = re.compile(r"\bhospital\b|surg(?:ery|ical) center|imaging center|medical center", re.I)
CARE_CLOSES = re.compile(r"\b(?:to close|closing|closes|closure|closed|shut(?:s|ting)? down|shutting|shutter\w*|ceas(?:e|es|ing))\b", re.I)
NOT_CARE = re.compile(r"\b(?:animal|pet|veterinary|temporar\w+|reopen\w*|for \d+ days|risks?|avert\w*|avoid\w*|road|street|lane|crash|parking)\b", re.I)
NEWS = "News of "  # opens the title when the story is about a plant on file
LEGAL = re.compile(r"\b(?:inc|llc|ltd|corp|corporation|company|co)\b\.?", re.I)
PLAIN = str.maketrans({"'": None, "\u2019": None, ".": None, "&": " and "})
CHANGE = re.compile(r"\b(?:auction\w*|sold|sells?|selling|sale|buys|buyer|new owners?|acquir\w+|purchas\w+|clos(?:e|es|ing|ure)|shut\w*|layoffs?|bankrupt\w*|receivership|liquidat\w+|reopen\w*|stripping|equipment|redevelop\w*|demoli\w+|plant|factory)\b", re.I)
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.S)
URL, PLACES, EXTRAS = 4, 9, 26  # columns of the Global Knowledge Graph 2.1 file


def download(moment, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(FILES.format(moment), headers={"User-Agent": "dealflow"}), timeout=timeout) as r:
        body = r.read(MAX_ZIP + 1)
    if len(body) > MAX_ZIP:
        raise ValueError("the news file is too large")
    return body


def headlines(body):
    """(title, url) of every story in one file whose places are mostly in the United States."""
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        info = z.infolist()[0]
        if info.file_size > MAX_TEXT:
            raise ValueError("the news file is too large")
        text = z.read(info).decode("utf-8", "replace")
    for line in text.split("\n"):
        row = line.split("\t")
        if len(row) > EXTRAS and 2 * row[PLACES].count("#US#") >= len(row[PLACES].split(";")) and "#US#" in row[PLACES] and (title := TITLE.search(row[EXTRAS])):
            yield " ".join(html.unescape(title[1]).split()), row[URL]


def medical(title):
    return bool(CARE.search(title) and CARE_CLOSES.search(title)) and not (NOT_CARE.search(title) or leads.PARTIAL.search(title))


def wanted(title, url):
    if medical(title):
        return not (leads.OLD.search(title) or leads.ABROAD.search(urlsplit(url).hostname or ""))
    return bool(CLOSES.search(title) and SITE.search(title)) and not (NOT.search(title) or leads.SOLD.search(title) or leads.OLD.search(title) or leads.ABROAD.search(urlsplit(url).hostname or ""))


def patterns(plants):
    """How each plant's company would be written in a headline. Names of one short word are left out: they'd match anything."""
    out = []
    for p in plants:
        words = re.findall(r"[^\W_]+", LEGAL.sub("", re.sub(r"\(.*?\)", "", p["company"]).split(",")[0]).translate(PLAIN))
        if len(words) > 1 or words and len(words[0]) > 5:
            out.append((re.compile(r"\b" + r"\W+".join(map(re.escape, words[:3])) + r"\b", re.I), p))
    return out


def on_file(title, known):
    """The plant on file this headline has news about, such as a buyer found, an auction or a new closing date."""
    if CHANGE.search(title):
        text = title.translate(PLAIN)
        return next((p for r, p in known if (hit := r.search(text)) and hit[0][0].isupper()), None)


def moments(since, until):
    """The quarter hours after `since`, up to `until`."""
    day = dt.datetime.combine(since.date(), dt.time())
    t = day + STEP * ((since - day) // STEP + 1)
    while t <= until:
        yield t
        t += STEP


def gist(title):
    """The start of a headline. The same agency story runs on dozens of sites with the site's name at the end."""
    return re.sub(r"[^a-z0-9]+", "", re.split(r"\s[|\u2013\u2014-]\s", re.sub(r"^(?:medical|news of [^:]*): ", "", title.lower()))[0])[:40]


def find(since, until, companies, seen, plants=(), get=download):
    """([(title, url)], [failures]) for the stories between two moments (UTC). `seen` is {link: {"title": ...}}, links already shown."""
    known = patterns(plants)

    def one(moment):
        try:
            return [(f"{NEWS}{p['company']}, {p['city']}: " if p else "", *x) for x in headlines(get(moment)) if (p := on_file(x[0], known)) or wanted(*x)]
        except urllib.error.HTTPError as e:
            return [] if e.code == 404 else e  # GDELT skips a quarter hour now and then
        except (OSError, ValueError, IndexError, zipfile.BadZipFile) as e:
            return e
    times = list(moments(max(since, until - LONGEST), until))
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(one, times))
    failed = [x for x in found if isinstance(x, Exception)]
    new, had = [], {gist(r["title"]) for r in seen.values()}
    for news, title, url in (x for stories in found if not isinstance(stories, Exception) for x in stories):
        if url in seen or gist(title) in had or not news and leads.is_known(title, companies, plants) or any(url == p.get("source_url") for p in plants):
            continue
        had.add(gist(title))
        new.append(((news or "Medical: " * medical(title)) + title, url))
    return new, [f"GDELT: {len(failed)} of {len(times)} news files, such as: {str(failed[0])[:80]}"] if failed else []
