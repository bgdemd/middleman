"""Sort replies the way the leading outreach tools do, and count results by lane.

The rules only decide the clear cases. Anything with a price, a signature, a yes or a doubt goes to the person.
"""
import datetime as dt
import functools
import html
import re
import unicodedata
from email.utils import parseaddr

from .data import day

try:
    from email_reply_parser import EmailReplyParser
except ImportError:
    EmailReplyParser = None

try:
    from ftfy import fix_text  # turns "donâ€™t" back into "don't"
except ImportError:
    fix_text = html.unescape

APOSTROPHE = re.compile("(?<=[a-z])(?:[\u2018\u2019\u02bc\u00b4`\ufffd]|\u00e2(?:\u20ac\u2122|\u0080\u0099)|\\?)(?=(?:t|s|re|ll|ve|d|m)\\b(?!=))", re.I)


@functools.lru_cache(1024)
def tidy(text):
    """The same words with plain spaces and apostrophes, so every rule here sees them.

    Outlook and web mail put non-breaking spaces between words, and some programs add invisible characters or mangle apostrophes.
    Without this, "please<non-breaking space>don't write again" isn't read as a no.
    """
    text = APOSTROPHE.sub("'", fix_text(text).replace("\u00c2\u00a0", " "))
    return "".join(" " if unicodedata.category(c) == "Zs" else c for c in text if unicodedata.category(c) != "Cf")


OURS = re.compile(r"this is a business solicitation.*?(?:won't write again\.?|$)", re.I | re.S)
QUOTED = re.compile(r"^(on .{5,200}wrote:|(?:am|le|el|il|op) .{5,200}(?:schrieb|écrit|escribió|ha scritto|schreef)\b.*:|-+ ?original message ?-+|[*_ ]*from:[*_ ].+|_{10,}|>.*)$", re.I | re.M)
BOUNCE_FROM = re.compile(r"^(mailer-daemon|postmaster|microsoftexchange[0-9a-f]{8,})@", re.I)
DELAYED = re.compile(r"\b(delayed|will (?:retry|keep trying)|temporar|not yet been delivered|postponed|continue to (?:attempt|try)|attempts will continue)|(?:mailbox|inbox)[^.\n]{0,20}\bfull\b|over (?:its |their )?quota|quota exceeded|\b5\.2\.2\b", re.I)  # a full mailbox is still someone's
BLOCKED = re.compile(r"\b5\.7\.\d+\b|(?:message|e-?mail|mail) (?:was |has been |is )?(?:blocked|rejected)|spam|blacklist|block ?list|policy|reputation|not (?:accepted|allowed|authori[sz]ed)", re.I)
MISSING = re.compile(r"\b5\.1\.\d+\b|(?:address|user|mailbox|recipient|account|domain)[^.\n]{0,40}(?:not found|unknown|doesn't exist|does not exist|couldn't be found|invalid|disabled|unavailable)|no such (?:user|address|recipient)|(?:unknown|invalid) (?:user|address|recipient)", re.I)
# Company mail filters report bounces from addresses of their own. The wording is checked against the real bounces collected by flufl.bounce.
UNDELIVERED = re.compile(r"\b(?:e-?mail|message)\b(?:[^.?]|\.(?!\s+(?-i:[A-Z]))){0,90}\b(?:(?:could not|cannot|can't|couldn't) be delivered|was (?:not delivered|automatically rejected)|has been postponed)|could not deliver (?:your )?message|unable to deliver (?:your )?(?:e-?mail|message)|"
                         r"permanent fatal delivery|non-delivery report|delivery of e-?mail to this address|no such user here|following mail could not be delivered|mail cannot be delivered to the following", re.I)
