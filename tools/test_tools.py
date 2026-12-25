#!/usr/bin/env python3
"""Offline tests of the tools and the importers: every source is a fake, and publishing goes to a throwaway remote.

  python3 -I -B tools/test_tools.py
"""
import datetime as dt, importlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, release, update  # noqa: E402
from common import FetchError, NeedsHuman  # noqa: E402

D = dt.date


def fake(pages):
    """A fetch that serves pages ({url: bytes}); any other url is a 404."""
    def fetch(url, tries=3, missing=False):
        if url in pages:
            return pages[url]
        if missing:
            return None
        raise FetchError(f"couldn't fetch {url} (HTTP 404)")
    return fetch


def data_rows(region, years):
    """The rows of data/<region>.tsv in years, as update.py writes them."""
    _, header, rows = update.split(os.path.join(build.ROOT, "data", f"{region}.tsv"))
    return header, sorted(t for t in rows if int(t[0][:4]) in years)


def as_of_2026(root):
    """Make a copy's data what it was at the end of 2026: 2026 and 2027, nothing retired. The tests then hold
    however many years data/ grows."""
    for f in os.listdir(os.path.join(root, "data")):
        path = os.path.join(root, "data", f)
        prefix, header, rows = update.split(path)
        prefix = [l for l in prefix if not l.startswith("# retired\t")]
        update.write(path, "\n".join(prefix + ["\t".join(header)] + ["\t".join(t) for t in rows if t[0] < "2028"]) + "\n")
    saved, build.ROOT = build.ROOT, root
    build.write()
    build.ROOT = saved


import hk  # noqa: E402


def hk_feed(events):
    return json.dumps({"vcalendar": [{"vevent": [{"dtstart": [s, {"value": "DATE"}], "dtend": [e, {"value": "DATE"}],
                                                  "summary": n} for s, e, n in events]}]}).encode("utf-8-sig")


class HongKong(unittest.TestCase):
    def test_rows(self):
        fetch = fake({hk.FEEDS["en"]: hk_feed([("20280101", "20280102", "The first day of January"),
                                               ("20280126", "20280127", "Lunar New Year\u2019s Day")]),
                      hk.FEEDS["zh-Hant"]: hk_feed([("20280101", "20280102", "一月一日"),
                                                    ("20280126", "20280127", "農曆年初一")])})
        rows = hk.load({2028}, fetch)[2028]
        self.assertEqual([r["id"] for r in rows], ["2028-first-day-of-january", "2028-lunar-new-years-day"])
        self.assertEqual((rows[1]["en"], rows[1]["zh-Hant"]), ("Lunar New Year's Day", "農曆年初一"))

    def test_languages_disagree(self):
        fetch = fake({hk.FEEDS["en"]: hk_feed([("20280101", "20280102", "The first day of January")]),
                      hk.FEEDS["zh-Hant"]: hk_feed([("20280102", "20280103", "一月一日")])})
        with self.assertRaises(NeedsHuman):
            hk.load({2028}, fetch)


