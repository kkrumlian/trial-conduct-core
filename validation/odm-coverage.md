# CDISC ODM → Trial Conduct

**Checked against the official CDISC schemas (2026-11-28).** The XSDs for ODM 1.3.2 and 2.0 ship in the `odmlib`
package; `validation/check_odm_schema.py` validates every synthetic ODM file against them (all 10 valid).

That check found the first ODM 2.0 implementation was wrong in ways our own test files couldn't show, because the
generator shared the loader's assumptions. Fixed:
- ODM 2.0 has **no FormDef/FormData**: a form is an `ItemGroupDef Type="Form"`, visits hold `ItemGroupData` directly and
  item groups nest. The old loader would have read subjects and visits from a real 2.0 file but no forms or values.
- Subjects reference their site with `SiteRef` in 2.0 too (not `LocationRef`).
- Timing sits in `Protocol/StudyTimings/StudyTiming/RelativeTimingConstraint`.
- Arms and epochs per visit come from `StudyEventGroupDef @ArmOID @EpochOID`.
- 2.0 has a native `Query` element; queries on item values now load from it.
- Each site's `Location/MetaDataVersionRef @EffectiveDate` gives protocol effective dates.
- The 1.3.2 metadata the generator wrote broke element order in AdminData and lacked `Location/MetaDataVersionRef`.

Tested: ODM 2.0 metadata alone yields arms, epochs per visit, the arm-only PK visit, all post-baseline windows, forms
with mandatory items, values and queries; a full load from FHIR + ODM 1.3.2 + ODM 2.0 + CSV gives the identical graph
(25,319 nodes) and synth/verify.py still matches all planted problems.

**Still not tested on real vendor exports.** No public EDC export was available; the next step is one real (or
vendor-sample) ODM 2.0 file per EDC you care about.

| ODM element / attribute | Trial Conduct | Status |
|---|---|---|
| Study/@OID, GlobalVariables/ProtocolName, StudyDescription | `Study.studyId`, `title` | ✅ |
| BasicDefinitions/MeasurementUnit (+ Symbol) | `MeasurementUnit` | ✅ |
| MetaDataVersion/@OID | `ProtocolVersion.versionId` | ✅ (effective date from `protocol_versions.csv`) |
| Protocol/StudyEventRef/@OrderNumber | `PlannedVisit.orderNumber` | ✅ |
| StudyEventDef (@OID, @Name, @Repeating, @Type) | `PlannedVisit` (+ `visitType`) | ✅ (FHIR visit type wins if loaded first) |
| StudyEventDef/FormRef | `expectsForm` | ✅ |
| FormDef / ItemGroupRef | `FormDefinition` / `hasItemGroup` | ✅ |
| ItemGroupDef (@Repeating) / ItemRef (@Mandatory, @OrderNumber) | `ItemGroupDefinition` / `ItemRef` | ✅ |
| ItemDef (@DataType, Question, CodeListRef, MeasurementUnitRef) | `ItemDefinition` | ✅ |
| ItemDef/RangeCheck (GE/GT, LE/LT) | `rangeLow`, `rangeHigh` | ✅ (other comparators ignored) |
| CodeList / CodeListItem (Decode) / EnumeratedItem | `CodeList` / `CodeListItem` | ✅ |
| AdminData/Location (@LocationType=Site) | `Site` | ✅ |
| AdminData/User (@UserType=Investigator) | `Investigator` | ✅ |
| Protocol/StudyStructure/Arm, Epoch (2.0) | `Arm`, `Epoch` | ✅ schema-checked |
| Protocol/StudyTimings/StudyTiming/RelativeTimingConstraint (2.0) | `TimingConstraint` | ✅ schema-checked; Type assumed StartToStart; absolute, transition and duration constraints not mapped |
| StudyEventGroupDef @ArmOID @EpochOID (2.0) | `forArm`, `inEpoch` | ✅ schema-checked |
| ItemGroupDef Type="Form" + nested ItemGroupRef (2.0) | `FormDefinition` + `hasItemGroup` | ✅ schema-checked |
| Location/MetaDataVersionRef @EffectiveDate | `ProtocolVersion.effectiveFrom` (earliest across sites) | ✅ site-level dates collapse to one date |
| Query on ItemData (2.0) | `DataQuery` | ✅ State mapped to open/answered/closed; queries on subjects, visits and item groups not mapped |
| ClinicalData (@MetaDataVersionOID) | protocol version of each visit | ✅ |
| SubjectData/@SubjectKey, SiteRef | `StudySubject`, `enrolledAt` | ✅ |
| StudyEventData (@StudyEventOID, @StudyEventRepeatKey) | `VisitOccurrence` | ✅ |
| Visit date | item `I.VISDAT` (configurable) | ⚠️ ODM has no visit-date attribute; sites record it as an item |
| FormData (1.3) / top-level ItemGroupData (2.0) | `FormInstance` | ✅ |
| ItemGroupData (@ItemGroupRepeatKey) / ItemData (@Value 1.3, Value element 2.0) | `ItemValue` | ✅ |
| ItemData/@TransactionType (Insert, Update, Remove...) | `AuditRecord.transactionType` | ✅ (Remove clears the value) |
| AuditRecord (UserRef, DateTimeStamp, ReasonForChange) | `AuditRecord` | ✅ |
| Signature, Annotation, ReferenceData, Association | — | ❌ not mapped yet |
| Queries from 1.3.2 systems | `DataQuery` | ➖ not in ODM 1.3.2; loaded from `queries.csv` |
| Subject status, randomization arm, consent, deviations | — | ➖ not in ODM core; loaded from CTMS/IRT CSVs |
