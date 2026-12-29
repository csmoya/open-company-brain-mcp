#!/usr/bin/env python3
"""Check that nothing from a private canon ends up in this public repo.

Why it exists: a server like this is developed next to canons that hold real customer
names in titles, aliases and examples. Copying a fix from one into a test here is how
names leak. Grepping by eye does not scale; this does.

Two layers:
  1. Generic patterns, versioned here (emails, credentials, anything you add in
     OCB_EXTRA_PATTERNS). They also run in the pre-push hook.
  2. A private denylist, one name per line, that is NEVER committed: publishing the list
     would be the leak. It is read from $OCB_DENYLIST or from
     ~/.config/open-company-brain/denylist.txt. If it does not exist (another machine), this layer is
     skipped and the script says so.

Whole-word match, ignoring accents and case. `.leakignore` (one path, or `path:term`,
per line) silences false positives that a person has reviewed.

Usage: python3 tools/leak_check.py [--staged]      # --staged: only what you are committing
Exits 1 if it finds anything.
"""
import os, re, subprocess, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT_EXT = {".md", ".py", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".toml", ".cfg", ""}

GENERIC = [
    (r"[\w.+-]+@(?!example\.(com|org)\b)[\w-]+\.[\w.]+", "email that is not at example.com"),
    (r"\b(api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}", "possible credential"),
    (r"\bProjects/Active/", "path into a personal notes vault"),
]


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def files(staged):
    if staged:
        out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                             cwd=ROOT, capture_output=True, text=True).stdout
    else:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                             cwd=ROOT, capture_output=True, text=True).stdout
    for rel in sorted(set(out.split())):
        if os.path.splitext(rel)[1] in TEXT_EXT and os.path.isfile(os.path.join(ROOT, rel)):
            yield rel


def denylist():
    path = os.environ.get("OCB_DENYLIST") or os.path.expanduser("~/.config/open-company-brain/denylist.txt")
    if not os.path.exists(path):
        return None, path
    terms = set()
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        core = re.sub(r"\s*\(.*?\)", "", line).split(" — ")[0].strip()
        for t in {line, core}:
            if len(t) >= 4:
                terms.add(norm(t))
    return sorted(terms), path


def ignores():
    path = os.path.join(ROOT, ".leakignore")
    rules = set()
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if line:
                rules.add(norm(line))
    return rules


def main():
    staged = "--staged" in sys.argv
    extra = [p for p in os.environ.get("OCB_EXTRA_PATTERNS", "").split(",") if p.strip()]
    patterns = GENERIC + [(r"\b" + re.escape(p.strip()) + r"\b", "extra pattern") for p in extra]
    terms, dl_path = denylist()
    skip = ignores()
    hits = []
    for rel in files(staged):
        if rel == ".leakignore" or norm(rel) in skip:
            continue
        text = open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read()
        low = norm(text)
        for pat, why in patterns:
            for m in re.finditer(pat, text, flags=re.I):
                line = text.count("\n", 0, m.start()) + 1
                hits.append((rel, line, m.group(0), why))
        for t in terms or []:
            if f"{norm(rel)}:{t}" in skip:
                continue
            for m in re.finditer(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low):
                line = low.count("\n", 0, m.start()) + 1
                hits.append((rel, line, t, "denylist"))
    if terms is None:
        print(f"private denylist not found ({dl_path}): generic patterns only", file=sys.stderr)
    for rel, line, what, why in hits:
        print(f"{rel}:{line}: {what!r} ({why})")
    n = len(terms or [])
    print(f"\nleak_check: {len(hits)} finding(s) · denylist of {n} terms", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
