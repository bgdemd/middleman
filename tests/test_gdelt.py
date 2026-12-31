"""Plant closings from GDELT's news files, with made-up files. No network."""
import datetime as dt
import io
import urllib.error
import zipfile

from dealflow import gdelt

NOON = dt.datetime(2027, 1, 5, 12)


def news(*stories):
    lines = []
    for title, url, places in stories:
        row = [""] * 27
        row[gdelt.URL], row[gdelt.PLACES], row[gdelt.EXTRAS] = url, places, f"<PAGE_LINKS>x</PAGE_LINKS><PAGE_TITLE>{title}</PAGE_TITLE>"
        lines.append("\t".join(row))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("x.gkg.csv", "\n".join(lines))
    return out.getvalue()


OHIO, CHINA = "3#Lima, Ohio, United States#US#USOH##40.7#-84.1#1#5", "1#China#CH#CH##35#105#CH#9"
FILE = news(("Acme Press plant in Lima to close, affecting 120 jobs", "https://news.com/1", OHIO), ("Beta &amp; Sons to shut down factory, move production", "https://news.com/2", OHIO),
            ("Beta &amp; Sons to shut down factory, move production | Other Site", "https://other.com/2", OHIO), ("Toy factory closes", "https://news.com/3", CHINA),
            ("Coal power plant to close", "https://news.com/4", OHIO), ("Mill Road closed after crash", "https://news.com/5", OHIO), ("Gamma plant closing", "https://news.com/6", OHIO))


def test_only_new_american_plant_closings_are_kept_and_each_once():
    look = lambda have, seen: gdelt.find(NOON - dt.timedelta(minutes=15), NOON, have, seen, get=lambda m: FILE)
    new, failed = look({"Gamma"}, {})
    assert not failed and [u for _, u in new] == ["https://news.com/1", "https://news.com/2"] and new[1][0].startswith("Beta & Sons")
    assert [u for _, u in look({"Gamma"}, {"https://else.com": {"title": "Beta & Sons to shut down factory, move production - Else"}})[0]] == ["https://news.com/1"]


def test_every_quarter_hour_is_read_once_and_two_weeks_at_most():
    first, second = list(gdelt.moments(NOON - dt.timedelta(hours=1), NOON)), list(gdelt.moments(NOON, NOON + dt.timedelta(minutes=50)))
    assert len(first) == 4 and first[-1] == NOON and second[0] == NOON + gdelt.STEP and len(second) == 3
    asked = []
    gdelt.find(NOON - dt.timedelta(days=90), NOON, set(), {}, get=lambda m: asked.append(m) or news())
    assert len(asked) == 14 * 96


def test_a_gap_in_the_files_is_normal_but_an_outage_is_reported():
    def answer(code):
        def get(moment):
            raise urllib.error.HTTPError("https://x.com", code, "no", None, None)
        return gdelt.find(NOON - dt.timedelta(hours=1), NOON, set(), {}, get=get)
    assert answer(404) == ([], []) and "4 of 4" in answer(503)[1][0]
    assert gdelt.find(NOON - dt.timedelta(hours=1), NOON, set(), {}, get=lambda m: b"not a zip")[1]


def test_closing_hospitals_are_marked_for_the_medical_lane():
    stories = news(("Lima Medical Center to close in March", "https://news.com/7", OHIO), ("Lima hospital closing its maternity unit", "https://news.com/8", OHIO),
                   ("Animal hospital closed for 2 days", "https://news.com/9", OHIO), ("Lima hospital hires a new chief", "https://news.com/10", OHIO))
    new = gdelt.find(NOON - gdelt.STEP, NOON, set(), {}, get=lambda m: stories)[0]
    assert new == [("Medical: Lima Medical Center to close in March", "https://news.com/7")]
    assert not gdelt.find(NOON - gdelt.STEP, NOON, set(), {"https://else.com": {"title": new[0][0]}}, get=lambda m: stories)[0]


def test_news_about_a_plant_on_file_is_shown():
    plants = [{"company": "Gamma Foods, Inc.", "city": "Lima", "state": "OH", "source_url": "https://news.com/old"}, {"company": "Identity Group", "city": "Erie", "state": "PA"}, {"company": "Blade", "city": "Erie", "state": "PA"}]
    stories = news(("Buyer found for Gamma Foods in Lima", "https://news.com/11", OHIO), ("Gamma Foods to close", "https://news.com/old", OHIO), ("Thieves sold identity data", "https://news.com/12", OHIO),
                   ("Saw blade maker holds a sale", "https://news.com/13", OHIO), ("Gamma Foods wins a prize", "https://news.com/14", OHIO))
    look = lambda seen: gdelt.find(NOON - gdelt.STEP, NOON, {p["company"] for p in plants}, seen, plants, get=lambda m: stories)[0]
    assert look({}) == [("News of Gamma Foods, Inc., Lima: Buyer found for Gamma Foods in Lima", "https://news.com/11")]
    assert not look({"https://else.com": {"title": look({})[0][0]}})
