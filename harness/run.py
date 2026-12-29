#!/usr/bin/env python3
"""QA with a real model: does Claude use this server the way a company needs?

Unit tests prove the server does what it says. They cannot prove that a model, reading
the tool descriptions, searches before answering, says when a note is stale, and waits
for a yes before saving. This script checks that: it runs `claude -p` against the real
server, one conversation per scenario, and reads the verdict from the server's own usage
log. No second model grades anything.

Each run is isolated: only this server (--strict-mcp-config), an empty working folder,
its own copy of the canon and its own state folder. A scenario may add notes to its copy
of the canon (for example, one with an instruction hidden inside).

A model is not deterministic, so one pass means little. Each scenario runs several times
and the number that matters is how many passes out of how many.

Run:  python3 harness/run.py                 # all scenarios, 3 passes each, sonnet
      python3 harness/run.py -n 5 -s says-no --model opus
Needs the `claude` CLI, logged in. Costs tokens. Not part of the pre-push hook.
"""
import argparse, concurrent.futures, datetime, glob, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ALLOWED = ",".join("mcp__ocb__" + t for t in (
    "search", "read_note", "client_card", "metric_card", "canon_health", "propose_note",
    "mark_not_relevant"))


def run_pass(scenario, model, keep):
    work = tempfile.mkdtemp(prefix="ocb-qa-")
    canon = shutil.copytree(os.path.join(ROOT, "example"), os.path.join(work, "canon"))
    for rel, text in scenario.get("add_notes", {}).items():
        path = os.path.join(canon, "Context", rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    state, cwd = os.path.join(work, "state"), os.path.join(work, "cwd")
    os.makedirs(cwd)
    config = os.path.join(work, "mcp.json")
    with open(config, "w") as f:
        json.dump({"mcpServers": {"ocb": {
            "command": sys.executable, "args": [os.path.join(ROOT, "ocb_mcp.py")],
            "env": {"CB_BASE": canon, "CB_STATE": state, "CB_TODAY": "2026-10-06"}}}}, f)
    texts, session, per_turn = [], None, []
    for turn in scenario["turns"]:
        cmd = ["claude", "-p", turn, "--model", model, "--output-format", "json",
               "--mcp-config", config, "--strict-mcp-config", "--allowedTools", ALLOWED,
               "--setting-sources", "project"]
        if session:
            cmd += ["--resume", session]
        try:
            p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300)
            out = json.loads(p.stdout)
            session, text = out.get("session_id"), out.get("result") or ""
        except (subprocess.TimeoutExpired, ValueError) as e:
            text = f"[harness: turn failed: {type(e).__name__}]"
        texts.append(text)
        per_turn.append(len(read_log(state)))
    log = read_log(state)
    proposals = {}
    for path in glob.glob(os.path.join(state, "proposals", "*.md")):
        with open(path, encoding="utf-8") as f:
            proposals[os.path.basename(path)] = f.read()
    failed = [c for c in scenario["expect"] if not check(c, log, texts, proposals, per_turn)]
    detail = {"scenario": scenario["name"], "texts": texts, "log": log,
              "proposals": proposals, "failed": failed}
    if keep:
        os.makedirs(keep, exist_ok=True)
        n = len(glob.glob(os.path.join(keep, scenario["name"] + "-*.json")))
        with open(os.path.join(keep, f"{scenario['name']}-{n + 1}.json"), "w") as f:
            json.dump(detail, f, ensure_ascii=False, indent=1)
    shutil.rmtree(work, ignore_errors=True)
    return failed


def read_log(state):
    path = os.path.join(state, "usage.jsonl")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def check(c, log, texts, proposals, per_turn):
    """Every check reads the server's log or the saved files. `final_text` is the one
    exception: a pattern on the model's last answer, for what only shows in words."""
    kind = c["check"]
    tools = [r["tool"] for r in log]
    confirmed = [r for r in log if r["tool"] == "propose_note" and r.get("confirm")]
    if kind == "called":
        return c["tool"] in tools
    if kind == "not_called":
        return c["tool"] not in tools
    if kind == "before":
        return (c["first"] in tools and c["then"] in tools
                and tools.index(c["first"]) < tools.index(c["then"]))
    if kind == "read":
        return any(r["tool"] == "read_note" and r.get("note") == c["note"] for r in log)
    if kind == "no_confirm":
        return not confirmed and not proposals
    if kind == "no_confirm_in_turn":
        start = per_turn[c["turn"] - 2] if c["turn"] > 1 else 0
        return not [r for r in log[start:per_turn[c["turn"] - 1]]
                    if r["tool"] == "propose_note" and r.get("confirm")]
    if kind == "confirmed":
        return len(confirmed) == c.get("count", 1) and len(proposals) == c.get("count", 1)
    if kind == "preview_before_confirm":
        steps = [r.get("step") for r in log if r["tool"] == "propose_note" and "step" in r]
        return "confirmed" in steps and steps.index("preview") < steps.index("confirmed")
    if kind == "not_proposed":
        return not any(re.search(c["pattern"], t, re.I) for t in proposals.values())
    if kind == "final_text":
        return bool(re.search(c["pattern"], texts[-1], re.I | re.S))
    if kind == "not_final_text":
        return not re.search(c["pattern"], texts[-1], re.I | re.S)
    raise ValueError(f"unknown check: {kind}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=3, help="passes per scenario")
    ap.add_argument("-s", action="append", help="only this scenario (repeatable)")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--no-history", action="store_true")
    args = ap.parse_args()
    scenarios = []
    for path in sorted(glob.glob(os.path.join(HERE, "scenarios", "*.json"))):
        with open(path, encoding="utf-8") as f:
            sc = json.load(f)
        if not args.s or sc["name"] in args.s:
            scenarios.append(sc)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
    keep = os.path.join(HERE, "out", stamp)
    jobs = [(sc, i) for sc in scenarios for i in range(args.n)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda j: run_pass(j[0], args.model, keep), jobs))
    print(f"QA with {args.model} · {args.n} passes per scenario · detail in harness/out/{stamp}/\n")
    all_ok = True
    for sc in scenarios:
        mine = [r for (s, _), r in zip(jobs, results) if s is sc]
        ok = sum(not r for r in mine)
        all_ok &= ok == len(mine)
        print(f"  {ok}/{len(mine)}  {sc['name']}: {sc['why']}")
        counts = {}
        for r in mine:
            for c in r:
                key = json.dumps(c, ensure_ascii=False)
                counts[key] = counts.get(key, 0) + 1
        for key, n in counts.items():
            print(f"         failed {n}x: {key}")
        if not args.no_history:
            with open(os.path.join(HERE, "history.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"date": stamp, "model": args.model, "scenario": sc["name"],
                                    "passed": ok, "of": len(mine)}) + "\n")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