AWAY = re.compile(r"happy (?:new year|holidays|thanksgiving)[^\n]{0,40}\bclosed (?:for|until|through|from)\b|out of (?:the )?office|automatic reply|auto-?reply|on (?:vacation|leave|pto)\b|away from (?:my|the) (?:desk|office)|(?:offices? (?:is|are|will be)|we are|we're|we will be) closed (?:for|until|through|from)\b[^\n]{0,80}(?:holiday|new year|christmas|re-?open|return)", re.I)
NO = re.compile(r"\bunsub\w+|\bun-subscribe|no need to (?:reach|follow|contact|write|e-?mail)|(?:\bf\w{0,3}|piss|bug|buzz) off\b|take a hike|leave our (?:\w+ ){0,2}alone|"
                r"(?:delete|remove) (?:all (?:of )?)?(?:my|our|this)\b[^.\n]{0,20}\b(?:data|info\w*|e-?mail|address)\b|remove\b[^.\n]{0,40}\b(?:mailings?|distribution)\b|\bremove from (?:your |the )?list|did not consent|\bblock me\b|\bdesist\b|lose my contact|"
                r"no interest here|(?:have|going|need) to pass\b(?! (?:this (?!time)|the\b|it\b|that\b|your\b|on (?!this)))|(?:we|i)(?: a|')(?:re|m) declining|^\W*spam\W*$|reported to the|not being contacted|^\W*(?:please )?cease\W*$|(?:not|n't) (?:bother (?:me|us)|reply again|ask again)|"
                r"no nos interesa|non merci|kein interesse|remove (?:me|us)\b|take (?:me|us) off|stop (?:emailing|contacting|sending)|do ?n[o']t (?:contact|e-?mail)(?: (?:me|us|our|this|any)\b|[^.\n]{0,40}\bagain\b|\W*(?:[.!\n]|$))|"
                r"(?:not|n't) (?:ever )?(?:reach out|get in touch|follow up)(?: again| (?:to|with) (?:me|us)\b|\W*(?:[.!\n]|$))|"
                r"(?:not|n't) (?:(?:be|at all|really|currently|presently|very|that|particularly|actually|even|at this time|looking to be) ){0,2}interested|no,? thank|no longer interested|(?:we|i)(?: wi|')ll pass\b(?! (?:this (?!time)|the\b|it\b|that\b|your\b|these\b|them\b|along\b|on to\b))|"
                r"\bopt(?:ing)?(?: (?:me|us))?[ -]?out\b|\bopt (?:me|us|our \w+) out|(?:quit|cease|refrain from) (?:e-?mail|contact|send|messag)\w*|(?:not|n't|never) (?:\w+ )?(?:send|want|wish)\b[^.\n]{0,30}\b(?:e-?mails?|messages?|contacted)\b(?! (?:to|until))|(?:^|[.!?\n]\s*)(?:please |just )?stop (?:these|the|all|your|this) (?:e-?mails?|messages?|nonsense)|"
                r"(?:stop|quit) (?:spamming|writing|e-?mailing|mailing|bothering|harassing)|\bnever (?:contact|e-?mail|write)\b|(?:not|n't) (?:hear from you|call or e-?mail|e-?mail or call)|(?:delete|remove|take) (?:me|us)\b[^.\n]{0,20}\b(?:list|database|mailings?)|^\W*(?:no interest|no thx|pass|get lost)\b\W*(?:\n|$)|\bnot int[a-z]{4,8}ed\b|"
                r"cease and desist|(?:take|get) (?:\w+ )?(?:our|my|this) (?:company|business|firm|name|e-?mail|address|office|team)\b[^.\n]{0,15} off\b|"
                r"(?:not|n't|never) (?:solicit|send (?:unsolicited|unwanted|junk))|\b(?:discontinue|end|halt) (?:these|this|all|your|any|sending|further)\b[^.\n]{0,20}(?:e-?mails?|messages?|contact|communications?|solicitations?)|\bunsu[bs]?[a-z]{0,2}cribe|"
                r"(?:rather|prefer) (?:you )?(?:not|didn't|don't) (?:to )?(?:hear|receive|get|be contacted)|"
                r"(?:^|[.!?\n]\s*)(?:pls|plz|please|kindly)? ?remove\W*(?:\n|$)|^\W*(?:nope|hard pass|go away|no gracias|not for us)\b(?!,? but)|cease and desist|(?:^|[.!?\n]\s*)(?:please )?stop(?: (?:this|it|now))?\W*(?:\n|$)|"
                r"(?:not|n't|never) (?:ever )?(?:e-?mail|contact|message|write(?: to)?) (?:me|us)|(?:not|n't|never) send (?:me |us )?(?:any ?(?:more|thing|further)|more|these|this|further)|"
                r"(?:remove|delete|take)\b[^.?\n]{0,40}\b(?:e-?mail|address|name|list)\b[^.?\n]{0,40}\b(?:list|database|system|records)\b|(?:remove|delete) (?:my|our) (?:e-?mail|address|name|info\w*|contact\w*)|"
                r"leave (?:me|us) alone|no (?:further|more) (?:e-?mails?|contact|messages?|communications?)\b|cease (?:all |any |further )*(?:communication|contact|e-?mail)\w*|(?:not|n't|never) (?:ever )?(?:e-?mail|write|contact|message)\b[^.\n]{0,20}\bagain|lose (?:my|this|our) (?:number|e-?mail|address)|(?:have|has|got) no interest|(?:we|i) (?:must |will |have to |respectfully )?decline\b|(?:this|your e-?mail) is spam|report(?:ed|ing) (?:this |you )?(?:as|for) spam", re.I)
