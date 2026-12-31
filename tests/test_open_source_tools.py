"""Tests for the pieces built on outside open source tools and data."""
import datetime as dt

import pytest

TODAY = dt.date(2026, 12, 30)


@pytest.mark.parametrize("text, day", [
    ("I am out of the office until 5 January.", dt.date(2027, 1, 5)),
    ("I will be back Monday.", dt.date(2027, 1, 4)),
    ("Out of office through the 8th of January", dt.date(2027, 1, 8)),
    ("I'll be away until 2027-01-06", dt.date(2027, 1, 6)),
    ("I'll return on Monday, January 11th.", dt.date(2027, 1, 11)),
    ("Please call back 800-555-1212 in 2 days", None),
    ("I will be back in the spring.", None),
    ("I will be back in September.", None),
])
def test_away_dates_in_other_wordings(text, day):
    pytest.importorskip("dateparser")
    from dealflow.replies import back_on
    assert back_on(text, TODAY) == day


HEAD = "hash_id,first_inserted_date,notice_date,effective_date,postal_code,company,location,jobs,is_closure,is_superseded\n"


def test_notices_keep_new_factories_and_put_them_first():
    from dealflow.notices import new
    text = HEAD + "\n".join([
        "1,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Acme Holdings,Marion,300,,False",
        "2,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Best Plastics Inc,Akron,80,True,False",
        "3,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,CA,Seaside Hotel,Napa,90,True,False",
        "4,2026-11-01 10:00:00+00:00,2026-10-20,2027-01-20,CA,Older Foods,Napa,90,True,False",
        "5,2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,Replaced Foods,Lima,90,True,True",
        "6,2026-12-29 10:00:00+00:00,2019-12-20,2020-02-20,OH,Long Gone Foods,Lima,90,True,False",
        "7,2026-12-29 10:00:00+00:00,,,PA,No Date Steel,Erie,,,False",
        "8,2026-12-29 10:00:00+00:00,2026-12-20,,OH,Tiny Foods,Lima,5,True,False"])
    rows, skipped, newest = new(text, dt.date(2026, 12, 23), TODAY, 40)
    assert [r["company"] for r in rows] == ["Best Plastics Inc", "No Date Steel", "Acme Holdings"]
    assert skipped == 1 and newest == dt.date(2026, 12, 29)


def test_notices_say_so_when_the_file_changes():
    from dealflow.notices import new
    with pytest.raises(ValueError):
        new("a,b\n1,2\n", TODAY, TODAY)
    with pytest.raises(ValueError):
        new(HEAD, TODAY, TODAY)


def test_a_notice_is_also_known_by_its_trade_name():
    from dealflow.names import known
    from dealflow.notices import also_called
    assert any(known(n, ["Randall Foods"]) for n in also_called("Jobbers Meat Packing Co., (Randall Foods) LLC"))
    assert "StaCyc, LLC" in also_called("LiveWire EV, LLC / StaCyc, LLC")


@pytest.mark.parametrize("text", [
    "Please opt me out.", "Opt out", "OPT-OUT", "please remove my email from your list", "Remove", "STOP", "Stop.\nSam", "Please don't send me any more emails",
    "Lose my number", "Take my name off this list", "never contact us again", "cease and desist", "This is spam", "We have no interest", "No thanks",
    "delete my address", "Please quit emailing", "kindly refrain from contacting us", "Do not ever contact me", "Unsubscribe"])
def test_every_way_of_saying_stop_is_an_opt_out(text):
    from dealflow.replies import sort_reply
    assert sort_reply("sam@plant.com", "Re: machinery", text) == "no"


@pytest.mark.parametrize("text", [
    "No.", "No problem, call it 40 machines. What do you pay?", "We will remove the presses in March. Do you want the list?", "Stop by the plant any time", "Not sure yet, send details",
    "The list has our address and the machines on it.", "Please send this to our plant manager", "No, the lathe is sold but the mills are available"])
