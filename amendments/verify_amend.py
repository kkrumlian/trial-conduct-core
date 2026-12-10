"""Check Amendment What-If on the planted deltas in amendments/planted, the way synth/verify.py checks the rules.

Always (no database): each planted delta is valid against delta.schema.json and loaders/amend.py applies it cleanly,
with the expected design (visits, windows, schedule) and visit occurrences to rebind.

With --db (an ArcadeDB server, see graphdb.py; use a scratch database, it is wiped): the study bundle is loaded, the
rules run, the delta is applied, the rules run again with the forward rebinding and once more with the hindsight
rebinding, and the impact queries (impact.cypher) run. The results must match each planted file's "expect" block
exactly: findings opened and closed per rule, subjects to re-consent per site, and procedures per site. Two checks
are recomputed from the bundle without the database, as an independent oracle: visit-window findings a window change
avoids, and the subjects to re-consent.

Usage:
  python amendments/verify_amend.py --bundle ../app/src/main/resources/bundle/ct-graph.json.gz
  ARCADEDB_PASSWORD=... ARCADEDB_DATABASE=ctscratch python amendments/verify_amend.py --bundle ... --db [--write-expected]
The Java app runs the same planted files through its own sandbox (WhatIf) and must match the same "expect" blocks.
"""
import argparse, datetime, json, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
import amend

HERE = Path(__file__).resolve().parent


def queries(path):
    """name -> cypher, from a file of "// name: ..." headed statements ending in ";"."""
    out, text = {}, path.read_text()
    for part in re.split(r";\s*\n", text):
        m = re.search(r"^// ([a-z0-9-]+): .*$", part, re.M)
        body = "\n".join(l for l in part.splitlines() if not l.startswith("//")).strip()
        if m and "MATCH" in body:
            out[m.group(1)] = body
    return out


def study_of(keys, studies):
    for k in keys:
        seg = str(k).split("|")
        if len(seg) > 1 and seg[1] in studies:
            return seg[1]
        if seg[0] in studies:
            return seg[0]
        for s in seg:
            if s in studies:
                return s
    return None


# ------------------------------------------------------------------ the oracle (no database)
def oracle(bd, planted, steps, rebind):
    """What a window change must avoid, and who must re-consent, recomputed from the bundle records."""
    d = planted["delta"]
    sid = d["studyId"]
    eff = datetime.date.fromisoformat(d["effectiveFrom"])
    out = {}
    # visit-out-of-window, for visits timed from day 0: outside the window they ran under, inside the new one
    new_tc = {}
    for q, rows, kind in steps:
        if kind == "nodes" and "TimingConstraint" in q:
            for r in rows:
                new_tc[r["id"]["key"].split("|")[-1]] = (r["props"]["earliestOffsetDays"], r["props"]["latestOffsetDays"])
    changed = {c["visit"] for c in d["changes"] if c["type"] == "window"}
    avoided, closed = set(), set()
    for vk in bd.keys("PlannedVisit"):
        oid = (bd.props(vk) or {}).get("oid")
        if not vk.startswith(f"VIS|{sid}|") or oid not in changed:
            continue
        tck = next((a["key"] for a in bd.sources(vk, "CONSTRAINS")), None)
        tp = bd.props(tck) if tck else None
        for occ in bd.sources(vk, "OCCURRENCE_OF"):
            op = bd.props(occ["key"]) or {}
            if not tp or op.get("studyDay") is None:
                continue
            day = op["studyDay"]
            lo, hi = new_tc[oid]
            if (day < tp["earliestOffsetDays"] or day > tp["latestOffsetDays"]) and lo <= day <= hi:
                avoided.add(occ["key"])
                if op.get("visitDate") is not None and op["visitDate"] >= eff:
                    closed.add(occ["key"])
    out["visit-out-of-window"] = {"avoided": sorted(avoided), "forwardClosed": sorted(closed)}
    # re-consent: active subjects (enrolled or screening) need consent to the new version, which nobody has yet
    by_site = defaultdict(int)
    for k, (label, idv, p) in bd.nodes.items():
        if label != "StudySubject" or idv.get("studyId") != sid:
            continue
        st = [b.get("uri", "").split("#")[-1] for t, b in bd.out.get(k, []) if t == "SUBJECT_STATUS"]
        if not set(st) & {"SubjectEnrolled", "SubjectScreening"}:
            continue
        site = next((b.get("siteId") for t, b in bd.out.get(k, []) if t == "ENROLLED_AT"), None)
        by_site[site] += 1
    out["reconsent"] = dict(sorted(by_site.items()))
    return out