# One of these as the whole message, or its first line, is an opt-out too. A bare "no" isn't: it may answer a question we asked.
ONLY = re.compile(r"\W*(?:please )?(?:stop|remove|unsubscribe|cancel|end|quit)(?: please| thanks| thank you)?\W*(?:\n|$)", re.I)


# A help desk or contact form answering by itself. Nobody has read our email yet, so it isn't an answer.
AUTO = re.compile(r"automat(?:ed|ic) (?:response|reply|message|e-?mail|acknowledg)|(?:do not|don't|please don't) reply to this|(?:not|un) ?monitored|"
                  r"(?<!in )(?:ticket|case|request)\b[^.\n]{0,40}\b(?:created|opened|received|logged|assigned)|"
                  r"(?<!\bI )received your (?:message|e-?mail|inquiry|enquiry|request|submission)[^?]{0,160}(?:within|shortly|as soon as possible|business (?:day|hour)|24|48)|"
                  r"(?<!I'll )(?<!I will )(?:respond|reply|get back|be in touch)[^.?\n]{0,30} within (?:\d+|one|two|three|a few|the next)[^.?\n]{0,20} ?(?:hour|day)", re.I)


# A spam filter asking the sender to prove they are a person. Our email waits until someone clicks, and only the person may.
CHALLENGE = re.compile(r"verify (?:that )?you(?:'re| are)\b[^.\n]{0,30}\b(?:human|person|real|sender)|(?:click|follow)[^.\n]{0,60}\bto (?:deliver|release|verify|have your (?:message|e-?mail) delivered)|sender verification|(?:human|sender) verification required", re.I)
LEFT = re.compile(r"\b(?:no longer|not) (?:with|at|employed|works?|working)\b|\bhas (?:left|retired)\b|\bis retired\b", re.I)


# "Not interested in an auction, but we'd sell directly" is an opening. "No thanks", "stop" and the like stay final whatever follows.
SOFT = re.compile(r"(?:not|n't) (?:(?:be|at all|really|currently|presently|very|that|particularly|actually|even|at this time|looking to be) ){0,2}interested|no longer interested|(?:have|has|got) no interest|(?:we|i) (?:must |will |have to |respectfully )?decline\b|(?:we|i)(?: wi|')ll pass\b", re.I)
THANKS = re.compile(r"\bno,? thank(?:s| you)?\b", re.I)
TURN = re.compile(r"\b(?:but(?!,? (?:thanks|thank you|good luck|best (?:of|wishes)|we appreciate|appreciate|i appreciate))|however|though|although|instead|unless|would sell|try (?:me|us|our)|check back|reach out in|not that we)\b|\?|[\w.+-]+@[\w-]+\.\w", re.I)


