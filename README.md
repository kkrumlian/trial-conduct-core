# Trial Conduct core

**The model behind Trial Conduct: ontology, business rules, graph queries, importers and synthetic data.**

Trial Conduct is an open quality and conduct layer for clinical trials, built on CDISC and HL7 standards. This
repository holds everything that defines the model and checks data against it. The web app, the Python MCP server and
the deploy files live in [trial-conduct](https://github.com/kkrumlian/trial-conduct), which mounts this repository as a
git submodule at `core/` and pins it to an exact commit.

All study data here is fictional or synthetic. Version 0.1.0 plus unreleased changes; the changelog is kept in the
trial-conduct repository.

## What's here

- **An ontology in four modules** (OWL/Turtle, 58 classes, 93 reference codes):

  | Module | File | Covers |
  |---|---|---|
  | design | `ct.ttl` | study, protocol versions (amendments), arms, epochs, planned visits, timing windows, anchor visit (day 0), planned and scheduled activities, ODM form, item and code-list definitions |
  | conduct | `ct-conduct.ttl` | subjects, informed consent per protocol version, visit occurrences with study day, form instances, item values, audit trail, protocol deviations, data queries |
  | safety | `ct-safety.ttl` | adverse events (severity, seriousness, causality, outcome, action taken), safety reports to sponsor, regulator and ethics committee |
  | dosing | `ct-dosing.ttl` | products, dosing regimen per arm and protocol version, doses given and missed, kits, lots, drug accountability |

- **69 business rules** written once in `rules/rules.yaml` and compiled to both SHACL and openCypher, with a parity
  test that checks both versions agree.
- **Importers behind one plugin layer** (`loaders/formats/`): CDISC USDM 4 (and 3.x), OpenStudyBuilder, HL7 FHIR
  Vulcan, CDISC ODM 1.3.2 and 2.0, SDTM AE/DV/EX/EC/DA, FHIR R5 AdverseEvent and MedicationAdministration, CDASH AE
  forms in ODM, and CSV exports from CTMS, IRT and safety databases. One exporter: USDM 4.
- **A synthetic study**, SYN-NEURO-301 (260 subjects, 8 sites), with known problems planted in it, and a verifier
  that checks every rule finds exactly what was planted.
- **A validation suite** (`validation/`): reasoner consistency, quality budgets, rule tests, competency questions and
  coverage notes for each standard.

## Quick start

Requires Python 3.10 or later.

```bash
pip3 install rdflib pyshacl pyyaml owlready2 neo4j mcp    # neo4j = the Bolt client library ArcadeDB speaks; no Neo4j server
python3 validate.py --as-of 2026-11-27       # example study against the shapes and rules
python3 validation/run_all.py                # reasoner, budgets, rule tests, competency questions
```

Loading the synthetic study into an ArcadeDB server, loading your own data and adding a format are described in the
[trial-conduct README](https://github.com/kkrumlian/trial-conduct#quick-start). Modelling conventions are in
[MODELING-GUIDE.md](MODELING-GUIDE.md).

## Folder guide

| Path | What |
|---|---|
| `ct.ttl`, `ct-conduct.ttl`, `ct-safety.ttl`, `ct-dosing.ttl` | the ontology modules (source of truth); file lists in `ct_files.py` |
| `reference/`, `ct-shapes.ttl` | reference code lists and structural SHACL shapes |
| `rules/` | `rules.yaml` (the 69 rules), `build_rules.py` (compiles them), `rules-shacl.ttl`, `run_parity.py` |
| `cypher/` | generated property graph model, schema, rule checks (`checks.cypher`, packaged into the app), example loader: [cypher/README.md](cypher/README.md) |
| `graphdb.py` | how the Python tools connect to an ArcadeDB server |
| `loaders/` | importers, the USDM exporter, `load_dataset.py`, `graph_writer.py`, `export_bundle.py` (data bundle for the app, written to `../app` by default) |
| `synth/` | synthetic study generator, loader and planted-truth verifier: [synth/README.md](synth/README.md) |
| `validation/` | validation suite and coverage notes per standard: [validation/README.md](validation/README.md) |
| `examples/`, `queries/` | small fictional sample study, SPARQL queries |
| `fixtures/` | public examples used in tests: HL7 Vulcan IG resources, CDISC USDM 4 LZZT example and schema, FHIR AdverseEvent IG example |

## Names that keep the old spelling

The project was called "Open CT" until 2026-12-01. Identifiers stay as they were so existing data and integrations
keep working: the namespace `https://w3id.org/open-ct/ontology#` (prefix `ct:`), the bundle format `open-ct-bundle/1`,
`OPEN_CT_FORMATS` and the `open_ct.formats` entry point.

## Licence

Trial Conduct Core is licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attributions:
`fixtures/vulcan/` and `fixtures/fhir-ae/` hold examples from HL7 implementation guides (CC0); `fixtures/usdm/` holds
CDISC's USDM 4 example (CC-BY 4.0) and API schema (MIT): see [fixtures/usdm/README.md](fixtures/usdm/README.md).

Contributions are welcome under the same licence, with a DCO sign-off: see [CONTRIBUTING.md](CONTRIBUTING.md).
