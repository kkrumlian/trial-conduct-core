# OWL/SHACL → property graph model and Cypher: conversion report

- Nodes: 59 (one per OWL class, plus a base `Reference` node)
- Identity: 36 uniqueness rules for operational data, 21 code lists for reference data
- Relationships: 82
- Datatype properties attached: 72 of 76
- Example import: 172 nodes, 174 relationships

## Inferred from example data (no domain/range in the OWL)

- `doseUnit` → DoseAdministration, DosingRegimen (inferred from example data).
- `inProtocolVersion` ends inferred from example data: FormDefinition→ProtocolVersion; PlannedActivity→ProtocolVersion; PlannedVisit→ProtocolVersion
- `name` → Arm, CodeList, Epoch, FormDefinition, InvestigationalProduct, Investigator, ItemDefinition, ItemGroupDefinition, PlannedActivity, PlannedVisit, Site, Sponsor (inferred from example data).
- `oid` → Arm, CodeList, Epoch, FormDefinition, ItemDefinition, ItemGroupDefinition, MeasurementUnit, PlannedActivity, PlannedVisit (inferred from example data).
- `orderNumber` → ItemRef, PlannedVisit (inferred from example data).
- `repeatKey` → VisitOccurrence (inferred from example data).
- `repeating` → ItemGroupDefinition (inferred from example data).
- `studyId` → Study, StudySubject (inferred from example data).
- `text` → DataQuery, EligibilityCriterion, Objective, ProtocolDeviation (inferred from example data).
- `title` → Study (inferred from example data).

## Lossy

- `doseAmount`: xsd:decimal stored as FLOAT (openCypher has no decimal type; keep money in cents if exactness matters).
- `plannedDose`: xsd:decimal stored as FLOAT (openCypher has no decimal type; keep money in cents if exactness matters).
- `rangeHigh`: xsd:decimal stored as FLOAT (openCypher has no decimal type; keep money in cents if exactness matters).
- `rangeLow`: xsd:decimal stored as FLOAT (openCypher has no decimal type; keep money in cents if exactness matters).

## Carried in custom data

- 69 SHACL-SPARQL and warning rules carried as text in custom data; their Cypher equivalents are in checks.cypher.
- Value range on `AccountabilityRecord.units` {'minInclusive': 0} carried in custom data (no native field).
- Value range on `AdverseEvent.toxicityGrade` {'minInclusive': 1, 'maxInclusive': 5} carried in custom data (no native field).
- Value range on `DosingRegimen.unitsPerDay` {'minInclusive': 1} carried in custom data (no native field).

## Computed keys in the examples

- 1 example records have no natural key and no ct:key, so the translator used '<Label>|<IRI fragment>'. Real loaders build ct:key from the record's identifying parts.
