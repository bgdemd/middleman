"""Find an email a company itself published, for plants that would otherwise be parked for lack of one.

Searches the web through reader.py and keeps only addresses on the company's own domain, each with the page it was on.
Domains are compared with tldextract (BSD-3-Clause, the Public Suffix List). Nothing is ever guessed or built from a name.
"""
import re

from . import names, reader
from .data import EMAIL, PRESS

try:
    import tldextract
    _split = tldextract.TLDExtract(suffix_list_urls=())  # the list that ships with the package: no download

    def domain(host):
        return _split(host).top_domain_under_public_suffix.lower()
except ImportError:
    def domain(host):
        return ".".join(re.sub(r"^\w+://", "", host).split("/")[0].lower().split(".")[-2:])

FOUND = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# Real inboxes, but the wrong people or a robot.
WRONG = re.compile(r"^(?:no-?reply|do-?not-?reply|privacy|legal|dmca|webmaster|jobs?|careers?|recruit\w*|hr|abuse|billing|unsubscribe|example|investor\w*|\w*privacy|\w*compliance|\w*feedback)(?:@|[._-])", re.I)
BEST = re.compile(r"^(?:info|sales|contact\w*|office|hello|inquir\w*|general|customer\w*|purchasing|facilities|maintenance|operations|plant\w*)\b", re.I)
GENERIC = {"american", "national", "united", "general", "international", "global", "first", "new", "north", "south", "east", "west", "food", "foods",
           "steel", "plastics", "products", "industries", "manufacturing", "packaging", "services", "systems", "solutions", "great", "best", "pacific"}


def owns(company, dom):
    """Does this domain look like the company's own? Its whole name, or a distinctive first word."""
    label = re.sub(r"[^a-z0-9]", "", dom.split(".")[0])
    words = names.plain(company).split()
    if not label or not words:
        return False
    whole = "".join(words)
    if label == whole or (len(label) >= 5 and whole.startswith(label) and label not in GENERIC) or (len(whole) >= 5 and label.startswith(whole)):
        return True
    return len(words[0]) >= 5 and words[0] not in GENERIC and label.startswith(words[0])


def published(company, text):
    """[(address, page, on the company's own site?)] from search results: own site first, then general inboxes.

    Directories sometimes make up personal addresses, so from other sites only general inboxes count.
    """
    out = {}
    for block in re.split(r"\n(?=Title: )", text):
        url = re.search(r"^URL: (\S+)", block, re.M)
        for address in FOUND.findall(block) if url else []:
            address = address.strip(".-_%+").lower()
            own = owns(company, domain(url[1]))
            if not own and not BEST.search(address):
                continue
            if EMAIL.match(address) and not PRESS.search(address.split("@")[0]) and not WRONG.search(address) and owns(company, domain(address.split("@")[1])):
                if address not in out or own and not out[address][1]:
                    out[address] = (url[1], own)
    return sorted(((a, page, own) for a, (page, own) in out.items()), key=lambda x: (not x[2], not BEST.search(x[0]), x[0]))


def find(company, place="", search=reader.search):
    return published(company, search(f"{company} {place} contact us email address".replace("  ", " "), 8))
