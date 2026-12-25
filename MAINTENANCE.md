# Maintenance

What users can count on, and all the owner has to do: one command, a few times a year.

## What is promised

- **Complete files.** Every calendar starts at 2026, and no year is ever removed.
- **As far ahead as is official.** Every year its government has published, up to four years ahead. Nothing is
  estimated: Hong Kong's and China's next year wait for the gazette and the State Council's notice.
- **The past stays put.** Tools never rewrite a past year. A mistake in one is corrected by hand and listed.
- **Corrections are visible.** Each release lists every event added, changed or removed since the one before.
- **Addresses are for good.** The site's `<region>-<language>.ics` addresses, event ids and UIDs don't change.
- **Releases are signed and final.** A correction is a new release, never a changed one.

Dates more than a year out can still change if a law does. Subscribers get the correction; imported copies don't.

## The one command

On a clean, up to date `main`, from any machine whose signing key is in `.github/allowed_signers`:

```sh
python3 -I tools/publish.py
```

It tests the tools, reads every source, and then one of three things happens:

- **Nothing changed:** it says so and stops. Running it often costs a few seconds.
- **Something changed:** it shows every event, its source and where other lists differ, and asks. Read them, type
  `yes`, and it commits, writes the review log, signs a tag and pushes. GitHub publishes the release and the site.
- **Something failed:** it names the region and what didn't hold, exits 1, and has written nothing.

[uv](https://docs.astral.sh/uv/) is optional: with it, the comparison with other lists runs too. To look without
changing anything: `python3 -I tools/update.py --check` (exit 0 the same, 2 changed, 1 failed).

## When

| When | What | Why |
| --- | --- | --- |
| January | Canada and its provinces | One more year comes within four years |
| When OPM extends its feed | United States | It lists several years at once |
| About May, by 15 July | Hong Kong's next year | Gazetted around May |
| November, by 10 December | China's next year | The State Council's notice |

There's no need to remember these. A check runs on GitHub on the 2nd of each month and keeps one issue open while
there's something to do, a source that failed or a year past its date included. It can't change the repository.

**Quebec's source refuses GitHub**, so that check passes it over and only `tools/publish.py` reads it. The January
run covers it each year.

GitHub switches scheduled checks off after 60 days without activity in a repository. The check switches itself back
on every month, which should prevent that but isn't guaranteed; `tools/publish.py` says so if it's off.
Running that command in January, July and December covers everything even with no check at all.

## When it fails

| It says | Do this |
| --- | --- |
| `couldn't fetch` in the GitHub issue | Run `tools/publish.py` on your machine: some sources refuse GitHub's addresses. If it works, nothing is wrong; if it keeps happening, set `REFUSES_GITHUB` in that importer. |
| `couldn't fetch` on your machine | Open the address in a browser. Down: wait. Moved: change it in the importer. |
| `now reads ..., not ...` | The law or its page changed. Read it, then update the importer's expected text, and its `HOLIDAYS` if a holiday did change, with `since` for a new one. |
| `no longer lists`, `looks incomplete`, `the importer broke`, `isn't the usual shape` | The source changed shape. Read it, then fix the importer named, with a test of the new shape. |
| `isn't published, and was due` | Search for the announcement. Late: wait. Published elsewhere: point the importer there. |
| `the push failed` | Fix the cause it prints and run `tools/publish.py` again: it carries on. |

Nothing wrong can reach a user meanwhile: the last release stays up. If another region has news that can't wait,
publish just that one: `python3 -I tools/publish.py --only hk`.

Fixing an importer by hand is an ordinary signed commit on `main`; the next `tools/publish.py` releases it. Adding a
year by hand is in CONTRIBUTING.md.

## Keys

`.github/allowed_signers` lists the keys that may sign a release. The release workflow uses the copy on `main`.

- **New key:** add its line in a commit signed by a key already listed, and add it to the GitHub profile as a
  signing key.
- **Retired key:** keep its line and add `valid-before="YYYYMMDD"`, so what it signed still verifies.
- **Stolen key:** remove its line and the key on the GitHub profile, and open an issue naming the releases it signed.

## Repository settings

Needed once, and worth a look each January:

- Pages: source is GitHub Actions; the `github-pages` environment lets tags `v*` deploy.
- Releases: immutable releases on.
- Rules: `main` takes only signed commits on a linear history, with no force-push; tags `v*` can't be moved or deleted.

Actions are pinned by commit. Move the pins when GitHub announces that a version stops working, or once a year.

## If this stops

Every calendar stays correct up to its last year; it only stops growing. If the owner stops for good, the README will
say so and the repository will be archived, not handed over quietly: a new maintainer means a new key, announced in a
release first. Everything is CC0, and `tools/update.py` runs anywhere with Python, so anyone can carry on from a fork.
