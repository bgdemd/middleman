import datetime as dt
import json
import subprocess
import sys
import shutil
from pathlib import Path

import pytest

from dealflow import drafts, fees, paperwork, reader
from dealflow.data import load, slug, usable_email
from dealflow.lanes import load_lanes
from dealflow.match import buyers_for
from dealflow.outbox import outbox
from dealflow.queue import DAILY_NEW, DAILY_TOTAL, build

HERE = Path(__file__).resolve().parent
DATA = HERE / "fixtures"   # frozen, so new leads can't break tests
LIVE = HERE.parent / "data"
TODAY = dt.date(2026, 12, 28)


@pytest.fixture
def leads():
    plants, payers, problems = load(DATA)
    assert problems == []
    return plants, payers


def ids(live):
    return {i["id"]: i for i in live}


@pytest.mark.parametrize("paid,fee", [(0, 0), (9_999, 500), (10_000, 1_000), (24_999, 1_000), (25_000, 1_250),
                                      (100_000, 5_000), (250_000, 11_000), (500_000, 21_000), (1_000_000, 36_000), (2_000_000, 56_000)])
def test_king_schedule(paid, fee):
    assert fees.king(paid) == fee


def test_no_published_amount_gives_no_estimate(leads):
    by = {p["id"]: p for p in leads[1]}
    assert fees.estimate(by["sterling-machinery-exchange"], 100_000) is None
    assert fees.estimate(by["king-surplus"], 100_000) == 5_000


def test_every_queued_message_is_clean(leads):
    live, _ = build(*leads, {}, [], TODAY)
    assert live
    for i in live:
        assert drafts.problems(i["kind"], i["subject"], i["body"]) == []


def test_press_inbox_is_never_emailed(leads):
    assert usable_email({"email": "media@conagra.com"}) == ""
    for wrong in ("pellawebsupport@pella.com", "webmaster@acme.com", "privacy@acme.com", "careers@acme.com", "no-reply@acme.com"):
        assert usable_email({"email": wrong}) == ""
    assert usable_email({"email": "info@acme.com"}) and usable_email({"email": "legalwood@acme.com"})
    assert usable_email({"email": "media.hotline@mapleleaf.com"}) == ""
    live, _ = build(*leads, {}, [], TODAY)
    assert not any(i["to"].startswith(("media", "press")) for i in live)


def test_one_message_per_inbox(leads):
    live, _ = build(*leads, {}, [], TODAY)
    to = [i["to"].lower() for i in live if i["to"]]
    assert len(to) == len(set(to))


def act(leads, prefix, status, sent_on="2026-12-22", state=None, today=TODAY):
    """Do what the page does: save the status with a copy of the item."""
    state = dict(state or {})
    item = next(i for i in build(*leads, state, [], today)[0] if i["id"].startswith(prefix))
    state[item["id"]] = {"status": status, "sent_on": sent_on, "item": item}
    return state


JL = "plant-sales-jlclark-com"


def plant_ids(live):
    return {p for i in live for p in i["plants"]}


def test_suppression_by_address_and_domain(leads):
    for sup in (["SALES@jlclark.com"], ["jlclark.com"]):
        assert JL not in ids(build(*leads, {}, sup, TODAY)[0])


def test_opt_out_survives_a_new_contact_or_channel(leads):
    plants, payers = leads
    state = act(leads, JL, "opted_out")
    for change in ({"email": "info@jlclark.com"}, {"email": "x@other.com"}, {"email": ""}):
        moved = [dict(p, **change) if p["company"].startswith("J.L.") else p for p in plants]
        assert not any("J.L." in i["title"] for i in build(moved, payers, state, [], TODAY)[0])


def test_phone_opt_out_covers_the_whole_company(leads):
    plants, payers = leads
    uni = [p for p in plants if p["company"] == "Silgan Unicep"]
    state = act((uni[:1], payers), "form-", "opted_out")
    assert not plant_ids(build([dict(p, email="new@unicep.com") for p in uni], payers, state, [], TODAY)[0])


def test_changed_contact_does_not_restart_a_conversation(leads):
    plants, payers = leads
    state = act(leads, JL, "sent")
    moved = [dict(p, email="info@jlclark.com") if p["company"].startswith("J.L.") else p for p in plants]
    assert not any(i["kind"] in ("plant_email", "plant_form") and "J.L." in i["title"] for i in build(moved, payers, state, [], TODAY)[0])


def test_daily_cap_counts_what_was_already_sent(leads):
    plants, payers = leads
    many = [dict(plants[0], id=f"p{n}", company=f"C{n}", email=f"info@example{n}.com") for n in range(40)]
    live, held = build(many, payers, {}, [], TODAY)
    mail = [i for i in live if i["kind"] in ("buyer_terms", "plant_email")]
    assert len(mail) == DAILY_NEW and any("limit" in h["reason"] for h in held)
    state = {i["id"]: {"status": "sent", "sent_on": str(TODAY), "item": i} for i in mail}
    again = lambda day: [i for i in build(many, payers, state, [], day)[0] if i["kind"] in ("buyer_terms", "plant_email")]
    assert again(TODAY) == [] and len(again(TODAY + dt.timedelta(1))) == DAILY_NEW


def test_single_follow_up_only_while_unanswered(leads):
    key = "followup-" + JL
    state = act(leads, JL, "sent")
    assert key not in ids(build(*leads, state, [], TODAY)[0])
    day = dt.date(2026, 12, 29)
    assert ids(build(*leads, state, [], day)[0])[key]["parent"] == JL
    for status in ("replied", "agreed", "opted_out", "skipped", "check"):
        assert key not in ids(build(*leads, {JL: {**state[JL], "status": status}}, [], day)[0])
    done = act(leads, key, "sent", state=state, today=day)
    assert key not in ids(build(*leads, done, [], dt.date(2027, 2, 1))[0])


def approve(items, state):
    """The seller says yes to the buyers named to them. Changes `state`, as a saved answer would."""
    for i in items:
        if i["id"].startswith("names-"):
            state[i["id"]] = {"status": "agreed", "sent_on": str(TODAY), "item": i}
    return state


def test_no_follow_up_once_the_plant_is_ruled_out(leads):
    """Its machines went to auction after our first email, so there is nothing left to ask about."""
    state, day = act(leads, JL, "sent"), dt.date(2026, 12, 29)
    plants = [dict(p, hold="sold at auction") if p["company"].startswith("J.L.") else p for p in leads[0]]
    assert "followup-" + JL not in ids(build(plants, *leads[1:], state, [], day)[0])


def intros(leads, state):
    approve(build(*leads, state, [], TODAY)[0], state)
    return [i for i in build(*leads, state, [], TODAY)[0] if i["kind"].startswith("introduction")]


