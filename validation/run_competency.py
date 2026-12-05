"""Level 2: run the competency questions in competency-questions.yaml and compare with expected rows.

Usage: python validation/run_competency.py   (writes validation/competency-results.md)
"""
import glob, sys
from pathlib import Path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ct_files as F  # the one list of model files
import yaml
from rdflib import Graph, URIRef

ROOT = Path(__file__).resolve().parent.parent
spec = yaml.safe_load((Path(__file__).parent / "competency-questions.yaml").read_text())
g = F.load(F.ONTOLOGY, F.REFERENCE, F.EXAMPLES)
fixtures = Path(__file__).parent / "cq-fixtures.ttl"  # extra cases that give "should find nothing" questions a positive hit
if fixtures.exists():
    g.parse(fixtures)
NS = {"ct:": "https://w3id.org/open-ct/ontology#", "ex:": "https://example.org/ct-demo/"}


def norm(v):
    s = str(v)
    for p, ns in NS.items():
        if isinstance(v, URIRef) and s.startswith(ns):
            return p + s[len(ns):]
    try:
        return f"{float(s):.2f}" if "." in s and s.replace(".", "", 1).replace("-", "", 1).isdigit() else s
    except ValueError:
        return s


out = ["# Competency question results", "", "| ID | Area | Question | Result |", "|---|---|---|---|"]
fails = 0
for q in spec["questions"]:
    rows = sorted(tuple(norm(x) for x in r) for r in g.query(spec["prefixes"] + q["query"]))
    exp = sorted(tuple(norm(x) for x in r) for r in q["expect"])
    ok = rows == exp
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {q['id']}  {q['question']}" + ("" if ok else f"\n      expected {exp}\n      got      {rows}"))
    out.append(f"| {q['id']} | {q['area']} | {q['question']} | {'✅ pass' if ok else '❌ fail'} |")
for gp in spec.get("gaps", []):
    print(f"GAP   {gp['id']}  {gp['question']}")
    out.append(f"| {gp['id']} | gap | {gp['question']} | ⚠️ not answerable: {gp['why']} |")
n = len(spec["questions"])
summary = f"{n - fails}/{n} answerable questions pass; {len(spec.get('gaps', []))} documented gaps."
print("\n" + summary)
(Path(__file__).parent / "competency-results.md").write_text("\n".join(out + ["", summary]) + "\n")
sys.exit(1 if fails else 0)
