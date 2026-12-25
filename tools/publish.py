#!/usr/bin/env python3
"""The one command that keeps this repo current. Standard library only (uv, if there, adds the comparison).

  python3 -I tools/publish.py [--only REGION,...]    --only: ask only these sources, while another one is down or late

On a clean, up to date main it:
  1. runs the offline tests, then reads every source (tools/update.py): any failure stops here, with nothing written;
  2. compares the calendars with the last release: the same means there's nothing to do, and it says so;
  3. shows every event that changed, the sources, and where other published lists differ, and asks;
  4. commits each region and a review log, signs a tag `vYYYY.MM.DD`, and pushes the commits and the tag together.

The tag starts .github/workflows/release.yml, which publishes the release and the site. Say no at 3 and the tree is
as it was. Commits already on main and not released yet go into the release too. If the push fails, run it again.
"""
import datetime as dt, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, release, update  # noqa: E402

SIGNERS = ".github/allowed_signers"
COMPARE = ["uv", "run", "--quiet", "--no-project", "--with-requirements", os.path.join(HERE, "compare-requirements.txt"),
           "python", "-I", "-B", os.path.join(HERE, "compare.py")]


def git(*args, check=True):
    r = subprocess.run(["git", "-C", build.ROOT, *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip() if check else r


def ask(question):
    try:
        return input(question).strip()
    except EOFError:
        return ""


def ready():
    """main, clean, and not behind origin."""
    if git("status", "--porcelain"):
        sys.exit("The working tree has changes: commit or drop them first (git status).")
    if git("branch", "--show-current") != "main":
        sys.exit("Not on main: git switch main")
    git("fetch", "--quiet", "--tags", "origin", "main")
    if git("merge-base", "--is-ancestor", "origin/main", "HEAD", check=False).returncode:
        sys.exit("main is behind origin/main, or has diverged: git pull --rebase")


def tested():
    r = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "test_tools.py")], capture_output=True, text=True)
    if r.returncode:
        sys.exit("The offline tests fail:\n" + r.stderr)


def checked(base):
    r = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "check.py"), "--base", base], capture_output=True, text=True)
    return r.stderr.strip() if r.returncode else ""


def compared():
    if not shutil.which("uv"):
        return "not run: uv isn't installed"
    try:
        r = subprocess.run(COMPARE, capture_output=True, text=True, timeout=300)
        return (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return "not finished within five minutes"


def restore():
    """Drop what this run wrote: the tree was clean when it began."""
    git("checkout", "--quiet", "HEAD", "--", "data", "calendars")
    git("clean", "--quiet", "--force", "--", "data", "calendars")


def review(today, out, changed, comparison, note):
    """Write the review log; returns its path."""
    n, path = 1, f"reviews/{today}.md"
    while os.path.exists(os.path.join(build.ROOT, path)):
        n += 1
        path = f"reviews/{today}.{n}.md"
    text = (f"# Review {today}\n\nWritten by tools/publish.py; the owner read the changes below and confirmed them.\n\n"
            + (f"{note}\n\n" if note else "") + "## What changed since the last release\n\n" + release.markdown(changed)
            + "\n## What the sources gave\n\n" + out["summary"].replace("### ", "#### ").split("\n", 2)[2].strip()
            + f"\n\n## Where other published lists differ\n\n```text\n{comparison}\n```\n")
    update.write(os.path.join(build.ROOT, path), text)
    return path


def next_tag(today):
    base = f"v{today:%Y.%m.%d}"
    taken = set(git("tag", "--list", base + "*").split())
    n = 1
    while (base if n == 1 else f"{base}.{n}") in taken:
        n += 1
    return base if n == 1 else f"{base}.{n}"


def push(tag):
    r = git("push", "--atomic", "origin", "HEAD:refs/heads/main", f"refs/tags/{tag}", check=False)
    if r.returncode:
        sys.exit(f"The push failed; {tag} and its commits are only here:\n{r.stderr.strip()}\n"
                 "Fix that, then run tools/publish.py again: it picks up from here.")
    print(f"Pushed {tag}. The release workflow publishes it: gh run watch, or the Actions tab.")


def alarm():
    """Say so when GitHub has switched the monthly check off (it does, in a repo with no activity for 60 days)."""
    if not shutil.which("gh"):
        return
    r = subprocess.run(["gh", "workflow", "list", "--all", "--json", "name,state"], capture_output=True, text=True, cwd=build.ROOT)
    if r.returncode == 0 and any(w["name"] == "update" and w["state"] != "active" for w in json.loads(r.stdout)):
        print("The monthly check is switched off on GitHub. Switch it on: gh workflow enable update.yml")


def main():
    args = sys.argv[1:]
    if args and (len(args) != 2 or args[0] != "--only"):
        sys.exit(__doc__)
    only = args[1].split(",") if args else []
    today = dt.date.today()
    ready()
    alarm()
    done = release.tags()
    last = done[0] if done else None
    if last and not git("ls-remote", "--tags", "origin", f"refs/tags/{last}"):
        print(f"{last} was made here and never pushed.")
        if ask("Type yes to push it now: ") != "yes":
            sys.exit("Not pushed.")
        return push(last)

    print("Testing the tools, then reading every source...")
    tested()
    out = update.run(today, only)
    if out["failures"]:
        for f in out["failures"]:
            print(f"FAILED {f['region']} ({f['importer']}): {f['error']}", file=sys.stderr)
        sys.exit("Nothing was written. MAINTENANCE.md, When it fails, says what to do.")
    problems = checked(last or "origin/main")
    if problems:
        restore()
        sys.exit(f"tools/check.py refuses the result, so it was dropped:\n{problems}")

    changed = release.changes(release.calendars_at(last), build.outputs())
    if not changed:
        restore()  # at most a data file's comments or retired lines, which change no calendar
        print(f"Nothing to publish: every calendar is the same as in {last}.")
        return
    comparison = compared()
    print("\n" + out["summary"])
    print(f"Where other published lists differ (tools/compare.py):\n\n{comparison}\n")
    print(f"Changes since {last or 'nothing: this is the first release'}:\n\n{release.markdown(changed)}")
    tag = next_tag(today)
    print("Read each change against its source, linked above.")
    if ask(f"Type yes to commit, sign and publish {tag}: ") != "yes":
        restore()
        sys.exit("Not published; the tree is as it was.")

    if out["commits"]:
        note = ask("Anything to add to the review log? (Enter for nothing) ")
        for c in out["commits"]:
            git("add", "--", *c["paths"])
            git("commit", "--quiet", "-S", "-m", c["message"])
        log = review(today, out, changed, comparison, note)
        git("add", "--", log)
        git("commit", "--quiet", "-S", "-m", f"docs(reviews): {os.path.basename(log)[:-3]} review")
    if git("status", "--porcelain"):
        sys.exit("Something is left uncommitted, so nothing was tagged: git status")
    git("tag", "-s", tag, "-m", f"Holiday calendars {tag[1:]}")
    bad = git("-c", "gpg.format=ssh", "-c", f"gpg.ssh.allowedSignersFile={os.path.join(build.ROOT, SIGNERS)}",
              "verify-tag", tag, check=False)
    if bad.returncode:
        git("tag", "-d", tag)
        sys.exit(f"{tag} was signed with a key that isn't in {SIGNERS}, so it was dropped. Add the key there "
                 f"(MAINTENANCE.md, Keys) or sign with one that is.\n{bad.stderr.strip()}")
    push(tag)


if __name__ == "__main__":
    main()