def test_introduction_needs_both_sides(leads):
    seller, buyer = act(leads, JL, "agreed"), act(leads, "terms-king", "agreed")
    assert intros(leads, seller) == [] and intros(leads, buyer) == []
    state = {**seller, **buyer}
    live = build(*leads, state, [], TODAY)[0]
    (ask,) = [i for i in live if i["id"].startswith("names-")]
    assert "King Surplus" in ask["body"] and not [i for i in live if i["kind"].startswith("introduction")]  # the seller hears the names first
    (reg,) = intros(leads, state)
    assert reg["id"].startswith("register-") and "J.L. Clark" not in reg["body"] + reg["subject"]
    state[reg["id"]] = {"status": "agreed", "sent_on": str(TODAY), "item": reg}
    (lead,) = intros(leads, state)
    assert "J.L. Clark" in lead["body"] and lead["to"] == "acquisitions@kingsurplus.com" and "[ADD" in lead["body"]


def test_introduction_after_a_web_form_and_to_a_form_only_buyer(leads):
    plants, payers = leads
    leads = ([dict(p, machinery={"electrical"}) if p["company"].startswith("Autokiniton") else p for p in plants], payers)
    state = {**act(leads, "form-autokiniton", "agreed"), **act(leads, "terms-integrated", "agreed")}
    (one,) = intros(leads, state)
    assert one["kind"] == "introduction_form" and one["to"] == "" and "autokiniton.com" in one["body"]


def test_exclusive_buyer_never_shares_a_lead(leads):
    plants, payers = leads
    payers = [dict(p, rules={**p["rules"], "legal_ok": True}) for p in payers]
    small = ([p for p in plants if p["company"].startswith("J.L.")], payers)
    seller, king, mied = act(small, JL, "agreed"), act(small, "terms-king", "agreed"), act(small, "terms-miedema", "agreed")
    assert [i["payer"] for i in intros(small, {**seller, **king, **mied})] == ["king-surplus"]
    alone = {**seller, **mied}
    (one,) = intros(small, alone)
    alone[one["id"]] = {"status": "sent", "sent_on": str(TODAY), "item": one}
    assert intros(small, {**alone, **king}) == []


def test_opted_out_buyer_gets_no_introduction(leads):
    state = {**act(leads, JL, "agreed"), **act(leads, "terms-king", "agreed")}
    assert [i for i in build(*leads, state, ["kingsurplus.com"], TODAY)[0] if i["kind"] == "introduction"] == []


def test_introduction_lists_only_plants_the_seller_agreed_to(leads):
    plants, payers = leads
    state = {**act(leads, JL, "agreed"), **act(leads, "terms-liberty", "agreed")}
    extra = dict(next(p for p in plants if p["company"].startswith("J.L.")), id="new", city="Newtown")
    (one,) = intros((plants + [extra], payers), state)
    assert "Newtown" not in one["body"]


def test_plant_is_not_named_to_buyers_before_consent(leads):
    names = {p["company"] for p in leads[0]}
    for i in build(*leads, {}, [], TODAY)[0]:
        if i["kind"].startswith("buyer"):
            assert not any(n in i["body"] for n in names)


def test_regional_and_unconfirmed_buyers_excluded(leads):
    plants, payers = leads
    pa = next(p for p in plants if p["state"] == "PA")
    names = {b["name"] for b in buyers_for(pa, payers)}
    assert "King Surplus" in names
    assert not names & {"Jones Swenson Auctions", "Backes Auctioneers", "Manufacturing Solutions", "EquipNet, Inc."}


@pytest.mark.parametrize("text", ["I have a buyer ready", "We guarantee a sale", "Act now", "I am a licensed broker", "We will buy it"])
def test_misleading_text_is_blocked(text):
    assert drafts.problems("plant_email", "Hi", text + drafts.SIGN + drafts.OPT_OUT)


def test_bad_rows_are_reported_and_not_used(tmp_path):
    for f in DATA.iterdir():
        shutil.copy(f, tmp_path)
    with open(tmp_path / "plants.csv", "a", encoding="utf-8") as f:
        f.write("Bad Co,x,Town,MA,,,not-a-date,closure,food,inferred,,,,https://a.com,e,page_read,2026-12-28\n")
    plants, _, problems = load(tmp_path)
    assert len(problems) == 1 and not any(p["company"] == "Bad Co" for p in plants)


def test_ids_are_unique_and_stable_when_long():
    a, b = slug("x" * 80, "a"), slug("x" * 80, "b")
    assert a != b and len(a) <= 60


def test_invoice():
    assert "$11,000.00" in paperwork.invoice("1", "me", "King", "lead", 11_000, "5%/4%", TODAY)
    with pytest.raises(ValueError):
        paperwork.invoice("1", "me", "King", "lead", 0, "", TODAY)


def test_wording_matches_the_event(leads):
    base = leads[0][0]
    text = lambda event: drafts.plant_intro([dict(base, event=event, closing_date=None)], TODAY)[1]
    assert "about the closing" in text("closure")
    assert "is moving" in text("consolidation") and "closing" not in text("consolidation")
    assert "some production units" in text("line_shutdown")


def test_auction_firms_wait_for_a_legal_check(leads):
    plants, payers = leads
    live, held = build(plants, payers, {}, [], TODAY)
    assert "terms-kd-auctions" not in ids(live) and any(h["id"] == "kd-auctions" for h in held)
    cleared = [dict(p, rules={**p["rules"], "legal_ok": True}) if p["id"] == "kd-auctions" else p for p in payers]
    assert "terms-kd-auctions" in ids(build(plants, cleared, {}, [], TODAY)[0])


def test_past_closing_is_worded_as_past(leads):
    live = ids(build(*leads, {}, [], TODAY + dt.timedelta(days=14))[0])
    assert "were due to end in December" in live["plant-info-fromthegroundupsnacks-com"]["body"]
    assert "Pendleton, OR facilities" in live["plant-info-keystonerv-com"]["body"]


def test_headline_only_plants_are_held(leads):
    unread = {p["id"] for p in leads[0] if p["verified"] != "page_read"}
    assert unread and not unread & plant_ids(build(*leads, {}, [], TODAY)[0])


def test_live_data_loads_and_every_message_is_clean():
    plants, payers, problems = load(LIVE)
    lanes, lane_problems = load_lanes(LIVE / "lanes")
    assert problems == [] and lane_problems == []
    for i in build(plants, payers, {}, [], TODAY, lanes)[0]:
        assert drafts.problems(i["kind"], i["subject"], i["body"]) == []


def lane_file(folder, lane="cars", n=1, **change):
    item = {"key": "k", "channel": "email", "role": "payer", "title": "Acme", "company": "Acme", "to": "info@acme0.com", "subject": "Terms",
            "body": "Hello" + drafts.SIGN + drafts.OPT_OUT, "source": "https://acme.com", "why": ["x"], "score": 50, "payout": "Unknown", "topic": "your program"}
    items = [{**item, "key": f"k{i}", "company": f"Acme{i}{lane}", "to": f"info@{lane}{i}.com", **change} for i in range(n)]
    (folder / f"{lane}.json").write_text(json.dumps({"lane": lane, "name": lane.title(), "items": items}))
    return load_lanes(folder)


