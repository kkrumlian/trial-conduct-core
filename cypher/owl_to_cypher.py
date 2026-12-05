"""Translate the Trial Conduct OWL + SHACL model into a labelled property graph model (YAML/JSON) and the openCypher
the graph database (embedded ArcadeDB in the app, an ArcadeDB server for the Python tools) needs: constraints and
the statements that load reference and example data.

Usage:  pip install rdflib pyyaml
        python cypher/owl_to_cypher.py
Outputs (in cypher/):
  graph-model.yaml / graph-model.json   the property graph model: labels, keys, properties, relationships, rules
  schema.cypher                         uniqueness constraints on business keys
  import-reference.cypher               the ontology's reference individuals (code lists)
  import-examples.cypher                the reference individuals + all example data
  checks-keys.cypher, reference-codes.csv, conversion-report.md
"""
import glob, json, re
from collections import defaultdict
from pathlib import Path
import yaml
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "cypher"
CT = Namespace("https://w3id.org/open-ct/ontology#")
SH = Namespace("http://www.w3.org/ns/shacl#")
SPEC = "https://w3id.org/open-ct/graph-model/1"
COLOURS = {"design": "#4C8EDA", "conduct": "#57C7A4", "safety": "#DA7194", "dosing": "#F79767", "base": "#A5ABB6"}

XSD_TO_CYPHER = {
    XSD.string: "STRING", XSD.anyURI: "STRING", XSD.boolean: "BOOLEAN", XSD.date: "DATE",
    XSD.dateTime: "ZONED DATETIME", XSD.decimal: "FLOAT", XSD.double: "FLOAT", XSD.float: "FLOAT",
    XSD.integer: "INTEGER", XSD.positiveInteger: "INTEGER", XSD.nonNegativeInteger: "INTEGER",
}
report = defaultdict(list)


def local(u):
    return str(u).split("#")[-1].split("/")[-1]


def kebab(name):
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "-", name)
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def snake_upper(name):
    return kebab(name).replace("-", "_").upper()


def text(g, s, p):
    for o in g.objects(s, p):
        if isinstance(o, Literal) and (o.language in (None, "en")):
            return str(o)
    return None


# ---------------------------------------------------------------- load (file lists come from ct_files.py)
import sys
sys.path.insert(0, str(ROOT))
import ct_files as F

onto, module_of = Graph(), {}
for f, mod in F.MODULES.items():
    for path in (ROOT / f, ROOT / "reference" / f"{mod}-reference.ttl"):
        g = Graph().parse(path)
        for c in set(g.subjects(RDF.type, OWL.Class)) | set(g.subjects(RDF.type, OWL.ObjectProperty)) | set(g.subjects(RDF.type, OWL.DatatypeProperty)):
            module_of.setdefault(c, mod)
        onto += g
shapes = F.load(F.SHAPES, F.RULES)
data = F.load(F.EXAMPLES)
full = onto + data

classes = sorted(c for c in onto.subjects(RDF.type, OWL.Class) if str(c).startswith(str(CT)))
obj_props = sorted(p for p in onto.subjects(RDF.type, OWL.ObjectProperty) if str(p).startswith(str(CT)))
dt_props = sorted(p for p in onto.subjects(RDF.type, OWL.DatatypeProperty) if str(p).startswith(str(CT)))
functional = set(onto.subjects(RDF.type, OWL.FunctionalProperty))
class_set = set(classes)


def ancestors(c, seen=None):
    seen = set() if seen is None else seen
    for sup in onto.objects(c, RDFS.subClassOf):
        if sup in class_set and sup not in seen:
            seen.add(sup)
            ancestors(sup, seen)
    return seen


ANC = {c: ancestors(c) for c in classes}


def most_general(cs):
    """Drop classes whose ancestor is also in the set."""
    cs = {c for c in cs if c in class_set}
    return sorted(c for c in cs if not (ANC[c] & cs))


def types_of(r):
    ts = {t for t in full.objects(r, RDF.type) if t in class_set}
    return {t for t in ts if not any(t in ANC[o] for o in ts if o != t)}  # most specific


node_id = {c: kebab(local(c)) for c in classes}


def classes_in(g, p, pred):
    """Classes named by rdfs:domain / rdfs:range, expanding owl:unionOf lists."""
    out = []
    for o in g.objects(p, pred):
        if o in class_set:
            out.append(o)
        else:
            for lst in g.objects(o, OWL.unionOf):
                out += [m for m in g.items(lst) if m in class_set]
    return out


