"""Records that look like the same company twice, and which sources of leads are worth reading, like a CRM's data tools."""
from collections import defaultdict

from .data import usable_email
from .names import maybe, same


def duplicates(plants, shared=()):
    """[(id, id, why)] for a person or the daily job to check. Several sites of one company are normal, so only odd pairs are listed."""
    out = []
    for n, a in enumerate(plants):
        for b in plants[n + 1:]:
            place = (a["city"].lower(), a["state"]) == (b["city"].lower(), b["state"])
            alike = same(a["company"], b["company"])
            mail = [(x["email"] or "").lower().split("@")[-1] for x in (a, b)]
            if place and (alike or maybe(a["company"], [b["company"]])):
                out.append((a["id"], b["id"], "same place, and nearly the same name"))
            elif place and a["source_url"] == b["source_url"] and a["employees"] and a["employees"] == b["employees"]:
                out.append((a["id"], b["id"], "same place, source and number of jobs"))
            elif not alike and mail[0] and mail[0] == mail[1] and mail[0] not in shared:
                out.append((a["id"], b["id"], f"different names but one email domain, {mail[0]}, so probably one owner"))
    return out


def breakdown(plants, state, group):
    """{group: counts} from leads found to sellers who agreed. `group` turns a plant into its label."""
    out = defaultdict(lambda: dict.fromkeys(("leads", "reachable", "on hold", "written to", "answered", "agreed"), 0))
    reached = defaultdict(set)
    for s in state.values():
        item = s.get("item") or {}
        if item.get("kind") in ("plant_email", "plant_form") and s.get("sent_on"):
            for p in item.get("plants", []):
                reached[p].add(s["status"])
    for p in plants:
        r, statuses = out[group(p)], reached[p["id"]]
        r["leads"] += 1
        r["reachable"] += bool(usable_email(p) or p.get("form_url"))
        r["on hold"] += bool(p.get("hold"))
        r["written to"] += bool(statuses)
        r["answered"] += bool(statuses & {"replied", "agreed", "won", "opted_out"})
        r["agreed"] += bool(statuses & {"agreed", "won"})
    return dict(sorted(out.items(), key=lambda x: (-x[1]["agreed"], -x[1]["answered"], -x[1]["reachable"], x[0])))


def size(plant):
    n = plant["employees"]
    return "size unknown" if not n else "250 or more jobs" if n >= 250 else "100 to 249 jobs" if n >= 100 else "under 100 jobs"