class Update(unittest.TestCase):
    """update.run on a copy of the repo, with Hong Kong's feeds faked."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        for d in ("data", "calendars"):
            shutil.copytree(os.path.join(build.ROOT, d), os.path.join(self.root, d))
        as_of_2026(self.root)
        self.saved = build.ROOT, update.fetch
        build.ROOT = self.root

    def tearDown(self):
        build.ROOT, update.fetch = self.saved
        shutil.rmtree(self.root)

    def files(self):
        out = {}
        for d in ("data", "calendars"):
            for f in os.listdir(os.path.join(self.root, d)):
                with open(os.path.join(self.root, d, f), "rb") as fh:
                    out[f] = fh.read()
        return out

    def feeds(self, change=lambda events: events):
        _, rows = data_rows("hk", {2026, 2027})
        en = [(t[1].replace("-", ""), (D.fromisoformat(t[1]) + dt.timedelta(1)).strftime("%Y%m%d"), t[4]) for t in rows]
        zh = [(s, e, t[5]) for (s, e, _), t in zip(en, rows)]
        return {hk.FEEDS["en"]: hk_feed(change(en)), hk.FEEDS["zh-Hant"]: hk_feed(change(zh))}

    def run_hk(self, today, change=lambda events: events, dry=False):
        update.fetch = fake(self.feeds(change))
        return update.run(D.fromisoformat(today), ["hk"], dry)

    def fails(self, out, text, before):
        """A run that failed says why, and wrote nothing at all."""
        self.assertEqual(len(out["failures"]), 1, out["failures"])
        self.assertIn(text, out["failures"][0]["error"])
        self.assertEqual(self.files(), before)

    def test_unchanged(self):
        before = self.files()
        out = self.run_hk("2026-12-18")
        self.assertEqual((out["commits"], out["failures"], out["changed"]), ([], [], False))
        self.assertEqual(self.files(), before)

    def move(self, events):  # National Day 2027 a day later
        return [(("20271002", "20271003", n) if s == "20271001" else (s, e, n)) for s, e, n in events]

    def test_moved_date_retires_uids(self):
        out = self.run_hk("2026-12-18", self.move)
        self.assertEqual(out["commits"][0]["message"], "fix(hk): 2027 corrected per the 1823 feeds")
        text = self.files()["hk.tsv"].decode()
        self.assertEqual(text.count("# retired\t"), 2)  # one UID per language
        self.assertIn("2027-national-day\t2027-10-02\t", text)
        self.assertIn(b"20271002", self.files()["hk-en.ics"])
        self.run_hk("2026-12-19")  # and back: its first UID is made again, the other retired in turn
        text = self.files()["hk.tsv"].decode()
        made = set(re.findall(r"UID:(\S+)", self.files()["hk-en.ics"].decode()))
        self.assertFalse(made & set(re.findall(r"# retired\t(\S+)", text)))

    def test_check_writes_nothing(self):
        before = self.files()
        self.assertTrue(self.run_hk("2026-12-18", self.move, dry=True)["changed"])
        self.assertEqual(self.files(), before)

    def test_past_years_stay(self):
        """In 2027 the feed no longer has 2026, or has it changed: 2026 stays as it was."""
        before = self.files()
        for change in (lambda ev: [e for e in ev if e[0] > "2027"], lambda ev: [e for e in ev if e[0] != "20261001"]):
            self.assertEqual(self.run_hk("2027-02-01", change)["failures"], [])
            self.assertEqual(self.files(), before)

    def test_overdue(self):
        before = self.files()
        out = self.run_hk("2027-07-14")
        self.assertEqual(out["failures"], [])
        self.assertIn("2028 isn't published yet; expected by 2027-07-15", out["summary"])
        self.fails(self.run_hk("2027-07-15"), "2028 isn't published", before)

    def test_source_down(self):
        before = self.files()
        update.fetch = fake({})
        out = update.run(D(2026, 12, 18), ["hk"])
        self.fails(out, "couldn't fetch", before)
        self.assertTrue(out["failures"][0]["fetch"])

    def test_empty_feed(self):
        before = self.files()
        self.fails(self.run_hk("2026-12-18", lambda ev: []), "no longer lists 2026, 2027", before)

    def test_year_vanished(self):
        before = self.files()
        self.fails(self.run_hk("2026-12-18", lambda ev: [e for e in ev if e[0] < "2027"]), "no longer lists 2027", before)

    def test_year_shrank(self):
        before = self.files()
        self.fails(self.run_hk("2026-12-18", lambda ev: ev[:-3]), "looks incomplete", before)

    def test_page_instead_of_feed(self):
        """A 200 that isn't the source: OPM's address gives a web page, holiday-cn's files are gone."""
        before = self.files()
        update.fetch = lambda url, tries=3, missing=False: b"<html>We moved</html>"
        self.fails(update.run(D(2026, 12, 18), ["us"]), "no longer lists", before)
        update.fetch = fake({})
        self.fails(update.run(D(2026, 12, 18), ["cn"]), "no longer lists 2026, 2027", before)

    def test_importer_breaks(self):
        """Whatever an importer raises is a failure that names it, not a bare traceback."""
        before = self.files()

        def broken(url, tries=3, missing=False):
            raise ZeroDivisionError("oops")
        update.fetch = broken
        self.fails(update.run(D(2026, 12, 18), ["hk"]), "the importer broke at test_tools.py:", before)

    def test_refuses_github(self):
        """The monthly check passes over Quebec's refusal, but nothing else about it, and no other source's."""
        today = D(2026, 12, 18)
        update.fetch = fake({})
        out = update.run(today, ["ca-qc", "ca-on"], True, on_github=True)
        self.assertEqual(([f["region"] for f in out["failures"]], [f["region"] for f in out["skipped"]]), (["ca-on"], ["ca-qc"]))
        self.assertIn("Not checked from here", out["summary"])
        self.assertEqual(len(update.run(today, ["ca-qc"], True)["failures"]), 1)
        update.fetch = lambda url, tries=3, missing=False: b"<html>We moved</html>"
        self.assertEqual(len(update.run(today, ["ca-qc"], True, on_github=True)["failures"]), 1)

    def test_one_failure_stops_all(self):
        """Hong Kong changed and Ontario is down: neither is written."""
        before = self.files()
        update.fetch = fake(self.feeds(self.move))
        out = update.run(D(2026, 12, 18), ["hk", "ca-on"])
        self.assertTrue(out["changed"])
        self.fails(out, "couldn't fetch", before)

    def test_exit_status(self):
        code = ("import sys; sys.path[:0] = [%r, %r]; import update; f = %s; update.run = lambda *a: {'summary': '', "
                "'failures': [{'region': 'x', 'error': 'e'}] if f == 1 else [], 'commits': [{'region': 'x'}] if f else []}; "
                "update.main()")
        for state, flag, status in ((0, [], 0), (2, [], 0), (1, [], 1), (0, ["--check"], 0), (2, ["--check"], 2), (1, ["--check"], 1)):
            r = subprocess.run([sys.executable, "-I", "-B", "-c", code % (HERE, os.path.join(HERE, "sources"), state), *flag],
                               capture_output=True)
            self.assertEqual(r.returncode, status, (state, flag, r.stderr))