# Object properties whose values are classes (punning), e.g. typicalAction -> ct:VisitScheduled.
punned = {p for p in obj_props if any(o in class_set for o in full.objects(None, p))}

# ---------------------------------------------------------------- identity
def is_reference(c):
    return any(onto.value(x, CT.referenceData) is not None and onto.value(x, CT.referenceData).toPython() is True
               for x in {c} | ANC[c])


def declared_key(c):
    """(declaring class, [props]) from ct:businessKey on c or its nearest ancestor, else None."""
    for x in sorted({c} | ANC[c], key=lambda a: -len(ANC[a])):  # most specific first
        v = onto.value(x, CT.businessKey)
        if v is not None:
            return x, [t.strip() for t in str(v).split(",") if t.strip()]
    return None


def identity(c):
    """How instances of c are identified: ('reference', root) or ('key', declaring class, props)."""
    if is_reference(c):
        return ("reference", c)
    dk = declared_key(c)
    if dk:
        return ("key", dk[0], dk[1])
    root = min({c} | ANC[c], key=lambda a: (len(ANC[a]), local(a)))  # most general ancestor (none declare a key)
    return ("key", root, ["key"])


IDENT = {c: identity(c) for c in classes}
KEY_DECLARERS = {}  # class -> props, for operational classes that carry a uniqueness rule
for c, idn in IDENT.items():
    if idn[0] == "key":
        KEY_DECLARERS.setdefault(idn[1], idn[2])
REF_ROOTS = sorted({c for c in classes if is_reference(c) and not any(is_reference(a) for a in ANC[c])}, key=local)
SPECIAL_PROPS = {CT.asOfDate, CT.key, CT.code, CT.sourceRef}

# ---------------------------------------------------------------- nodes
nodes = {
    "reference": {
        "label": "Reference",
        "description": ("Base label for reference data maintained with the ontology (visit types, statuses, code lists, "
                        "policies). Identified by IRI and by a short code. Operational data does not carry this label."),
        "properties": {
            "uri": {"type": "STRING", "unique": True, "description": "The IRI of the reference instance."},
            "code": {"type": "STRING", "description": "Short stable code, e.g. 'CO' or 'ENROLL_ACTIVE'."},
            "name": {"type": "STRING", "description": "Display name (rdfs:label or skos:prefLabel)."},
        },
        "extensions": {"display": {"x": 0, "y": -300, "colour": COLOURS["base"]}},
    }
}
for c in classes:
    implied = sorted(local(a) for a in ANC[c]) + (["Reference"] if IDENT[c][0] == "reference" else [])
    n = {"labels": {"identifier": local(c), "implied": implied}}
    desc = text(onto, c, RDFS.comment)
    if desc:
        n["description"] = desc[:1024]
    lab = text(onto, c, RDFS.label)
    if lab and lab != local(c):
        n["aliases"] = [lab]
    n["reference"] = str(c)
    idn = IDENT[c]
    custom = {"module": module_of.get(c, "design"),
              "identity": ("reference data: uri + code" if idn[0] == "reference"
                           else f"business key {idn[2]} declared on {local(idn[1])}")}
    fhir = [str(o) for o in onto.objects(c, CT.fhirElement)]
    x12 = [str(o) for o in onto.objects(c, CT.odmElement)]
    see = [str(o) for o in onto.objects(c, RDFS.seeAlso)]
    if fhir: custom["fhir_elements"] = fhir
    if x12: custom["odm_elements"] = x12
    if see: custom["see_also"] = see
    n["extensions"] = {"custom": {"open_ct": custom}}
    nodes[node_id[c]] = n


def attach_property(cid, pid, spec):
    props = nodes[cid].setdefault("properties", {})
    if pid in props:
        props[pid].update({k: v for k, v in spec.items() if k not in props[pid]})
    else:
        props[pid] = dict(spec)


