"""Write a Trial Conduct rdflib graph into the graph database (an ArcadeDB server over Bolt) in batches, using the same
labels, keys and relationship types as the generated schema (cypher/owl_to_cypher.py). Operational nodes MERGE on their business key (or ct:key); links to
reference data (statuses, visit types...) MATCH the reference node by IRI.
"""
import contextlib, io, sys
from collections import defaultdict
from datetime import timezone
from pathlib import Path
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, XSD

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "cypher"))
with contextlib.redirect_stdout(io.StringIO()):
    import owl_to_cypher as T  # regenerates cypher/ outputs; exposes IDENT, ANC, naming helpers

BATCH = 2000


def py(l: Literal):
    v = l.toPython()
    if l.datatype == XSD.decimal:
        return float(v)
    if l.datatype == XSD.dateTime and getattr(v, "tzinfo", None) is None:
        return v.replace(tzinfo=timezone.utc)
    return v


def split(statements_text):
    return [x.strip() for x in statements_text.split(";\n") if any(l.strip() and not l.strip().startswith("//") for l in x.splitlines())]


def plan(g):
    """The load as a list of (cypher, rows) batches: nodes first (MERGE on business key or ct:key), then relationships.
    Used by write() for the ArcadeDB server over Bolt and by export_bundle.py for the Java app's embedded ArcadeDB."""
    ident, groups = {}, defaultdict(list)
    for subj, t in g.subject_objects(RDF.type):
        if t not in T.class_set or subj in ident:
            continue
        types = {x for x in g.objects(subj, RDF.type) if x in T.class_set}
        types = {x for x in types if not any(x in T.ANC[o] for o in types if o != x)}
        kind = T.IDENT[next(iter(types))]
        if kind[0] == "reference":
            continue
        label, props = None, None
        for tt in sorted(types, key=str):  # prefer a declared business key whose values are present
            k = T.IDENT[tt]
            if k[2] != ["key"] and all(g.value(subj, T.CT[p]) is not None for p in k[2]):
                label, props = T.local(k[1]), tuple(k[2]); break
        if label is None:
            label, props = T.local(T.IDENT[next(iter(types))][1]), ("key",)
        labels = sorted({T.local(x) for x in types} | {T.local(a) for x in types for a in T.ANC[x]} - {label})
        row = {"id": {p: py(g.value(subj, T.CT[p])) for p in props}, "props": {}}
        for p, o in g.predicate_objects(subj):
            if isinstance(o, Literal):
                row["props"][T.local(p)] = py(o)
        row["props"].setdefault("name", row["props"].get("name") or str(row["props"].get("key", "")))
        ident[subj] = (label, props, row["id"])
        groups[(label, props, tuple(labels))].append(row)
    out = []
    for (label, props, labels), rows in groups.items():
        match = ", ".join(f"{p}: r.id.{p}" for p in props)
        all_labels = ":".join([label] + [x for x in labels if x != label])  # all labels at creation (see owl_to_cypher.py)
        out.append((f"UNWIND $rows AS r MERGE (n:{all_labels} {{{match}}}) SET n += r.props", rows, "nodes"))
    rels = defaultdict(list)
    for subj, (label, props, idv) in ident.items():
        for p, o in g.predicate_objects(subj):
            if p not in T.obj_props or not isinstance(o, URIRef):
                continue
            rtype = T.snake_upper(T.local(p))
            if o in ident:
                l2, p2, id2 = ident[o]
                rels[(rtype, label, props, l2, p2)].append({"a": idv, "b": id2})
            elif str(o).startswith(str(T.CT)):
                rels[(rtype, label, props, "Reference", ("uri",))].append({"a": idv, "b": {"uri": str(o)}})
    for (rtype, l1, p1, l2, p2), rows in rels.items():
        m1 = ", ".join(f"{p}: r.a.{p}" for p in p1)
        m2 = ", ".join(f"{p}: r.b.{p}" for p in p2)
        out.append((f"UNWIND $rows AS r MATCH (a:{l1} {{{m1}}}) MATCH (b:{l2} {{{m2}}}) MERGE (a)-[:{rtype}]->(b)", rows, "relationships"))
    return out


def setup_statements():
    return split((ROOT / "cypher" / "schema.cypher").read_text()) + split((ROOT / "cypher" / "import-reference.cypher").read_text())


def write(g, driver, reset=False, log=print):
    with driver.session() as s:
        if reset:
            log("deleting existing data...")
            while s.run("MATCH (n) WITH n LIMIT 20000 DETACH DELETE n RETURN count(*) AS c").single()["c"]:
                pass
        for st in setup_statements():
            s.run(st)
        counts = {"nodes": 0, "relationships": 0}
        for q, rows, kind in plan(g):
            for i in range(0, len(rows), BATCH):
                s.run(q, rows=rows[i:i + BATCH]); counts[kind] += len(rows[i:i + BATCH])
    log(f"wrote {counts['nodes']} nodes and {counts['relationships']} relationships")
    return counts["nodes"], counts["relationships"]