@pytest.mark.parametrize("change", [{"body": "Hello"}, {"to": "press@acme.com"}, {"to": "nope"}, {"source": "http://a.com"}, {"channel": "fax"},
                                    {"score": 500}, {"why": []}, {"role": "x"}, {"channel": "call"}, {"body": "I have a buyer" + drafts.SIGN + drafts.OPT_OUT}])
def test_bad_lane_items_are_rejected(tmp_path, change):
    items, problems = lane_file(tmp_path, **change)
    assert items == [] and len(problems) == 1


def test_lane_limits_and_total(tmp_path):
    for lane in ("cars", "sales", "homes"):
        items, _ = lane_file(tmp_path, lane, DAILY_NEW + 2)
    live, held = build([], [], {}, [], TODAY, items)
    assert len(live) == DAILY_TOTAL and max(sum(i["lane"] == n for i in live) for n in ("Cars", "Sales", "Homes")) == DAILY_NEW


def test_lane_opt_out_follow_up_and_shared_inbox(tmp_path):
    (item,), _ = lane_file(tmp_path)
    twin = {**item, "id": "other-k", "lane": "Other"}
    assert [i["id"] for i in build([], [], {}, [], TODAY, [item, twin])[0]] == [item["id"]]
    state = {item["id"]: {"status": "sent", "sent_on": "2026-12-20", "item": item}}
    (follow,) = build([], [], state, [], TODAY, [item])[0]
    assert follow["parent"] == item["id"] and "about your program" in follow["body"] and follow["lane"] == "Cars"
    state[item["id"]]["status"] = "opted_out"
    assert build([], [], state, [], TODAY, [item, twin])[0] == []


def test_retiring_owner_is_not_condoled(leads):
    base = dict(leads[0][0], signal="owner_run")
    assert "sorry" not in drafts.plant_intro([base], TODAY)[1]


def test_no_in_one_lane_stops_equipment_follow_up(leads, tmp_path):
    state = act(leads, JL, "sent")
    no = {"kind": "lane_form", "to": "", "phone": "", "companies": ["J.L. Clark LLC"], "plants": [], "source": "https://x.com"}
    state["cars-x"] = {"status": "opted_out", "item": no}
    assert not any("J.L." in i["title"] for i in build(*leads, state, [], dt.date(2027, 1, 5))[0])


@pytest.mark.parametrize("line", ["@cars0.com", "www.cars0.com", "https://cars0.com/x", "cars0.com", "(617) 555-0100", "INFO@cars0.com"])
def test_suppressed_formats(tmp_path, line):
    items, _ = lane_file(tmp_path, phone="617.555.0100")
    assert build([], [], {}, [line], TODAY, items)[0] == []


def test_suppression_covers_forms_and_subdomains_and_reports_junk(tmp_path):
    items, _ = lane_file(tmp_path, channel="form", to="", source="https://shop.acme.com/sell")
    live, held = build([], [], {}, ["acme.com"], TODAY, items)
    assert live == []
    assert any("not understood" in h["reason"] for h in build([], [], {}, ["??"], TODAY, [])[1])


@pytest.mark.parametrize("change", [{"to": None}, {"phone": 5}, {"company": 7}])
def test_wrong_types_are_reported_not_fatal(tmp_path, change):
    items, problems = lane_file(tmp_path, **change)
    assert items == [] and problems


@pytest.mark.parametrize("text", ['{"lane": "x", "name": "X", "items": null}', '{"lane": "x", "name": null, "items": []}', "[]", "{"])
def test_broken_lane_file_is_reported(tmp_path, text):
    (tmp_path / "x.json").write_text(text)
    items, problems = load_lanes(tmp_path)
    assert items == [] and len(problems) == 1


def cli(*args):
    return subprocess.run([sys.executable, "-m", "dealflow", *map(str, args)], cwd=HERE.parent, capture_output=True, text=True)


def test_cli_refuses_missing_or_odd_state(tmp_path):
    base = ["run", "--out", tmp_path / "out", "--state", tmp_path / "s.json"]
    assert cli(*base).returncode != 0
    (tmp_path / "s.json").write_text('{"a": {"version": 1, "data": {"status": "opted_out"}}}')
    assert cli(*base).returncode != 0
    (tmp_path / "e.txt").write_text(json.dumps({"id": "a", "version": 1, "data": {"status": "skipped"}}))
    assert cli("import-state", tmp_path / "e.txt", "--state", tmp_path / "s.json").returncode == 0
    assert cli(*base).returncode == 0
    (tmp_path / "bad.txt").write_text("oops")
    assert cli("sync", tmp_path / "bad.txt").returncode != 0 and cli("sync").returncode != 0


def asker(leads, status=None):
    """Leads where one outright buyer publishes no fee, plus the state after its answer."""
    plants, payers = leads
    p = dict(payers[0], id="acme-buys", name="Acme Buys", tier="ask", email="buy@acmebuys.com", phone="", rules={}, buys={"general"}, fee_terms_quote="")
    leads = (plants, payers + [p])
    return leads, act(leads, "terms-acme-buys", status) if status else {}


def test_unpublished_buyer_is_asked_without_claiming_a_fee(leads):
    leads, _ = asker(leads)
    plants, payers = leads
    everything = build(plants, payers, {}, [], TODAY)
    ask = ids(everything[0])["terms-acme-buys"]
    assert ask["kind"] == "buyer_terms" and "I didn't see a finder's fee" in ask["body"] and "published finder's fee" not in ask["body"]
    assert all("Acme Buys" not in buyers_for_name for buyers_for_name in ([b["name"] for b in buyers_for(x, payers)] for x in plants))
    assert "terms-acme-buys" not in ids(build(plants, payers, {}, ["acmebuys.com"], TODAY)[0])


@pytest.mark.parametrize("status,gets_lead", [("sent", False), ("opted_out", False), ("agreed", True)])
def test_unpublished_buyer_gets_leads_only_after_agreeing(leads, status, gets_lead):
    leads, state = asker(leads, status)
    state = {**state, **act(leads, JL, "agreed")}
    assert any(i["payer"] == "acme-buys" for i in intros(leads, state)) is gets_lead


def test_locked_item_waits_for_agreement_without_taking_a_place(tmp_path):
    items, _ = lane_file(tmp_path, n=DAILY_NEW + 1)
    first, second = items[0], items[1]
    second.update(after=first["id"], score=90)
    live = ids(build([], [], {}, [], TODAY, items)[0])
    assert len(live) == DAILY_NEW + 1 and second["id"] in live
    done = lambda status: {first["id"]: {"status": status, "sent_on": "2026-12-20", "item": first}}
    assert len(build([], [], done("agreed"), [], TODAY, items)[0]) == DAILY_NEW
    assert second["id"] not in ids(build([], [], done("skipped"), [], TODAY, items)[0])
    sent = {"status": "sent", "sent_on": "2026-12-20", "item": second}
    followed = lambda status: any(i["parent"] == second["id"] for i in build([], [], {**done(status), second["id"]: sent}, [], TODAY, items)[0])
    assert followed("agreed") and not followed("replied")