dt_home = {}
for p in dt_props:
    if p in SPECIAL_PROPS:
        continue  # identity and validator plumbing, handled separately
    rng = next(onto.objects(p, RDFS.range), None)
    ptype = XSD_TO_CYPHER.get(rng, "STRING")
    if rng == XSD.decimal:
        report["lossy"].append(f"`{local(p)}`: xsd:decimal stored as FLOAT (openCypher has no decimal type; keep money in cents if exactness matters).")
    spec = {"type": ptype}
    d = text(onto, p, RDFS.comment)
    if d: spec["description"] = d[:1024]
    lab = text(onto, p, RDFS.label)
    if lab: spec["aliases"] = [lab]
    spec["reference"] = str(p)
    doms = classes_in(onto, p, RDFS.domain)
    source = "declared domain"
    if not doms:
        used = set()
        for s in data.subjects(p, None):
            used |= types_of(s)
        doms = most_general(used)
        source = "inferred from example data"
    if not doms:
        report["unattached"].append(f"`{local(p)}` has no domain and isn't used in the examples; kept under model custom data.")
        continue
    if source != "declared domain":
        report["inferred"].append(f"`{local(p)}` → {', '.join(local(d) for d in doms)} ({source}).")
    dt_home[p] = [node_id[d] for d in doms]
    for d in doms:
        attach_property(node_id[d], local(p), spec)

# ---------------------------------------------------------------- relationships
relationships = {}
rel_index = defaultdict(list)  # property -> list of rel ids


def add_rel(p, frm, to, extra_desc=None):
    base = kebab(local(p))
    rid = base if base not in relationships else f"{base}--{frm or 'any'}--{to or 'any'}"
    r = {"type": snake_upper(local(p)), "from": {}, "to": {}}
    if frm: r["from"]["node"] = frm
    if to: r["to"]["node"] = to
    d = text(onto, p, RDFS.comment) or extra_desc
    if d: r["description"] = d[:1024]
    lab = text(onto, p, RDFS.label)
    if lab: r["aliases"] = [lab]
    r["reference"] = str(p)
    if p in functional:
        r["from"]["max_count"] = 1
    relationships[rid] = r
    rel_index[p].append(rid)
    return rid


for p in sorted(punned):
    doms = classes_in(onto, p, RDFS.domain)
    spec = {"type": "LIST<STRING>", "description": (text(onto, p, RDFS.comment) or "") +
            " Values are class names (OWL punning), stored as strings.", "reference": str(p)}
    for d in doms:
        attach_property(node_id[d], local(p), spec)
    report["lossy"].append(f"`{local(p)}` points at classes, not instances; stored as a list of class names.")

for p in obj_props:
    if p in punned:
        continue
    doms = classes_in(onto, p, RDFS.domain)
    rngs = classes_in(onto, p, RDFS.range)
    if doms and rngs:
        for d in doms:
            for r in rngs:
                add_rel(p, node_id[d], node_id[r])
        continue
    pairs = set()
    for s, o in data.subject_objects(p):
        for ts in (most_general(types_of(s)) if not doms else doms):
            for to in (most_general(types_of(o)) if not rngs else rngs):
                pairs.add((ts, to))
    # collapse pairs to most general on each side
    if pairs:
        froms = most_general({a for a, _ in pairs}) if not doms else doms
        tos = most_general({b for _, b in pairs}) if not rngs else rngs
        pairs = {(a, b) for a in froms for b in tos if any((x == a or a in ANC[x]) and (y == b or b in ANC[y]) for x, y in pairs)}
        for a, b in sorted(pairs):
            add_rel(p, node_id[a], node_id[b])
        report["inferred"].append(f"`{local(p)}` ends inferred from example data: " + "; ".join(f"{local(a)}→{local(b)}" for a, b in sorted(pairs)))
    else:
        add_rel(p, node_id[doms[0]] if doms else None, node_id[rngs[0]] if rngs else None)
        report["open_ended"].append(f"`{local(p)}`: no {'domain' if not doms else ''}{' and ' if not doms and not rngs else ''}{'range' if not rngs else ''} declared or seen in examples; written with an open end.")

# skos:broader is used by the denial taxonomy
relationships["broader"] = {"type": "BROADER", "from": {"node": "denial-category"}, "to": {"node": "denial-category"},
                            "description": "SKOS broader: the parent category in the denial taxonomy.",
                            "reference": str(SKOS.broader)}
rel_index[SKOS.broader].append("broader")

# ---------------------------------------------------------------- identity → properties and constraints
for c, props in KEY_DECLARERS.items():
    nid = node_id[c]
    for k in props:
        prop = CT[k]
        rng = onto.value(prop, RDFS.range)
        spec = {"type": XSD_TO_CYPHER.get(rng, "STRING")}
        d = text(onto, prop, RDFS.comment)
        if d: spec["description"] = d[:1024]
        attach_property(nid, k, spec)
    attach_property(nid, "name", {"type": "STRING", "description": "Display name."})
    attach_property(nid, "sourceRef", {"type": "STRING", "description": text(onto, CT.sourceRef, RDFS.comment)})
    nodes[nid].setdefault("constraints", {})[f"{nid}-key"] = {
        "type": "UNIQUE", "properties": props, "name": f"{nid.replace('-', '_')}_key"}
