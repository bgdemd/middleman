"""Look for a published company inbox or contact page for plants that have none.

The idea is the "waterfall" of Clay and Apollo: try one source after another until something turns up. Here every source is
a public page, only shared inboxes on the company's own domain count, and nothing is ever guessed. The page must be opened
and read before a result goes into plants.csv.
"""
import re
from urllib.parse import urlsplit

from . import reader
from .data import EMAIL, PRESS

GENERIC = {"the", "and", "inc", "llc", "corp", "corporation", "company", "group", "new", "american", "america", "national", "general", "global", "manufacturing",
           "products", "industries", "food", "foods", "packaging", "solutions", "usa", "north", "plant", "windows", "doors"}

ROLE = re.compile(r"^(info|information|sales|contact|contactus|office|customer\.?(?:service|care|support)|cs|support|help|inquir(?:y|ies)|enquir(?:y|ies)|general|admin|"
                  r"hello|mail|email|reception|frontdesk|facilit(?:y|ies)|purchasing|procurement|operations|service|orders|plant|quotes?|surplus|assets?|realestate|corporate(?!\W*comm))[\w.-]*$", re.I)
WRITTEN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PAGE = re.compile(r"contact|get-in-touch|reach-us|inquir|enquir", re.I)
QUERIES = ("{company} {city} {state} contact us email", "{company} official website contact form customer service email")


def words(company):
    """The words that make this company's name its own."""
    found = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", re.sub(r"\(.*?\)", "", company))]
    return [w for w in found if len(w) > 2 and w not in GENERIC] or found


def own_domain(host, company):
    """Is this the company's own site? The first distinctive word must be in the name of the domain itself."""
    parts = host.lower().split(".")
    if len(parts) < 2:
        return False
    name = parts[-2].replace("-", "")
    w = words(company)
    for short in re.findall(r"\(([A-Z]{3,6})\b", company):  # International Automotive Components (IAC) is iacgroup.com
        if re.fullmatch(short.lower() + r"(group|corp|inc|usa|na|global)?", name):
            return True
    if w[0] in GENERIC:  # "Packaging Corporation of America": packagingcorp.com is theirs, acmepackaging.com isn't
        return name.startswith("".join(w[:2])) or name in {w[0] + end for end in ("", "corp", "co", "inc", "usa")}
    return w[0] in name or len(w) > 1 and "".join(w[:2]) in name


def found_in(company, text):
    """({email: page}, {contact page}) from search results. Personal and press inboxes are left out."""
    emails, pages = {}, []
    for block in re.split(r"\n(?=Title: )", text):
        m = re.search(r"^URL: (\S+)", block, re.M)
        if not m:
            continue
        url = m[1]
        for e in WRITTEN.findall(block):
            e = e.lower().rstrip(".")
            local, _, host = e.partition("@")
            if EMAIL.match(e) and ROLE.match(local) and not PRESS.search(local) and own_domain(host, company):
                emails.setdefault(e, url)
        u = urlsplit(url)
        if u.scheme == "https" and PAGE.search(u.path) and own_domain(u.hostname or "", company) and url not in pages:
            pages.append(url)
    return emails, pages


def find(plant, search=reader.search, read=reader.read):
    """({email: page on the company's own site}, {email: other page}, [contact pages]). Tries each source until an own-site inbox turns up.

    Directories often invent addresses such as admin@ from a domain name, so theirs are only a hint.
    Raises if every search failed, so "nothing found" is always true.
    """
    own, elsewhere, pages, error, worked = {}, {}, [], None, False
    company = plant["company"]

    def sort(emails):
        for e, url in emails.items():
            (own if own_domain(urlsplit(url).hostname or "", company) else elsewhere).setdefault(e, url)

    for q in QUERIES:
        try:
            emails, more = found_in(company, search(q.format(**plant), 8))
        except (OSError, ValueError) as e:
            error = e
            continue
        worked = True
        sort(emails)
        pages += [p for p in more if p not in pages]
        if own:
            break
    if not worked:
        raise ValueError(str(error)[:120])
    for url in pages[:2] if not own else ():
        try:
            sort(found_in(company, f"Title: x\nURL: {url}\n{read(url)}")[0])
        except (OSError, ValueError):
            pass
    return own, {e: u for e, u in elsewhere.items() if e not in own}, pages