def test_after_must_name_another_key(tmp_path):
    items, problems = lane_file(tmp_path, n=2, after="k0")
    assert [i.get("after") for i in items] == ["cars-k0"] and len(problems) == 1


def test_nothing_asks_for_a_phone_call(tmp_path):
    plants, payers, _ = load(LIVE)
    live, held = build(plants, payers, {}, [], TODAY, load_lanes(LIVE / "lanes")[0])
    assert not [i["title"] for i in live if "call" in i["kind"] or i["subject"].lower().startswith("call ") or "Ask for:" in i["body"]]
    assert any("can only be phoned" in h["reason"] for h in held)
    assert lane_file(tmp_path, channel="call", phone="617-555-0100")[0] == []


def test_low_payout_goes_last_and_takes_no_place(tmp_path):
    good, _ = lane_file(tmp_path, "cars", 3, score=10)
    low, _ = lane_file(tmp_path, "gems", DAILY_NEW + 9, score=99, low=True)
    low = [i for i in low if i["lane"] == "Gems"]
    live = build([], [], {}, [], TODAY, low + good)[0]
    assert [i["low"] for i in live] == [False] * 3 + [True] * (DAILY_NEW + 9)


def test_every_item_says_what_it_could_pay():
    plants, payers, _ = load(LIVE)
    live = build(plants, payers, {}, [], TODAY, load_lanes(LIVE / "lanes")[0])[0]
    assert all(i["payout"] for i in live)
    assert "$5,000 when it pays the seller $100,000" in ids(live)["terms-king-surplus"]["payout"]


ON, ME = {"on": True, "adult": True}, {"name": "Test Person", "address": "1 Test St, Boston MA 02101"}
WORKDAY = dt.date(2026, 12, 28)


def box(items, state=None, me=ME, auto=ON, today=WORKDAY, suppressed=()):
    return outbox(items, state or {}, me, auto, suppressed, today)


def test_outbox_sends_nothing_unless_turned_on(tmp_path):
    items, _ = lane_file(tmp_path, n=3)
    assert len(box(items)[0]) == 3
    for off in ({}, {"on": False}, {"on": "yes"}):
        assert box(items, auto=off) == ([], "automatic sending is off")
    assert box(items, me={})[0] == box(items, me={"name": "A", "address": "x"})[0] == []
    assert box(items, today=dt.date(2027, 1, 1))[0] == box(items, today=dt.date(2027, 1, 2))[0] == []


def test_outbox_fills_details_and_records_a_claim(tmp_path):
    items, _ = lane_file(tmp_path, n=1)
    (m,), _ = box(items)
    assert "Test Person" in m["body"] and "1 Test St" in m["body"] and "{{" not in m["body"]
    assert m["claim"]["status"] == "sending" and m["claim"]["item"]["to"] == m["to"]


def test_outbox_starts_small_and_stops_on_trouble(tmp_path):
    items, _ = lane_file(tmp_path, n=30)
    assert len(box(items)[0]) == 10
    old = lambda n, day, status="sent": {f"x{n}": {"status": status, "sent_on": day, "item": {**items[0], "to": f"q@old{n}.com", "companies": [f"Old {n}"]}}}
    seen = {**old(1, "2026-12-22"), **old(2, "2026-12-23"), **old(3, "2026-12-24")}
    assert len(box(items, seen)[0]) == DAILY_NEW
    bad = {**old(1, "2026-12-24", "bounced"), **old(2, "2026-12-24", "check"), **old(3, "2026-12-24", "bounced")}
    assert box(items, bad)[1].startswith("too many bounces")
    today = {k: v for n in range(10) for k, v in old(n, str(WORKDAY)).items()}
    assert box(items, today)[0] == []


def test_outbox_skips_low_locked_done_refused_and_adults_only(tmp_path):
    items, _ = lane_file(tmp_path, n=5)
    items[0]["low"] = True
    items[1]["after"] = "someone-else"
    state = {items[2]["id"]: {"status": "skipped", "item": items[2]}, "no": {"status": "opted_out", "item": {**items[3], "id": "no"}}}
    items[4]["id"] = "records-micro1-company-referral-terms"
    assert box(items, state, auto={"on": True})[0] == []
    assert [m["id"] for m in box(items, state)[0]] == [items[4]["id"]]


def test_reader_refuses_private_addresses_and_block_pages():
    for bad in ("http://localhost/x", "http://127.0.0.1/", "file:///etc/passwd", "https://user:pw@example.com/", "http://box.internal/"):
        with pytest.raises(ValueError):
            reader.public_url(bad)
    assert reader.parse_page("Title: A\nMarkdown Content:\nHello") == "Hello"
    for bad in ("Title: Just a moment...\nMarkdown Content:\nx", "Warning: Target URL returned error 404: Not Found\nMarkdown Content:\nx"):
        with pytest.raises(ValueError):
            reader.parse_page(bad)
    assert reader.parse_search('data: {"result":{"content":[{"type":"text","text":"Title: A"}]}}') == "Title: A"


def test_replies_are_sorted_and_doubt_goes_to_the_person():
    from dealflow.replies import sort_reply
    quote = "\n\nOn Mon, Jan 4, 2027 at 9:00 AM Me <me@x.com> wrote:\n> Reply no thanks and I won't email again. Not interested?"
    assert sort_reply("a@b.com", "Re: x", "Not interested." + quote) == "no"
    assert sort_reply("a@b.com", "Re: x", "Please remove us from your list") == "no"
    assert sort_reply("a@b.com", "Re: x", "Yes, what does the sale look like?" + quote) == "person"
    assert sort_reply("a@b.com", "Re: x", "We are not sure yet") == "person"
    assert sort_reply("a@b.com", "Automatic reply: x", "I return Monday") == "away"
    assert sort_reply("mailer-daemon@googlemail.com", "Delivery Status Notification (Failure)", "Address not found") == "bounced"
    assert sort_reply("mailer-daemon@googlemail.com", "Delivery Status Notification (Delay)", "Gmail will retry for 46 hours") == "delayed"


def test_results_count_by_lane():
    from dealflow.replies import results
    row = lambda status, **k: {"status": status, "sent_on": "2027-01-04", "item": {"to": "a@b.com", "lane": "Energy", **k}}
    assert results({"a": row("sent"), "b": row("agreed"), "c": row("bounced"), "d": row("skipped", to="")}) == {
        "Energy": {"sent": 3, "replied": 1, "agreed": 1, "bounced": 1}}