# They have something to sell or say yes. With one of these in it, a "don't" is about how, not whether.
OFFER = re.compile(r"\b(?:we|i) (?:do |still |also )?(?:have|got)\b(?! (?:no|nothing|sold)\b)[^.\n]{0,40}(?:machine|equipment|press|lathe|mill|laser|loom|extruder|mixer|oven|\blines?\b)|"
                   r"\b(?:\d{1,3}|two|three|four|five|six|couple of|a few)\s+(?:[\w-]+\s+){0,3}(?:machines?|press(?:es)?|lathes?|mills?|lasers?|looms?|extruders?|mixers?|ovens?|lines|welders?|grinders?|fillers?|labelers?)\b|"
                   r"\bhere(?:'s| is| are) (?:the|our|a) list\b|\bstill have (?:it|them|all|everything)\b|\bhappy to talk\b|\blove an introduction\b|\b(?:we|i) (?:do )?pay\b(?! (?:no|nothing)\b)|\b(?:is|are|still) (?:all )?(?:still )?(?:available|here)\b|\b(?:would|we'd|like to|to|will|might|may|could|can) sell\b|\bfor sale\b|\b(?:more|other|another) (?:offers?|buyers?|bids?)\b", re.I)
NONE = re.compile(r"\b(?:no|not|nothing|none|never)\b[^.\n]{0,30}\b(?:for sale|available|sell|left|here)\b|n't\b[^.\n]{0,30}\b(?:for sale|available|sell|left|here)\b", re.I)
SAYS_YES = re.compile(r"\byes\b|(?:^|[.!?\n]\s*)interested\b", re.I)
# These always close the company, whatever else the message says.
HARD = re.compile(r"\bunsub|\bremove (?:me|us)\b(?! from (?:the|this|your) (?:closing|warn))|take (?:me|us) off|(?:stop|quit) (?:e-?mailing|contacting|sending|writing|spamming)|\bopt (?:me|us) out|leave (?:me|us) alone|"
                  r"(?:not|n't|never)\b[^.\n]{0,15}\b(?:contact|e-?mail|write|message)\b(?:[^.\n]{0,25}\bagain|(?: to)? (?:me|us)\W*(?:[.!\n]|$))", re.I)


def offers(text):
    """Do they say something is there to sell? "Nothing is for sale" doesn't count."""
    return bool(OFFER.search(NONE.sub(" ", text)))


def mixed(text):
    """A yes or an offer in the same message as a "don't". Only a person can tell what they want."""
    rest = THANKS.sub(" ", SOFT.sub(" ", text))
    return bool(NO.search(rest)) and not HARD.search(text) and (offers(text) or bool(SAYS_YES.search(text)))


def _opening(text, sender=""):
    if sender:
        text = re.sub(re.escape(sender), " ", text, flags=re.I)  # their own address in a signature isn't a referral
    text = re.sub(r"(?im)^\W*(?:e-?mail:?\s*)?[\w.+-]+@[\w.-]+\W*$", " ", text)  # nor is one alone on a line, as in a signature
    text = re.sub(r"\b(?:why (?:do|are|would) you|how did you|do you have no)\b[^?\n]*\?", " ", text, flags=re.I)  # a complaint, not a question
    return bool(SOFT.search(text) and TURN.search(text) and not NO.search(SOFT.sub(" ", text)))


def mild(text):
    """A no to this one thing, such as "not interested in selling the forklifts", with no request to stop writing."""
    text = own_words(text)
    return bool(NO.search(text)) and not NO.search(THANKS.sub(" ", SOFT.sub(" ", text))) and not ONLY.match(text)


