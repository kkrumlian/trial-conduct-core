"""Level 1b: ontology quality report and complexity budgets.

Usage: python validation/quality_report.py [--update-baseline]
Writes validation/quality-report.md. Exits 1 if a budget in validation/budgets.yaml is exceeded.
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path
import yaml
from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ct_files as F

HERE = Path(__file__).parent
R = "https://w3id.org/open-ct/ontology#"
SH = "http://www.w3.org/ns/shacl#"
budgets = yaml.safe_load((HERE / "budgets.yaml").read_text())
onto, ref = F.load(F.ONTOLOGY), F.load(F.REFERENCE)
model = onto + ref
shapes = F.load(F.SHAPES, F.RULES)
data = F.load(F.EXAMPLES)
# test data that should count as coverage: valid test files and competency-question fixtures
test_data = Graph()
for f in sorted((HERE / "tests" / "good").glob("*.ttl")) + [HERE / "cq-fixtures.ttl"]:
    test_data.parse(f)
cq_text = (HERE / "competency-questions.yaml").read_text()
cq = yaml.safe_load(cq_text)
rules_text = (F.ROOT / "rules" / "rules.yaml").read_text()

ours = lambda u: isinstance(u, URIRef) and str(u).startswith(R)
local = lambda u: str(u).split("#")[-1]
classes = sorted(c for c in onto.subjects(RDF.type, OWL.Class) if ours(c))
cset = set(classes)
oprops = sorted(p for p in onto.subjects(RDF.type, OWL.ObjectProperty) if ours(p))
dprops = sorted(p for p in onto.subjects(RDF.type, OWL.DatatypeProperty) if ours(p))
aprops = sorted(p for p in onto.subjects(RDF.type, OWL.AnnotationProperty) if ours(p))
ref_inds = sorted({s for s, t in ref.subject_objects(RDF.type) if ours(s)})
declared = {x for x in model.subjects(RDF.type, None) if ours(x)} | cset | set(oprops) | set(dprops) | set(aprops)

issues = defaultdict(list)
def add(sev, check, item): issues[(sev, check)].append(item)
metrics = {}

# --- module size and depth
module_of = {}
for f, mod in F.MODULES.items():
    for c in Graph().parse(F.ROOT / f).subjects(RDF.type, OWL.Class):
        if ours(c): module_of.setdefault(c, mod)
per_module = defaultdict(int)
for c in classes: per_module[module_of.get(c, "core")] += 1
def depth(c, seen=()):
    sups = [s for s in onto.objects(c, RDFS.subClassOf) if s in cset and s not in seen]
    return 1 + max([depth(s, seen + (c,)) for s in sups], default=0)
metrics["max_classes_per_module"] = max(per_module.values())
metrics["max_hierarchy_depth"] = max(depth(c) for c in classes)

# --- labels and definitions
nodef = [local(c) for c in classes if not onto.value(c, RDFS.comment)]
nolab = [local(c) for c in classes if not onto.value(c, RDFS.label)]
noplab = [local(p) for p in oprops + dprops + aprops if not onto.value(p, RDFS.label)]
for x in nodef: add("ERROR", "Class without definition (rdfs:comment)", x)
for x in nolab: add("ERROR", "Class without rdfs:label", x)
for x in noplab: add("ERROR", "Property without rdfs:label", x)
for i in ref_inds:
    if not ref.value(i, RDFS.label) and not ref.value(i, SKOS.prefLabel): add("WARN", "Reference individual without a label", local(i))
metrics.update(classes_without_definition=len(nodef), classes_without_label=len(nolab), properties_without_label=len(noplab))

# --- typos
used = {x for g in (onto, ref, shapes, data) for t in g for x in t if ours(x)}
cq_queries = "\n".join(q["query"] for q in cq["questions"])  # gap notes may name proposed terms; only queries count
used |= {URIRef(R + m) for m in re.findall(r"ct:([A-Za-z_][A-Za-z0-9_]*)", rules_text + cq_queries)}
undeclared = sorted(local(u) for u in used - declared)
for u in undeclared: add("ERROR", "Term used but never declared (likely typo)", u)
metrics["undeclared_terms"] = len(undeclared)

# --- ontology vs data line
in_modules = sorted(local(s) for s, t in onto.subject_objects(RDF.type) if ours(s) and t in cset)
for x in in_modules: add("ERROR", "Reference individual inside a schema module (move to reference/)", x)
metrics["reference_individuals_in_modules"] = len(in_modules)

# --- deprecated terms
deprecated = {s for s in model.subjects(OWL.deprecated, None) if model.value(s, OWL.deprecated).toPython() is True}
dep_used = sorted(local(d) for d in deprecated if any(d in t for g in (data, shapes) for t in g) or f"ct:{local(d)}" in rules_text)
for x in dep_used: add("ERROR", "Deprecated term still in use", x)
metrics["deprecated_terms_in_use"] = len(dep_used)

# --- punning
allowed_pun = set(budgets["allow"]["punned_properties"])
pun = sorted({f"{local(p)}" for s, p, o in model if ours(p) and p not in (RDF.type, RDFS.subClassOf) and o in cset})
for p in pun:
    add("INFO" if p in allowed_pun else "ERROR", "Class used as a property value (OWL punning)" + (" — allowed" if p in allowed_pun else ""), p)
metrics["unexpected_punning"] = len([p for p in pun if p not in allowed_pun])

# --- informational
for p in oprops:
    if onto.value(p, RDFS.domain) is None: add("INFO", "Object property without domain", local(p))
    if onto.value(p, RDFS.range) is None: add("INFO", "Object property without range", local(p))
for p in dprops:
    if onto.value(p, RDFS.domain) is None: add("INFO", "Datatype property without domain", local(p))
    if onto.value(p, RDFS.range) == XSD.date: add("INFO", "xsd:date range (outside OWL 2 DL; accepted, see validation/README.md)", local(p))
for c in classes:
    if not re.match(r"^[A-Z][A-Za-z0-9_]*$", local(c)): add("WARN", "Class name not UpperCamelCase", local(c))
for p in oprops + dprops:
    if not re.match(r"^[a-z][A-Za-z0-9]*$", local(p)): add("WARN", "Property name not lowerCamelCase", local(p))

# --- ratchet metrics
inst_types = set(data.objects(None, RDF.type)) | set(ref.objects(None, RDF.type)) | set(test_data.objects(None, RDF.type))
sub = defaultdict(set)
for c in classes:
    for s in onto.objects(c, RDFS.subClassOf): sub[s].add(c)
def covered(c, seen=frozenset()):
    return c in inst_types or any(covered(x, seen | {c}) for x in sub[c] if x not in seen)
untested = [local(c) for c in classes if not covered(c)]
for x in untested: add("INFO", "Class with no instances in examples, reference data or valid test data (untested)", x)
in_use = set(data.predicates()) | set(ref.predicates()) | set(test_data.predicates()) | set(shapes.objects(None, URIRef(SH + "path")))
text_uses = rules_text + cq_queries
unexercised = [local(p) for p in oprops + dprops if p not in in_use and f"ct:{local(p)}" not in text_uses]
for x in unexercised: add("INFO", "Property not exercised by any example, rule or competency question", x)
empty_cq = [q["id"] for q in cq["questions"] if not q["expect"]]
metrics.update(untested_classes=len(untested), unexercised_properties=len(unexercised), empty_competency_questions=len(empty_cq))

# --- budgets
base_file = HERE / "budgets-baseline.json"
if "--update-baseline" in sys.argv or not base_file.exists():
    base_file.write_text(json.dumps({k: metrics[k] for k in budgets["ratchet"]}, indent=2) + "\n")
baseline = json.loads(base_file.read_text())
rows, breaches = [], 0
for k, limit in budgets["hard"].items():
    ok = metrics[k] <= limit; breaches += not ok
    rows.append(f"| {k} | {metrics[k]} | ≤ {limit} | {'✅' if ok else '❌'} |")
for k in budgets["ratchet"]:
    ok = metrics[k] <= baseline[k]; breaches += not ok
    rows.append(f"| {k} (ratchet) | {metrics[k]} | ≤ {baseline[k]} (baseline) | {'✅' if ok else '❌'} |")

order = {"ERROR": 0, "WARN": 1, "INFO": 2}
lines = ["# Ontology quality report", "",
         f"Version {F.VERSION}: {len(classes)} classes ({', '.join(f'{m} {n}' for m, n in per_module.items())}), "
         f"{len(oprops)} object properties, {len(dprops)} datatype properties, {len(ref_inds)} reference individuals.", "",
         "## Budgets", "", "| Metric | Value | Budget | |", "|---|---|---|---|"] + rows + ["",
         "## Findings", "", "| Severity | Check | Count |", "|---|---|---|"]
for (sev, chk), items in sorted(issues.items(), key=lambda kv: (order[kv[0][0]], kv[0][1])):
    lines.append(f"| {sev} | {chk} | {len(items)} |")
for (sev, chk), items in sorted(issues.items(), key=lambda kv: (order[kv[0][0]], kv[0][1])):
    lines += ["", f"### {sev}: {chk}", "", ", ".join(f"`{i}`" for i in sorted(set(items)))]
(HERE / "quality-report.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines[:8 + len(rows)]))
print(f"\n{'all budgets met' if not breaches else f'{breaches} budget(s) exceeded'}")
sys.exit(1 if breaches else 0)
