#!/usr/bin/env python3
"""Reintroduce real bugs on purpose and check that tests/test_mcp.py notices.

A suite that is green proves little until it has been seen going red. Each mutant below
is one line of the server changed into a bug that matters (a safeguard removed, a defect
hidden). A mutant that the suite does not catch is a hole in the suite, and this script
exits 1.

Each mutant runs against its own copy of the example canon. Some of these bugs write
where they should not, and the first version of this script let one of them drop two
notes into the real example/.

Run:  python3 tests/mutants.py          # a few minutes; not part of every push
"""
import concurrent.futures, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = open(os.path.join(ROOT, "ocb_mcp.py"), encoding="utf-8").read()

MUTANTS = [
    ('defects no longer push a result down',
     '                s *= PENALTY[flag]',
     '                s *= 1.0'),
    ('confirm accepted without a matching preview',
     '    if given != fingerprint or not state.issued(fingerprint):',
     '    if False:'),
    ('confirm accepted for a preview this session never issued',
     '    if given != fingerprint or not state.issued(fingerprint):',
     '    if given != fingerprint:'),
    ('a tool error does not say what the tool takes',
     'f"{e} {usage_hint(tool)}"',
     'str(e)'),
    ('a preview already writes the file',
     '        state.issue(fingerprint, p["file"])\n',
     '        state.issue(fingerprint, p["file"])\n        os.makedirs(os.path.join(state.path, \'proposals\'), exist_ok=True)\n        open(os.path.join(state.path, \'proposals\', p[\'file\']), \'w\').write(p[\'text\'])\n'),
    ('a proposal is born validated',
     '    lines += ["validated: false", "status: proposed"]',
     '    lines += ["validated: true", "status: proposed"]'),
    ('a proposal lands in the canon folder',
     '    folder = os.path.join(state.path, "proposals")',
     '    folder = os.path.join(canon.ctx, "decision-logs")'),
    ('frontmatter fields are not quoted',
     '    q = lambda s: json.dumps(str(s), ensure_ascii=False)',
     '    q = lambda s: str(s)'),
    ('a title can carry a path',
     '    slug = re.sub(r"[^a-z0-9]+", "-", norm(title)).strip("-")',
     "    slug = norm(title).replace(' ', '-')"),
    ('label titles are accepted',
     '    if len(title.split()) < 4:',
     '    if False:'),
    ('the duplicate warning never fires',
     'DUPLICATE_AT = 0.6',
     'DUPLICATE_AT = 9'),
    ('an unvalidated note counts as confirmed',
     '        if fm.get("validated") is not True:',
     '        if fm.get("validated") is False:'),
    ('a superseded note is not flagged',
     '        if fm.get("status") == "superseded" or fm.get("superseded_by"):',
     '        if False:'),
    ('the superseded status does not name the replacement',
     '(f" by {by[0]}: read that one instead" if by else "")',
     '""'),
    ('contradictions in the graph are ignored',
     'if r.get("rel") == "contradice"',
     'if r.get("rel") == "never"'),
    ('contradicted in the frontmatter is ignored',
     '        if fm.get("contradicted") is True or n["id"] in contradicted:',
     '        if n["id"] in contradicted:'),
    ('block lists in frontmatter are dropped',
     '                fm[key].append({m.group(1): scalar(m.group(2))} if m else scalar(item))',
     '                pass'),
    ('the type filter is ignored',
     '                if note_type and n["fm"].get("type") != note_type:',
     '                if False:'),
    ('alternative wordings are ignored',
     '    hits = canon.search([query] + extra,',
     '    hits = canon.search([query],'),
    ('searches are not logged',
     '    state.log("search", query=query, also=extra, returned=[r["id"] for r in results])',
     '    pass'),
    ('the log does not tell a preview from a confirmation',
     '    state.log("propose_note", step="confirmed", file=p["file"], confirm=True)',
     '    state.log("propose_note", step="preview", file=p["file"], confirm=False)'),
    ('how a figure is known is dropped from the client card',
     '                                              "evidence_basis": o.get("evidence_basis")}',
     '                                              }'),
    ('a TODO counts as a definition',
     ' or str(fm[k]).strip().upper() == "TODO"]',
     ']'),
    ('the data notice is dropped from read_note',
     '            "relations": rels, "notice": NOTICE, "text": n["body"]}',
     '            "relations": rels, "text": n["body"]}'),
    ('a crash in one message kills the server',
     '            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})\n            continue',
     '            raise'),
    ('a folder without Context starts anyway',
     '        return 2\n',
     '        pass\n'),
    ('a restart between the preview and the yes loses the preview',
     '                if json.loads(line).get("fingerprint") == fingerprint:',
     '                if False:'),
    ('the yes does not cover the body',
     'said = json.dumps([name, note_type, title, owner, body, client, occurred, source],',
     'said = json.dumps([name, note_type, title, owner, "", client, occurred, source],'),
    ('the yes dies at midnight',
     'said = json.dumps([name, note_type, title, owner, body, client, occurred, source],',
     'said = json.dumps([name, note_type, title, owner, body, client, occurred, source, str(canon.today)],'),
    ('any date string is accepted',
     '                         and occurred.isascii() and to_date(occurred)):',
     '                         ):'),
    ('expiry is read backwards',
     '        if (exp and exp < self.today) or how == "undated":',
     '        if (exp and exp > self.today) or how == "undated":'),
    ('a validated note with no expiry line never expires',
     '            return since + datetime.timedelta(days=days), "derived"',
     '            return None, "never"'),
    ('raw sources and loose files become notes',
     '            if not fm or fm.get("type") not in NOTE_TYPES:',
     '            if not fm:'),
    ('a proposal becomes canon when the queue sits under Context',
     '            if fm.get("status") == "proposed":',
     '            if False:'),
    ('an id can be a path',
     '        ref = ref.split("/")[-1]\n        if not ref:',
     '        if ref and os.path.isfile(os.path.join(self.ctx, ref)):\n            return {"id": ref, "fm": {}, "flags": [], "expires": (None, "never"),\n                    "body": open(os.path.join(self.ctx, ref)).read()}\n        ref = ref.split("/")[-1]\n        if not ref:'),
    ('an empty id returns some note',
     '        ref = ref.split("/")[-1]\n        if not ref:\n            return None',
     '        ref = ref.split("/")[-1]'),
    ('the client filter is ignored',
     '                if client and not self.about(n, client):',
     '                if False:'),
    ('an unknown client is guessed',
     '        return hits[0] if len(hits) == 1 else None',
     '        return hits[0] if hits else None'),
    ('a prospect without an id has no card',
     '               [{"id": None, "name": name} for name in self.prospects.values()]',
     '               []'),
    ('an undefined metric returns the nearest one',
     '        near = [f"{m[\'id\']} (\\"{m[\'fm\'].get(\'title\')}\\")"',
     '        hit = canon.search([text[:MAX_QUERY]], "metric", None, 1)\n        if hit:\n            n = hit[0][0]\n            return {"id": n["id"], "title": n["fm"].get("title")}\n        near = [f"{m[\'id\']} (\\"{m[\'fm\'].get(\'title\')}\\")"'),
    ('any protocol version is echoed back',
     'asked if isinstance(asked, str) and asked in PROTOCOLS',
     'asked if isinstance(asked, str)'),
    ('a notification can run a tool',
     '        return None  # a notification. It never runs a tool: nobody would see the result.',
     "        handle(live, state, msg) if msg.get('method') == 'tools/call' else None\n        return None"),
    ('both ends of a contradiction are flagged',
     'contradicted = {r["target"] for r in self.relations if r.get("rel") == "contradice"}',
     'contradicted = {r[k] for r in self.relations if r.get("rel") == "contradice" for k in ("source", "target")}'),
    ('a trailing comment hides a status',
     '    v = re.sub(r"\\s+#.*$", "", v)  # a trailing comment is not part of the value',
     '    pass'),
    ('True with a capital is not true',
     '    if v.lower() in ("true", "false"):',
     '    if v in ("true", "false"):'),
    ('a file with a BOM is not a note',
     'text = text.lstrip("\\ufeff").replace("\\r\\n", "\\n")',
     'text = text.replace("\\r\\n", "\\n")'),
    ('flush-left lists are dropped',
     '        is_item = line.startswith("- ") or line == "-"\n        if indent == 0 and not is_item:',
     '        is_item = line.startswith("- ") or line == "-"\n        if indent == 0:'),
    ('plurals do not match singulars',
     'return [stem(t) for t in re.findall(',
     'return [t for t in re.findall('),
    ('ontology aliases are not searchable',
     'links + [a for l in links for a in aliases.get(norm(l), [])] +',
     'links +'),
    ('unicode line breaks pass in a frontmatter field',
     'in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for ch in v):',
     'in ("Cs",) for ch in v):'),
    ('the canon is read once and never again',
     '        if key != self.key:',
     '        if self.key is None:'),
    ('the wire follows the locale',
     '        sys.stdout.reconfigure(encoding="utf-8", errors="replace")',
     '        pass'),
    ('a batch gets no answers',
     'out = [a for a in (answer(live, state, m) for m in msg[:100]) if a is not None]',
     'out = []'),
    ('a query of stop words is searched',
     '    if not any(tokens(q) for q in [query] + extra):',
     '    if False:'),
    ('pending proposals are invisible to the duplicate check',
     '    for pid, ptitle in state.pending():',
     '    for pid, ptitle in []:'),
    ('a state folder that cannot be written is an internal error',
     '        except OSError as e:\n            raise ToolError(f"Cannot write to the state folder',
     '        except ZeroDivisionError as e:\n            raise ToolError(f"Cannot write to the state folder'),
    ('one bad row in the graph drops the rows after it',
     '            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):\n                continue',
     '            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):\n                break'),
]


def run(i):
    name, old, new = MUTANTS[i]
    if SOURCE.count(old) != 1:
        return name, "STALE (the line it mutates is gone or repeated)"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "ocb_mcp.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(SOURCE.replace(old, new))
        canon = shutil.copytree(os.path.join(ROOT, "example"), os.path.join(tmp, "example"))
        try:
            p = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_mcp.py")],
                               env=dict(os.environ, OCB_SERVER=path, OCB_EXAMPLE=canon),
                               capture_output=True,
                               text=True, timeout=300)
            alive = p.returncode == 0
        except subprocess.TimeoutExpired:
            alive = False  # a hang is a failure the suite would show
    return name, "SURVIVED" if alive else "caught"


def main():
    base = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_mcp.py")],
                          capture_output=True, text=True)
    if base.returncode != 0:
        print("The suite is red before any mutant. Fix that first: a red suite catches everything.")
        return 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(run, range(len(MUTANTS))))
    bad = [r for r in results if r[1] != "caught"]
    for name, verdict in results:
        print(f"  {verdict:8}  {name}")
    print(f"\n{len(results) - len(bad)}/{len(results)} mutants caught")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