# Something no automatic reply says. "I was out of the office last week. Yes, we have three presses to sell" is an answer.
REAL = re.compile(r"\byes\b|\b(?:to|will|might|may|could|can) sell\b|\bfor sale\b|finder'?s fee", re.I)


# Legal and mailing-list footers. "Do not contact us" in one of these is the lawyer's text, not an answer to us.
FOOTER = re.compile(r"^[^\n]*(?:intended (?:recipient|only for|solely for)|confidentiality (?:notice|note)|(?:e-?mail|message|communication|transmission)[^.\n]{0,80}(?:confidential|privileged)|"
                    r"^\W*(?:to|click here to|if you (?:wish|want|would like) to) unsubscribe|unsubscribe from (?:our|this|these)\b|[^\n]*\breply stop to\b|unsubscribe\W{0,3}\||\|\W{0,3}unsubscribe\b|information in this [^.\n]{0,40}privileged|(?:received|reached you)[^.\n]{0,40} in error|if you no longer (?:wish|want) to receive|^\W*to opt out of|manage (?:your )?(?:email )?preferences|view (?:this (?:email )?)?in (?:your )?browser)", re.I | re.M)


# "CAUTION: this email came from outside the organization", added by the receiving company above the message.
BANNER = re.compile(r"\A\W*(?:caution|external|warning|attention|notice)\b[^\n]*\b(?:outside|external|originated|unknown sender|links?|attachments?)\b[^\n]*\n+", re.I)
MARK = re.compile(r"^\s*(?:>.*|on .{5,200}wrote:)\s*$", re.I | re.M)


def _below(body):
    """The words of someone who wrote under or between the quoted lines."""
    text = MARK.sub("", re.sub(r"(?im)^(on [^\n]{5,150})\n(wrote:)", r"\1 \2", body))
    return re.sub(r"\n{3,}", "\n\n", OURS.sub("", text)).strip()


def own_words(body):
    """The reply without the quoted email under it, so our own opt-out line is never read as theirs."""
    body = tidy(body)
    body = re.sub(r"\S{200,}", " ", body)  # pasted data, never words
    if len(body) > 12000:
        body = body[:9000] + "\n" + body[-3000:]
    # A line drawn across their own words isn't the end of them. Outlook draws one too, but right above "From:".
    body = re.sub(r"(?m)^[ \t]*[_=~*-]{3,}[ \t]*\n(?!\s*[*_ ]*(?:from|sent|to|subject|date)[*_ ]*:)(?=\s*\S)", "\n", body.replace("\r\n", "\n"))
    body = re.sub(r"(?m)^([ \t]*)-{1,3}(?=\w)", r"\1- ", body)  # the parser takes "-2015 Haas mill" for a signature and drops the whole list
    whole = body = BANNER.sub("", body)
    if EmailReplyParser:
        body = EmailReplyParser.parse_reply(body)
    body = OURS.sub("", body)
    hit = QUOTED.search(body)
    body = (body[:hit.start()] if hit else body).strip()
    if not body and (re.search(r"^>", whole, re.M) or "business solicitation" not in whole.lower()):
        body = _below(whole)
    foot = FOOTER.search(body)
    return body[:foot.start()].strip() or body if foot else body


def bounce_kind(text):
    """"blocked" when the address works but refused this email, else "dead". The answer to the first is a web form, to the second another address."""
    text = text.replace("\u2019", "'")
    return "blocked" if BLOCKED.search(text) and not MISSING.search(text) else "dead"


