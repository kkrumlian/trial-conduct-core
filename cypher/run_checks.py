"""Run every query in checks.cypher against the ArcadeDB server and print the problems found.

Usage:  pip install neo4j        (the Bolt client; see graphdb.py)
        ARCADEDB_PASSWORD=... python cypher/run_checks.py [--as-of 2026-11-27]
"""
import argparse, datetime, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import graphdb

ap = argparse.ArgumentParser()
ap.add_argument("--as-of", default=datetime.date.today().isoformat())
args = ap.parse_args()
here = Path(__file__).parent
text = "\n".join((here / f).read_text() for f in ("checks.cypher", "checks-keys.cypher") if (here / f).exists())
queries = [q.strip() for q in re.split(r";\s*\n", text) if "MATCH" in q]
drv = graphdb.driver()
with drv.session() as s:
    total = 0
    for q in queries:
        for row in s.run(q, asOf=datetime.date.fromisoformat(args.as_of)):
            total += 1
            print(" | ".join(str(v) for v in row.values()))
    print(f"{total} problems as of {args.as_of}")
drv.close()
