"""Company records: which AI data buyers fit a company, what each would pay the finder, and answers to an owner's questions.

Rules and fees come from the buyers' own pages (data/records_buyers.json). See docs/RECORDS.md.
"""
import json
import re

from .drafts import ADDRESS, NAME


def load_buyers(data_dir):
    return json.loads((data_dir / "records_buyers.json").read_text(encoding="utf-8"))


def reward(buyer, licence, country="US"):
    """What the buyer's published formula gives on a licence of this size. Never a forecast of what a company gets."""
    if country != "US" and "abroad_rate" in buyer:
        return round(licence * buyer["abroad_rate"])
    tier = next((t for t in reversed(buyer["tiers"]) if licence >= t["from"]), None)
    return round(max(tier["flat"] + licence * tier["rate"], licence * tier.get("or_rate", 0))) if tier else 0


def fit(buyer, staff, country="US", industry="", closed=False):
    """(verdict, reasons). The verdict is yes, maybe or no. `staff` is the most full-time employees it ever had if it has closed."""
    no, maybe = [], []
    need = buyer["small_ok"].get(industry, buyer["staff"])
    if country not in buyer["countries"]:
        no.append(f"doesn't list {country}")
    if staff is None:
        maybe.append(f"find the headcount: it wants {need} or more")
    elif staff < min(need, buyer["maybe_staff"]):
        no.append(f"wants {need} or more employees")
    elif staff < need:
        maybe.append(f"usually wants {need} or more employees, and looks at smaller ones case by case")
    if closed and buyer["closed"] != "yes":
        maybe.append("doesn't say whether it takes closed companies")
    return ("no" if no else "maybe" if maybe else "yes"), no or maybe


def rank(buyers, staff, country="US", industry="", closed=False, licence=200000):
    """Buyers worth a try, clear fits first, then by what they'd pay the finder."""
    rows = [(b, *fit(b, staff, country, industry, closed), reward(b, licence, country)) for b in buyers]
    return sorted((r for r in rows if r[1] != "no"), key=lambda r: (r[1] != "yes", -r[3])), [r for r in rows if r[1] == "no"]

def show(data_dir, staff, country, industry, closed, licence):
    data = load_buyers(data_dir)
    good, bad = rank(data["buyers"], staff, country, industry, closed, licence)
    print(f"Fees on an example licence of ${licence:,}. Rules read on {data['checked']}; open the page again before you use one.")
    for b, verdict, reasons, fee in good:
        print(f"\n{'FITS ' if verdict == 'yes' else 'MAYBE'} {b['name']}: ${fee:,} to you ({b['fee']})\n      join {b['join']}")
        for x in reasons + b["notes"]:
            print("      -", x)
    for b, _, reasons, _ in bad:
        print(f"\nNO    {b['name']}: {'; '.join(reasons)}")
    print("\nAmount not confirmed on the buyer's page:")
    for b in data["check_first"]:
        print(f"      {b['name']}: {b['why']} {b['url']}")
    return 0


NEXT = ("To see whether a buyer would be interested, could you tell me:\n\n"
        "1. The most full-time employees you had, and how many years the company ran\n"
        "2. Which systems hold the records (email, chat, job or accounting software), and whether you can still log in\n"
        "3. Who can sign for the company now: the owners, a board, or a trustee\n"
        "4. Whether a lender has a claim on the company's assets\n"
        "5. Whether client contracts limit what you can share\n\n"
        "Please don't send me any files or records. I don't need them, and nobody should see them before you have an agreement. "
        "If a buyer looks like a fit, I'll send you its own page to apply on. The link would show that I referred you.")
GONE = (r"(?:records?|files?|data|emails?|e-mails?|servers?|systems?|everything|it)\b[^.?\n]{0,25}\b(?:deleted|destroyed|wiped|erased|shredded)\b|(?:don't|do not|no longer|didn't) (?:still )?(?:have|keep)\b[^.?\n]{0,25}\b(?:records|files|data|emails)\b",
        "Thank you for telling me. Without the records there is nothing to license, so I'll leave it there.")
