"""Sort replies the way the leading outreach tools do, and count results by lane.

The rules only decide the clear cases. Anything with a price, a signature, a yes or a doubt goes to the person.
"""
import datetime as dt
import functools
import html
import re
import unicodedata
from email.utils import parseaddr

try:
    from email_reply_parser import EmailReplyParser
except ImportError:
    EmailReplyParser = None

try:
    from dateparser.search import search_dates  # reads "Monday", "5 January", "the 8th of January", "next week"
except ImportError:
    search_dates = None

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


try:
    from spellchecker import SpellChecker  # its list of real English words, loaded when the first reply is read
except ImportError:
    SpellChecker = None

NO_WORDS = ("not never don't won't can't doesn't we'll i'll no nope thanks thank pass please take remove delete stop quit leave alone lose refrain discontinue unsubscribe opt out "
            "contact contacting email emails emailing emailed write writing send sending message messages reach call again further ever anymore more "
            "interest interested solicit unsolicited spam from list off our name number address this these have hear got cease desist company communication currently really away hard").split()


@functools.lru_cache(1)
def _real_words():
    return SpellChecker(language="en", distance=1)


def _slips(word):
    """The word with one letter swapped, dropped or doubled."""
    for i in range(1, len(word)):
        yield word[:i - 1] + word[i] + word[i - 1] + word[i + 1:]
    for i in range(len(word)):
        yield word[:i] + word[i + 1:]
        yield word[:i] + word[i] + word[i:]


SLIPS = {}
for _w in NO_WORDS:
    for _s in _slips(_w):
        if len(_s) > 2:
            SLIPS.setdefault(_s, _w)


def mend(text):
    """The same text with mistyped words of a no put right: "do nto cotnact us" is a no. Real words, names and codes stay as they are."""
    if SpellChecker is None:
        return text

    def word(m):
        w = m[0].lower()
        if w not in SLIPS or w in NO_WORDS or m[0].isupper() and len(w) < 5 or w in _real_words():
            return m[0]
        if m[0].istitle() and re.search(r"[\w,]\s+$", text[:m.start()]):
            return m[0]  # a capital inside a sentence is a name
        return SLIPS[w]
    return re.sub(r"(?<![\w@./-])[A-Za-z][A-Za-z']+[A-Za-z](?![\w@/]|\.\w)", word, text)


OURS = re.compile(r"this is a business solicitation.*?(?:won't write again\.?|$)", re.I | re.S)
QUOTED = re.compile(r"^(on .{5,200}wrote:|(?:am|le|el|il|op) .{5,200}(?:schrieb|écrit|escribió|ha scritto|schreef)\b.*:|-+ ?original message ?-+|[*_ ]*from:[*_ ].+|_{10,}|>.*)$", re.I | re.M)
BOUNCE_FROM = re.compile(r"^(mailer-daemon|postmaster|microsoftexchange[0-9a-f]{8,})@", re.I)
DELAYED = re.compile(r"\b(delayed|will (?:retry|keep trying)|temporar|not yet been delivered|postponed|continue to (?:attempt|try)|attempts will continue)", re.I)
# Company mail filters report bounces from addresses of their own. The wording is checked against the real bounces collected by flufl.bounce.
UNDELIVERED = re.compile(r"\b(?:e-?mail|message)\b(?:[^.?]|\.(?!\s+(?-i:[A-Z]))){0,90}\b(?:(?:could not|cannot|can't|couldn't) be delivered|was (?:not delivered|automatically rejected)|has been postponed)|could not deliver (?:your )?message|unable to deliver (?:your )?(?:e-?mail|message)|"
                         r"permanent fatal delivery|non-delivery report|delivery of e-?mail to this address|no such user here|following mail could not be delivered|mail cannot be delivered to the following", re.I)
AWAY = re.compile(r"out of (?:the )?office|automatic reply|auto-?reply|on (?:vacation|leave|pto)\b|away from (?:my|the) (?:desk|office)|(?:offices? (?:is|are|will be)|we are|we're|we will be) closed (?:for|until|through|from)\b[^\n]{0,80}(?:holiday|new year|christmas|re-?open|return)", re.I)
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
    text = mend(own_words(text))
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


