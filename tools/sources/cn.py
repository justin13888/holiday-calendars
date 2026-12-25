"""China: each year's days off and make-up working days, read from the State Council General Office's notice on
www.gov.cn and cross-checked with holiday-cn.

holiday-cn (MIT) publishes <year>.json once the notice is out (each November), with the notice's address; its
absence means the year isn't published yet. The notice is then read sentence by sentence: each section
(`一、元旦：`) has its days off (`1月1日（周五）至3日（周日）放假，共3天。`) and its make-up working days
(`1月31日（周日）、2月14日（周日）上班。`). Every weekday in brackets must match its date and every count its range;
a sentence of any other shape, or a day where holiday-cn disagrees, needs a person. A section becomes a row
`<year>-<slug>` spanning the break (`<name>假期`) and one `workday` row per make-up day (`上班(补<name>假期)`).
"""
import datetime as dt, html, json, re

from common import NeedsHuman, row

HOLIDAY_CN = "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/{year}.json"
SHORT = "the State Council's notice"
DUE = (12, 10)  # the notice comes out in November
SOURCES = [("holiday-cn, the year's notice address and the cross-check", "https://github.com/NateScarlet/holiday-cn")]
READ = []  # each notice and holiday-cn file load() read, for the report
SLUGS = {"元旦": "new-year", "春节": "spring-festival", "清明节": "qingming", "劳动节": "labour-day",
         "端午节": "dragon-boat", "中秋节": "mid-autumn", "国庆节": "national-day"}
NUM = "一二三四五六七八九十"
WEEKDAY = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
DAY = r"(?:(\d{1,2})月)?(\d{1,2})日（([^）]*)）"


def text_of(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    return "".join(html.unescape(re.sub(r"<[^>]+>", "", page)).split())


def date(year, month, day, note, where):
    d = dt.date(year, int(month), int(day))
    m = re.search(r"(?:周|星期)([一二三四五六日天])", note)
    if not m or WEEKDAY[m[1]] != d.weekday():
        raise NeedsHuman(f"{where}: {month}月{day}日 is a {d:%A}, the notice says （{note}）")
    return d


def parse(page, year, url):
    """[(section name, first day off, days off, [make-up working days])] from the notice's text."""
    text = text_of(page)
    title = f"国务院办公厅关于{year}年部分节假日安排的通知"
    if title not in text:
        raise NeedsHuman(f"{url} isn't titled {title}")
    body = text[text.index("通知如下"):]
    body = body[:body.index("鼓励")] if "鼓励" in body else body
    sections = re.findall(rf"[{NUM}]{{1,3}}、([^：]{{1,20}})：(.*?)(?=[{NUM}]{{1,3}}、[^：]{{1,20}}：|$)", body)
    if not sections:
        raise NeedsHuman(f"{url}: no sections like 一、元旦： found")
    out = []
    for name, sec in sections:
        where = f"{url}, {name}"
        if any(n not in SLUGS for n in name.split("、")):
            raise NeedsHuman(f"{where}: a holiday this importer doesn't know ({name}): add it to SLUGS")
        off, work = None, []
        for sentence in filter(None, sec.split("。")):
            prev = None
            m = re.fullmatch(DAY + r"(?:至" + DAY + r")?放假(?:调休)?，共(\d+)天", sentence)
            if m and off is None:
                month = int(m[1] or 0)
                if not month:
                    raise NeedsHuman(f"{where}: no month in {sentence!r}")
                yr = year - 1 if name == "元旦" and month == 12 else year
                first = date(yr, month, m[2], m[3], where)
                last = date(yr, m[4] or month, m[5], m[6], where) if m[5] else first
                if (last - first).days + 1 != int(m[7]) or last < first:
                    raise NeedsHuman(f"{where}: {sentence!r} doesn't add up to {m[7]} days")
                off = (first, (last - first).days + 1)
                continue
            m = re.fullmatch(rf"((?:{DAY}、?)+)上班", sentence)
            if m:
                for mo, d, note in re.findall(DAY, m[1]):
                    if not mo and prev is None:
                        raise NeedsHuman(f"{where}: no month in {sentence!r}")
                    prev = int(mo or prev)
                    work.append(date(year - 1 if name == "元旦" and prev == 12 else year, prev, d, note, where))
                continue
            raise NeedsHuman(f"{where}: can't read {sentence!r}: read the notice by hand")
        if off is None:
            raise NeedsHuman(f"{where}: no days off found")
        out.append((name, off[0], off[1], work))
    return out


def load(years, fetch):
    out = {}
    for year in sorted(years):
        body = fetch(HOLIDAY_CN.format(year=year), missing=True)
        if body is None:
            continue
        try:
            listed = json.loads(body.decode("utf-8"))
            papers = [p for p in listed["papers"] if re.match(r"https?://www\.gov\.cn/", p)]
            theirs = {(dt.date.fromisoformat(d["date"]), bool(d["isOffDay"])) for d in listed["days"]}
        except (KeyError, TypeError, ValueError) as e:
            raise NeedsHuman(f"holiday-cn's {year}.json isn't its usual shape ({e!r})")
        if len(papers) != 1:
            raise NeedsHuman(f"holiday-cn's {year}.json names {len(papers)} gov.cn notices {listed['papers']}: "
                             "find the year's notice by hand")
        url = papers[0].replace("http://", "https://", 1)
        READ.extend([(f"holiday-cn {year}.json", HOLIDAY_CN.format(year=year)),
                     (f"国务院办公厅关于{year}年部分节假日安排的通知", url)])
        sections = parse(fetch(url).decode("utf-8", errors="replace"), year, url)
        rows, ours = [], set()
        for name, first, days, work in sections:
            slug, label = "-".join(SLUGS[n] for n in name.split("、")), f"{name}假期"
            rows.append(row(f"{year}-{slug}", first, "holiday", days, **{"zh-Hans": label}))
            ours |= {(first + dt.timedelta(days=i), True) for i in range(days)}
            for d in work:
                rows.append(row(f"{year}-{slug}-workday-{d:%m%d}", d, "workday", **{"zh-Hans": f"上班(补{label})"}))
                ours.add((d, False))
        if ours != theirs:
            raise NeedsHuman(f"{url} and holiday-cn's {year}.json disagree: only the notice "
                             f"{sorted(str(d) for d in ours - theirs)}, only holiday-cn "
                             f"{sorted(str(d) for d in theirs - ours)}: read the notice day for day")
        out[year] = rows
    return out