import us  # noqa: E402


def opm(events):
    body = "".join(f"BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:{d}\r\nSUMMARY:{n}\r\nEND:VEVENT\r\n" for d, n in events)
    return f"BEGIN:VCALENDAR\r\n{body}END:VCALENDAR\r\n".encode()


class UnitedStates(unittest.TestCase):
    def test_reproduces_data(self):
        """OPM's dates (the observed day only) give back data/us.tsv, observed rows and all."""
        header, rows = data_rows("us", {2026, 2027, 2028})
        listed = [(t[1].replace("-", ""), t[4].replace(" (observed)", "").replace(",", "\\,"))
                  for t in rows if t[3] == "observed" or not any(o[0] == t[0] + "-observed" for o in rows)]
        listed.append(("20290120", "Inauguration Day"))
        got = us.load({2026, 2027, 2028}, fake({us.FEED: opm(listed)}))
        self.assertEqual(sorted(update.as_tuple(header, r) for y in got.values() for r in y), rows)

    def test_breaks_the_rule(self):
        with self.assertRaises(NeedsHuman):  # Labor Day 2028 is 09-04
            us.load({2028}, fake({us.FEED: opm([("20280905", "Labor Day")])}))

    def test_unknown_holiday(self):
        with self.assertRaises(NeedsHuman):
            us.load({2028}, fake({us.FEED: opm([("20280301", "Some New Day")])}))

    def test_no_date(self):
        with self.assertRaisesRegex(NeedsHuman, "without a date"):
            us.load({2028}, fake({us.FEED: b"BEGIN:VEVENT\r\nSUMMARY:Labor Day\r\nEND:VEVENT\r\n"}))

    def test_year_incomplete(self):
        with self.assertRaises(NeedsHuman):
            us.load({2028}, fake({us.FEED: opm([("20280117", "Birthday of Martin Luther King\\, Jr.")])}))


