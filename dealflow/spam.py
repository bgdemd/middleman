"""Score queued emails with Apache SpamAssassin's content rules, on this machine only.

Sender reputation, SPF and DKIM are Gmail's side and can't be judged here, so only the wording is tested.
"""
import email.message
import email.utils
import re
import shutil
import subprocess

LIMIT = 2.0  # SpamAssassin calls 5.0 spam; wording alone should stay far below


def message(item):
    """A normal plain-text message with made-up sender details. The real name and address are never used."""
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"] = "Pat Example <pat@example.com>", item["to"], item["subject"]
    m["Date"], m["Message-ID"] = email.utils.formatdate(localtime=True), "<check@mail.example.com>"
    m.set_content(item["body"].replace("{{NAME}}", "Pat Example").replace("{{ADDRESS}}", "PO Box 12, Springfield, MA 01101"))
    return m.as_bytes()


def parse(report):
    """(score, rules that added points) from `spamassassin -t` output."""
    score = re.search(r"^X-Spam-Status:.*?score=(-?[\d.]+)", report, re.M)
    if not score:
        raise ValueError("SpamAssassin gave no score")
    rules = re.findall(r"^\s*(-?\d+\.\d+) ([A-Z][A-Z0-9_]+)", report, re.M)
    return float(score[1]), [name for points, name in rules if float(points) > 0]


def check(items):
    """Yield (id, score, rules). Identical wording is tested once per kind of email and link."""
    exe = shutil.which("spamassassin")
    if not exe:
        raise FileNotFoundError("spamassassin is not installed (apt-get install spamassassin)")
    for i in items:
        r = subprocess.run([exe, "--local", "-t"], input=message(i), capture_output=True, timeout=120)
        yield (i["id"], *parse(r.stdout.decode("utf-8", "replace")))
