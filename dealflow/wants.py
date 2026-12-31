"""What a buyer says it wants, read from its own answer. Axial calls this a buyer's mandate.

Every first email to a buyer asks which regions and machinery types it wants most. The answer decides who gets a deal first.
It never rules a buyer out by itself: a sentence can be misread, so its words are shown next to the introduction.
"""
import re

STATES = dict(p.split(":") for p in ("Alabama:AL,Alaska:AK,Arizona:AZ,Arkansas:AR,California:CA,Colorado:CO,Connecticut:CT,Delaware:DE,Florida:FL,Georgia:GA,Hawaii:HI,Idaho:ID,Illinois:IL,Indiana:IN,Iowa:IA,"
    "Kansas:KS,Kentucky:KY,Louisiana:LA,Maine:ME,Maryland:MD,Massachusetts:MA,Michigan:MI,Minnesota:MN,Mississippi:MS,Missouri:MO,Montana:MT,Nebraska:NE,Nevada:NV,New Hampshire:NH,New Jersey:NJ,New Mexico:NM,"
    "New York:NY,North Carolina:NC,North Dakota:ND,Ohio:OH,Oklahoma:OK,Oregon:OR,Pennsylvania:PA,Rhode Island:RI,South Carolina:SC,South Dakota:SD,Tennessee:TN,Texas:TX,Utah:UT,Vermont:VT,Virginia:VA,"
    "Washington:WA,West Virginia:WV,Wisconsin:WI,Wyoming:WY").split(","))
NORTHEAST, MIDWEST = "CT ME MA NH NJ NY PA RI VT", "IL IN IA KS MI MN MO NE ND OH SD WI"
SOUTHEAST, WEST = "AL AR FL GA KY LA MS NC SC TN VA WV", "AZ CA CO ID MT NV NM OR UT WA WY"
REGIONS = [(r"north ?east|new england", NORTHEAST), (r"mid-?west|great lakes|rust belt", MIDWEST), (r"south ?east", SOUTHEAST), (r"south ?west", "AZ NM OK TX"),
           (r"south\b(?! ?(?:carolina|dakota|east|west))", SOUTHEAST + " OK TX"), (r"west coast|pacific", "CA OR WA"), (r"east coast", NORTHEAST + " DE MD VA NC SC GA FL"), (r"mid-?atlantic", "NY NJ PA DE MD VA WV")]
KINDS = {"machine_tools": r"\bcnc\b|machine tools?|machining|lathes?|\bmills\b|milling|grinders?|\bedm\b|tool ?room", "fabrication": r"fabricat\w+|press brakes?|\blasers?\b|shears?|weld\w+|stamping|punch(?:es)? press|metal ?working|metal forming",
         "plastics": r"plastics?|injection|mou?ld(?:ing|ers?)|extru\w+|blow mou?ld", "packaging": r"packag\w+|filling lines?|bottling|cartoners?|palletizers?|labell?ers?|wrappers?",
         "food": r"\bfood\b|bakery|baking|dairy|meat|beverage|snack|process(?:ing)? kettles?", "printing": r"print(?:ing|ers)|bindery|flexo\w*|offset press", "electrical": r"electrical|switchgear|transformers?|generators?|breakers",
         "textile": r"textiles?|sewing|knitting|looms?", "woodworking": r"wood ?working|sawmills?|furniture mach\w+|moulders?",
         "warehouse": r"\brack(?:s|ing)\b|pallet rack|cantilever|\bshelving\b|conveyors?|material handling"}
KINDS = {k: re.compile(p, re.I) for k, p in KINDS.items()}
NOT = re.compile(r"\b(?:not|no|never|except|avoid|skip|other than|exclud\w+|outside|stay away)\b|n't\b", re.I)
EVERYWHERE = re.compile(r"nation-?wide|anywhere|all (?:states|regions|over)|any (?:state|region|location)|entire (?:us|country)|across the (?:us|country|united states)|all of the (?:us|united states)", re.I)
TOPIC = re.compile(r"\b(?:want|prefer|look(?:ing)? for|interested|focus|speciali[sz]e|buy|purchas\w+|need|cover|target|regions?|types?|mostly|mainly|primarily|like|best|strong|only)\b|^\s*\d\s*[.):-]", re.I)
BASED = re.compile(r"\b(?:we(?:'re| are)|based|located|office|warehouse|headquarter\w*)\b[^,.;]{0,25}$", re.I)