for c in REF_ROOTS:
    nid = node_id[c]
    attach_property(nid, "code", {"type": "STRING", "description": "Short stable code for this reference instance."})
    nodes[nid].setdefault("constraints", {})[f"{nid}-code"] = {
        "type": "UNIQUE", "properties": ["code"], "name": f"{nid.replace('-', '_')}_code"}

# ---------------------------------------------------------------- SHACL → model
rules_by_node = defaultdict(list)
for shape in shapes.subjects(RDF.type, SH.NodeShape):
    tc = next(shapes.objects(shape, SH.targetClass), None)
    if tc not in node_id:
        continue
    nid = node_id[tc]
    shape_sev = local(next(shapes.objects(shape, SH.severity), SH.Violation))
    for ps in shapes.objects(shape, SH.property):
        path = next(shapes.objects(ps, SH.path), None)
        if path is None:
            continue
        mn = next(shapes.objects(ps, SH.minCount), None)
        mx = next(shapes.objects(ps, SH.maxCount), None)
        sev = local(next(shapes.objects(ps, SH.severity), SH.Violation))
        msg = next(shapes.objects(ps, SH.message), None)
        if path in dt_props:
            spec = {}
            if mn is not None and int(mn) >= 1 and sev == "Violation":
                spec["must_exist"] = True
            pat = next(shapes.objects(ps, SH.pattern), None)
            if pat is not None:
                spec["pattern"] = str(pat)
            ranges = {local(k): v.toPython() for k in (SH.minInclusive, SH.minExclusive, SH.maxInclusive, SH.maxExclusive)
                      for v in shapes.objects(ps, k)}
            if ranges:
                spec.setdefault("extensions", {"custom": {"open_ct": {}}})["custom"]["open_ct"]["value_range"] = ranges
                report["carried"].append(f"Value range on `{local(tc)}.{local(path)}` {ranges} carried in custom data (no native field).")
            if sev != "Violation" and mn is not None:
                report["carried"].append(f"Warning-level minCount on `{local(tc)}.{local(path)}` carried as a rule, not must_exist.")
                rules_by_node[nid].append({"kind": "min_count", "property": local(path), "severity": sev, "message": str(msg or "")})
            if spec:
                base = {"type": XSD_TO_CYPHER.get(next(onto.objects(path, RDFS.range), None), "STRING")}
                base.update(spec)
                attach_property(nid, local(path), base)
        elif path in rel_index:
            targets = [rid for rid in rel_index[path] if relationships[rid]["from"].get("node") in (nid, *[node_id[a] for a in ANC[tc]], None)]
            if not targets:
                rng = next(onto.objects(path, RDFS.range), None)
                targets = [add_rel(path, nid, node_id.get(rng))]
            for rid in targets:
                end = relationships[rid]["from"]
                if mn is not None and sev == "Violation" and int(mn) > end.get("min_count", 0):
                    end["min_count"] = int(mn)
                if mx is not None and ("max_count" not in end or int(mx) < end["max_count"]):
                    end["max_count"] = int(mx)
        else:
            report["unmapped_shapes"].append(f"Property shape on `{local(tc)}` for path `{path}` (not a model property).")
    for sp in shapes.objects(shape, SH.sparql):
        rule = {"severity": local(next(shapes.objects(sp, SH.severity), None) or shape_sev) if shape_sev else "Violation",
                "message": str(next(shapes.objects(sp, SH.message), "")),
                "sparql": re.sub(r"\s+", " ", str(next(shapes.objects(sp, SH.select), ""))).strip(),
                "cypher_check": "see cypher/checks.cypher"}
        rules_by_node[nid].append(rule)
for nid, rules in rules_by_node.items():
    nodes[nid]["extensions"]["custom"]["open_ct"]["rules"] = rules
report["carried"].append(f"{sum(len(r) for r in rules_by_node.values())} SHACL-SPARQL and warning rules carried as text in custom data; their Cypher equivalents are in checks.cypher.")

