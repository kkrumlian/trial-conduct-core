# Ontology quality report

Version 0.1.0: 58 classes (dosing 7, safety 9, design 28, conduct 14), 79 object properties, 76 datatype properties, 93 reference individuals.

## Budgets

| Metric | Value | Budget | |
|---|---|---|---|
| max_classes_per_module | 28 | ≤ 60 | ✅ |
| max_hierarchy_depth | 2 | ≤ 3 | ✅ |
| classes_without_definition | 0 | ≤ 0 | ✅ |
| classes_without_label | 0 | ≤ 0 | ✅ |
| properties_without_label | 0 | ≤ 0 | ✅ |
| undeclared_terms | 0 | ≤ 0 | ✅ |
| reference_individuals_in_modules | 0 | ≤ 0 | ✅ |
| deprecated_terms_in_use | 0 | ≤ 0 | ✅ |
| unexpected_punning | 0 | ≤ 0 | ✅ |
| untested_classes (ratchet) | 0 | ≤ 0 (baseline) | ✅ |
| unexercised_properties (ratchet) | 1 | ≤ 1 (baseline) | ✅ |
| empty_competency_questions (ratchet) | 0 | ≤ 0 (baseline) | ✅ |

## Findings

| Severity | Check | Count |
|---|---|---|
| INFO | Datatype property without domain | 13 |
| INFO | Object property without domain | 1 |
| INFO | Property not exercised by any example, rule or competency question | 1 |
| INFO | xsd:date range (outside OWL 2 DL; accepted, see validation/README.md) | 22 |

### INFO: Datatype property without domain

`asOfDate`, `code`, `doseUnit`, `key`, `name`, `oid`, `orderNumber`, `repeatKey`, `repeating`, `sourceRef`, `studyId`, `text`, `title`

### INFO: Object property without domain

`inProtocolVersion`

### INFO: Property not exercised by any example, rule or competency question

`sourceRef`

### INFO: xsd:date range (outside OWL 2 DL; accepted, see validation/README.md)

`asOfDate`, `awareOn`, `closedOn`, `doseEndOn`, `doseStartOn`, `effectiveFrom`, `endedOn`, `expiresOn`, `occurredOn`, `openedOn`, `quarantinedOn`, `recordedOn`, `referenceStartDate`, `releasedOn`, `reportedOn`, `resolvedOn`, `screenedOn`, `signedOn`, `startedOn`, `submittedOn`, `visitDate`, `withdrawnOn`
