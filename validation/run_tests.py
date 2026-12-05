"""Level 1c: rule regression tests. Every file in tests/bad/ must trigger the message in its '# expect:' line;
every file in tests/good/ must produce no findings at all. Evaluated as of 2026-11-27.

Usage: python validation/run_tests.py
"""
import glob, sys
from pathlib import Path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ct_files as F  # the one list of model files
import pyshacl
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import XSD

ROOT = Path(__file__).resolve().parent.parent
CT = Namespace("https://w3id.org/open-ct/ontology#")
import subprocess
subprocess.run([sys.executable, str(F.ROOT / "rules" / "build_rules.py")], check=True, stdout=subprocess.DEVNULL)
onto = F.load(F.ONTOLOGY, F.REFERENCE)
shapes = F.load(F.SHAPES, F.RULES)


def findings(path):
    g = Graph().parse(path) + onto
    g.add((CT.AsOf, CT.asOfDate, Literal("2026-11-27", datatype=XSD.date)))
    _, _, text = pyshacl.validate(g, shacl_graph=shapes, inference="rdfs", advanced=True)
    return [l.strip()[len("Message: "):] for l in text.splitlines() if l.strip().startswith("Message:")]


fails = 0
here = Path(__file__).parent / "tests"
for f in sorted(glob.glob(str(here / "bad" / "*.ttl"))):
    expect = Path(f).read_text().splitlines()[0].split("expect:", 1)[1].strip()
    msgs = findings(f)
    hit = any(expect in m for m in msgs)
    fails += not hit
    print(f"{'PASS' if hit else 'FAIL'}  bad/{Path(f).name}" + ("" if hit else f"  expected '{expect}', got {msgs}"))
for f in sorted(glob.glob(str(here / "good" / "*.ttl"))):
    msgs = findings(f)
    fails += bool(msgs)
    print(f"{'PASS' if not msgs else 'FAIL'}  good/{Path(f).name}" + ("" if not msgs else f"  unexpected: {msgs}"))
print(f"\n{fails} failing" if fails else "\nall rule tests pass")
sys.exit(1 if fails else 0)
