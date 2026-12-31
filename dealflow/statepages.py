"""Plant closings from SupplyChain911's page for each state: one short list per state, taken from the official notices.

Its robots rules allow reading. A row is only a start: the notice or a news story must be opened before a plant is added.
"""
import datetime as dt
import re

from . import names, reader

AGAIN = "Another plant of "  # opens the title when the company is on file for a different town
PAGE = "https://supplychain911.com/closures/{}"
CODES = ("OH IN MI IL PA WI NC TX CA TN GA KY SC NY AL MO MN IA VA MA NJ CT WA AR MS KS OR FL MD NE LA OK CO AZ NH ME WV UT NV ID").split()
ROW = re.compile(r"State filing Filed (\w{3} \d{1,2}, \d{4})/ (.*?)/ Plant closing(?:/ effective (\w{3} \d{1,2}, \d{4}))?")
OTHER = re.compile(r"\b(?:logistics|distribut\w*|warehous\w*|transit|transport\w*|deliver\w*|freight|trucking|airlines?|air ?ways|ambul\w*|health\w*|hospital|medical center|clinic|care|mercy|nursing|"
                   r"senior|retirement|hotel|resort|inn|casino|restaurants?|ale house|grill|taverna|oyster bar|chick-fil-a|cafe|kitchens? llc|food kitchen|air conditioning and heating|staffing|housekeeping|janitorial|security|bank|acceptance|insurance|financial|"
                   r"credit|school|university|college|children|stores?|markets?|t\.? ?j\.? ?maxx|tjx|old navy|dillard'?s|macy'?s|retail|outlet|tree service|event|consult\w*|"
                   r"software|solutions, inc|laborator\w*|rnd?c|republic national|l\.?l\.?p\.?)\b", re.I)


def date(text):
    return dt.datetime.strptime(text, "%b %d, %Y").date() if text else None


def rows(text):
    """(company, town, jobs, filed, ends) for every plant closing on one state's page."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    for i, line in enumerate(lines):
        m = ROW.match(line)
        if not m or not i:
            continue
        name = lines[i - 1]
        tag = re.match(r"([A-Z&0-9]{1,3}) (?=\S)", name)  # the page prints a monogram, the company's initials, before the name
        if tag and re.sub(r"^the ", "", name[tag.end():], flags=re.I)[:1].upper() == tag[1][:1]:
            name = name[tag.end():]
        jobs = re.match(r"([\d,]+) employees", lines[i + 1]) if i + 1 < len(lines) else None
        yield name, m[2], int(jobs[1].replace(",", "")) if jobs else 0, date(m[1]), date(m[3])


def today(day, count=8):
    n = day.toordinal() * count
    return [CODES[(n + i) % len(CODES)] for i in range(count)]


def find(day, companies, seen, plants=(), read=reader.read, states=None, least=40, age=130):
    """Return ([(title, link)], [failed pages]) for closings of companies not in the system. The same town and job count is the same plant.

    A company on file as a plant, but in other towns, is shown too: one email can cover both plants, which makes the deal bigger.
    """
    here = {}
    for p in plants:
        here.setdefault(f"{p['city']}, {p['state']}".lower(), []).append(p)
    new, failed, had = [], [], set(seen)
    for code in states or today(day):
        try:
            text = read(PAGE.format(code))
        except (OSError, ValueError) as e:
            failed.append(f"{code} closing list: {str(e)[:80]}")
            continue
        for name, town, jobs, filed, ends in rows(text):
            link = PAGE.format(code) + "#" + re.sub(r"[^a-z0-9]+", "-", f"{name} {town}".lower()).strip("-")
            at = lambda p: town.lower() in (f"{p['city']}, {p['state']}".lower(), p["state"].lower())  # some notices give only the state
            near = [p for p in plants if at(p)] if "," not in town else here.get(town.lower(), [])
            if any(p["employees"] and p["employees"] == jobs for p in near) or link in had or OTHER.search(name) or 0 < jobs < least or (day - filed).days > age:
                continue
            sure = set(names.known(name, companies))
            same = sure or set(names.maybe(name, companies))
            ours = [p for p in plants if p["company"] in same]
            if same and (len({p["company"] for p in ours}) < len(same) or any(map(at, ours))):
                continue
            had.add(link)
            new.append(((f"{AGAIN}{ours[0]['company']}{'' if sure else ', or just a similar name'} ({ours[0]['city']}, {ours[0]['state']}): " if ours else "") + f"{name}, {town}: plant closing" + (f", {jobs} jobs" if jobs else "") + (f", {ends}" if ends else "")
                        + (f" (already on file there: {'; '.join(p['company'] for p in near)})" if near and "," in town else ""), link))
    return new, failed