def test_warn_rows_are_new_once(tmp_path):
    from dealflow.warnlists import new_rows, remember
    f = tmp_path / "x.csv"
    f.write_text("Company,Type\nAcme,Closing,extra\n")
    get = lambda code, folder: f
    rows, seen, keys = new_rows("wi", tmp_path, get)
    assert rows == [{"Company": "Acme", "Type": "Closing"}]
    remember(seen, keys)
    f.write_text("Company,Type\nAcme,Closing,extra\nBeta,Closing\n")
    assert [r["Company"] for r in new_rows("wi", tmp_path, get)[0]] == ["Beta"]


def test_auction_check_needs_company_city_and_sale():
    from dealflow import auctions
    text = ("Title: Complete Plant Closure of PMG Indiana Corp\nURL: https://x.com/auctions/1\nColumbus, IN\n"
            "Title: PMG Auction\nURL: https://x.com/2\nReno, NV\nTitle: PMG Indiana to close\nURL: https://news.com/3\nColumbus")
    assert [u for _, u in auctions.hits("PMG Indiana", "Columbus", text)] == ["https://x.com/auctions/1"]
    plant = {"id": "a", "company": "PMG Indiana", "city": "Columbus", "state": "IN"}

    def broken(*_):
        raise OSError("down")
    assert auctions.check([plant], broken) == ({}, {"a": "down"})
    assert "a" in auctions.check([plant], lambda *_: text)[0]


def test_own_words_survive_wrapped_and_inline_quotes():
    from dealflow.replies import own_words, sort_reply
    wrapped = ("Yes please.\n\nOn Mon, Jan 4, 2027 at 9:00 AM A Person With A Long Name\n<me@x.com> wrote:\n\nHello,\n"
               "This is a business solicitation. If you would rather not hear from me, reply \"no thanks\" and I won't write again.")
    assert "no thanks" not in own_words(wrapped)
    assert sort_reply("a@b.com", "Re: x", wrapped) == "person"
    assert sort_reply("a@b.com", "Re: x", "We\u2019re not interested") == "no"


def test_business_hours_follow_the_recipient():
    from dealflow import zones
    at = lambda h, d=4: dt.datetime(2027, 1, d, h, 30, tzinfo=dt.timezone.utc)
    assert zones.open_now("NY", at(14)) and not zones.open_now("CA", at(14))
    assert zones.open_now("CA", at(17)) and zones.open_now("", at(17)) and not zones.open_now("", at(14))
    assert not zones.open_now("NY", at(17, 2))  # Saturday
    assert len(zones.ZONE) == 51
    assert zones.share(10, at(14)) == 1 and zones.share(25, at(17)) == 4 and zones.share(3, at(23)) == 2


def test_outbox_spreads_the_day_and_stops_a_company_that_answered(tmp_path):
    items, _ = lane_file(tmp_path, n=30)
    noon = dt.datetime(2026, 12, 28, 18, 0, tzinfo=dt.timezone.utc)
    me, on = {"name": "Test Person", "address": "1 Test St, Town, MA 02000"}, {"on": True, "adult": True}
    assert 0 < len(outbox(items, {}, me, on, [], WORKDAY, noon.replace(day=WORKDAY.day, month=WORKDAY.month, year=WORKDAY.year))[0]) < 10
    assert outbox(items, {}, me, on, [], WORKDAY, noon.replace(hour=5))[0] == []
    domain = items[0]["to"].split("@")[-1]
    state = {"x": {"status": "replied", "sent_on": "2026-12-20", "item": {**items[0], "id": "x", "to": "other@" + domain, "companies": ["Else"]}}}
    assert items[0]["id"] not in [m["id"] for m in box(items, state)[0]]


def test_same_company_under_another_spelling():
    from dealflow import names
    assert names.known("KPS Global, L.L.C.", ["KPS Global LLC", "Dexter Axle LLC"]) == ["KPS Global LLC"]
    assert names.known("Dakota Integrated Systems Inc", ["Dakkota Integrated Systems"])
    assert not names.known("Morgan Foods", ["Morgan Truck Body, LLC"])


def test_away_reply_moves_the_follow_up(leads):
    from dealflow.queue import due
    from dealflow.replies import back_on
    day = dt.date(2026, 12, 30)
    assert back_on("I am out of the office and will return on January 11.", day) == dt.date(2027, 1, 11)
    assert back_on("Out until Mon 1/4/2027", day) == dt.date(2027, 1, 4)
    assert back_on("I'm away. Call Jim.", day) is None and back_on("Back on 13/45", day) is None
    s = {"sent_on": "2026-12-20", "away_until": "2027-01-11"}
    assert not due(s, dt.date(2027, 1, 11)) and due(s, dt.date(2027, 1, 12)) and due({"sent_on": "2026-12-20"}, day)


def test_prepared_answers():
    from dealflow.answers import draft_answer
    plant = {"kind": "plant_email", "to": "info@x.com", "source": "https://n.com/a"}
    topics = lambda t, item=plant: draft_answer(t, item)["topics"]
    assert topics("Yes, we have presses. What are they worth and how do you get paid?") == ["cost", "worth", "yes"]
    assert topics("We already hired an auctioneer. What do you charge?") == ["handled"]
    assert topics("I'm not the right person for this") == ["wrong person"]
    r = draft_answer("How did you hear about this?", plant)
    assert "https://n.com/a" in r["answer"] and "{{NAME}}" in r["answer"] and "{source}" not in r["answer"]
    for risky in ("Please sign our NDA first", "Send your W-9 and bank details", "Our attorney will write"):
        r = draft_answer("Yes, interested. " + risky, plant)
        assert not r["answer"] and "yours" in r["note"]
    assert "jane@x.com" in draft_answer("Ask jane@x.com", plant)["note"]
    buyer = {"kind": "buyer_terms", "to": "a@b.com"}
    assert topics("What do you have?", buyer) == ["leads"]
    assert "state a fee" in draft_answer("We pay 5% on closing", buyer)["note"]
    assert not draft_answer("Yes", {"kind": "lane_email"})["answer"]
    # Our own quoted words must not trigger topics.
    assert topics("Thanks.\n\nOn Mon, Dec 28, 2026 at 9:00 AM Me <me@x.org> wrote:\n> how do you get paid") == []


def test_every_prepared_answer_is_clean():
    from dealflow import answers
    for _, _, words in answers.SELLER + answers.BUYER + answers.PARTNER + answers.LISTING:
        assert not [w for pat, w in drafts.BANNED if __import__("re").search(pat, words, 2)]


def test_weekly_report():
    from dealflow.replies import report
    row = lambda status, day, lane="Equipment", **k: {"status": status, "sent_on": day, "item": {"to": "a@b.com", "lane": lane, "title": "Acme"}, **k}
    assert report({}, TODAY) == ""
    r = report({"a": row("replied", "2026-12-28"), "b": row("sent", "2026-12-21"), "c": row("replied", "2026-12-22", answered_on="2026-12-23")}, TODAY)
    assert "last 7 days: 2 sent, 2 replied" in r and "All time: 3 sent" in r and r.count("Acme") == 1 and "Too early" in r
    r = report({str(n): row("sent", "2026-12-28", "Cars") for n in range(40)}, TODAY)
    assert "Cars got no replies from 40" in r and "Too early" not in r