def test_an_open_reply_is_not_taken_for_an_opt_out(text):
    from dealflow.replies import sort_reply
    assert sort_reply("sam@plant.com", "Re: machinery", text) == "person"


def test_scans_and_photos_of_equipment_lists(tmp_path):
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("tesseract is not installed")
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    from PIL import Image, ImageDraw, ImageFont
    from dealflow import attachments as at
    page = Image.new("RGB", (1700, 700), "white")
    for i, line in enumerate(["Equipment list", "1. 2014 Haas VF-2 mill", "2. Amada press brake 100 ton", "Thank you"]):
        ImageDraw.Draw(page).text((80, 60 + i * 120), line, fill="black", font=ImageFont.load_default(size=60))
    want = ["2014 Haas VF-2 mill", "Amada press brake 100 ton"]
    for name in ("photo.png", "photo.jpg", "scan.pdf"):
        page.save(tmp_path / name)
        text = at.to_text(tmp_path / name)
        assert at.rows(text) == want and at.is_picture(tmp_path / name, text), name
    turned, exif = page.transpose(Image.Transpose.ROTATE_90), Image.Exif()
    exif[0x0112] = 6  # how a phone marks a photo taken sideways
    turned.save(tmp_path / "sideways.jpg", exif=exif)
    assert at.rows(at.to_text(tmp_path / "sideways.jpg")) == want
    heif = pytest.importorskip("pillow_heif")
    heif.from_pillow(page).save(tmp_path / "iphone.heic")
    assert at.rows(at.to_text(tmp_path / "iphone.heic")) == want
    (tmp_path / "fake.heic").write_bytes(b"not a photo at all")
    with pytest.raises(ValueError):
        at.to_text(tmp_path / "fake.heic")


def test_reading_a_reply_never_crashes_and_an_opt_out_always_counts():
    """Hypothesis (MPL-2.0) makes up thousands of odd replies. A crash here would stop the inbox run."""
    hypothesis = pytest.importorskip("hypothesis")
    from hypothesis import strategies as st
    from dealflow.answers import draft_answer
    from dealflow.replies import back_on, sort_reply
    words = st.sampled_from(["On", "Mon", "wrote:", ">", "\n", "\r\n", "until", "back", "return", "31", "February", "2/30", "13/45", "next week", "$5", "%", "?", "ticket #1", "\u2019", "\x00", "--", "____________", "From: x"])
    text = st.one_of(st.text(max_size=200), st.lists(st.one_of(words, st.text(max_size=8)), max_size=25).map(" ".join))

    @hypothesis.settings(max_examples=150, deadline=None, database=None)
    @hypothesis.given(text, st.text(max_size=40))
    def check(body, subject):
        assert sort_reply("sam@plant.com", subject, body) in ("bounced", "delayed", "away", "auto", "no", "person")
        day = back_on(body, TODAY)
        assert day is None or TODAY <= day <= TODAY + dt.timedelta(days=120)
        draft_answer(body, {"kind": "plant_email", "to": "sam@plant.com", "company": "Plant Co", "title": "Plant Co"})
        assert sort_reply("sam@plant.com", subject, "Please unsubscribe us.\n\n" + body) == "no"
    check()


def test_paperwork_as_pdf_says_exactly_what_the_text_says(tmp_path):
    pytest.importorskip("reportlab")
    pdfplumber = pytest.importorskip("pdfplumber")
    from dealflow import paperwork, pdf
    squash = lambda s: "".join(s.split()).replace("(DRAFT", "DRAFT").replace("signing)", "signing")
    for text in (paperwork.invoice("001", "Pat <Example> & Co", "Buyer Inc", "Plant X", 11000, "5% of $100,000, 4% of $150,000", TODAY), paperwork.agreement("Pat Example", "Buyer Inc", "5% of the price it pays the owner")):
        pdf.save(text, tmp_path / "x.pdf")
        with pdfplumber.open(tmp_path / "x.pdf") as f:
            assert squash("".join(p.extract_text() for p in f.pages)) == squash(text)
    with pytest.raises(ValueError):
        pdf.save("INVOICE 1\nTo: \u4e2d", tmp_path / "y.pdf")


