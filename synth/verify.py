"""Check that the business rules find exactly the problems synth/generate.py planted, no more and no fewer.

Run after loading synth/out into the ArcadeDB server (see synth/README.md). Compares, per rule, the set of focus records from
cypher/checks.cypher (as of the dataset's date) with out/truth.json. Rules with nothing planted must find nothing.
Usage: ARCADEDB_PASSWORD=... python synth/verify.py
"""
import datetime, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import graphdb
truth = json.loads((ROOT / "synth" / "out" / "truth.json").read_text())
as_of = datetime.date.fromisoformat(truth["as_of"])
text = (ROOT / "cypher" / "checks.cypher").read_text() + "\n" + (ROOT / "cypher" / "checks-keys.cypher").read_text()
checks = [q.strip() for q in re.split(r";\s*\n", text) if "MATCH" in q]
drv = graphdb.driver()


def norm(rule, focus):
    if rule == "change-without-reason":  # audit keys carry a load counter: AU|<item value key>|n
        return "AUDIT|" + focus[3:].rsplit("|", 1)[0]
    return focus


found = {}
with drv.session() as s:
    for q in checks:
        rule = re.search(r"'([a-z0-9-]+)' AS rule", q).group(1)
        t0 = datetime.datetime.now()
        rows = [r.values() for r in s.run(q, asOf=as_of)]
        found[rule] = ({norm(rule, str(r[2])) for r in rows}, (datetime.datetime.now() - t0).total_seconds())
drv.close()
ok = True
print(f"{'rule':38s} {'planted':>8s} {'found':>6s}  result")
for rule in sorted(set(found) | set(truth["planted"])):
    exp = set(truth["planted"].get(rule, []))
    got, secs = found.get(rule, (set(), 0))
    match = exp == got
    ok &= match
    print(f"{rule:38s} {len(exp):8d} {len(got):6d}  {'MATCH' if match else 'DIFF'}  ({secs:.2f}s)")
    if not match:
        for x in sorted(exp - got)[:5]: print(f"      planted, not found: {x}")
        for x in sorted(got - exp)[:5]: print(f"      found, not planted: {x}")
print("\nALL MATCH" if ok else "\nMISMATCHES FOUND")
sys.exit(0 if ok else 1)