def sort_reply(sender, subject, body):
    """bounced, delayed, away, auto, no, or person (the person or Claude has to read it)."""
    subject, body = tidy(subject), tidy(body)
    if BOUNCE_FROM.search(parseaddr(sender)[1] or sender.strip()) or re.match(r"(?:undeliverable|undelivered mail|returned mail|mail delivery (?:failed|failure)|delivery (?:has )?failed|failure notice|delivery status notification)\b", subject.strip(), re.I):
        return "delayed" if DELAYED.search(subject + " " + body) else "bounced"
    if not re.match(r"(?:re|aw|fwd?)\s*:", subject.strip(), re.I) and UNDELIVERED.search(body[:600]):  # a person's answer keeps our subject, with Re:
        return "delayed" if DELAYED.search(subject + " " + body) else "bounced"
    text = own_words(body)
    # A long or questioning "no" may still hold an opening or a referral, but an opt-out always counts.
    if NO.search(text) or ONLY.match(text):
        if ONLY.match(text) or HARD.search(text):
            return "no"
        return "person" if offers(text) or mixed(text) or _opening(text, parseaddr(sender)[1]) else "no"
    if not text and ONLY.match(re.sub(r"^(?:re|fwd?):\s*", "", subject.strip(), flags=re.I)):
        return "no"
    if (REAL.search(text) or offers(text)) and not AWAY.search(subject):
        return "person"
    if AWAY.search(subject) or AWAY.search(text[:300]):
        return "away"
    if CHALLENGE.search(text) or (AUTO.search(text) and "?" not in text):
        return "auto"
    return "person"


MONTHS = {m: n for n, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
BACK = re.compile(r"(?:return(?:ing)?|re-?open(?:ing)?|back|until|through|resume)\b[^.\n]{0,40}?(?:(\d{1,2})/(\d{1,2})(?:/\d{2,4})?|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2}))", re.I)


def back_on(text, today):
    """The day an out-of-office reply says they return, if it names one in the next 120 days."""
    m = BACK.search(own_words(text))
    if not m:
        return None
    month, day = (int(m[1]), int(m[2])) if m[1] else (MONTHS[m[3].lower()], int(m[4]))
    for year in (today.year, today.year + 1):
        try:
            d = dt.date(year, month, day)
        except ValueError:
            return None
        if today <= d <= today + dt.timedelta(days=120):
            return d
    return None


LATER = re.compile(
    r"(?:check|circle|reach|get|come|write|try|touch|contact|email|follow|talk|connect|revisit|decid\w*|decision|know more|ready|sell\w*|buy\w*|available|wait|maybe|perhaps|possibly)\b[^.\n?]{0,60}?"
    r"\b(?:(?P<after>after|in|until|till|around|by|early|late|mid|before|next|this)[ -]+(?:the )?(?:end of |first of |beginning of |middle of |early |late |mid-?)?(?:the )?)"
    r"(?:(?P<month>january|february|march|april|may|june|july|august|september|october|november|december)\b(?: (?P<day>\d{1,2})\b(?!\d))?"
    r"|(?P<n>\d{1,2}|a|an|one|two|three|four|five|six|few|couple of|a few|a couple of) (?P<unit>day|week|month)s?\b"
    r"|(?P<next>week|month|quarter|year)\b|q(?P<q>[1-4])\b)", re.I)
COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "few": 3, "a few": 3, "couple of": 2, "a couple of": 2}


SEASONS = {"spring": "April", "summer": "July", "fall": "October", "autumn": "October"}


