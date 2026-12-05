# Modeling guide

Rules we follow so the model stays small and the rules stay checkable. Same principles as Open RCM.

1. **Design is versioned; conduct points at the version in force.** Visits, forms and items belong to a protocol
   version. A visit occurrence links to the planned visit of the version the data was collected under (the ODM
   ClinicalData MetaDataVersionOID). Rules that compare across versions match visits by OID.
2. **Time is relative to day 0.** Every window is an offset in days from a reference visit, normally the anchor.
   Loaders compute `studyDay` (anchor = 0, negative before, no gap at zero) so rules use integer arithmetic.
   SDTM's --DY convention (no day 0) is a reporting convention; convert at export.
3. **Facts, not conclusions.** We store what happened (dates, values, statuses, deviations recorded by the site).
   "Out of window", "missed" and "outdated consent" are computed by rules, never stored.
4. **Reference data is data.** Statuses, visit types, categories and data types are instances in `reference/`,
   matched by code. Add a code, not a class.
5. **Subclass only when rules differ.** Sponsor and Site are subclasses of Organization because rules treat them
   differently. Visit types are a reference list, not subclasses.
6. **Keys come from the source.** Subjects are keyed by study + subject key; design records by study + version + OID;
   collected data by the ODM path (subject, visit, repeat, form, item group, repeat, item). Re-loading is idempotent.
7. **No direct identifiers.** Subject keys are pseudonymous. Never load names, dates of birth or record numbers;
   hash any source identifier that could identify a person (`loaders/common.py: pseudonym`).
8. **Every rule ships with a failing and a passing test**, and both implementations must agree (`rules/run_parity.py`).