ANSWERS = [  # what owners ask most about this kind of deal
    ("what", r"(?:what|which)\b(?! about)[^.?\n]{0,25}\b(?:records?|data|files?|information|kinds?|types?)\b[^.\n]{0,60}\?|what (?:exactly|specifically)|(?:more )?specific",
     "Mostly everyday work history: email, team chat, procedures, project or job files, support tickets, and estimates compared with final cost. Payroll, health and personnel files should stay out, and so should anything a client or supplier owns."),
    ("use", r"(?:how|what)\b[^.?\n]{0,40}\b(?:used?|using|do with|for)\b[^.\n]{0,30}\?|why (?:would|do|does|are)\b[^.\n]{0,50}\?",
     "AI companies use them to teach software how real work gets done, from the first question to the finished job. Ask for the exact uses, and who else may receive a copy, to be written into the agreement."),
    ("privacy", r"\bpriva(?:te|cy)\b|confidential|personal (?:info|data|details)|customer (?:info|data|names)|\bsensitive\b|\banonymi",
     "That is the right thing to check. Buyers say they remove or replace personal details, but some can be missed. Before you agree, ask how it's done, who checks it, and what happens to a copy if you change your mind. I never see or hold your records."),
    ("worth", r"\bworth\b|how much\b|\bprice\b|what (?:do|would|will|could) (?:they|it|we)\b[^.\n]{0,20}\b(?:pay|get)",
     "I can't say, and I'd be careful with anyone who does before seeing what you have. Buyers advertise $100,000 and up, but an advertised range isn't an offer. One closed startup was reported to have received about $25,000 for its code. It depends on size, years and who owns the records."),
    ("buyers", r"(?:who(?:'s| is| are| would)?|which|what)\b[^.?\n]{0,30}\b(?:buy(?:er|ers|ing|s)?|compan(?:y|ies))\b[^.\n]{0,40}\?|who do you work (?:for|with)",
     "I don't work for any buyer. The one I named, micro1, has its own public page for companies. You can compare it with others before you decide, and I'd encourage that."),
    ("cost", r"(?:what(?:'s| is)|any|is there an?|your) (?:\w+ )?(?:cost|fee|charge|commission|catch)\b|how (?:do|are|would) you (?:get |make )?(?:paid|money)|in it for you",
     "You pay me nothing. If you sign with a buyer I refer you to, that buyer may pay me a referral fee. You can apply to any buyer without me."),
    ("keep", r"\b(?:sell|give up|lose|keep)\b[^.?\n]{0,30}\b(?:records|data|files|copies|rights|ownership|them)\b[^.\n]{0,20}\?|\bexclusive\b",
     "It is usually a licence, so the company keeps its originals. Some buyers ask to be the only one for a time, so check that before you sign."),
]
YES = re.compile(r"(?<!not )\binterested\b|^\W*(?:yes|sure|ok(?:ay)?)\b|\b(?:sounds good|tell me more|more info\w*|(?:please|you can|feel free to) (?:do |go ahead|send|share)|send (?:me |us |over )?(?:the )?(?:details|info\w*)|we (?:still )?have (?:the |our |all |most )|open to (?:it|this|hearing))", re.I | re.M)


def owner_answer(text):
    """(topics, answer) for a reply from a company we asked about its records, or None if nothing here fits."""
    def letter(*parts):
        return "Hello,\n\n" + "\n\n".join(parts) + f"\n\n{NAME}\n{ADDRESS}"
    if re.search(r"\bstop\b|unsubscribe|\bremove (?:me|us)\b|(?:don't|do not|never) (?:contact|e-?mail|write)", text, re.I):
        return [], ""  # never answer over a request to stop
    if re.search(GONE[0], text, re.I):
        return ["handled"], letter(GONE[1])
    found = [(t, words) for t, pattern, words in ANSWERS if re.search(pattern, text, re.I)]
    yes = bool(YES.search(text)) and not re.search(r"\bnot (?:\w+ )?interested\b|\bno,? thank", text, re.I)
    if not found and not yes:
        return None
    return [t for t, _ in found] + ["yes"] * yes, letter("Thank you for getting back to me.", *(w for _, w in found), *([NEXT] if yes else []))