def test_spam_report_is_read_and_private():
    from dealflow import spam
    r = "X-Spam-Status: Yes, score=6.1 required=5.0\n\n pts rule name\n 5.1 FREE_MONEY  BODY: x\n-0.0 NO_RELAYS  y\n 1.0 TO_NO_BRKTS_PCNT z\n"
    assert spam.parse(r) == (6.1, ["FREE_MONEY", "TO_NO_BRKTS_PCNT"])
    with pytest.raises(ValueError):
        spam.parse("nothing")
    m = spam.message({"to": "a@b.com", "subject": "s", "body": "Hi {{NAME}} {{ADDRESS}}"}).decode()
    assert "Pat Example" in m and "{{" not in m


def test_fee_page_watch():
    from dealflow import terms
    p = [{"id": "ez", "name": "EZ", "source_url": "https://x.com"}]
    page = lambda pct: lambda url: f"# Deals\nNew stock today: lathe\nWe pay finders {pct}% of profit"
    ch, bad, seen = terms.watch(p, {}, page(30))
    assert not ch and not bad and seen["ez"] == ["We pay finders 30% of profit"]
    ch, _, _ = terms.watch(p, seen, page(10))
    assert ch["EZ"] == ["-We pay finders 30% of profit", "+We pay finders 10% of profit"]

    def down(url):
        raise ValueError("down")
    ch, bad, after = terms.watch(p, seen, down)
    assert bad == {"EZ": "down"} and after == seen


def test_seller_facts_fill_the_introduction(leads):
    from dealflow.answers import facts
    f = facts("Yes. I'm Jane Doe, 413-555-0100, jane@x.com\n\n- 2 Haas VF-2 CNC mills\n1. 2014 Amada press brake, runs\nWe close on March 3, 2027 with the last line.\nHow much is a 2010 lathe worth?", "info@x.com")
    assert f == {"equipment": "- 2 Haas VF-2 CNC mills\n- 2014 Amada press brake, runs", "contact": "jane@x.com, 413-555-0100"}
    assert facts("Yes please") == {}
    plants, payers = leads
    empty = drafts.buyer_lead(payers[0], plants[:1], "info@x.com")[1]
    full = drafts.buyer_lead(payers[0], plants[:1], "info@x.com", **{"equipment": f["equipment"], "person": f["contact"]})[1]
    assert "[ADD" in empty and "[ADD" not in full and "Amada" in full and "jane@x.com" in full
    assert "[ADD" not in drafts.register_lead(payers[0], plants[:1], "2 mills")[1]


def test_introductions_are_never_sent_automatically():
    item = {"id": "lead-x", "kind": "introduction", "to": "a@b.com", "score": 200, "low": False, "lane": "Equipment", "companies": [], "plants": [], "phone": "", "parent": "", "subject": "Lead", "body": drafts.SIGN + drafts.OPT_OUT}
    out, why = outbox([item], {}, {"name": "Pat Example", "address": "1 Main St, Town"}, {"on": True}, [], dt.date(2026, 12, 29))
    assert out == [] and why


def test_equipment_value_picks_the_better_buyer():
    from dealflow import value
    e = value.estimate("- 2 Haas VF-2SS mills\n- 2014 Haas VF2, runs\n- Haas VF-6/50\n- Haas VF-20\n- 3 conveyors\n- Amada press brake", year=2026)
    assert e == {"resale": round(2 * 41000 + 33500 * .836 ** 2 + 65000), "known": 3, "lines": 6}
    assert value.quantity("2014 Haas VF-2") == 1 and value.quantity("(3) Haas TL-1") == 3 and value.quantity("2 x Haas TL-1") == 2 and value.quantity("2 2014 Haas TL-1") == 2
    # Auction prices of dated VF-2SS machines, from Open Factory: the estimate must not be far above them.
    for built, hammer in ((2004, 5025), (2008, 14100), (2011, 17030), (2013, 28455)):
        assert value.estimate(f"{built} Haas VF-2SS", year=2026)["resale"] < 1.25 * hammer
    king, ez, other = {"rules": {"schedule": "king"}}, {"rules": {"profit_share": .3}}, {"rules": {}}
    assert value.fee_guess(ez, 55000) == 4500  # EZ's own example
    assert value.fee_guess(ez, 200000) > value.fee_guess(king, 200000) > 5000
    assert value.fee_guess(other, 200000) is None
    assert value.note(king, "3 conveyors") == (0, "")


def test_attached_equipment_lists(tmp_path):
    pytest.importorskip("markitdown")
    import openpyxl
    from dealflow import attachments as at
    wb = openpyxl.Workbook()
    for r in (["Qty", "Make", "Model", "Year"], [2, "Haas", "VF-2SS", 2014], [1, "Amada", "press brake", None], [None] * 4, ["Total", 3, None, None]):
        wb.active.append(r)
    wb.save(tmp_path / "list.xlsx")
    assert at.rows(at.to_text(tmp_path / "list.xlsx")) == ["2, Haas, VF-2SS, 2014", "1, Amada, press brake"]
    (tmp_path / "l.csv").write_text("item,year\nHaas VF-4 mill,2012\n")
    assert at.rows(at.to_text(tmp_path / "l.csv")) == ["Haas VF-4 mill, 2012"]
    assert at.rows("Dear all,\n1. 2010 Okuma lathe\nThanks for your help in 2026") == ["2010 Okuma lathe"]
    (tmp_path / "x.zip").write_bytes(b"x")
    with pytest.raises(ValueError):
        at.to_text(tmp_path / "x.zip")
    (tmp_path / "bad.xlsx").write_bytes(b"not a workbook")
    with pytest.raises(ValueError):
        at.to_text(tmp_path / "bad.xlsx")


def test_one_nudge_when_a_conversation_goes_quiet():
    from dealflow.answers import nudges
    row = lambda **k: {"status": "replied", "answered_on": "2026-12-20", "item": {"kind": "plant_email"}, **k}
    n = nudges({"a": row(), "b": row(nudged=True), "c": row(answered_on="2026-12-26"), "d": row(topics=["handled"]), "e": row(status="opted_out"), "f": row(answered_on=""),
                "g": row(away_until="2027-01-05")}, TODAY)
    assert list(n) == ["a"] and n["a"]["nudged"] and "{{NAME}}" in n["a"]["answer"]