def _places(text):
    found = {}
    for name, code in sorted(STATES.items(), key=lambda x: -len(x[0])):  # West Virginia before Virginia
        for m in re.finditer(rf"\b{name}\b", text):
            if not any(a <= m.start() < b for a, b, _ in found.values()):
                found[code] = (m.start(), m.end(), {code})
    for m in re.finditer(r"(?<![A-Za-z.])(" + "|".join(sorted(STATES.values())) + r")(?![A-Za-z])", text):
        if m[1] not in ("IN", "OR", "OK", "ME", "HI") or re.search(r"[,/&]\s*$", text[:m.start()]) or re.match(r"\s*[,/&]", text[m.end():]):  # those are words too, so they need a list around them
            found.setdefault(m[1], (m.start(), m.end(), {m[1]}))
    for pattern, codes in REGIONS:
        if m := re.search(rf"\b(?:{pattern})", text, re.I):
            found[pattern] = (m.start(), m.end(), set(codes.split()))
    return list(found.values())


def read(said):
    """{"states", "kinds", "not_states", "not_kinds", "only", "words"} from a buyer's reply, or {} if it doesn't say."""
    yes_s, no_s, yes_k, no_k, words, only, everywhere = set(), set(), set(), set(), [], False, False
    for line in re.split(r"(?<=[A-Za-z%)][.!?;])\s+|\n+", said.replace("\u2019", "'")):
        if not TOPIC.search(line) or line.strip().endswith("?"):
            continue
        used = False
        for part in re.split(r"\bbut\b|;|\bthough\b|\bhowever\b", line, flags=re.I):
            cut = NOT.search(part)
            edge = cut.start() if cut else len(part)
            if EVERYWHERE.search(part[:edge]):
                everywhere = used = True
            for start, _, codes in _places(part):
                if BASED.search(part[:start]):
                    continue  # where they are, not where they buy
                (yes_s if start < edge else no_s).update(codes)
                used = True
            for kind, pattern in KINDS.items():
                for m in pattern.finditer(part):
                    (yes_k if m.start() < edge else no_k).add(kind)
                    used = True
        if used:
            words.append(line.strip())
            only = only or bool(re.search(r"\b(?:only|exclusively|strictly)\b", line, re.I))
    if everywhere:
        yes_s = set()
    if not (yes_s or no_s or yes_k or no_k or everywhere):
        return {}
    return {"states": sorted(yes_s - no_s), "not_states": sorted(no_s), "kinds": sorted(yes_k - no_k), "not_kinds": sorted(no_k), "only": only, "words": " ".join(words)[:400]}


LISTED = {  # words that say more on a seller's list than in a buyer's sentence
    "machine_tools": r"\bmills?\b|\b(?:haas|mazak|okuma|doosan|bridgeport|mori seiki|hurco|fadal)\b", "fabrication": r"\b(?:amada|trumpf|bystronic|cincinnati)\b|plasma|iron ?worker|turret punch",
    "packaging": r"case (?:packer|sealer|erector)|shrink|stretch wrap|bagger|\bfillers?\b|checkweigher|capper", "food": r"\b(?:fryer|proofer|slicer|smokehouse|depositor|pasteurizer|homogenizer)s?\b",
    "electrical": r"motor control|\bmcc\b|\bups\b|substation|panelboard", "plastics": r"\b(?:arburg|engel|husky|milacron|krauss|nissei)\b|granulator"}


def kinds_listed(equipment):
    """The kinds of machinery on a seller's own list. It often holds more than the product suggests: every plant has electrical gear."""
    return {k for k in KINDS for line in (equipment or "").splitlines() if KINDS[k].search(line) or k in LISTED and re.search(LISTED[k], line, re.I)}


def judge(plant, wants):
    """(1 wanted, 0 nothing known, -1 not what they want; a sentence with their words)."""
    if not wants:
        return 0, ""
    kinds = plant["machinery"] - {"general", "whole_plant"}
    quote = f"In their words: \"{wants['words']}\""
    if plant["state"] in wants["not_states"] or kinds and kinds <= set(wants["not_kinds"]):
        return -1, f"They said they don't want this. {quote}"
    state_ok = not wants["states"] or plant["state"] in wants["states"]
    kind_ok = not wants["kinds"] or not kinds or bool(kinds & set(wants["kinds"]))
    if state_ok and kind_ok:
        return (1, f"This is what they asked for. {quote}") if wants["states"] or wants["kinds"] else (0, "")
    missing = " or ".join([*([plant["state"]] if not state_ok else []), *(["this kind of machinery"] if not kind_ok else [])])
    return (-1, f"They said they buy only other things, not {missing}. {quote}") if wants["only"] else (0, f"They didn't name {missing} among what they want most. {quote}")