import ca, canada  # noqa: E402,E401


def code(en=ca.EXPECTED["en"], fr=ca.EXPECTED["fr"]):
    """The Code's XML, as much of it as the importer reads."""
    return fake({ca.XML["en"]: f"<Text>{ca.TERM['en']} {en.replace(chr(39), chr(0x2019))}</Text>".encode(),
                 ca.XML["fr"]: f"<Text>{ca.TERM['fr']} {fr.replace('1er', '1<Sup>er</Sup>')}</Text>".encode()})


class Canada(unittest.TestCase):
    def test_reproduces_data(self):
        header, rows = data_rows("ca", {2026, 2027, 2028, 2029, 2030})
        got = ca.load({2026, 2027, 2028, 2029, 2030}, code())
        self.assertEqual(sorted(update.as_tuple(header, r) for y in got.values() for r in y), rows)

    def test_christmas_on_sunday(self):
        """2022: Boxing Day is Monday, so Christmas is observed Tuesday."""
        observed = {r["id"]: r["start"] for r in canada.year(ca.HOLIDAYS, 2022) if r["kind"] == "observed"}
        self.assertEqual(observed["2022-christmas-observed"], D(2022, 12, 27))
        self.assertEqual(canada.year(ca.HOLIDAYS, 2022)[2]["start"], D(2022, 5, 23))  # Victoria Day, the Monday before 25 May

    def test_list_changed(self):
        with self.assertRaises(NeedsHuman):
            ca.load({2029}, code(en=ca.EXPECTED["en"].replace("Boxing Day", "Boxing Day, Easter Monday")))


    def test_since(self):
        """A holiday isn't in the years before it began."""
        self.assertNotIn("2020-truth-reconciliation", [r["id"] for r in canada.year(ca.HOLIDAYS, 2020)])
        self.assertIn("2021-truth-reconciliation", [r["id"] for r in canada.year(ca.HOLIDAYS, 2021)])


on, bc, ab, qc = (importlib.import_module(f"ca-{p}") for p in ("on", "bc", "ab", "qc"))
YEARS = {2026, 2027, 2028, 2029, 2030}


def ontario(text=on.EXPECTED, state="current"):
    content = f"<p>“premium pay” means x;</p><p>“public holiday” {text.replace(chr(39), chr(0x2019))} (“jour férié”)</p>"
    return fake({on.API: json.dumps({"state": state, "content": content}).encode()})


def bc_laws(text=bc.EXPECTED):
    return fake({bc.XML: f"<bcl:text>\n <in:term>statutory holiday</in:term> {text}</bcl:text>".encode()})


def alberta(change=lambda page: page):
    """alberta.ca's two tables, as printed in December 2026."""
    rows = [("New Year’s Day", "January 1", "January 1", "January 1", "January 1"),
            ("Alberta Family Day", "Third Monday in February", "February 16", "February 15", "February 21"),
            ("Good Friday", "Friday before Easter", "April 3", "March 26", "April 14"),
            ("Victoria Day", "Monday before May 25", "May 18", "May 24", "May 22"),
            ("Canada Day", ab.CANADA_DAY, "July 1", "July 1", "July 1"),
            ("Labour Day", "September 1", "September 7", "September 6", "September 4"),
            ("Thanksgiving Day", "Second Monday in October", "October 12", "October 11", "October 9"),
            ("Remembrance Day", "November 11", "November 11", "November 11", "November 11"),
            ("Christmas Day", "December 25", "December 25", "December 25", "December 25")]
    head = "".join(f"<th>{c}</th>" for c in ("General holiday", "Date", "2026", "2027", "2028"))
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    page = (f"<h2>General holidays in Alberta</h2><div><table class='table'><thead><tr>{head}</tr></thead><tbody>{body}"
            "</tbody></table></div><h2>Optional general holidays</h2><table><tr><td>Heritage Day</td></tr></table>")
    return fake({ab.PAGE: change(page).encode()})