def test_dress_rehearsal_from_first_email_to_invoice(leads):
    """One made-up deal, every step in order. Only the sending itself is left out."""
    from dealflow.answers import draft_answer, facts, nudges
    from dealflow.replies import sort_reply
    me, on = {"name": "Pat Example", "address": "1 Main St, Town, MA 01000"}, {"on": True}
    state, day = {}, dt.date(2026, 12, 28)
    queue = lambda d: build(*leads, state, [], d)[0]
    sent, _ = outbox(queue(day), state, me, on, [], day)
    assert sent and len({m["to"] for m in sent}) == len(sent)
    for m in sent:
        state[m["id"]] = {**m["claim"], "status": "sent", "thread": "t" + m["id"]}
    assert not {m["id"] for m in outbox(queue(day), state, me, on, [], day)[0]} & set(state)  # nobody twice

    buyer = "terms-king-surplus"
    if buyer not in state:
        state[buyer] = {"status": "sent", "sent_on": str(day), "item": next(i for i in queue(day) if i["id"] == buyer)}
    seller = next(k for k, s in state.items() if s["item"]["kind"] == "plant_email")
    words = "Yes, we are selling. How do you get paid?\n\n- 4 Haas VF-2SS mills\n- 2 Haas ST-20Y lathes\n\nJane Doe, jane@plant.example"
    assert sort_reply(state[seller]["item"]["to"], "Re: Equipment", words) == "person"
    a = draft_answer(words, state[seller]["item"])
    assert a["topics"] == ["cost", "yes"] and a["answer"]
    state[seller].update(status="replied", answered_on="2026-12-29", topics=a["topics"], **facts(a["said"], state[seller]["item"]["to"]))
    assert not [i for i in queue(day) if i["kind"].startswith("introduction")]  # no introduction before both sides agree
    assert list(nudges(state, dt.date(2027, 1, 4))) == [seller]
    state[seller]["status"] = "agreed"
    assert not [i for i in queue(day) if i["kind"].startswith("introduction")]
    state[buyer].update(status="agreed", terms="Our published schedule applies, paid within 30 days.")
    assert not [i for i in queue(day) if i["kind"].startswith("introduction")]
    approve(queue(day), state)

    first = next(i for i in queue(day) if i["kind"] == "introduction")
    company = state[seller]["item"]["companies"][0]
    assert first["id"].startswith("register-") and company not in first["body"] and "VF-2SS" in first["body"] and "[ADD" not in first["body"]
    assert any("in their words: Our published schedule" in w for w in first["why"])
    assert any("Rough guess at your fee" in w for w in first["why"])
    assert first["id"] not in {m["id"] for m in outbox(queue(day), state, me, on, [], day + dt.timedelta(1))[0]}
    state[first["id"]] = {"status": "agreed", "sent_on": "2026-12-30", "item": first}
    lead = next(i for i in queue(day) if i["id"].startswith("lead-"))
    assert company in lead["body"] and "jane@plant.example" in lead["body"] and "[ADD" not in lead["body"]
    state[lead["id"]] = {"status": "won", "sent_on": "2026-12-31", "item": lead}
    assert fees.king(250_000) == 11_000
    bill = paperwork.invoice("1", "Pat Example", "King Surplus", company, fees.king(250_000), "their schedule", day)
    assert "11,000" in bill and company in bill


def test_buyer_terms_are_kept_in_their_words(leads):
    from dealflow.answers import draft_answer, stated_terms
    said = "Hi Pat, thanks. We pay 10% of our purchase price. Payment goes out within 30 days of pickup.\nDo you want 5% or a flat fee?\nBest, Sam"
    terms = stated_terms(said)
    assert terms == "We pay 10% of our purchase price.\nPayment goes out within 30 days of pickup."
    assert stated_terms("Thanks, we'll get back to you.") == ""
    partner = {"kind": "lane_email", "role": "payer", "lane": "Equipment financing"}
    assert draft_answer("Sounds good. Do you have any clients in mind?", partner)["topics"] == ["leads"]
    assert not draft_answer("Can we set up a call?", {**partner, "lane": "Real estate wholesaling"})["answer"]
    assert "questions in my first email" not in draft_answer("Can we set up a call?", {**partner, "role": "source"})["answer"]  # the other side has its own answers


def test_molding_machines_use_the_low_published_price():
    from dealflow import value
    e = value.estimate("2 Engel 300 ton injection molding machines\n1,000 ton Milacron\n300 ton stamping press\nHusky, 90T", year=2026)
    assert e == {"resale": 2 * 40000 + 150000 + 15000, "known": 3, "lines": 4}


def test_no_email_on_us_holidays():
    pytest.importorskip("holidays")
    from dealflow.outbox import day_off
    off = [dt.date(2027, 1, 1), dt.date(2027, 1, 18), dt.date(2027, 11, 25), dt.date(2027, 11, 26), dt.date(2027, 12, 24), dt.date(2027, 7, 5), dt.date(2027, 1, 2)]
    assert all(map(day_off, off))
    assert not day_off(dt.date(2026, 12, 31)) and not day_off(dt.date(2027, 1, 19))


def test_upgrade_leads_do_not_talk_about_a_closing(leads):
    plant = {**leads[0][0], "event": "upgrade", "machinery": {"packaging"}, "news_text": "", "wish_text": "", "offer_text": "", "signal": "", "closing_date": None}
    body = drafts.plant_intro([plant], TODAY)[1]
    assert "congratulations on the investment. If the packaging machinery it replaces will be sold, I can introduce" in body
    assert "closing" not in body and "sorry" not in body


def test_contact_finder_trusts_only_the_companys_own_site():
    from dealflow import contacts
    text = ("Title: Acme contact\nURL: https://www.acmepress.com/contact\nWrite to info@acmepress.com, jane.doe@acmepress.com or press@acmepress.com\n"
            "Title: Directory\nURL: https://allbiz.example/acme\nadmin@acmepress.com sales@other.com")
    plant = {"company": "Acme Press Inc", "city": "Troy", "state": "OH"}
    own, hints, pages = contacts.find(plant, search=lambda q, n: text)
    assert own == {"info@acmepress.com": "https://www.acmepress.com/contact"} and hints == {"admin@acmepress.com": "https://allbiz.example/acme"}
    assert pages == ["https://www.acmepress.com/contact"]
    page_only = "Title: Acme\nURL: https://acmepress.com/contact-us\nForm"
    assert contacts.find(plant, search=lambda q, n: page_only, read=lambda u: "Email sales@acmepress.com")[0] == {"sales@acmepress.com": "https://acmepress.com/contact-us"}

    def down(q, n):
        raise ValueError("limit")
    with pytest.raises(ValueError):
        contacts.find(plant, search=down)
    assert not contacts.own_domain("notacme.example.com", "Acme Press Inc") and contacts.own_domain("newfrenchbakery.com", "New French Bakery (FGF Brands)")


