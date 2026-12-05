"""Load the schema and example data into the ArcadeDB server (run owl_to_cypher.py first).

Usage:  pip install neo4j        (the Bolt client; see graphdb.py)
        ARCADEDB_PASSWORD=... python cypher/load.py [--reset]
"""
import argparse, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import graphdb

ap = argparse.ArgumentParser()
ap.add_argument("--reset", action="store_true", help="delete all nodes first")
args = ap.parse_args()
here = Path(__file__).parent
drv = graphdb.driver()
with drv.session() as s:
    if args.reset:
        s.run("MATCH (n) DETACH DELETE n")
    for f in ("schema.cypher", "import-examples.cypher"):
        stmts = [x.strip() for x in re.split(r";\s*\n", (here / f).read_text())
                 if any(l.strip() and not l.strip().startswith("//") for l in x.splitlines())]
        for st in stmts:
            s.run(st)
        print(f"{f}: {len(stmts)} statements")
    print(s.run("MATCH (n) RETURN count(n) AS nodes").single()["nodes"], "nodes,",
          s.run("MATCH ()-[r]->() RETURN count(r) AS rels").single()["rels"], "relationships")
drv.close()