def cnesst(items=qc.EXPECTED):
    return fake({qc.PAGE: ("<p>Les jours fériés sont&nbsp;:</p><ul>" + "".join(
        f"<li data-x='1'>{i.replace(chr(39), chr(0x2019)).replace(' ou ', ' <strong>ou</strong> ')}<br>&nbsp;</li>" for i in items)
        + "</ul>").encode()})


class Provinces(unittest.TestCase):
    def test_reproduce_data(self):
        for name, mod, fetch in (("ca-on", on, ontario()), ("ca-bc", bc, bc_laws()), ("ca-ab", ab, alberta()), ("ca-qc", qc, cnesst())):
            header, rows = data_rows(name, YEARS)
            got = mod.load(YEARS, fetch)
            self.assertEqual(sorted(update.as_tuple(header, r) for y in got.values() for r in y), rows, name)

    def test_canada_day_on_sunday(self):
        """1 July 2029 is a Sunday: 2 July where the source says so, and nowhere else."""
        for mod, fetch, moved in ((on, ontario(), False), (bc, bc_laws(), False), (ab, alberta(), True), (qc, cnesst(), True)):
            observed = [r["start"] for r in mod.load(YEARS, fetch)[2029] if r["kind"] == "observed"]
            self.assertEqual(observed, [D(2029, 7, 2)] if moved else [], mod.__name__)

    def test_list_changed(self):
        for mod, fetch in ((on, ontario(on.EXPECTED.replace("8. December 26.", "8. December 26. 8.1 September 30."))),
                           (on, ontario(state="historical")), (on, fake({on.API: b"<html></html>"})),
                           (bc, bc_laws(bc.EXPECTED.replace("Christmas Day", "Christmas Day, Boxing Day"))),
                           (ab, alberta(lambda p: p.replace("then it is July 2", "then it is July 3"))),
                           (ab, alberta(lambda p: p.replace("<td>Good Friday</td>", "<td>Easter Friday</td>"))),
                           (ab, alberta(lambda p: p.replace("<h2>General", "<h2>Public"))),
                           (qc, cnesst(qc.EXPECTED[:-1])), (qc, fake({qc.PAGE: b"<html></html>"}))):
            with self.assertRaises(NeedsHuman):
                mod.load(YEARS, fetch)

    def test_alberta_prints_another_date(self):
        with self.assertRaisesRegex(NeedsHuman, "prints Labour Day 2027 as September 13"):
            ab.load(YEARS, alberta(lambda p: p.replace("September 6", "September 13")))
        with self.assertRaisesRegex(NeedsHuman, "doesn't print 2029"):
            ab.load({2029, 2030}, alberta())


import cn  # noqa: E402

