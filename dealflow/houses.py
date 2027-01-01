"""Real estate wholesaling by email: what a buyer wants, the most to offer, and what must be on file before a buyer hears of a house.

Texas and Arizona only. Where each rule comes from: docs/WHOLESALING.md. Not legal advice.
"""
import datetime as dt
import re

from .drafts import ADDRESS, NAME, OPT_OUT

LANE = "Real estate wholesaling"
MIN_DAYS = 21  # a working wholesaler says not to ask on day one and that 3 to 4 weeks without an offer is the sign. The exact number is our choice
OF_ASKING = .75  # the same person's ceiling for a house that is publicly listed, because buyers can see the asking price
MIN_COMPS = 3  # our choice
CANCEL_ALERT = 3  # days before the cancel-by date; our choice

OWNER = ("I am a wholesale buyer, not a licensed agent, and I do not represent you. I intend to assign my interest in this contract to another buyer for a profit.")
BUYER = ("I hold a contract to buy this house and am selling my interest in that contract, not the house. "
         "I do not hold legal title, I hold an equitable interest only, and I may not be able to convey title.")
CLAIMS = re.compile(r"\b(?:my (?:property|house|listing)|house for sale|(?:I'm|I am|as) a cash buyer|(?:my|our) proof of funds|my partners?)\b", re.I)


def wording(role, body):
    """Reasons a wholesaling email must not be queued. Empty means clean."""
    out = [f"says {m[0]!r}, which isn't true here" for m in CLAIMS.finditer(body)]
    for pattern, why in ((r"\bassign", "doesn't say the contract will be assigned"), (r"\bfor a (?:fee|profit)\b", "doesn't say it is done for a fee"),
                         (r"\bnot a licensed agent\b", "doesn't say the sender has no licence")):
        if not re.search(pattern, body, re.I):
            out.append(why)
    if role == "source" and "not an offer" not in body:
        out.append("doesn't say it is a question and not an offer")
    return out


def too_new(listed_on, today):
    """The day a listing is old enough to ask about, or None if it already is."""
    ready = dt.date.fromisoformat(listed_on) + dt.timedelta(MIN_DAYS)
    return ready if today < ready else None


# What a buyer's reply settles. Each is (name, what shows it was answered, how to ask for it).
BOX = (
    ("assignment", r"\bassign|double[- ]clos", "Do you take a contract by assignment, including a house that is listed with an agent?"),
    ("area", r"\bzip|\bcount(?:y|ies)\b|\bmetro\b|\bgreater (?!than)\w+|\b(?:phoenix|tucson|mesa|glendale|scottsdale|tempe|houston|harris|dallas|fort worth|dfw|san antonio|austin|anywhere in|all of)\b|\b7[5-9]\d{3}\b|\b85\d{3}\b",
     "Which zip codes or towns do you want most?"),
    ("price", r"\b[4-9]\d\s?(?:%|percent)|\b(?:arv|after[- ]repair)\b[^.\n]{0,30}\d|\$\s?\d+[^.\n]{0,20}\b(?:under|below) (?:arv|market)", "How do you set your top price, for example a percentage of the repaired value less repairs?"),
    ("proof", r"(?:bought|closed|purchased)[^\n]{0,40}\b\d{2,6} [A-Z]\w+|\brecent purchases?\b[^\n]{0,60}\d", "Which company name do you buy under, and what are two houses it bought lately? I'd look them up in the county records."),
    ("deposit", r"\b(?:emd|earnest|deposit)\b", "How large a deposit do you place with the title company when you take an assignment, and how fast can you close?"),
)
NO_ASSIGN = re.compile(r"\b(?:do not|don't|never|can't|cannot|won't|will not|not|no)\b(?! (?:\w+ )?(?:mind|care|problem|issue|limit|matter))[^.?\n]{0,25}\bassign(?!\w*[^.\n]{0,15}(?:problem|issue))", re.I)
NO_LISTED = re.compile(r"(?:off[- ]market (?:deals? |houses? |properties )?only|only (?:buy |take |want )?off[- ]market|(?:do not|don't|no|not|never)\b[^.?\n]{0,30}\b(?:mls|listed|on[- ]market))", re.I)


def settled(text):
    return [name for name, pattern, _ in BOX if re.search(pattern, text, re.I if name != "proof" else 0)]


def percent(text):
    """The share of repaired value a buyer says it pays, if it states exactly one."""
    found = {int(x) for x in re.findall(r"\b([4-9]\d)(?:\.0)?\s?(?:%|percent)", text)}
    return found.pop() if len(found) == 1 else None


def answer_buyer(text):
    """(topics, answer, note) for a house buyer's reply. The person reads it and presses Send."""
    if NO_ASSIGN.search(text):
        return ["no fee"], "Thank you for the clear answer. Assigning a contract is the only way I work, so I'll leave it there.", "They don't take assigned contracts, so don't mark them as agreed."
    have = settled(text)
    if not have:
        return [], "", ""
    todo = [(name, ask) for name, _, ask in BOX if name not in have][:3]
    note = f"They stated their buying rules: {', '.join(have)}."
    if p := percent(text):
        note += f" Their top price looks like {p}% of repaired value."
    if NO_LISTED.search(text):
        note += " They don't want houses listed with an agent, and those are the only ones on file, so don't mark them as agreed."
        return have, "Thank you, that helps. The houses I follow today are publicly listed, so I won't send you any. I'll write here if that changes.", note
    if {"assignment", "area", "price"} <= set(have):
        note += " That is enough to ask agents about houses for them: press Terms confirmed in writing."
    else:
        note += " Wait for the rest before you mark them as agreed."
    words = "Thank you, that helps."
    if todo:
        words += " To be sure I only bring what fits, could you also tell me:\n\n" + "\n".join(f"{n}. {ask}" for n, (_, ask) in enumerate(todo, 1))
    return have, words + "\n\nI'll only write about a house once I hold a signed contract on it.", note


