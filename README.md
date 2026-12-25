# holiday-calendars

Public holiday calendars as static iCalendar files, imported by code from official sources, read and signed by a
person before each release. Subscribe once and new years and corrections arrive by themselves.

**[Pick a calendar and subscribe](https://justin13888.github.io/holiday-calendars/)**

## Calendars

| Place | Language | Address to subscribe to |
| --- | --- | --- |
| Canada, federal | English | `https://justin13888.github.io/holiday-calendars/ca-en.ics` |
| Canada, federal | French | `https://justin13888.github.io/holiday-calendars/ca-fr.ics` |
| Ontario | English | `https://justin13888.github.io/holiday-calendars/ca-on-en.ics` |
| British Columbia | English | `https://justin13888.github.io/holiday-calendars/ca-bc-en.ics` |
| Alberta | English | `https://justin13888.github.io/holiday-calendars/ca-ab-en.ics` |
| Quebec | French | `https://justin13888.github.io/holiday-calendars/ca-qc-fr.ics` |
| United States, federal | English | `https://justin13888.github.io/holiday-calendars/us-en.ics` |
| Hong Kong | English | `https://justin13888.github.io/holiday-calendars/hk-en.ics` |
| Hong Kong | Traditional Chinese | `https://justin13888.github.io/holiday-calendars/hk-zh-hant.ics` |
| Mainland China | Simplified Chinese | `https://justin13888.github.io/holiday-calendars/cn-zh-hans.ics` |

**In Canada, take one:** your province's, or the federal one if your employer is federally regulated (banks,
airlines, telecoms). They overlap, so two together show most days twice.

**Years:** every calendar starts at 2026 and no year is ever removed. It runs as far ahead as its government has
published, up to four years: so Canada and the United States reach further than Hong Kong (next year from about
May) and China (next year from November). Each file is complete, so one fetch is always enough.

**Ways to keep up to date:**

- **Subscribe** to an address above: nothing more to do. It serves the latest release.
- **Import a file** from the [latest release](https://github.com/justin13888/holiday-calendars/releases/latest):
  import the newer one when you want more years. In an app that goes by event UIDs, it updates events in place.
- **Pin a release** if you build on this: its files never change. Each release's notes list every event that
  changed since the one before. `data/*.tsv`, attached too, is the easier form for a program.

There's one calendar per place and official language, since an iCalendar event has one title. Every event is
all-day, free (`TRANSP:TRANSPARENT`), with no alarm, and `CATEGORIES` says what it is: `HOLIDAY`, `OBSERVED` (the
weekday a weekend holiday moves to) or `WORKDAY` (China's make-up working days, 调休上班).

## Can I trust it?

Two different things, so choose:

- **A pinned release** needs one look. It can't change afterwards, so there's nothing to review again.
- **A subscription** trusts the owner's future releases as well. What backs that: only a signed tag is released,
  every change is listed event by event, and anyone can repeat the import from the official sources.

No bot can change a date. The monthly check only opens an issue; every commit and release tag is signed by the
owner; the tools use Python's standard library alone; and the calendars hold no links, alarms or attachments.

### Verify it yourself

```sh
git clone https://github.com/justin13888/holiday-calendars && cd holiday-calendars
tag=$(git describe --tags --abbrev=0)
git switch --detach "$tag"

# Signed by the owner. Compare the keys with https://api.github.com/users/justin13888/ssh_signing_keys
git -c gpg.format=ssh -c gpg.ssh.allowedSignersFile=.github/allowed_signers verify-tag "$tag"

# The calendars are exactly what data/ gives, and data/ is exactly what the governments publish today
python3 -I tools/build.py --check
python3 -I tools/update.py --check

# The files on the release are the ones at this tag
gh release download "$tag" --dir /tmp/holidays && (cd /tmp/holidays && sha256sum -c SHA256SUMS)
python3 -I tools/release.py assets "$tag" /tmp/rebuilt && diff -r /tmp/rebuilt /tmp/holidays
```

`update.py --check` also exits 2 when a government has published something newer than the release; it lists what.
`gh release verify "$tag"` adds GitHub's own statement that the release hasn't changed since it came out.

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
- **Ontario:** the nine public holidays of the Employment Standards Act, 2000 (section 1), from the document
  e-Laws' page loads.
- **British Columbia:** the eleven statutory holidays of the Employment Standards Act (section 1), from BC Laws' XML.
- **Alberta:** the nine general holidays every employer must recognize, from alberta.ca, whose printed dates must
  match too. The optional ones (Heritage Day, Boxing Day and others) are left out.
- **Quebec:** the CNESST's list, in French. Good Friday or Easter Monday is each employer's choice, so both are
  there and say so.
- **The four provinces** have an `OBSERVED` day only where the source itself sets one: 2 July when Canada Day is a
  Sunday, in Alberta and Quebec. Elsewhere the day off for a weekend holiday is up to each employer. Compared with
  canada-holidays.ca and python-holidays, which works out observed days of its own.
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
another shape, a missing year, a date off its rule or the cross-check), stops the whole update and says what a
person has to read; it never guesses. Each review's findings, discrepancies included, are in `reviews/<date>.md`.

## Layout

- `data/<region>.tsv`: the data, one row per event, with every language's name; written by `tools/update.py`,
  or by hand when an importer can't read its source.
- `calendars/*.ics`: generated from `data/` by `tools/build.py`. Never edited by hand.
- `tools/publish.py`: the one command that updates and releases (MAINTENANCE.md).
- `tools/update.py`: regenerates `data/` from the sources through `tools/sources/<region>.py`, all or nothing.
- `tools/build.py`, `tools/check.py`: write the calendars; validate the data and every calendar.
- `tools/release.py`, `tools/website.py`: a release's files and notes; the page people subscribe from.
- `tools/compare.py`: prints where `data/` differs from the other lists above.
- `tools/test_tools.py`: offline tests of all of it.
- `tools/commit_msg.py`, `tools/hooks/`: the commit-message and pre-commit checks (CONTRIBUTING.md).
- `reviews/`: one log per review.
- `.github/`: `validate` checks every push; `update` asks the sources monthly and opens an issue; `release`
  publishes a signed tag; `issues` closes an issue no form opened. `allowed_signers` has the owner's keys.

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

## Maintenance

[MAINTENANCE.md](MAINTENANCE.md) says what is promised, when each year is due, and what happens if this stops being
maintained. [CONTRIBUTING.md](CONTRIBUTING.md) says how to report a date or add a region.

## Licence

CC0 1.0 Universal (`LICENSE`): the data and the calendars are dedicated to the public domain. The sources above
are named as a courtesy, not a condition.