# ------------------------------------------------------------------ the database run
def run_db(bd_path, planted, steps, rebind, as_of):
    import gzip
    import graphdb
    gw = amend._graph_writer()
    d = planted["delta"]
    sid = d["studyId"]
    checks_text = (ROOT / "cypher" / "checks.cypher").read_text() + "\n" + (ROOT / "cypher" / "checks-keys.cypher").read_text()
    checks = [q.strip() for q in re.split(r";\s*\n", checks_text) if "MATCH" in q]
    imp = queries(HERE / "impact.cypher")
    drv = graphdb.driver()
    with gzip.open(bd_path, "rt", encoding="utf-8") as fh:
        bundle = json.load(fh)

    def write_steps(s, sts):
        for st in sts:
            rows = [amend._dec(r) for r in st["rows"]]
            for i in range(0, len(rows), 2000):
                s.run(st["cypher"], rows=rows[i:i + 2000]).consume()

    def rules(s):
        studies = [r["id"] for r in s.run("MATCH (x:Study) RETURN x.studyId AS id")]
        hits = defaultdict(set)
        for q in checks:
            rule = re.search(r"'([a-z0-9-]+)' AS rule", q).group(1)
            for r in s.run(q, asOf=as_of):
                v = r.values()
                ev = [x for x in (r.get("evidence") or []) if x is not None] if "evidence" in r.keys() else []
                focus = str(v[2])
                if study_of([focus] + ev, studies) == sid:
                    hits[rule].add(focus)
        return hits

    with drv.session() as s:
        while s.run("MATCH (n) WITH n LIMIT 20000 DETACH DELETE n RETURN count(*) AS c").single()["c"]:
            pass
        for st in gw.setup_statements():
            s.run(st).consume()
        write_steps(s, bundle["steps"])
        base = rules(s)
        write_steps(s, [{"cypher": q, "rows": amend._enc(r)} for q, r, _ in steps])
        if rebind["forward"]:
            s.run(amend.REBIND, rows=rebind["forward"]).consume()
        fwd = rules(s)
        params = {"study": sid, "version": f"PV|{sid}|{d['newVersion']}", "asOf": as_of,
                  "effective": datetime.date.fromisoformat(d["effectiveFrom"]),
                  "base": next(r["b"]["key"] for q, rows, k in steps if "SUPERSEDES" in q for r in rows)}
        recon = [dict(r) for r in s.run(imp["reconsent"], **params)]
        work = [dict(r) for r in s.run(imp["workload"], **params)]
        if rebind["hindsight"]:
            s.run(amend.HINDSIGHT, rows=rebind["hindsight"]).consume()
        hind = rules(s)
    drv.close()
    return summarize(base, fwd, hind, recon, work)


