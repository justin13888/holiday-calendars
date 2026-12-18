#!/usr/bin/env python3
"""Offline tests of tools/update.py and its importers: every source is a fake, so nothing is fetched.

  python3 -I -B tools/test_tools.py
"""
import datetime as dt, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, update  # noqa: E402
from common import NeedsHuman  # noqa: E402

D = dt.date


def fake(pages):
    """A fetch that serves pages ({url: bytes}); any other url is a 404."""
    def fetch(url, tries=3, missing=False):
        if url in pages:
            return pages[url]
        if missing:
            return None
        raise NeedsHuman(f"couldn't fetch {url} (HTTP 404): read it by hand")
    return fetch


def data_rows(region, years):
    """The rows of data/<region>.tsv in years, as update.py writes them."""
    _, header, rows = update.split(os.path.join(build.ROOT, "data", f"{region}.tsv"))
    return header, sorted(t for t in rows if int(t[0][:4]) in years)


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
    """update.region on a copy of the repo, with Hong Kong's feeds faked."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        for d in ("data", "calendars"):
            shutil.copytree(os.path.join(build.ROOT, d), os.path.join(self.root, d))
        self.saved = build.ROOT, update.fetch
        build.ROOT = self.root

    def tearDown(self):
        build.ROOT, update.fetch = self.saved
        shutil.rmtree(self.root)

    def run_hk(self, today, change=None):
        _, rows = data_rows("hk", {2026, 2027})
        en = [(t[1].replace("-", ""), (D.fromisoformat(t[1]) + dt.timedelta(1)).strftime("%Y%m%d"), t[4]) for t in rows]
        zh = [(s, e, t[5]) for (s, e, _), t in zip(en, rows)]
        if change:
            en, zh = change(en), change(zh)
        update.fetch = fake({hk.FEEDS["en"]: hk_feed(en), hk.FEEDS["zh-Hant"]: hk_feed(zh)})
        out = {"needs_human": [], "commits": []}
        return update.region("hk", D.fromisoformat(today), out), out

    def test_unchanged(self):
        before = open(os.path.join(self.root, "data", "hk.tsv"), "rb").read()
        sec, out = self.run_hk("2026-12-18")
        self.assertEqual((out["commits"], out["needs_human"]), ([], []))
        self.assertEqual(open(os.path.join(self.root, "data", "hk.tsv"), "rb").read(), before)

    def test_moved_date_retires_uids(self):
        def move(events):  # National Day 2027 a day later
            return [(("20271002", "20271003", n) if s == "20271001" else (s, e, n)) for s, e, n in events]
        sec, out = self.run_hk("2026-12-18", move)
        self.assertEqual(out["commits"][0]["message"], "fix(hk): 2027 corrected per the 1823 feeds")
        text = open(os.path.join(self.root, "data", "hk.tsv"), encoding="utf-8").read()
        self.assertEqual(text.count("# retired\t"), 2)  # one UID per language
        self.assertIn("2027-national-day\t2027-10-02\t", text)

    def test_next_year_missing(self):
        sec, out = self.run_hk("2027-07-10")
        self.assertEqual(len(out["needs_human"]), 1)
        self.assertIn("2028 isn't published", out["needs_human"][0])

    def test_source_down(self):
        update.fetch = fake({})
        out = {"needs_human": [], "commits": []}
        update.region("hk", D(2026, 12, 18), out)
        self.assertIn("couldn't fetch", out["needs_human"][0])
        self.assertEqual(out["commits"], [])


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

    def test_year_incomplete(self):
        with self.assertRaises(NeedsHuman):
            us.load({2028}, fake({us.FEED: opm([("20280117", "Birthday of Martin Luther King\\, Jr.")])}))


import ca  # noqa: E402


def code(en=ca.EXPECTED["en"], fr=ca.EXPECTED["fr"]):
    """The Code's XML, as much of it as the importer reads."""
    return fake({ca.XML["en"]: f"<Text>{ca.TERM['en']} {en.replace(chr(39), chr(0x2019))}</Text>".encode(),
                 ca.XML["fr"]: f"<Text>{ca.TERM['fr']} {fr.replace('1er', '1<Sup>er</Sup>')}</Text>".encode()})


class Canada(unittest.TestCase):
    def test_reproduces_data(self):
        header, rows = data_rows("ca", {2026, 2027, 2028})
        got = ca.load({2026, 2027, 2028}, code())
        self.assertEqual(sorted(update.as_tuple(header, r) for y in got.values() for r in y), rows)

    def test_christmas_on_sunday(self):
        """2022: Boxing Day is Monday, so Christmas is observed Tuesday."""
        observed = {r["id"]: r["start"] for r in ca.year(2022) if r["kind"] == "observed"}
        self.assertEqual(observed["2022-christmas-observed"], D(2022, 12, 27))
        self.assertEqual(ca.year(2022)[2]["start"], D(2022, 5, 23))  # Victoria Day, the Monday before 25 May

    def test_list_changed(self):
        with self.assertRaises(NeedsHuman):
            ca.load({2029}, code(en=ca.EXPECTED["en"].replace("Boxing Day", "Boxing Day, Easter Monday")))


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


if __name__ == "__main__":
    unittest.main(verbosity=1)