def test_lead_finder_drops_known_seen_and_old():
    from dealflow import leads as ld
    text = "\n".join(f"Title: {t}\nURL: https://n.com/{i}\n" for i, t in enumerate((
        "Acme Press to close Troy plant", "Beta Foods closing bakery, 200 jobs", "Gamma factory closing auction", "Delta plant closing in 2019", "Weather report", "Zeta closing plant")))
    new, failed = ld.find(TODAY, {"Acme Press Inc"}, {"https://n.com/5"}, search=lambda q, n: text)
    assert new == [("Beta Foods closing bakery, 200 jobs", "https://n.com/1")] and not failed
    assert ld.find(TODAY, set(), set(), search=lambda q, n: "Title: Mill closing\nURL: https://www.rnz.co.nz/1") == ([], [])
    week = {q for d in range(7) for q in ld.queries(TODAY + dt.timedelta(d))}
    assert all(any(q.startswith(s) for q in week) for s in ld.STATES) and all(t.format(year=2027) in week for t in ld.TOPICS)

    def down(q, n):
        raise ValueError("limit")
    assert len(ld.find(TODAY, set(), set(), search=down)[1]) == 8


def test_lead_links_stay_until_done(tmp_path, monkeypatch, capsys):
    from argparse import Namespace
    from dealflow import __main__ as cli
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "load", lambda d: ([{"company": "Acme Press Inc"}], []))
    monkeypatch.setattr(cli, "load_lanes", lambda d: ([], []))
    monkeypatch.setattr(cli.leads, "find", lambda *a, **k: ([("Beta plant closing", "https://n.com/1")], []))
    monkeypatch.setattr(cli.statepages, "find", lambda *a: ([], []))
    ask = lambda **k: cli.find_leads(Namespace(**{"today": TODAY, "list": False, "done": [], **k}))
    assert ask() == 0 and ask(list=True) == 0
    assert capsys.readouterr().out.count("Beta plant closing") == 2
    assert ask(done=["https://n.com/1"]) == 0 and ask(done=["https://n.com/x"]) == 1 and ask(list=True) == 0
    assert "0 links to read" in capsys.readouterr().out


def test_short_company_names_are_pointed_out():
    from dealflow import names
    have = {"Milgard Windows and Doors", "Acme Press Inc", "General Mills"}
    assert names.maybe("Milgard", have) == ["Milgard Windows and Doors"] and not names.maybe("General Motors", have) and not names.maybe("Acme Press", have)


def test_old_property_listings_are_checked_again():
    items = [i for i in load_lanes(LIVE / "lanes")[0] if i.get("seen_on") and not i.get("hold")]
    assert items
    for i in items:
        day = dt.date.fromisoformat(i["seen_on"])
        held = lambda later: [h for h in build([], [], {}, [], day + dt.timedelta(later), [i])[1] if "listing last seen" in h["reason"]]
        assert not held(10) and len(held(11)) == 1


def test_listing_status_needs_a_clear_line():
    from dealflow.listings import status
    assert status("Active Under Contract\n$185,000") == status("Active - Pending\nBuilt 1950") == "gone"
    assert status("Active\nBuyers under contract elsewhere may write") == "live"
    assert status("Status\nACTIVE\nNice home. Sold as-is.") == "live" and status("Home\nStatus: Sold\n") == "gone"
    assert status("Being sold as is, active neighborhood") == "unclear" and status("Active\nSimilar homes\nPending") == "unclear"


def test_inbox_check_remembers_what_it_confirmed(tmp_path, monkeypatch, capsys):
    from argparse import Namespace
    from dealflow import __main__ as cli
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "load", lambda d: ([{"company": c, "email": f"info@{c}.com", "contact_url": f"https://{c}.com"} for c in ("a", "b")], [], []))
    read = []
    monkeypatch.setattr(cli, "load_lanes", lambda d: ([], []))
    monkeypatch.setattr(cli.reader, "search", lambda q, n: "nothing")
    monkeypatch.setattr(cli.reader, "read", lambda u: read.append(u) or "Write to Info@A.com")
    assert cli.check_inboxes(Namespace(today=TODAY, limit=9)) == 1 and "LOOK b" in capsys.readouterr().out
    monkeypatch.setattr(cli.reader, "search", lambda q, n: "Title: b\nReach us at info@b.com")
    cli.check_inboxes(Namespace(today=TODAY, limit=9))
    assert "2 of 2" in capsys.readouterr().out
    assert read == ["https://a.com", "https://b.com", "https://b.com"]


def test_a_dealers_list_without_the_city_still_counts_as_a_sale():
    from dealflow.auctions import hits
    page = "Title: Browse Liquidation & Auction Machinery\nURL: https://www.rtmachine.com/liquidation/\nGunlocke is closing one of its manufacturing facilities and moving all production."
    assert hits("Gunlocke (HNI Corp.)", "Wayland", page)
    assert not hits("Marks Lumber", "Clancy", page)
    assert not hits("American Wood Column Corp.", "Brooklyn", page.replace("Gunlocke", "American Seating"))


def test_wording_does_not_change_on_the_closing_day(leads):
    plant = next(p for p in leads[0] if p["event"] == "closure" and p["closing_date"] and not p.get("news_text"))
    from dealflow.drafts import plant_intro
    day = plant["closing_date"]
    assert "about the closing" in str(plant_intro([plant], day))
    assert "were due to end" in str(plant_intro([plant], day + dt.timedelta(days=14)))


def test_a_plant_listed_under_its_parent_is_noticed():
    from dealflow import names
    from dealflow.data import same_place
    have = {"Matthew Warren, LLC (MW Components)", "Fluid Routing Solutions (ParkOhio)", "Acme Press"}
    assert names.maybe("MW Components", have) == ["Matthew Warren, LLC (MW Components)"]
    assert names.maybe("Park-Ohio", have) == ["Fluid Routing Solutions (ParkOhio)"]
    row = lambda name, **k: {"company": name, "city": "Logansport", "state": "IN", "email": "", "source_url": "https://a.com/1", "employees": 95, **k}
    assert len(same_place([row("A"), row("B", source_url="https://b.com/2")])) == 1
    assert not same_place([row("A"), row("B", source_url="https://b.com/2", employees=40)]) and not same_place([row("A"), row("B", city="Gary")])


def test_press_inboxes_are_skipped_unless_the_page_gives_them_for_other_questions():
    from dealflow.data import usable_email
    assert not usable_email({"email": "communications@timken.com"}) and not usable_email({"email": "media@edgewell.com"})
    assert usable_email({"email": "corporate.communications@edgewell.com"})


def test_a_new_plant_does_not_rewrite_every_buyer():
    from dealflow.__main__ import worth_writing
    old = {"kind": "buyer_terms", "score": 199, "why": ["Fits 98 of 99 plants", "10%"], "body": "x"}
    assert not worth_writing(old, {**old, "score": 201, "why": ["Fits 100 of 101 plants", "10%"]})
    assert worth_writing(old, {**old, "body": "y"}) and worth_writing(old, {**old, "why": ["Fits 98 of 99 plants", "5%"]}) and worth_writing(old, {**old, "score": 249})


def test_every_command_can_explain_itself():
    import re, subprocess, sys
    run = lambda *a: subprocess.run([sys.executable, "-m", "dealflow", *a, "--help"], cwd=HERE.parent, capture_output=True, text=True)
    commands = re.search(r"\{(.*?)\}", run().stdout)[1].split(",")
    for c in commands:
        assert run(c).returncode == 0, c