NOTICE_URL = "https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm"
# The 2027 notice (国办发明电〔2026〕10号) as its page has it, less the page around it.
NOTICE = """<html><head><script>var x = "一、假：";</script></head><body><h1>国务院办公厅关于2027年部分节假日安排的通知</h1>
<p>各省、自治区、直辖市人民政府，国务院各部委、各直属机构：</p>
<p>经国务院批准，现将2027年元旦、春节、清明节、劳动节、端午节、中秋节和国庆节放假调休日期的具体安排通知如下。</p>
<p><strong>一、元旦：</strong>1月1日（周五）至3日（周日）放假，共3天。</p>
<p><strong>二、春节：</strong>2月5日（农历除夕、周五）至13日（农历正月初八、周六）放假调休，共9天。1月31日（周日）、2月14日（周日）上班。</p>
<p><strong>三、清明节：</strong>4月3日（周六）至5日（周一）放假，共3天。</p>
<p><strong>四、劳动节：</strong>5月1日（周六）至5日（周三）放假调休，共5天。5月8日（周六）上班。</p>
<p><strong>五、端午节：</strong>6月9日（周三）放假，共1天。</p>
<p><strong>六、中秋节：</strong>9月15日（周三）放假，共1天。</p>
<p><strong>七、国庆节：</strong>10月1日（周五）至7日（周四）放假调休，共7天。9月26日（周日）、10月9日（周六）上班。</p>
<p>鼓励单位和个人结合落实带薪年休假等制度，实际形成较长假期。</p></body></html>"""


def china(notice=NOTICE, drop=None):
    """holiday-cn's 2027.json, built from data/cn.tsv, and the notice."""
    _, rows = data_rows("cn", {2027})
    days = [{"name": "x", "date": str(D.fromisoformat(t[1]) + dt.timedelta(i)), "isOffDay": t[3] == "holiday"}
            for t in rows for i in range(int(t[2]))]
    days = [d for d in days if d["date"] != drop]
    listed = json.dumps({"year": 2027, "papers": [NOTICE_URL], "days": days}).encode()
    return fake({cn.HOLIDAY_CN.format(year=2027): listed, NOTICE_URL: notice.encode()})


class China(unittest.TestCase):
    def test_reproduces_data(self):
        header, rows = data_rows("cn", {2027})
        got = cn.load({2027, 2028}, china())
        self.assertEqual(list(got), [2027])  # 2028.json isn't out: not published
        self.assertEqual(sorted(update.as_tuple(header, r) for r in got[2027]), rows)

    def test_wrong_weekday(self):
        with self.assertRaises(NeedsHuman):
            cn.load({2027}, china(NOTICE.replace("6月9日（周三）", "6月9日（周四）")))

    def test_unreadable_sentence(self):
        with self.assertRaises(NeedsHuman):
            cn.load({2027}, china(NOTICE.replace("共1天。</p>\n<p><strong>六", "共1天。另行通知。</p>\n<p><strong>六")))

    def test_count_off(self):
        with self.assertRaises(NeedsHuman):
            cn.load({2027}, china(NOTICE.replace("放假调休，共9天", "放假调休，共8天")))

    def test_holiday_cn_disagrees(self):
        with self.assertRaises(NeedsHuman):
            cn.load({2027}, china(drop="2027-05-08"))


class Release(unittest.TestCase):
    def test_changes(self):
        """A new year is one line; a date moved or a title changed is spelled out."""
        name, meta = "hk-en.ics", {"region": "HK"}
        cal = {"column": "en", "lang": "en", "name": "x"}

        def text(*rows):
            return build.calendar(meta, cal, [{"id": i, "start": D.fromisoformat(s), "days": 1, "kind": "holiday", "en": n}
                                              for i, s, n in rows])
        old = {name: text(("2027-a", "2027-01-01", "A, b"), ("2027-c", "2027-03-01", "C"))}
        new = {name: text(("2027-a", "2027-01-01", "A; b"), ("2027-c", "2027-03-02", "C"), ("2028-a", "2028-01-01", "A"))}
        self.assertEqual(release.changes(old, new), [(name, [
            "2028 added: 1 events", "**changed:** 2027-01-01 A, b → 2027-01-01 A; b", "**removed:** 2027-03-01 C",
            "added: 2027-03-02 C"])])
        self.assertEqual(release.changes(old, old), [])
        self.assertEqual(release.changes(old, {}), [(name, ["**calendar removed**"])])

    def test_order(self):
        names = ["v2027.01.02", "v2027.01.02.10", "v2027.01.02.2", "v2026.12.31"]
        self.assertEqual(sorted(names, key=release.order), ["v2026.12.31", "v2027.01.02", "v2027.01.02.2", "v2027.01.02.10"])

    def test_forms_list_everything(self):
        """The issue forms offer every region and every calendar."""
        forms = os.path.join(build.ROOT, ".github", "ISSUE_TEMPLATE")
        with open(os.path.join(forms, "4-import-problem.yml"), encoding="utf-8") as f:
            self.assertEqual(sorted(re.findall(r"- calendars/(\S+)", f.read())), sorted(build.outputs()))
        regions = sorted(f[:-4] for f in os.listdir(os.path.join(build.ROOT, "data")))
        for form in ("1-wrong-holiday.yml", "2-new-year.yml"):
            with open(os.path.join(forms, form), encoding="utf-8") as f:
                self.assertEqual(sorted(re.findall(r"\(([a-z-]+)\)", re.search(r"options: \[Canada.*", f.read())[0])), regions)