def test_medical_notices_are_a_list_of_their_own():
    from dealflow.notices import new
    row = "{},2026-12-29 10:00:00+00:00,2026-12-20,2027-02-20,OH,{},Akron,30,True,False"
    names = ["Mercy Hospital", "Lakeside Surgery Center", "Best Plastics Inc", "Valley Home Health Care", "Hospital Laundry Services", "Davey Tree Surgery Company", "Acme Clinical Software"]
    text = HEAD + "\n".join(row.format(i, n) for i, n in enumerate(names))
    assert {r["company"] for r in new(text, dt.date(2026, 12, 23), TODAY, 10, medical=True)[0]} == {"Mercy Hospital", "Lakeside Surgery Center"}


def test_michigans_own_list():
    import json
    from dealflow.notices import michigan
    item = lambda name, **facts: {"Html": f"<h3>{name}</h3><ul>" + "".join(f"<li><strong>{k.replace('_', ' ')}: </strong>{v}</li>" for k, v in facts.items()) + "</ul>"}
    text = json.dumps({"Results": [
        item("Euclid Manufacturing &amp; Co.", Site_address="1500 Euclid Ave., Detroit, MI 48211", County="Wayne", Type_of_company_action="Facility closure", First_layoff_date="1/18/2027",
             Closure_date="Not reported", Number_of_jobs_impacted="1,136"),
        item("Old Stamping", City="Flint", Type_of_company_action="Permanent layoff", Commencing_date="3/1/2026", Number_of_jobs_impacted="90"),
        item("Wrong Date Steel", City="Flint", Layoff_date="2/30/2027", Number_of_jobs_impacted="90"),
        item("Lansing Hotel", City="Lansing", Layoff_date="2/1/2027", Number_of_jobs_impacted="90")]})
    assert michigan(text, TODAY, 40) == [{"company": "Euclid Manufacturing & Co.", "location": "1500 Euclid Ave., Detroit, MI 48211", "state": "MI", "jobs": 1136, "notice": "",
                                          "ends": "2027-01-18", "closure": True, "maker": True}]


def test_a_notice_points_to_what_may_be_the_same_plant():
    from dealflow.names import inside
    from dealflow.notices import new, same_town
    assert inside("HV Randall Foods, LLC", ["Randall Foods", "Foods"]) == ["Randall Foods"]
    plants = [{"company": "Borden Dairy", "city": "Lafayette", "state": "LA"}, {"company": "Other", "city": "Lafayette", "state": "IN"}, {"company": "Third", "city": "Bert", "state": "LA"}]
    assert same_town({"location": "1308 Bertrand Drive Lafayette, LA 70506", "state": "LA"}, plants) == ["Borden Dairy"]
    text = HEAD.replace("is_superseded", "is_superseded,is_temporary") + "1,2026-12-29,2026-12-20,2027-01-02,AL,Big Lumber Mill,Lanett,123,,False,True\n2,2026-12-29,2026-12-20,2027-01-02,AL,Acme,Lanett,50,,False,"
    rows = new(text, dt.date(2026, 12, 23), TODAY)[0]
    assert [r["company"] for r in rows] == ["Acme", "Big Lumber Mill"] and rows[1]["temporary"]