# ---------------------------------------------------------------- layout: one column per module, rows by hierarchy depth
cols = defaultdict(list)
for c in classes:
    cols[module_of.get(c, "design")].append(c)
x0 = {"design": 0, "conduct": 2200, "safety": 4400, "dosing": 6600}
for mod, cs in cols.items():
    roots = sorted(cs, key=lambda c: (len(ANC[c]), local(c)))
    for i, c in enumerate(roots):
        per_row = 10 if mod == "core" else 5
        nodes[node_id[c]]["extensions"]["display"] = {"x": x0[mod] + (i % per_row) * 260, "y": (i // per_row) * 140,
                                                       "colour": COLOURS[mod]}

model = {
    "schema": SPEC, "version": F.VERSION, "id": "open-ct", "name": "Trial Conduct Ontology",
    "description": ("Clinical trials: study design, protocol versions, arms, epochs, the schedule of activities with "
                    "visit windows, ODM data collection definitions, and conduct: subjects, consent, visits, collected "
                    "data, audit trail, deviations and queries; safety: adverse events and safety reports; dosing: regimens, doses, kits and accountability. Aligned with CDISC ODM "
                    "and SDTM and with the HL7 FHIR Vulcan SoA and Adverse Event Clinical Research IGs."),
    "nodes": nodes, "relationships": relationships,
    "extensions": {"custom": {"open_ct": {
        "source": [str(p.relative_to(ROOT)) for p in F.ONTOLOGY + F.REFERENCE + F.SHAPES + F.RULES], "translator": "cypher/owl_to_cypher.py",
        "unattached_datatype_properties": [r for r in report["unattached"]],
    }}},
}
(OUT / "graph-model.yaml").write_text(yaml.safe_dump(model, sort_keys=False, allow_unicode=True, width=120))
(OUT / "graph-model.json").write_text(json.dumps(model, indent=2, ensure_ascii=False))

# ---------------------------------------------------------------- schema.cypher
lines = ["// Generated by owl_to_cypher.py. Uniqueness constraints in openCypher; ArcadeDB backs each with a unique index.",
         "",
         "// Reference data: identified by IRI, and by code within each list",
         "CREATE CONSTRAINT reference_uri IF NOT EXISTS FOR (n:Reference) REQUIRE n.uri IS UNIQUE;"]
for c in REF_ROOTS:
    lines.append(f"CREATE CONSTRAINT {node_id[c].replace('-', '_')}_code IF NOT EXISTS FOR (n:{local(c)}) REQUIRE n.code IS UNIQUE;")
lines += ["", "// Operational data: one uniqueness rule per label that declares (or defaults to) a business key"]
key_ent = ["", "// Not enforced: the same keys as NODE KEY (the key properties must also exist); checks-keys.cypher reports nodes without them"]
for c, props in sorted(KEY_DECLARERS.items(), key=lambda kv: local(kv[0])):
    cname = node_id[c].replace("-", "_") + "_key"
    cols = ", ".join(f"n.{k}" for k in props)
    cols = cols if len(props) == 1 else f"({cols})"
    lines.append(f"CREATE CONSTRAINT {cname} IF NOT EXISTS FOR (n:{local(c)}) REQUIRE {cols} IS UNIQUE;")
    key_ent.append(f"// CREATE CONSTRAINT {cname}_node_key IF NOT EXISTS FOR (n:{local(c)}) REQUIRE {cols} IS NODE KEY;")
lines += key_ent
ent = ["", "// Not enforced: existence constraints derived from SHACL minCount 1 (the SHACL shapes check them)"]
for nid, n in nodes.items():
    lab = n.get("label") or n["labels"]["identifier"]
    for pid, p in n.get("properties", {}).items():
        if p.get("must_exist"):
            ent.append(f"// CREATE CONSTRAINT {nid.replace('-', '_')}_{pid}_exists IF NOT EXISTS FOR (n:{lab}) REQUIRE n.{pid} IS NOT NULL;")
(OUT / "schema.cypher").write_text("\n".join(lines + ent) + "\n")

# ---------------------------------------------------------------- import-examples.cypher
def cy_str(s):
    return "'" + str(s).replace("\\", "\\\\").replace("'", "\\'") + "'"


def cy_lit(l):
    dt = l.datatype
    if dt == XSD.date: return f"date({cy_str(l)})"
    if dt == XSD.dateTime: return f"datetime({cy_str(l)})"
    if dt in (XSD.decimal, XSD.double, XSD.float): return str(float(l))
    if dt in (XSD.integer, XSD.positiveInteger, XSD.nonNegativeInteger): return str(int(l))
    if dt == XSD.boolean: return "true" if l.toPython() else "false"
    return cy_str(l)


def uri_of(r):
    return str(r) if isinstance(r, URIRef) else f"urn:bnode:{r}"


def ref_code(s):
    for p in (CT.code, CT.codeValue):
        v = full.value(s, p)
        if v is not None:
            return str(v)
    return snake_upper(local(s))



def cypher_import(data_graph):
    """Cypher statements that load the reference data plus data_graph (examples or a test file) into the graph database."""
    global full, PLAN
    full = onto + data_graph
    instances = {s for s, t in full.subject_objects(RDF.type) if t in class_set or t == SKOS.Concept}
    instances = {s for s in instances if s not in class_set}


    def plan(s):
        """Decide how to identify instance s: ('reference', None, {uri}) or ('key', Label, {prop: cypher literal})."""
        ts = types_of(s)
        if any(IDENT[t][0] == "reference" for t in ts):
            return "reference", "Reference", {"uri": cy_str(uri_of(s))}
        options = sorted({(local(IDENT[t][1]), tuple(IDENT[t][2])) for t in ts})
        for label, props in options:  # prefer a declared key whose values are present
            vals = {k: full.value(s, CT[k]) for k in props}
            if props != ("key",) and all(v is not None for v in vals.values()):
                return "key", label, {k: cy_lit(v) for k, v in vals.items()}
        for label, props in options:
            if props == ("key",):
                v = full.value(s, CT.key)
                if v is None:
                    report["computed_keys"].append(local(s))
                return "key", label, {"key": cy_str(v if v is not None else f"{label}|{local(s)}")}
        label, props = options[0]
        report["missing_keys"].append(f"`{local(s)}` ({label}) has no values for {list(props)}; identified by IRI fragment.")
        return "key", label, {"key": cy_str(f"{label}|{local(s)}")}


    PLAN = {s: plan(s) for s in instances}


    def pattern(var, s):
        kind, label, ident = PLAN[s]
        return f"({var}:{label} {{" + ", ".join(f"{k}: {v}" for k, v in ident.items()) + "})"


    out = ["// Generated by owl_to_cypher.py: reference individuals from the ontology + all example data.",
           "// Operational nodes MERGE on their business key; reference nodes MERGE on IRI. Run schema.cypher first.", ""]
    multi = defaultdict(list)
    for s in sorted(instances, key=lambda x: (PLAN[x][0] != "reference", str(x))):
        kind, label, ident = PLAN[s]
        labels = set()
        for t in full.objects(s, RDF.type):
            if t in class_set:
                labels |= {local(t)} | {local(a) for a in ANC[t]}
        if kind == "reference":
            labels.add("Reference")
        labels.discard(label)
        props = {}
        name = text(full, s, RDFS.label) or text(full, s, SKOS.prefLabel) or text(full, s, CT.identifier)
        if not name:  # fall back to the code value or the IRI fragment so every node has a caption
            cv = text(full, s, CT.codeValue)
            name = (cv and f"{local(next(iter(types_of(s)), 'Code'))} {cv}") or (local(s) if isinstance(s, URIRef) else "")
        if name: props["name"] = cy_str(name)
        if kind == "reference":
            props["code"] = cy_str(ref_code(s))
        else:
            props["sourceRef"] = cy_str(uri_of(s))
        for p, o in full.predicate_objects(s):
            if isinstance(o, Literal) and p not in (RDFS.label, SKOS.prefLabel, RDFS.comment):
                multi[(s, local(p))].append(cy_lit(o))
            elif p in obj_props and isinstance(o, URIRef) and o in class_set:
                multi[(s, local(p))].append(cy_str(local(o)))  # punned class values become strings
                multi[(s, "__list__" + local(p))] = []
        for (subj, k), vals in list(multi.items()):
            if subj == s and not k.startswith("__list__") and k not in ident:
                as_list = len(vals) > 1 or (subj, "__list__" + k) in multi
                props[k] = "[" + ", ".join(vals) + "]" if as_list else vals[0]
        # every label goes in the MERGE pattern: ArcadeDB gives a node all its labels when it is created
        # (a later SET n:Label would have to move the record to another type)
        sets = [f"n.{k} = {v}" for k, v in props.items()]
        pat = pattern('n', s).replace(f"(n:{label} ", f"(n:{':'.join([label] + sorted(labels))} ", 1)
        out.append(f"MERGE {pat}" + (" SET " + ", ".join(sets) if sets else "") + ";")
    rel_count = 0
    for s in sorted(instances, key=str):
        for p, o in full.predicate_objects(s):
            if (p in obj_props or p == SKOS.broader) and o in instances:
                out.append(f"MATCH {pattern('a', s)}, {pattern('b', o)} "
                           f"MERGE (a)-[:{'BROADER' if p == SKOS.broader else snake_upper(local(p))}]->(b);")
                rel_count += 1
    return out, instances, rel_count


out, instances, rel_count = cypher_import(data)
(OUT / "import-examples.cypher").write_text("\n".join(out) + "\n")

decl = sorted(KEY_DECLARERS.items(), key=lambda kv: local(kv[0]))
ok_terms = [f"(n:{local(c)} AND " + " AND ".join(f"n.{k} IS NOT NULL" for k in props) + ")" for c, props in decl]
need = "; ".join(f"{local(c)}: {', '.join(props)}" for c, props in decl)
kc = ["// Generated by owl_to_cypher.py: operational nodes that can't be identified by any of their business keys.",
      "// A node passes if, for at least one of its labels that declares a key, every key property is set.",
      "// (Uniqueness rules allow missing values, so this catches incomplete loads.)",
      f"// Keys: {need}", "",
      "MATCH (n) WHERE NOT n:Reference",
      "WITH n, [l IN labels(n) WHERE l IN [" + ", ".join(f"'{local(c)}'" for c, _ in decl) + "]] AS keyed,",
      "     (" + "\n      OR ".join(ok_terms) + ") AS identified",
      "WHERE size(keyed) > 0 AND NOT identified",
      "RETURN 'Warning' AS severity, 'missing-business-key' AS rule, coalesce(n.sourceRef, n.name, elementId(n)) AS focus,",
      "       'no complete key for ' + reduce(s = '', l IN keyed | s + CASE s WHEN '' THEN '' ELSE '/' END + l) AS detail;", ""]
(OUT / "checks-keys.cypher").write_text("\n".join(kc))

codes = ["list,code,name,uri"]
for s in sorted((x for x in instances if PLAN[x][0] == "reference"), key=lambda x: (local(min(types_of(x), key=local)), ref_code(x))):
    lst = local(min(types_of(s), key=local))
    nm = (text(full, s, RDFS.label) or text(full, s, SKOS.prefLabel) or "").replace('"', "'")
    codes.append(f'{lst},{ref_code(s)},"{nm}",{uri_of(s)}')
(OUT / "reference-codes.csv").write_text("\n".join(codes) + "\n")

# ---------------------------------------------------------------- report
r = ["# OWL/SHACL → property graph model and Cypher: conversion report", "",
     f"- Nodes: {len(nodes)} (one per OWL class, plus a base `Reference` node)",
     f"- Identity: {len(KEY_DECLARERS)} uniqueness rules for operational data, {len(REF_ROOTS)} code lists for reference data",
     f"- Relationships: {len(relationships)}",
     f"- Datatype properties attached: {len(dt_home)} of {len(dt_props)}",
     f"- Example import: {len(instances)} nodes, {rel_count} relationships", ""]
for k, title in [("inferred", "Inferred from example data (no domain/range in the OWL)"),
                 ("open_ended", "Relationships with an open end"), ("unattached", "Not attached"),
                 ("missing_keys", "Example records missing their declared key"),
                 ("lossy", "Lossy"), ("carried", "Carried in custom data"), ("unmapped_shapes", "SHACL not mapped")]:
    if report[k]:
        r += [f"## {title}", ""] + [f"- {x}" for x in sorted(set(report[k]))] + [""]
if report["computed_keys"]:
    r += ["## Computed keys in the examples", "",
          f"- {len(report['computed_keys'])} example records have no natural key and no ct:key, so the translator used "
          "'<Label>|<IRI fragment>'. Real loaders build ct:key from the record's identifying parts.", ""]
(OUT / "conversion-report.md").write_text("\n".join(r))
print("\n".join(r[:7]))

# ---------------------------------------------------------------- import-reference.cypher (reference data only, for real-data loads)
_ref_out, _ref_inst, _ = cypher_import(Graph())
(OUT / "import-reference.cypher").write_text("\n".join(_ref_out) + "\n")