# Runs tools/publish.py in the copy, with every source giving back what data/ has, or National Day 2027 a day later.
PUBLISH = """
import importlib, sys
here, change, answers = sys.argv[1], sys.argv[2], sys.argv[3].split("|")
sys.argv[1:] = sys.argv[4:]
sys.path[:0] = [here, here + "/sources"]
import build, publish, update
import datetime as dt
def loader(name):
    def load(years, fetch):
        out = {}
        for r in build.read(f"{build.ROOT}/data/{name}.tsv")[1]:
            if change == "down" and name == "us":
                raise update.FetchError("couldn't fetch it")
            if change == "move" and r["id"] == "2027-national-day" and name == "hk":
                r["start"] = dt.date(2027, 10, 2)
            if int(r["id"][:4]) in years:
                out.setdefault(int(r["id"][:4]), []).append(r)
        return out
    return load
for name in ("ca", "ca-on", "ca-bc", "ca-ab", "ca-qc", "us", "hk", "cn"):
    importlib.import_module(name).load = loader(name)
class Day(dt.date):
    @classmethod
    def today(cls):
        return dt.date(2026, 12, 30)
publish.dt = type("dt", (), {"date": Day})
publish.tested = publish.alarm = lambda: None
publish.compared = lambda: "none"
publish.ask = lambda q: answers.pop(0)
publish.main()
"""


