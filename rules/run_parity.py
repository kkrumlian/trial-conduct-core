"""Parity test: both implementations of every rule (SHACL-SPARQL and Cypher) must flag the same rules on the
same data. For each test file it validates with pyshacl, loads the same file into the ArcadeDB server and runs
cypher/checks.cypher, then compares the sets of rule IDs. Evaluated as of 2026-11-27.

Usage: pip install rdflib pyshacl pyyaml neo4j        (neo4j is the Bolt client; see graphdb.py)
       ARCADEDB_PASSWORD=... ARCADEDB_DATABASE=scratch python rules/run_parity.py
WARNING: deletes all nodes in the target database for each test file. Use a scratch database.
"""
import datetime, glob, io, os, re, sys, contextlib
from pathlib import Path
import pyshacl
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import XSD

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "cypher"))
import ct_files as F, graphdb
with contextlib.redirect_stdout(io.StringIO()):
    import owl_to_cypher as T  # regenerates cypher/ outputs, exposes cypher_import()

AS_OF = "2026-11-27"
CT = Namespace("https://w3id.org/open-ct/ontology#")
RULE_NS = "https://w3id.org/open-ct/rules#"
model = F.load(F.ONTOLOGY, F.REFERENCE)
shapes = F.load(F.RULES)  # business rules only; structural shapes have no Cypher twin
checks = [q.strip() for q in re.split(r";\s*\n", (ROOT / "cypher" / "checks.cypher").read_text()) if "MATCH" in q]
schema = [x.strip() for x in re.split(r";\s*\n", (ROOT / "cypher" / "schema.cypher").read_text())
          if any(l.strip() and not l.strip().startswith("//") for l in x.splitlines())]


def shacl_rules(data):
    g = data + model
    g.add((CT.AsOf, CT.asOfDate, Literal(AS_OF, datatype=XSD.date)))
    _, rg, _ = pyshacl.validate(g, shacl_graph=shapes, inference="rdfs", advanced=True)
    SHN = Namespace("http://www.w3.org/ns/shacl#")
    return {str(s)[len(RULE_NS):] for s in rg.objects(None, SHN.sourceShape) if str(s).startswith(RULE_NS)}


def cypher_rules(session, data):
    session.run("MATCH (n) DETACH DELETE n")
    stmts, _, _ = T.cypher_import(data)
    for st in [x for x in stmts if x and not x.startswith("//")]:
        session.run(st)
    found = set()
    for q in checks:
        for row in session.run(q, asOf=datetime.date.fromisoformat(AS_OF)):
            found.add(row["rule"])
    return found


files = sorted(glob.glob(str(ROOT / "validation" / "tests" / "bad" / "*.ttl"))) + \
        sorted(glob.glob(str(ROOT / "validation" / "tests" / "good" / "*.ttl"))) + ["examples (all)"]
drv = graphdb.driver()
fails = 0
with drv.session() as s:
    for st in schema:
        s.run(st)
    for f in files:
        data = F.load(F.EXAMPLES) if f == "examples (all)" else Graph().parse(f)
        a, b = shacl_rules(data), cypher_rules(s, data)
        ok = a == b
        fails += not ok
        name = f if f == "examples (all)" else str(Path(f).relative_to(ROOT / "validation" / "tests"))
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {sorted(a) or '-'}" + ("" if ok else f"\n      SHACL only: {sorted(a - b)}\n      Cypher only: {sorted(b - a)}"))
    s.run("MATCH (n) DETACH DELETE n")
drv.close()
print(f"\n{fails} file(s) where SHACL and Cypher disagree" if fails else "\nSHACL and Cypher agree on every file")
sys.exit(1 if fails else 0)
