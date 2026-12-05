"""Validate clinical trial data against the Trial Conduct ontology, structural shapes and business rules, then run the sample queries.

Usage:  pip install rdflib pyshacl pyyaml
        python validate.py                                  (all examples, as of today)
        python validate.py examples/sample-claim.ttl        (specific files)
        python validate.py --as-of 2026-11-27               (fix the evaluation date)
"""
import argparse, datetime, glob, subprocess, sys
from pathlib import Path
import pyshacl
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import XSD
import ct_files as F

CT = Namespace("https://w3id.org/open-ct/ontology#")
ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="*")
ap.add_argument("--as-of", default=datetime.date.today().isoformat())
args = ap.parse_args()

# keep generated rules in step with rules/rules.yaml
subprocess.run([sys.executable, str(F.ROOT / "rules" / "build_rules.py")], check=True, stdout=subprocess.DEVNULL)

model = F.load(F.ONTOLOGY, F.REFERENCE)
shapes = F.load(F.SHAPES, F.RULES)
data = Graph()
for f in args.files or F.EXAMPLES:
    data.parse(f)

graph = data + model  # reference individuals (states, CARCs, policies) must be visible to the rules
graph.add((CT.AsOf, CT.asOfDate, Literal(args.as_of, datatype=XSD.date)))
conforms, _, text = pyshacl.validate(graph, shacl_graph=shapes, inference="rdfs", advanced=True)
print(f"As of {args.as_of}  Conforms: {conforms}")
for line in text.splitlines():
    line = line.strip()
    if line.startswith(("Severity:", "Focus Node:", "Message:")):
        print("  " + line)

for q in sorted(glob.glob(str(F.ROOT / "queries" / "*.rq"))):
    print(f"\n== {Path(q).name}")
    for row in graph.query(Path(q).read_text()):
        print("  " + " | ".join(str(x) for x in row))