def summarize(base, fwd, hind, recon, work):
    """The comparable result of one run; the app's WhatIf builds the same shape."""
    def diff(a, b):
        out = {}
        for rule in sorted(set(a) | set(b)):
            x = sorted(a.get(rule, set()) - b.get(rule, set()))
            if x:
                out[rule] = x
        return out
    by_site = defaultdict(int)
    for r in recon:
        by_site[r["site"]] += 1
    wl = defaultdict(lambda: {"old": 0, "new": 0})
    for r in work:
        wl[r["site"]][r["version"]] += r["procedures"]
    return {"findings": {"forwardNew": diff(fwd, base), "forwardClosed": diff(base, fwd),
                         "avoided": diff(base, hind), "hindsightNew": diff(hind, base)},
            "reconsent": dict(sorted(by_site.items())),
            "procedures": {k: dict(v) for k, v in sorted(wl.items())}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True, help="a data bundle holding the planted deltas' study (the demo bundle)")
    ap.add_argument("--db", action="store_true", help="also run the rules on an ArcadeDB server (scratch database: it is wiped)")
    ap.add_argument("--write-expected", action="store_true", help="store each run's result as the planted file's expect block")
    ap.add_argument("only", nargs="*", help="planted file names to run (default: all)")
    a = ap.parse_args()
    if a.db:
        import graphdb
        if graphdb.DATABASE == "trialconduct":
            raise SystemExit("--db wipes the database: set ARCADEDB_DATABASE to a scratch database, not trialconduct")
    try:
        import jsonschema
        schema = json.loads((HERE / "delta.schema.json").read_text())
    except ImportError:
        jsonschema = None
        print("(jsonschema not installed: schema check skipped)")
    bd = amend.Bundle.read(a.bundle)
    ok = True
    for path in sorted((HERE / "planted").glob("*.json")):
        if a.only and path.stem not in a.only and path.name not in a.only:
            continue
        planted = json.loads(path.read_text())
        problems = []
        if jsonschema:
            for e in jsonschema.Draft202012Validator(schema).iter_errors(planted["delta"]):
                problems.append(f"schema: {e.message}")
        steps, rebind, report = amend.apply(bd, planted["delta"])
        if report["notes"]:
            problems.append(f"notes: {report['notes']}")
        exp = planted.get("expect", {})
        got_design = {"counts": report["counts"]}
        if exp.get("design") and exp["design"] != got_design:
            problems.append(f"design: expected {exp['design']}, got {got_design}")
        orc = oracle(bd, planted, steps, rebind)
        result = None
        if a.db:
            result = run_db(a.bundle, planted, steps, rebind, datetime.date.fromisoformat(planted["asOf"]))
            f = result["findings"]
            vow = orc["visit-out-of-window"]
            if f["avoided"].get("visit-out-of-window", []) != vow["avoided"]:
                problems.append(f"oracle: visit-out-of-window avoided {len(vow['avoided'])} expected, "
                                f"rules gave {len(f['avoided'].get('visit-out-of-window', []))}")
            if f["forwardClosed"].get("visit-out-of-window", []) != vow["forwardClosed"]:
                problems.append("oracle: visit-out-of-window closed forward differs")
            if result["reconsent"] != orc["reconsent"]:
                problems.append(f"oracle: re-consent {orc['reconsent']} expected, query gave {result['reconsent']}")
            if a.write_expected:
                planted["expect"] = {"design": got_design, **result}
                path.write_text(json.dumps(planted, indent=2) + "\n")
            elif exp.get("findings") is not None:
                for k in ("findings", "reconsent", "procedures"):
                    if exp.get(k) != result[k]:
                        problems.append(f"{k}: differs from the expected result")
            else:
                problems.append("no expect block yet: run with --write-expected and review it")
        elif a.write_expected:
            planted["expect"] = {**exp, "design": got_design}
            path.write_text(json.dumps(planted, indent=2) + "\n")
        ok &= not problems
        line = f"{path.stem:16s} {'ok' if not problems else 'FAIL'}"
        if result:
            f = result["findings"]
            n = lambda x: sum(len(v) for v in x.values())
            line += (f"  new {n(f['forwardNew'])}, avoided {n(f['avoided'])}, re-consent {sum(result['reconsent'].values())}, "
                     f"procedures {sum(v['old'] for v in result['procedures'].values())} -> {sum(v['new'] for v in result['procedures'].values())}")
        print(line)
        for p in problems:
            print("   ", p)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