def test_no_machine_is_lost_from_an_equipment_list():
    from dealflow.attachments import read_rows, rows
    text = "Equipment list\n2015 Haas VF-2SS\n2012 Okuma LB3000 EX\nAmada HFE 100-3, 2010\nThanks for your help in 2026\nWe close in March 2027"
    assert read_rows(text) == (["2015 Haas VF-2SS", "2012 Okuma LB3000 EX", "Amada HFE 100-3, 2010"], ["Equipment list", "Thanks for your help in 2026", "We close in March 2027"])
    assert rows("| Haas | VF-2 | 2014 |\n| --- | --- | --- |\n| Haas | VF-4 | 2012 |") == ["Haas, VF-2, 2014", "Haas, VF-4, 2012"]
    assert rows("| Make | Model |\n| --- | --- |\n" + "| Haas | VF-2 |\n" * 3) == ["Haas, VF-2"] * 3
    titled = "| Plant equipment list | Unnamed: 1 | Unnamed: 2 |\n| --- | --- | --- |\n| Make | Model | Year |\n| Haas | VF-2 | 2014.0 |\n| Total | 1 | NaN |"
    assert rows(titled) == ["Haas, VF-2, 2014"]


@pytest.mark.parametrize("asked, on_file", [
    ("M&N Plastics", "Lear Corporation (former M&N Plastics)"), ("Glastron", "Rec Boat Holdings (Four Winns, Glastron, Scarab)"), ("Schuff Steel", "Banker Steel (division of Schuff Steel)"),
    ("Quad Graphics", "Quad/Graphics Commercial & Specialty, LLC"), ("ZF Group", "ZF Active Safety & Electronics US LLC"), ("Conagra Foods", "Conagra Brands")])
def test_companies_on_file_are_found_under_their_other_names(asked, on_file):
    from dealflow import names
    assert names.known(asked, [on_file]) or names.maybe(asked, [on_file])


def test_a_town_in_brackets_does_not_make_two_companies_one():
    from dealflow import names
    assert not names.known("Ford Motor (Lansing)", ["Dakkota Systems (Lansing)"])
    assert not names.maybe("Pacific Foods", ["Pacific Products"]) and not names.maybe("Vonachen Group (at Tire Plant, LLC)", ["Acme (Some, LLC)"])


def test_known_command_with_a_city():
    import subprocess
    import sys
    from pathlib import Path
    r = subprocess.run([sys.executable, "-m", "dealflow", "known", "Pella", "--city", "Reidsville"], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
    assert r.returncode == 0 and "Pella" in r.stdout.splitlines()[1]


@pytest.mark.parametrize("kind, subject, body", [
    ("bounced", "Mail could not be delivered", "Message from the mail filter\nReceived >>> 550 5.1.1 unknown user. Unable to deliver message to <info@acme.com>"),
    ("bounced", "Delivery Failure", "Could not deliver message to the following recipient(s):\nFailed Recipient: info@acme.com"),
    ("bounced", "Automatically rejected mail", "Your message to <info@acme.com> was automatically rejected:\nQuota exceeded"),
    ("delayed", "Delivery failure notification", "Your message with Subject: Presses.... could not be delivered to the following recipients:\ninfo@acme.com\nPlease do not resend your original message.\nDelivery attempts will continue to be made for 5 day(s)."),
    ("delayed", "Mail Delivery Warning", "Please do not reply to it. Delivery of email to this address info@acme.com has been postponed due to a full mailbox."),
    ("person", "Re: Presses", "Your email was forwarded to me. The presses could not be delivered last year, so we still have them."),
    ("person", "Presses", "I got your message. Our two presses could not be delivered to the buyer, so they are for sale.")])
def test_mail_filters_that_report_a_bounce_from_their_own_address(kind, subject, body):
    """Wordings follow the real bounces collected by flufl.bounce. "Please do not resend" must never close a company as an opt-out."""
    from dealflow import inbox
    from dealflow.replies import sort_reply
    assert sort_reply("filter@mail.acme-security.com", subject, body) == kind
    state = {"acme": {"status": "sent", "sent_on": "2027-01-04", "item": {"to": "info@acme.com", "kind": "plant_email", "subject": "Something else"}}}
    thread = {"id": "t9", "messages": [{"id": "m9", "sender": "filter@mail.acme-security.com", "subject": subject, "plaintextBody": body}]}
    found = inbox.changes([thread], state, dt.date(2027, 1, 5))[0]
    assert found.get("acme", {}).get("status") == ("bounced" if kind == "bounced" else None)