# The same request in Spanish, French, German and Portuguese, without accents. HARD always counts. SOFT counts in a short answer only.
ABROAD_HARD = re.compile(
    r"\b(?:no|ya no|nunca)\b[^.,\n?]{0,25}\b(?:contact(?:e|en|es|ar|arnos|arme)|escrib(?:a|an|as|ir|irnos|irme)|envi(?:e|en|es|ar|arnos|arme)|mand(?:e|en|es|ar|arnos|arme))\b|"
    r"\b(?:quit|elimin|remuev|borr|sa(?:qu|c)|retir)(?:e|en|a|ar|ue|uen)?(?:me|nos)\b|\b(?:quite|quiten|elimine|eliminen|borre|borren)\b[^.\n]{0,20}\b(?:mi (?:correo|e-?mail|direccion|nombre)|nuestr[oa]|correo|direccion|lista)\b|"
    r"\b(?:deje|dejen|deja) de (?:enviar|mandar|escribir|contactar)\w*|cancelar (?:la |mi )?suscripcion|(?:dar|de|den)(?:me|nos)? de baja|^\W*baja(?: por favor)?\W*$|"
    r"\bne (?:nous |me |m')?(?:contactez|ecrivez|envoyez)\b[^.\n]{0,15}\b(?:plus|pas)\b|\b(?:retirer|supprimer|enlever)\b[^.\n]{0,40}\bliste\b|\b(?:me|nous) desabonner\b|^\W*(?:se )?(?:desabonner|desinscrire)\W*$|"
    r"\b(?:kontaktieren|schreiben) sie (?:uns|mich|mir)\b[^.\n]{0,10}\bnicht\b|\bkeine (?:weiteren |werbe-?)?(?:e-?)?mails?\b|^\W*abmelden\W*$|\baus (?:ihrer|der|eurer) (?:mailing)?liste\b|\bvon (?:ihrer|der|eurer) (?:mailing)?liste (?:streichen|nehmen|entfernen|loschen)\b|"
    r"\b(?:(?:retire|tire)-(?:me|nos)|(?:remova|exclua)[- ]?(?:me|nos|meu|nosso))\b|\bnao\b[^.\n?]{0,20}\b(?:envie|enviem|mande|mandem|contate|contatem|entre em contato|escreva)\b|^\W*descadastrar\W*$", re.I)
ABROAD_SOFT = re.compile(
    r"\bno,? (?:muchas )?gracias\b|\bno (?:me|nos) interesa|\bno (?:estoy|estamos) interesad|\bno tenemos interes|\bnon,? merci|\bpas interesse|\bpas d'interet|\bnein,? danke|\bkein(?:en|erlei)? (?:interesse|bedarf)|\bnicht interessiert|"
    r"\bnao,? (?:muito )?obrigad|\bnao (?:temos|tenho|ha) interesse|\bno,? grazie", re.I)


def foreign_no(text):
    """A no in another language. Only the accents are dropped, so "contacte más" and "contacte mas" read the same."""
    flat = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return bool(ABROAD_HARD.search(flat) or len(flat) < 200 and "?" not in flat and ABROAD_SOFT.search(flat))


def sort_reply(sender, subject, body):
    """bounced, delayed, away, auto, no, or person (the person or Claude has to read it)."""
    subject, body = tidy(subject), tidy(body)
    if BOUNCE_FROM.search(parseaddr(sender)[1] or sender.strip()) or re.match(r"(?:undeliverable|undelivered mail|returned mail|mail delivery (?:failed|failure)|delivery (?:has )?failed|failure notice|delivery status notification)\b", subject.strip(), re.I):
        return "delayed" if DELAYED.search(subject + " " + body) else "bounced"
    if not re.match(r"(?:re|aw|fwd?)\s*:", subject.strip(), re.I) and UNDELIVERED.search(body[:600]):  # a person's answer keeps our subject, with Re:
        return "delayed" if DELAYED.search(subject + " " + body) else "bounced"
    text = own_words(body)
    if foreign_no(text):
        return "no"
    text = mend(text)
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


PHRASE = re.compile(r"\b(?:return(?:ing)?|back|until|till|through|resume)\b([^.\n]{3,60})", re.I)
DAYLIKE = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\d{4}-\d\d-\d\d|\btomorrow\b|\bnext week\b", re.I)


def back_on(text, today):
    """The day an out-of-office reply says they return, if it names one in the next 120 days."""
    words, days = own_words(text), []
    m = BACK.search(words)
    if m:
        month, day = (int(m[1]), int(m[2])) if m[1] else (MONTHS[m[3].lower()], int(m[4]))
        for year in (today.year, today.year + 1):
            try:
                days.append(dt.date(year, month, day))
            except ValueError:
                pass
    elif search_dates:
        now = dt.datetime.combine(today, dt.time())
        for phrase in PHRASE.findall(words):
            if DAYLIKE.search(phrase):
                days += [d.date() for _, d in search_dates(phrase, languages=["en"], settings={"RELATIVE_BASE": now, "PREFER_DATES_FROM": "future"}) or []][:1]
    return next((d for d in days if today <= d <= today + dt.timedelta(days=120)), None)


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


ENOUGH = 40  # fewer emails than this say nothing about whether a kind of deal works


def report(state, today):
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
    waiting = [s["item"]["title"] for s in state.values() if s["status"] in ("replied", "check") and not s.get("answered_on") and s.get("item")]
    if waiting:
        out.append("Waiting on you: " + "; ".join(sorted(waiting)))
    for lane, r in sorted(everything.items()):
        if r["bounced"] >= 3 and r["bounced"] * 10 >= r["sent"]:
            out.append(f"Change: {lane} has too many dead addresses. Check them again before sending more.")
        elif r["sent"] >= ENOUGH and not r["replied"]:
            out.append(f"Change: {lane} got no replies from {r['sent']} emails. Rewrite the email or pause it.")
    if total(everything, "sent") < ENOUGH:
        out.append(f"Too early to judge: fewer than {ENOUGH} emails sent in total.")
    return "\n".join(out)
