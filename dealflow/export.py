"""Everyone written to, as one CSV that HubSpot, Pipedrive and other CRMs can import."""
import csv
import re

FIELDS = ("Company", "Email", "Contact", "Kind of deal", "Role", "Status", "First written", "Last step", "Their words", "Fee", "Sale date", "Source")


def rows(state):
    for key, s in sorted(state.items(), key=lambda x: (x[1].get("sent_on") or "", x[0])):
        item = s.get("item") or {}
        if not item or item.get("kind") == "follow_up":
            continue
        kind = item.get("kind", "")
        role = "seller" if kind.startswith("plant") else "buyer" if kind.startswith(("buyer", "introduction")) else item.get("role", "")
        yield ("; ".join(item.get("companies", [])) or item.get("title", key), s.get("reply_to") or item.get("to", ""), s.get("contact") or s.get("signed", ""), item.get("lane", "Equipment"), role,
               s.get("status", ""), s.get("sent_on", ""), s.get("moved_on") or s.get("answered_on") or s.get("sent_on", ""), " ".join((s.get("said") or "").split())[:500], s.get("fee", ""), s.get("sold_on", ""), item.get("source", ""))


def safe(value):
    """Text from a reply must never run as a spreadsheet formula."""
    text = str(value if value is not None else "")
    return "'" + text if re.match(r"\s*[=+\-@]", text) else text


def write(state, path):
    found = list(rows(state))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        w.writerows([safe(v) for v in r] for r in found)
    return len(found)