def top_offer(repaired, share, repairs, fee, costs=0, asking=None):
    """The most to offer the owner: what the buyer would pay in all, less our fee and costs, and never above 75% of a public asking price."""
    buyer_pays = repaired * share / 100 - repairs
    most = buyer_pays - fee - costs
    return {"buyer_pays": round(buyer_pays), "offer": max(0, round(min(most, asking * OF_ASKING) if asking else most)), "capped": bool(asking and asking * OF_ASKING < most)}


NEED = {"address": "the address", "state": "the state", "asking": "the asking price", "repaired_value": "the repaired value (use the low end)", "repairs": "the repair cost (use the high end)",
        "buyer_percent": "the percentage this buyer wrote", "fee": "your fee"}
PAPERS = {"signed_on": "a contract signed by you and the owner", "assignment_allowed": "a clause that lets you assign it, written or checked by a lawyer in that state",
          "marketing_allowed": "the owner's written permission to offer the contract to buyers", "owner_told_on": "the date the owner was told in writing that you will assign it for a profit",
          "cancel_by": "the date until which you may cancel for any reason", "deposit": "the deposit (0 if none)", "loss_capped": "a clause that limits your loss to the deposit",
          "title_company": "a title company that agreed in writing to handle an assignment"}


def missing(deal, names):
    return [why for key, why in names.items() if (v := deal.get(key)) is None or v is False or v == ""]  # 0 is an answer


def review(deal, today):
    """{"price", "before_offer", "before_buyers", "alerts"}: the most to offer, and what is still open at each step."""
    offer = missing(deal, NEED)
    if deal.get("state") and deal["state"] not in ("TX", "AZ"):
        offer.append("another house: only Texas and Arizona are cleared")
    if len(deal.get("comps") or []) < MIN_COMPS:
        offer.append(f"{MIN_COMPS} nearby sales with address, date and price")
    price = None
    if not missing(deal, NEED):
        price = top_offer(deal["repaired_value"], deal["buyer_percent"], deal["repairs"], deal["fee"], deal.get("costs", 0), deal["asking"])
        if not price["offer"]:
            offer.append("a better deal: at these numbers there is nothing left to offer the owner")
    buyers, alerts = missing(deal, PAPERS), []
    if deal.get("signed_on") and deal.get("owner_told_on") and deal["owner_told_on"] > deal["signed_on"]:
        buyers.append("a lawyer's view: the owner was told after signing, and both states want it before")
    if price and deal.get("contract_price") and deal["contract_price"] > price["offer"]:
        buyers.append(f"a lower price: the contract is at ${deal['contract_price']:,}, above the ${price['offer']:,} limit")
    elif deal.get("signed_on") and not deal.get("contract_price"):
        buyers.append("the contract price")
    if deal.get("cancel_by") and not deal.get("buyer_deposit_on"):
        left = (dt.date.fromisoformat(deal["cancel_by"]) - today).days
        if left < 0:
            alerts.append(f"The cancel-by date was {deal['cancel_by']} and no buyer has paid a deposit. Ask the lawyer today: you may have to buy the house or lose the deposit")
            buyers.append("a cancel-by date that hasn't passed")
        elif left <= CANCEL_ALERT:
            alerts.append(f"{left} days left to cancel and no buyer has paid a deposit. Send the written cancellation now, unless you accept losing the deposit")
    return {"price": price, "before_offer": offer, "before_buyers": [*offer, *buyers], "alerts": alerts}


def deal_email(deal, today):
    """The email that offers the contract to a buyer. Refuses until everything is on file."""
    if todo := review(deal, today)["before_buyers"]:
        raise ValueError("still needed: " + "; ".join(todo))
    money = lambda n: f"${n:,}"
    body = (f"Hello,\n\n{BUYER}\n\nThis is a contract that fits what you told me:\n\n- {deal['address']}, {deal['state']}\n- Price to you in all: {money(deal['contract_price'] + deal['fee'])}, "
            f"which includes my {money(deal['fee'])} assignment fee\n- Repaired value, my estimate: {money(deal['repaired_value'])}\n- Repairs, my estimate: {money(deal['repairs'])}\n"
            + (f"- Known problems: {deal['problems']}\n" if deal.get("problems") else "") + "- Nearby sales:\n" + "\n".join(f"  {c}" for c in deal["comps"])
            + f"\n\nPlease check every number yourself. {deal['title_company']} handles the closing and would hold your deposit. If you want it, please reply by email with your deposit and closing date. "
            f"The first signed assignment with a deposit at the title company gets it.\n\n{NAME}\n{ADDRESS}")
    return "Contract for assignment: " + deal["address"], body + OPT_OUT