def later_on(text, today):
    """The day to write again when someone says "not yet, try us in March". None unless they name a time within a year."""
    words = re.sub(r"(?<=[ -])(?:the )?(spring|summer|fall|autumn)\b", lambda s: SEASONS[s[1].lower()], own_words(text), flags=re.I)
    m = LATER.search(words)
    if not m:
        return None
    first = lambda month: dt.date(today.year + (month <= today.month), month, 1)
    if m["month"]:
        month = "january february march april may june july august september october november december".split().index(m["month"].lower()) + 1
        try:
            d = first(month).replace(day=int(m["day"] or 1))
        except ValueError:
            return None
        if month == today.month:  # "later in March", said in March
            this = d.replace(year=today.year)
            d = this if m["day"] and this > today else today + dt.timedelta(days=14)
    elif m["n"]:
        n = COUNT.get(m["n"].lower()) or int(m["n"])
        d = today + dt.timedelta(days=n * {"day": 1, "week": 7, "month": 30}[m["unit"].lower()])
    elif m["q"]:
        d = first(int(m["q"]) * 3 - 2)
    else:
        if m["after"].lower() not in ("next", "after"):
            return None
        d = {"week": today + dt.timedelta(days=7), "month": first(today.month % 12 + 1),
             "quarter": first(((today.month - 1) // 3 + 1) % 4 * 3 + 1), "year": dt.date(today.year + 1, 1, 4)}[m["next"].lower()]
        if m["next"].lower() == "quarter" and (d - today).days < 14:
            d = today + dt.timedelta(days=30)  # "next quarter", said on its last day, doesn't mean tomorrow
    while d.weekday() > 4:
        d += dt.timedelta(days=1)
    return d if today < d <= today + dt.timedelta(days=366) else None


def results(state):
    """Emails sent, answered, agreed and bounced for each lane."""
    out = {}
    for s in state.values():
        item = s.get("item") or {}
        if not s.get("sent_on") or not item.get("to"):
            continue
        r = out.setdefault(item.get("lane", "Equipment"), {"sent": 0, "replied": 0, "agreed": 0, "bounced": 0})
        r["sent"] += 1
        r["replied"] += s["status"] in ("replied", "agreed", "won", "opted_out")
        r["agreed"] += s["status"] in ("agreed", "won")
        r["bounced"] += s["status"] == "bounced"
    return out


ANSWERS = 10  # fewer than this say nothing about how long people take


def answer_times(state):
    """Days between the first email and the answer, a "no" included, shortest first."""
    out = []
    for s in state.values():
        sent = day(s.get("sent_on"))
        came = day(s.get("replied_on") or (s.get("moved_on") if s.get("status") == "opted_out" else ""))
        if sent and came and came >= sent and not (s.get("item") or {}).get("kind", "").startswith("introduction"):
            out.append((came - sent).days)
    return sorted(out)


def patience(state, follow_up=7):
    """One line on how long answers take, and whether the follow-up goes out too early or too late."""
    days = answer_times(state)
    if len(days) < ANSWERS:
        return ""
    half, most = days[(len(days) - 1) // 2], days[(len(days) * 9 + 9) // 10 - 1]
    late = sum(d > follow_up for d in days)
    line = f"Half of the {len(days)} answers came within {half} days and 9 in 10 within {most}"
    if most <= follow_up - 3:
        return line + f". The follow-up goes out after {follow_up} days, so it could go sooner"
    return line + (f". {late} came after the follow-up, on day {follow_up}" if late else "")


def first_email(key, item):
    """Which kind of first email this was, or "" for everything that continues a conversation."""
    kind = item.get("kind", "")
    if kind not in ("plant_email", "buyer_terms", "lane_email") or key.startswith(("names-", "ref-")) or not item.get("to"):
        return ""
    if kind == "buyer_terms":
        return "Buyers without a published fee" if item.get("subject", "").startswith("Do you pay") else "Buyers with a published fee"
    return "Closing plants" if kind == "plant_email" else item.get("lane", "Other")


def steps(state):
    """{kind of first email: counts}: how many were answered, before and after the one follow-up. Bounces never arrived, so they are apart."""
    out = {}
    for key, s in state.items():
        kind, sent = first_email(key, s.get("item") or {}), day(s.get("sent_on"))
        if not kind or not sent:
            continue
        r = out.setdefault(kind, {"sent": 0, "bounced": 0, "first": 0, "followed up": 0, "after": 0})
        if s["status"] == "bounced":
            r["bounced"] += 1
            continue
        r["sent"] += 1
        again = day((state.get("followup-" + key) or {}).get("sent_on"))
        r["followed up"] += bool(again)
        if s["status"] in ("replied", "agreed", "won", "opted_out"):
            came = day(s.get("replied_on") or (s.get("moved_on") if s["status"] == "opted_out" else ""))
            r["after" if again and came and came >= again else "first"] += 1
    return out


def steps_text(state):
    lines = []
    for kind, r in sorted(steps(state).items(), key=lambda x: -x[1]["sent"]):
        rate = lambda n, of: f"{n} of {of}" + (f" ({n * 100 // of}%)" if of >= ENOUGH else "")
        line = f"  {kind}: {rate(r['first'] + r['after'], r['sent'])} answered"
        if r["followed up"]:
            line += f", {r['after']} of them after the follow-up ({r['followed up']} sent)"
        lines.append(line + (f", {r['bounced']} bounced" if r["bounced"] else ""))
    return "\n".join(lines)


ENOUGH = 40  # fewer emails than this say nothing about whether a kind of deal works


REPLY_TIME = 7  # days an email gets before its silence counts


def paused(state, today, restarts=None):
    """{lane: why} for kinds of deal whose new emails stop by themselves. The big outreach tools pause a failing campaign too.

    `restarts` gives the day each lane was fixed. Emails sent before that day no longer count against it.
    """
    out, restarts = {}, restarts or {}
    lanes = {}
    for s in state.values():
        item = s.get("item") or {}
        lane, sent = item.get("lane", "Equipment"), day(s.get("sent_on"))
        since = day(restarts.get(lane))
        if sent and item.get("to") and not (item.get("kind") or "").startswith("introduction") and not (since and sent < since):
            lanes.setdefault(lane, []).append((item.get("kind"), s["status"], sent))
    for lane, rows in lanes.items():
        first = [r for r in rows if r[0] != "follow_up"]
        dead = sum(status == "bounced" for _, status, _ in first)
        old = [r for r in first if (today - r[2]).days >= REPLY_TIME]
        if dead >= 3 and dead * 10 >= len(first):
            out[lane] = f"{dead} of {len(first)} addresses were dead. Check the rest before sending more"
        elif len(old) >= ENOUGH and not any(status in ("replied", "agreed", "won", "opted_out") for _, status, _ in rows):
            out[lane] = f"nobody answered {len(old)} emails. Rewrite the email first"
    return out


def report(state, today, restarts=None):
    """The last 7 days, what waits on the person, and what the numbers say to change. Empty if nothing was ever sent."""
    everything = results(state)
    if not everything:
        return ""
    since = str(today - dt.timedelta(days=6))
    week = results({k: s for k, s in state.items() if (s.get("sent_on") or "") >= since})
    total = lambda rows, key: sum(r[key] for r in rows.values())
    line = lambda rows: ", ".join(f"{total(rows, k)} {k}" for k in ("sent", "replied", "agreed", "bounced"))
    out = [f"Sent in the last 7 days: {line(week) if week else 'nothing'}", f"All time: {line(everything)}"]
    for lane, r in sorted(everything.items(), key=lambda x: (-x[1]["agreed"], -x[1]["replied"], x[0])):
        out.append(f"  {lane}: {r['sent']} sent, {r['replied']} replied, {r['agreed']} agreed")
    if first := steps_text(state):
        out += ["First emails:", first]
    if speed := patience(state):
        out.append(speed)
    waiting = [s["item"]["title"] for s in state.values() if s["status"] in ("replied", "check") and not s.get("answered_on") and s.get("item")]
    if waiting:
        out.append("Waiting on you: " + "; ".join(sorted(waiting)))
    stopped = paused(state, today, restarts)
    out += [f"Paused by itself: {lane}, because {why}" for lane, why in sorted(stopped.items())]
    for lane, r in sorted(everything.items()):
        if lane not in stopped and r["sent"] >= ENOUGH and not r["replied"]:
            out.append(f"Change: {lane} got no replies from {r['sent']} emails. Rewrite the email or pause it.")
    if total(everything, "sent") < ENOUGH:
        out.append(f"Too early to judge: fewer than {ENOUGH} emails sent in total.")
    return "\n".join(out)
