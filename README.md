# holiday-calendars

Public holiday calendars as static iCalendar files, imported by code from official sources and checked against
other published lists, then read and signed by a person before they reach `main`. Holidays change rarely and are
announced ahead, so a reviewed file beats a library or a scraper running every day: the bot proposes, the owner
signs.

They're written for Stalwart (shared, read-only calendars every account can turn on), but they're plain `.ics`
files: import one, or subscribe to its raw URL, in any calendar app.

## Calendars

One calendar per place and official language: an iCalendar event has one title, so a calendar can't switch
language per reader.

| File | Place | Language | Name | Years |
| --- | --- | --- | --- | --- |
| `calendars/ca-en.ics` | Canada, federal | English (`en-CA`) | Canada federal holidays | 2026-2028 |
| `calendars/ca-fr.ics` | Canada, federal | French (`fr-CA`) | Jours fériés fédéraux du Canada | 2026-2028 |
| `calendars/us-en.ics` | United States, federal | English (`en-US`) | United States federal holidays | 2026-2028 |
| `calendars/hk-en.ics` | Hong Kong | English (`en-HK`) | Hong Kong general holidays | 2026-2027 |
| `calendars/hk-zh-hant.ics` | Hong Kong | Traditional Chinese (`zh-Hant-HK`) | 香港公眾假期 | 2026-2027 |
| `calendars/cn-zh-hans.ics` | Mainland China | Simplified Chinese (`zh-Hans-CN`) | 中国法定节假日 | 2026-2027 |

Hong Kong 2028 is added once it's gazetted (mid-2027), China 2028 once the State Council's notice is out
(November 2027); Canada and the United States each run two years past the current one. Hong Kong is never in
Simplified Chinese.

Every event is all-day, free (`TRANSP:TRANSPARENT`), with no alarm, and `CATEGORIES` says what it is: `HOLIDAY`,
`OBSERVED` (the weekday a weekend holiday moves to) or `WORKDAY` (China's make-up working days, 调休上班).

## Sources

What each file follows, read by its importer (`tools/sources/<region>.py`, standard library only), and what it's
compared with (`tools/compare.py`):

- **Canada:** the Canada Labour Code's ten general holidays for federally regulated workplaces: its definition
  of "general holiday" (section 166), read from Justice Canada's consolidated XML of the Code
  (`justicecanada/laws-lois-xml`, English and French), must read word for word as the importer expects, and the
  dates follow from fixed rules. Not the federal public service's twelve: no Easter Monday, no Civic Holiday.
  Names as canada.ca's English and French pages give them (Annual vacations and general holidays; Congés annuels
  et jours fériés), kept in the importer because canada.ca refuses scripts. The Code moves six of them off a
  weekend to "the scheduled work day immediately before or after"; the observed rows put it on the next weekday,
  as canada-holidays.ca does. Compared with canada-holidays.ca's federal list and python-holidays' `government`
  category.
- **United States:** the eleven holidays of 5 U.S.C. 6103(a), named as the law names them, on the dates OPM's
  holidays feed (`holidays.ics`, of OPM's Federal Holidays page) lists, each checked against the law's rule
  (observed: Saturday to the Friday before, Sunday to the Monday after). Compared with python-holidays.
- **Hong Kong:** the government's general holidays, from its 1823 feeds (`en.json`, `tc.json`; the same as
  `en.ics`, `tc.ics`, linked from gov.hk's General holidays page), word for word. Compared with the iCalendar
  feeds and python-holidays.
- **China:** the State Council General Office's notice for each year (2027: 国办发明电〔2026〕10号), read on
  www.gov.cn sentence by sentence, every weekday and count checked, make-up working days included; found and
  cross-checked through holiday-cn (MIT), whose `<year>.json` names the notice. Compared with holiday-cn's feed
  and python-holidays.
- **Also looked at:** Apple's and Thunderbird's holiday calendars, which differ per platform; Thunderbird's China
  file had 2027's Spring Festival wrong and no make-up days (December 2026).

An importer that can't fetch its source, or finds anything it doesn't expect (a new holiday, a sentence of
another shape, a date off its rule or the cross-check), stops and says what a person has to read; it never
guesses. Each review's findings, discrepancies included, are in `reviews/<date>.md`.

## Layout

- `data/<region>.tsv`: the data, one row per event, with every language's name; written by `tools/update.py`,
  or by hand when an importer can't read its source.
- `calendars/*.ics`: generated from `data/` by `tools/build.py`. Never edited by hand.
- `tools/build.py`: writes the calendars; `--check` fails if one is stale. Standard library only.
- `tools/check.py`: validates the data and every calendar (see its header).
- `tools/update.py`: regenerates `data/` from the sources through `tools/sources/<region>.py`, and reports what
  changed and what needs a person. `tools/test_tools.py`: its offline tests.
- `tools/compare.py`: prints where `data/` differs from the other lists above (`tools/compare-requirements.txt`
  pins python-holidays for the workflow).
- `tools/commit_msg.py`, `tools/hooks/`: the commit-message and pre-commit checks (CONTRIBUTING.md).
- `reviews/`: one log per review.
- `.github/`: the workflows below, and the issue forms (blank issues are off).

`validate` only validates: the calendars rebuild byte for byte from `data/`, the tools' tests and
`tools/check.py` pass (with a warning once a calendar's coverage ends within six months), and every commit
message follows CONTRIBUTING.md. `update` (monthly) proposes changes from the sources as one pull request and
anything that needs a person as one issue. `issues` closes an issue no form opened. Every commit on `main` is
signed.

## UIDs

Each event's UID is a name-based UUID (version 5, RFC 9562) in the fixed namespace
`6a74f28c-b93f-4ffe-8145-ab3a6d411210` (generated once, 2026-12-18; `NAMESPACE` in `tools/build.py`), over
`<region>-<language>/<start date>/<id>`, where `<id>` is the row's `<year>-<slug>`, chosen once and never reused
or renamed. Canada Day 2026 in English:

```sh
python3 -c 'import uuid; print(uuid.uuid5(uuid.UUID("6a74f28c-b93f-4ffe-8145-ab3a6d411210"), "ca-en/2026-07-01/2026-canada-day"))'
# e9b2ea02-ca76-5190-a2a0-b9f268d29c9f
```

A UID names no host, domain or account, so nothing outside this data can make it change. A re-import or a sync
updates an event in place; a corrected date is a new UID. A UID that disappears must be retired in its data file
(`# retired<TAB><UID><TAB><why>`), or `tools/check.py` refuses the commit. Event content changes only when the
data does (`DTSTAMP` is fixed).

## Review

The `update` workflow imports every source on the 2nd of each month. A new year shows up as a pull request
once its source publishes it: Hong Kong's around May, China's in early November, Canada's and the United States'
each January (two years ahead). The owner reads it against the sources and takes it with signed commits; a
calendar ending within six months with nothing published opens an issue. CONTRIBUTING.md has the steps, and how
to add a year or a region by hand.

## Licence

CC0 1.0 Universal (`LICENSE`): the data and the calendars are dedicated to the public domain. The sources above
are named as a courtesy, not a condition.