@unittest.skipUnless(shutil.which("git") and shutil.which("ssh-keygen"), "needs git and ssh-keygen")
class Publish(unittest.TestCase):
    """tools/publish.py in a copy of the repo with its own key, pushing to a bare repository beside it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.repo, self.remote = os.path.join(self.dir, "repo"), os.path.join(self.dir, "remote.git")
        for d in ("data", "calendars", "tools"):
            shutil.copytree(os.path.join(build.ROOT, d), os.path.join(self.repo, d), ignore=shutil.ignore_patterns("__pycache__"))
        as_of_2026(self.repo)
        os.mkdir(os.path.join(self.repo, "reviews"))
        os.mkdir(os.path.join(self.repo, ".github"))
        key = os.path.join(self.dir, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        with open(key + ".pub") as f:
            self.signer = "a@example.com " + " ".join(f.read().split()[:2]) + "\n"
        update.write(os.path.join(self.repo, ".github", "allowed_signers"), self.signer)
        # Only this configuration: never the machine's own identity, keys or hooks.
        update.write(os.path.join(self.dir, "gitconfig"), "[user]\nname = a\nemail = a@example.com\n"
                     f"signingkey = {key}.pub\n[gpg]\nformat = ssh\n[gpg \"ssh\"]\n"
                     f"allowedSignersFile = {self.repo}/.github/allowed_signers\n[init]\ndefaultBranch = main\n")
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SSH_"))},
                    "GIT_CONFIG_GLOBAL": os.path.join(self.dir, "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True, env=self.env)
        self.git("init", "-q")
        self.git("remote", "add", "origin", self.remote)
        self.git("add", ".")
        self.git("commit", "-q", "-m", "chore(repo): start")
        self.git("push", "-q", "origin", "main")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def git(self, *args, where=None):
        return subprocess.run(["git", "-C", where or self.repo, *args], check=True, capture_output=True, text=True, env=self.env).stdout

    def publish(self, change="same", answers="yes|", *args):
        return subprocess.run([sys.executable, "-I", "-B", "-c", PUBLISH, os.path.join(self.repo, "tools"), change, answers, *args],
                              capture_output=True, text=True, env=self.env, cwd=self.dir)

    def test_publish(self):
        first = self.publish()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.git("tag", where=self.remote).split(), ["v2026.12.30"])
        again = self.publish()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("Nothing to publish", again.stdout)

        head = self.git("rev-parse", "HEAD")
        no = self.publish("move", "no")
        self.assertIn("Not published", no.stderr)
        down = self.publish("down")
        self.assertIn("FAILED us", down.stderr)
        self.assertIn("Nothing to publish", self.publish("down", "", "--only", "hk,ca").stdout)
        self.assertEqual((no.returncode, down.returncode, self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")), (1, 1, "", head))

        moved = self.publish("move", "yes|a note")
        self.assertEqual(moved.returncode, 0, moved.stderr)
        self.assertEqual(self.git("log", "-2", "--format=%s", where=self.remote).splitlines(),
                         ["docs(reviews): 2026-12-30 review", "fix(hk): 2027 corrected per the 1823 feeds"])
        self.assertEqual(set(self.git("log", "-2", "--format=%G?", "main").split()), {"G"})
        with open(os.path.join(self.repo, "reviews", "2026-12-30.md"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("a note", log)
        self.assertIn("**removed:** 2027-10-01 National Day", log)
        tools = os.path.join(self.repo, "tools")
        notes = subprocess.run([sys.executable, "-I", "-B", os.path.join(tools, "release.py"), "notes", "v2026.12.30.2"],
                               capture_output=True, text=True, env=self.env)
        self.assertIn("Changes since v2026.12.30\n", notes.stdout)
        self.assertIn("added: 2027-10-02 National Day", notes.stdout)
        out, web = os.path.join(self.dir, "assets"), os.path.join(self.dir, "web")
        for args in (["release.py", "assets", "v2026.12.30.2", out], ["website.py", "v2026.12.30.2", out, web]):
            r = subprocess.run([sys.executable, "-I", "-B", os.path.join(tools, args[0]), *args[1:]], capture_output=True, text=True, env=self.env)
            self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(web, "index.html"), encoding="utf-8") as f:
            page = f.read()
        for name in build.outputs():
            self.assertIn(f'webcal://justin13888.github.io/holiday-calendars/{name}"', page)
            self.assertTrue(os.path.exists(os.path.join(web, name)))

    def test_push_fails_then_resumes(self):
        hook = os.path.join(self.remote, "hooks", "pre-receive")
        update.write(hook, "#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        r = self.publish("move")
        self.assertEqual(r.returncode, 1)
        self.assertIn("The push failed", r.stderr)
        self.assertEqual(self.git("tag", where=self.remote), "")
        os.remove(hook)
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.git("rev-parse", "main", where=self.remote), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("tag", where=self.remote).split(), ["v2026.12.30"])

    def test_refuses(self):
        update.write(os.path.join(self.repo, "stray"), "x")
        self.assertIn("working tree has changes", self.publish().stderr)
        os.remove(os.path.join(self.repo, "stray"))
        update.write(os.path.join(self.repo, ".github", "allowed_signers"), "# none\n")
        self.git("commit", "-q", "-am", "chore(repo): no keys")
        self.assertIn("isn't in .github/allowed_signers", self.publish().stderr)
        self.assertEqual(self.git("tag"), "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
