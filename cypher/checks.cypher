// GENERATED from rules/rules.yaml by rules/build_rules.py. Do not edit.
// One query per business rule; each returns severity, rule, focus, detail, evidence (one row per problem).
// evidence is a list of the keys of the other records the rule matched (the timing constraint, the subject, ...).
// Reference nodes (states, statuses, code lists) are matched by code; see cypher/reference-codes.csv.
// Pass the evaluation date as the parameter $asOf (a date), e.g. with cypher/run_checks.py --as-of 2026-11-27.

// timing-window-excludes-target: Visit window doesn't contain the visit's own target day
MATCH (t:TimingConstraint)
WHERE t.earliestOffsetDays > t.targetOffsetDays OR t.latestOffsetDays < t.targetOffsetDays
RETURN 'Violation' AS severity, 'timing-window-excludes-target' AS rule, coalesce(t.key, t.sourceRef) AS focus,
       'target ' + toString(t.targetOffsetDays) + ', window ' + toString(t.earliestOffsetDays) + '..' + toString(t.latestOffsetDays) AS detail,
       [] AS evidence;

// timing-crosses-versions: Visit timed relative to a visit from a different protocol version
MATCH (t:TimingConstraint)-[:CONSTRAINS]->(v)-[:IN_PROTOCOL_VERSION]->(p1),
      (t)-[:RELATIVE_TO]->(r)-[:IN_PROTOCOL_VERSION]->(p2)
WHERE p1 <> p2
RETURN 'Violation' AS severity, 'timing-crosses-versions' AS rule, coalesce(t.key, t.sourceRef) AS focus, v.oid + ' relative to ' + r.oid AS detail,
       [ek IN [v.key, r.key, p1.key, p2.key] WHERE ek IS NOT NULL] AS evidence;

// visit-without-timing: Scheduled visit with no timing constraint
MATCH (v:PlannedVisit)-[:VISIT_TYPE]->(:VisitType {code: 'VISIT_SCHEDULED'})
WHERE coalesce(v.isAnchor, false) = false AND NOT EXISTS { MATCH (:TimingConstraint)-[:CONSTRAINS]->(v) }
RETURN 'Warning' AS severity, 'visit-without-timing' AS rule, coalesce(v.key, v.sourceRef) AS focus, v.oid AS detail,
       [] AS evidence;

// no-anchor-visit: Protocol version with scheduled visits but no anchor (day 0) visit
MATCH (v:PlannedVisit)-[:IN_PROTOCOL_VERSION]->(p:ProtocolVersion), (v)-[:VISIT_TYPE]->(:VisitType {code: 'VISIT_SCHEDULED'})
WHERE NOT EXISTS { MATCH (a:PlannedVisit)-[:IN_PROTOCOL_VERSION]->(p) WHERE a.isAnchor = true }
WITH DISTINCT p
RETURN 'Violation' AS severity, 'no-anchor-visit' AS rule, coalesce(p.key, p.sourceRef) AS focus, p.versionId AS detail,
       [] AS evidence;

// activity-not-scheduled: Planned activity that isn't scheduled at any visit
MATCH (a:PlannedActivity) WHERE NOT EXISTS { MATCH (:ScheduledActivity)-[:OF_ACTIVITY]->(a) }
RETURN 'Warning' AS severity, 'activity-not-scheduled' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.name, '') AS detail,
       [] AS evidence;

// form-without-items: Form definition with no items
MATCH (f:FormDefinition) WHERE NOT EXISTS { MATCH (f)-[:HAS_ITEM_GROUP]->()-[:HAS_ITEM_REF]->() }
RETURN 'Violation' AS severity, 'form-without-items' AS rule, coalesce(f.key, f.sourceRef) AS focus, f.oid AS detail,
       [] AS evidence;

// data-before-consent: Visit took place before the subject signed consent
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s)
WHERE o.visitDate IS NOT NULL
  AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s) WHERE c.signedOn <= o.visitDate }
RETURN 'Violation' AS severity, 'data-before-consent' AS rule, coalesce(o.key, o.sourceRef) AS focus, 'visit ' + toString(o.visitDate) + ' before consent' AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// consent-outdated: Subject seen under a protocol amendment they haven't consented to
MATCH (s:StudySubject)-[:IN_STUDY]->(:Study)-[:HAS_PROTOCOL_VERSION]->(pv:ProtocolVersion)
WHERE pv.effectiveFrom IS NOT NULL
  AND EXISTS { MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s) WHERE o.visitDate >= pv.effectiveFrom }
  AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s), (c)-[:CONSENTED_VERSION]->(cv)
                   WHERE cv = pv OR EXISTS { MATCH (cv)-[:SUPERSEDES*1..]->(pv) } }
RETURN 'Warning' AS severity, 'consent-outdated' AS rule, s.studyId + '|' + s.subjectKey AS focus, 'no consent to ' + pv.versionId AS detail,
       [ek IN [pv.key] WHERE ek IS NOT NULL] AS evidence;

// randomized-without-arm: Enrolled or completed subject with no assigned arm
MATCH (s:StudySubject)-[:SUBJECT_STATUS]->(st)
WHERE st.code IN ['ENROLLED', 'COMPLETED'] AND NOT EXISTS { MATCH (s)-[:ASSIGNED_ARM]->() }
RETURN 'Violation' AS severity, 'randomized-without-arm' AS rule, s.studyId + '|' + s.subjectKey AS focus, st.code AS detail,
       [] AS evidence;

// screen-failure-with-treatment-visit: Screen-failed subject has a treatment-epoch visit
MATCH (s:StudySubject)-[:SUBJECT_STATUS]->(:SubjectStatus {code: 'SCREEN_FAILED'}),
      (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(v)-[:IN_EPOCH]->()-[:EPOCH_TYPE]->(:EpochType {code: 'TREATMENT'})
RETURN 'Violation' AS severity, 'screen-failure-with-treatment-visit' AS rule, s.studyId + '|' + s.subjectKey AS focus, v.oid AS detail,
       [ek IN [o.key, v.key] WHERE ek IS NOT NULL] AS evidence;

// visit-out-of-window: Visit outside its allowed window
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(v)<-[:CONSTRAINS]-(t:TimingConstraint)-[:RELATIVE_TO]->(r)
WHERE o.studyDay IS NOT NULL
OPTIONAL MATCH (o2:VisitOccurrence)-[:FOR_SUBJECT]->(s) WHERE (o2)-[:OCCURRENCE_OF]->(r) AND o2.studyDay IS NOT NULL
WITH o, s, t, r, o2, CASE WHEN coalesce(r.isAnchor, false) THEN 0 ELSE o2.studyDay END AS base
WHERE base IS NOT NULL AND (o.studyDay - base < t.earliestOffsetDays OR o.studyDay - base > t.latestOffsetDays)
RETURN DISTINCT 'Warning' AS severity, 'visit-out-of-window' AS rule, coalesce(o.key, o.sourceRef) AS focus,
       'day ' + toString(o.studyDay - base) + ', window ' + toString(t.earliestOffsetDays) + '..' + toString(t.latestOffsetDays) AS detail,
       [ek IN [s.key, t.key, r.key, o2.key] WHERE ek IS NOT NULL] AS evidence;

// out-of-window-not-reported: Out-of-window visit with no protocol deviation recorded
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(v)<-[:CONSTRAINS]-(t:TimingConstraint)-[:RELATIVE_TO]->(r)
WHERE o.studyDay IS NOT NULL
  AND NOT EXISTS { MATCH (d:ProtocolDeviation)-[:RELATED_VISIT]->(o), (d)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_VISIT_WINDOW'}) }
OPTIONAL MATCH (o2:VisitOccurrence)-[:FOR_SUBJECT]->(s) WHERE (o2)-[:OCCURRENCE_OF]->(r) AND o2.studyDay IS NOT NULL
WITH o, s, t, r, o2, CASE WHEN coalesce(r.isAnchor, false) THEN 0 ELSE o2.studyDay END AS base
WHERE base IS NOT NULL AND (o.studyDay - base < t.earliestOffsetDays OR o.studyDay - base > t.latestOffsetDays)
RETURN DISTINCT 'Violation' AS severity, 'out-of-window-not-reported' AS rule, coalesce(o.key, o.sourceRef) AS focus,
       'day ' + toString(o.studyDay - base) + ', window ' + toString(t.earliestOffsetDays) + '..' + toString(t.latestOffsetDays) + ', no deviation' AS detail,
       [ek IN [s.key, t.key, r.key, o2.key] WHERE ek IS NOT NULL] AS evidence;

// missed-visit-not-reported: Visit window closed with no visit and no missed-visit deviation
MATCH (s:StudySubject)-[:SUBJECT_STATUS]->(:SubjectStatus {code: 'ENROLLED'}),
      (c:InformedConsent)-[:CONSENT_OF]->(s), (c)-[:CONSENTED_VERSION]->(pv)
WHERE s.referenceStartDate IS NOT NULL AND s.referenceStartDate <= coalesce($asOf, date())
  AND NOT EXISTS { MATCH (c2:InformedConsent)-[:CONSENT_OF]->(s), (c2)-[:CONSENTED_VERSION]->(pv2)-[:SUPERSEDES*1..]->(pv) }
MATCH (v:PlannedVisit)-[:IN_PROTOCOL_VERSION]->(pv), (v)-[:VISIT_TYPE]->(:VisitType {code: 'VISIT_SCHEDULED'}),
      (t:TimingConstraint)-[:CONSTRAINS]->(v), (t)-[:RELATIVE_TO]->(r)
WHERE r.isAnchor = true
  AND NOT EXISTS { MATCH (v)-[:FOR_ARM]->(arm) WHERE NOT (s)-[:ASSIGNED_ARM]->(arm) }
WITH s, v, t, pv, duration.inDays(s.referenceStartDate, coalesce($asOf, date())).days AS days
WHERE days > t.latestOffsetDays
  AND NOT EXISTS { MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(pvx) WHERE pvx.oid = v.oid }
  AND NOT EXISTS { MATCH (d:ProtocolDeviation)-[:DEVIATION_OF]->(s), (d)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_MISSED_VISIT'}),
                         (d)-[:RELATED_PLANNED_VISIT]->(px) WHERE px.oid = v.oid }
RETURN DISTINCT 'Warning' AS severity, 'missed-visit-not-reported' AS rule, s.studyId + '|' + s.subjectKey AS focus, v.oid + ' window closed day ' + toString(t.latestOffsetDays) AS detail,
       [ek IN [v.key, t.key, pv.key] WHERE ek IS NOT NULL] AS evidence;

// visit-wrong-arm: Subject had a visit that belongs to a different arm
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (o)-[:OCCURRENCE_OF]->(v)
WHERE EXISTS { MATCH (v)-[:FOR_ARM]->() } AND NOT (v)-[:FOR_ARM]->(arm)
RETURN 'Violation' AS severity, 'visit-wrong-arm' AS rule, coalesce(o.key, o.sourceRef) AS focus, v.oid + ' not for ' + coalesce(arm.oid, arm.name) AS detail,
       [ek IN [s.key, v.key, arm.key] WHERE ek IS NOT NULL] AS evidence;

// visit-after-withdrawal: Scheduled visit recorded after the subject withdrew
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(v)
WHERE s.withdrawnOn IS NOT NULL AND o.visitDate > s.withdrawnOn
  AND NOT EXISTS { MATCH (v)-[:VISIT_TYPE]->(vt) WHERE vt.code IN ['VISIT_EARLY_TERMINATION', 'VISIT_FOLLOW_UP'] }
RETURN 'Violation' AS severity, 'visit-after-withdrawal' AS rule, coalesce(o.key, o.sourceRef) AS focus, toString(o.visitDate) + ' after withdrawal ' + toString(s.withdrawnOn) AS detail,
       [ek IN [s.key, v.key] WHERE ek IS NOT NULL] AS evidence;

// duplicate-visit-occurrence: Non-repeating visit recorded more than once for a subject
MATCH (o:VisitOccurrence)-[:OCCURRENCE_OF]->(v)
WHERE coalesce(v.repeating, false) = false
MATCH (o)-[:FOR_SUBJECT]->(s)
WITH s, v, collect(o) AS os
WHERE size(os) > 1
UNWIND os AS o
UNWIND os AS o2
WITH o, o2, v WHERE o2.key < o.key
RETURN DISTINCT 'Warning' AS severity, 'duplicate-visit-occurrence' AS rule, coalesce(o.key, o.sourceRef) AS focus, v.oid + ' repeated' AS detail,
       [ek IN [o2.key, v.key] WHERE ek IS NOT NULL] AS evidence;

// missing-expected-form: Completed visit is missing a form the schedule expects
MATCH (o:VisitOccurrence)-[:VISIT_STATUS]->(:VisitStatus {code: 'VISIT_COMPLETED'}), (o)-[:OCCURRENCE_OF]->(v)-[:EXPECTS_FORM]->(f)
WHERE NOT EXISTS { MATCH (fi:FormInstance)-[:COLLECTED_AT]->(o) WHERE (fi)-[:INSTANCE_OF]->(f) }
RETURN 'Warning' AS severity, 'missing-expected-form' AS rule, coalesce(o.key, o.sourceRef) AS focus, 'missing ' + f.oid AS detail,
       [ek IN [v.key, f.key] WHERE ek IS NOT NULL] AS evidence;

// mandatory-item-missing: Form is missing a mandatory item
MATCH (fi:FormInstance)-[:INSTANCE_OF]->(f)-[:HAS_ITEM_GROUP]->()-[:HAS_ITEM_REF]->(r)-[:REFERS_TO]->(i)
WHERE r.mandatory = true
  AND NOT EXISTS { MATCH (fi)-[:HAS_ITEM_VALUE]->(iv)-[:VALUE_FOR]->(i) WHERE size(coalesce(iv.value, '')) > 0 }
RETURN DISTINCT 'Violation' AS severity, 'mandatory-item-missing' AS rule, coalesce(fi.key, fi.sourceRef) AS focus, 'missing ' + i.oid AS detail,
       [ek IN [f.key, r.key, i.key] WHERE ek IS NOT NULL] AS evidence;

// value-not-in-codelist: Value is not in the item's code list
MATCH (iv:ItemValue)-[:VALUE_FOR]->(i)-[:USES_CODE_LIST]->(cl)
WHERE size(coalesce(iv.value, '')) > 0
  AND NOT EXISTS { MATCH (cl)-[:HAS_CODE_LIST_ITEM]->(ci) WHERE ci.codedValue = iv.value }
RETURN 'Violation' AS severity, 'value-not-in-codelist' AS rule, coalesce(iv.key, iv.sourceRef) AS focus, i.oid + '=' + iv.value AS detail,
       [ek IN [i.key, cl.key] WHERE ek IS NOT NULL] AS evidence;

// value-out-of-range: Numeric value outside the item's plausible range
MATCH (iv:ItemValue)-[:VALUE_FOR]->(i)-[:DATA_TYPE]->(dt)
WHERE dt.code IN ['integer', 'float'] AND toFloat(iv.value) IS NOT NULL
  AND ((i.rangeLow IS NOT NULL AND toFloat(iv.value) < i.rangeLow) OR (i.rangeHigh IS NOT NULL AND toFloat(iv.value) > i.rangeHigh))
RETURN 'Warning' AS severity, 'value-out-of-range' AS rule, coalesce(iv.key, iv.sourceRef) AS focus, i.oid + '=' + iv.value AS detail,
       [ek IN [i.key] WHERE ek IS NOT NULL] AS evidence;

// change-without-reason: Value changed or removed with no reason recorded
MATCH (a:AuditRecord)-[:TRANSACTION_TYPE]->(tx)
WHERE tx.code IN ['Update', 'Remove'] AND size(coalesce(a.reasonForChange, '')) = 0
RETURN 'Warning' AS severity, 'change-without-reason' AS rule, coalesce(a.key, a.sourceRef) AS focus, tx.code + ' by ' + coalesce(a.changedBy, '?') AS detail,
       [] AS evidence;

// query-open-too-long: Data query open for more than 30 days
MATCH (q:DataQuery)-[:QUERY_STATUS]->(:QueryStatus {code: 'QUERY_OPEN'})
WITH q, duration.inDays(q.openedOn, coalesce($asOf, date())).days AS days
WHERE days > 30
RETURN 'Warning' AS severity, 'query-open-too-long' AS rule, coalesce(q.key, q.sourceRef) AS focus, toString(days) + ' days open' AS detail,
       [] AS evidence;

// pre-consent-visit-not-reported: Visit before consent with no informed-consent deviation recorded
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s)
WHERE o.visitDate IS NOT NULL
  AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s) WHERE c.signedOn <= o.visitDate }
  AND NOT EXISTS { MATCH (d:ProtocolDeviation)-[:RELATED_VISIT]->(o), (d)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_CONSENT'}) }
RETURN 'Violation' AS severity, 'pre-consent-visit-not-reported' AS rule, coalesce(o.key, o.sourceRef) AS focus, 'visit ' + toString(o.visitDate) + ' before consent, no deviation' AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// deviation-not-classified: Deviation not classified as important or not important
MATCH (d:ProtocolDeviation) WHERE NOT EXISTS { MATCH (d)-[:DEVIATION_CLASS]->() }
RETURN 'Warning' AS severity, 'deviation-not-classified' AS rule, coalesce(d.key, d.sourceRef) AS focus, coalesce(d.text, '') AS detail,
       [] AS evidence;

// deviation-reported-before-it-happened: Deviation reported before the date it happened
MATCH (d:ProtocolDeviation) WHERE d.reportedOn < d.occurredOn
RETURN 'Violation' AS severity, 'deviation-reported-before-it-happened' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'reported ' + toString(d.reportedOn) + ', happened ' + toString(d.occurredOn) AS detail,
       [] AS evidence;

// important-deviation-open: Important deviation unresolved for more than 30 days
MATCH (d:ProtocolDeviation)-[:DEVIATION_CLASS]->(:DeviationClass {code: 'IMPORTANT'})
WHERE d.reportedOn IS NOT NULL AND d.resolvedOn IS NULL
WITH d, duration.inDays(d.reportedOn, coalesce($asOf, date())).days AS days
WHERE days > 30
RETURN 'Warning' AS severity, 'important-deviation-open' AS rule, coalesce(d.key, d.sourceRef) AS focus, toString(days) + ' days unresolved' AS detail,
       [] AS evidence;

// window-deviation-but-in-window: Visit-window deviation recorded for a visit that was in its window
MATCH (d:ProtocolDeviation)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_VISIT_WINDOW'}),
      (d)-[:RELATED_VISIT]->(o)-[:OCCURRENCE_OF]->(v)<-[:CONSTRAINS]-(t:TimingConstraint)-[:RELATIVE_TO]->(r)
WHERE r.isAnchor = true AND o.studyDay >= t.earliestOffsetDays AND o.studyDay <= t.latestOffsetDays
RETURN 'Warning' AS severity, 'window-deviation-but-in-window' AS rule, coalesce(d.key, d.sourceRef) AS focus,
       'day ' + toString(o.studyDay) + ' is inside ' + toString(t.earliestOffsetDays) + '..' + toString(t.latestOffsetDays) AS detail,
       [ek IN [o.key, t.key] WHERE ek IS NOT NULL] AS evidence;

// missed-deviation-but-visit-done: Missed-visit deviation recorded for a visit that took place
MATCH (d:ProtocolDeviation)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_MISSED_VISIT'}),
      (d)-[:DEVIATION_OF]->(s), (d)-[:RELATED_PLANNED_VISIT]->(pv)
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:VISIT_STATUS]->(:VisitStatus {code: 'VISIT_COMPLETED'}), (o)-[:OCCURRENCE_OF]->(v)
WHERE v.oid = pv.oid
RETURN DISTINCT 'Warning' AS severity, 'missed-deviation-but-visit-done' AS rule, coalesce(d.key, d.sourceRef) AS focus, v.oid + ' was completed' AS detail,
       [ek IN [s.key, pv.key, o.key] WHERE ek IS NOT NULL] AS evidence;

// ae-before-consent: Adverse event started before the subject signed consent
MATCH (a:AdverseEvent)-[:EXPERIENCED_BY]->(s)
WHERE a.startedOn IS NOT NULL
  AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s) WHERE c.signedOn <= a.startedOn }
RETURN 'Warning' AS severity, 'ae-before-consent' AS rule, coalesce(a.key, a.sourceRef) AS focus, 'started ' + toString(a.startedOn) + ' before consent' AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// ae-ends-before-start: Adverse event ends before it starts
MATCH (a:AdverseEvent) WHERE a.endedOn < a.startedOn
RETURN 'Violation' AS severity, 'ae-ends-before-start' AS rule, coalesce(a.key, a.sourceRef) AS focus, toString(a.startedOn) + ' to ' + toString(a.endedOn) AS detail,
       [] AS evidence;

// ae-not-assessed: Adverse event with no severity or grade, or no causality
MATCH (a:AdverseEvent)
WITH a, CASE WHEN EXISTS { MATCH (a)-[:CAUSALITY]->() } THEN [] ELSE ['causality'] END +
        CASE WHEN a.toxicityGrade IS NOT NULL OR EXISTS { MATCH (a)-[:AE_SEVERITY]->() } THEN [] ELSE ['severity or grade'] END AS missing
WHERE size(missing) > 0
RETURN 'Warning' AS severity, 'ae-not-assessed' AS rule, coalesce(a.key, a.sourceRef) AS focus, 'missing ' + reduce(t = '', m IN missing | t + CASE t WHEN '' THEN '' ELSE ', ' END + m) AS detail,
       [] AS evidence;

// duplicate-ae: Same adverse event recorded twice with overlapping dates
MATCH (a:AdverseEvent)-[:EXPERIENCED_BY]->(s)<-[:EXPERIENCED_BY]-(b:AdverseEvent)
WHERE a.preferredTerm = b.preferredTerm AND b.key < a.key AND a.startedOn IS NOT NULL AND b.startedOn IS NOT NULL
  AND (a.endedOn IS NULL OR a.endedOn >= b.startedOn) AND (b.endedOn IS NULL OR b.endedOn >= a.startedOn)
RETURN DISTINCT 'Warning' AS severity, 'duplicate-ae' AS rule, coalesce(a.key, a.sourceRef) AS focus, a.preferredTerm + ' also ' + b.key AS detail,
       [ek IN [b.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// ae-outcome-date-mismatch: Adverse event outcome and end date disagree
MATCH (a:AdverseEvent)-[:AE_OUTCOME]->(out)
WHERE (out.code IN ['RECOVERED', 'RECOVERED_SEQUELAE', 'FATAL'] AND a.endedOn IS NULL)
   OR (out.code IN ['NOT_RECOVERED', 'RECOVERING'] AND a.endedOn IS NOT NULL)
RETURN 'Warning' AS severity, 'ae-outcome-date-mismatch' AS rule, coalesce(a.key, a.sourceRef) AS focus, out.code + ', end date ' + coalesce(toString(a.endedOn), 'missing') AS detail,
       [] AS evidence;

// sae-without-criteria: Serious adverse event with no seriousness criterion
MATCH (a:AdverseEvent) WHERE a.serious = true AND NOT EXISTS { MATCH (a)-[:SERIOUSNESS_CRITERION]->() }
RETURN 'Violation' AS severity, 'sae-without-criteria' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.verbatimTerm, '') AS detail,
       [] AS evidence;

// seriousness-mismatch: Event meets a seriousness criterion or is fatal but is not marked serious
MATCH (a:AdverseEvent)
WHERE a.serious = false AND (EXISTS { MATCH (a)-[:SERIOUSNESS_CRITERION]->() } OR EXISTS { MATCH (a)-[:AE_OUTCOME]->(:AeOutcome {code: 'FATAL'}) })
RETURN 'Violation' AS severity, 'seriousness-mismatch' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.verbatimTerm, '') AS detail,
       [] AS evidence;

// fatal-outcome-mismatch: Serious event where fatal outcome and the death criterion disagree
MATCH (a:AdverseEvent)-[:AE_OUTCOME]->(out)
WHERE a.serious = true
WITH a, out, EXISTS { MATCH (a)-[:SERIOUSNESS_CRITERION]->(:SeriousnessCriterion {code: 'SER_DEATH'}) } AS death
WHERE (out.code = 'FATAL') <> death
RETURN 'Violation' AS severity, 'fatal-outcome-mismatch' AS rule, coalesce(a.key, a.sourceRef) AS focus, 'outcome ' + out.code + CASE WHEN death THEN ', death criterion' ELSE ', no death criterion' END AS detail,
       [] AS evidence;

// fatal-ae-subject-active: Subject with a fatal adverse event still has an active status
MATCH (a:AdverseEvent)-[:AE_OUTCOME]->(:AeOutcome {code: 'FATAL'}), (a)-[:EXPERIENCED_BY]->(s)-[:SUBJECT_STATUS]->(st)
WHERE st.code IN ['SCREENING', 'ENROLLED']
RETURN DISTINCT 'Violation' AS severity, 'fatal-ae-subject-active' AS rule, s.studyId + '|' + s.subjectKey AS focus, 'fatal event, status ' + st.code AS detail,
       [ek IN [a.key] WHERE ek IS NOT NULL] AS evidence;

// visit-after-death: Visit recorded after the subject's date of death
MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s)<-[:EXPERIENCED_BY]-(a:AdverseEvent)-[:AE_OUTCOME]->(:AeOutcome {code: 'FATAL'})
WHERE o.visitDate > a.endedOn
RETURN DISTINCT 'Violation' AS severity, 'visit-after-death' AS rule, coalesce(o.key, o.sourceRef) AS focus, toString(o.visitDate) + ' after death ' + toString(a.endedOn) AS detail,
       [ek IN [a.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// sae-aware-date-missing: Serious adverse event with no awareness date
MATCH (a:AdverseEvent) WHERE a.serious = true AND a.awareOn IS NULL
RETURN 'Violation' AS severity, 'sae-aware-date-missing' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.verbatimTerm, '') AS detail,
       [] AS evidence;

// sae-not-reported: Serious adverse event not reported to the sponsor within 24 hours, and still not reported
MATCH (a:AdverseEvent) WHERE a.serious = true AND a.awareOn IS NOT NULL
  AND NOT EXISTS { MATCH (r:SafetyReport)-[:REPORT_OF]->(a), (r)-[:REPORT_RECIPIENT]->(:ReportRecipient {code: 'RECIPIENT_SPONSOR'}) }
WITH a, duration.inDays(a.awareOn, coalesce($asOf, date())).days AS days
WHERE days > 1
RETURN 'Violation' AS severity, 'sae-not-reported' AS rule, coalesce(a.key, a.sourceRef) AS focus, toString(days) + ' days since awareness, not reported' AS detail,
       [] AS evidence;

// sae-reported-late: Serious adverse event reported to the sponsor later than 24 hours
MATCH (r:SafetyReport)-[:REPORT_OF]->(a:AdverseEvent), (r)-[:REPORT_RECIPIENT]->(:ReportRecipient {code: 'RECIPIENT_SPONSOR'})
WHERE a.serious = true AND a.awareOn IS NOT NULL
WITH a, min(r.submittedOn) AS first, collect(r.key) AS reports
WITH a, reports, duration.inDays(a.awareOn, first).days AS days WHERE days > 1
RETURN 'Violation' AS severity, 'sae-reported-late' AS rule, coalesce(a.key, a.sourceRef) AS focus, toString(days) + ' days from awareness to sponsor' AS detail,
       [ek IN reports WHERE ek IS NOT NULL] AS evidence;

// sae-late-no-deviation: Late serious event report with no safety-reporting deviation recorded
MATCH (r:SafetyReport)-[:REPORT_OF]->(a:AdverseEvent), (r)-[:REPORT_RECIPIENT]->(:ReportRecipient {code: 'RECIPIENT_SPONSOR'})
WHERE a.serious = true AND a.awareOn IS NOT NULL
WITH a, min(r.submittedOn) AS first, collect(r.key) AS reports
WITH a, reports, duration.inDays(a.awareOn, first).days AS days
WHERE days > 1
  AND NOT EXISTS { MATCH (d:ProtocolDeviation)-[:RELATED_ADVERSE_EVENT]->(a), (d)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_SAFETY_REPORTING'}) }
RETURN 'Violation' AS severity, 'sae-late-no-deviation' AS rule, coalesce(a.key, a.sourceRef) AS focus, toString(days) + ' days to sponsor, no deviation' AS detail,
       [ek IN reports WHERE ek IS NOT NULL] AS evidence;

// related-sae-no-expectedness: Related serious adverse event with no expectedness assessment
MATCH (a:AdverseEvent)-[:CAUSALITY]->(c)
WHERE a.serious = true AND c.code IN ['POSSIBLE', 'PROBABLE', 'DEFINITE', 'RELATED'] AND a.expected IS NULL
RETURN 'Violation' AS severity, 'related-sae-no-expectedness' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.verbatimTerm, '') + ', ' + c.code AS detail,
       [] AS evidence;

// susar-not-reported-in-time: Suspected unexpected serious event (SUSAR) not reported to the regulator in time
MATCH (r:SafetyReport)-[:REPORT_OF]->(a:AdverseEvent)-[:CAUSALITY]->(c), (r)-[:REPORT_RECIPIENT]->(:ReportRecipient {code: 'RECIPIENT_SPONSOR'})
WHERE a.serious = true AND a.expected = false AND c.code IN ['POSSIBLE', 'PROBABLE', 'DEFINITE', 'RELATED']
WITH a, min(r.submittedOn) AS clock, collect(r.key) AS reports,
     CASE WHEN EXISTS { MATCH (a)-[:SERIOUSNESS_CRITERION]->(sc) WHERE sc.code IN ['SER_DEATH', 'SER_LIFE_THREATENING'] } THEN 7 ELSE 15 END AS limit
WHERE duration.inDays(clock, coalesce($asOf, date())).days > limit
  AND NOT EXISTS { MATCH (r2:SafetyReport)-[:REPORT_OF]->(a), (r2)-[:REPORT_RECIPIENT]->(:ReportRecipient {code: 'RECIPIENT_REGULATOR'})
                   WHERE duration.inDays(clock, r2.submittedOn).days <= limit }
RETURN 'Violation' AS severity, 'susar-not-reported-in-time' AS rule, coalesce(a.key, a.sourceRef) AS focus, 'sponsor told ' + toString(clock) + ', ' + toString(limit) + '-day deadline missed' AS detail,
       [ek IN reports WHERE ek IS NOT NULL] AS evidence;

// arm-without-regimen: Arm with no dosing regimen in a study that defines regimens
MATCH (study:Study)-[:HAS_ARM]->(a:Arm)
WHERE NOT EXISTS { MATCH (:DosingRegimen)-[:REGIMEN_FOR_ARM]->(a) }
  AND EXISTS { MATCH (study)-[:HAS_ARM]->(:Arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen) }
RETURN DISTINCT 'Warning' AS severity, 'arm-without-regimen' AS rule, coalesce(a.key, a.sourceRef) AS focus, coalesce(a.name, a.oid, '') AS detail,
       [ek IN [study.key] WHERE ek IS NOT NULL] AS evidence;

// dose-before-consent: Dose given before the subject signed consent
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE d.doseStartOn IS NOT NULL AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s) WHERE c.signedOn <= d.doseStartOn }
RETURN 'Violation' AS severity, 'dose-before-consent' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'dose ' + toString(d.doseStartOn) + ' before consent' AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// dose-without-arm: Dose given to a subject with no assigned arm
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE NOT EXISTS { MATCH (s)-[:ASSIGNED_ARM]->() }
RETURN 'Violation' AS severity, 'dose-without-arm' AS rule, coalesce(d.key, d.sourceRef) AS focus, s.subjectKey + ' has no arm' AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// dose-wrong-product: Subject was given a product that is not in their arm's regimen
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'}), (d)-[:PRODUCT_GIVEN]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= d.doseStartOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= d.doseStartOn AND px.effectiveFrom > pv.effectiveFrom }
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(rb:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv) WHERE (rb)-[:REGIMEN_PRODUCT]->(p) }
RETURN DISTINCT 'Violation' AS severity, 'dose-wrong-product' AS rule, coalesce(d.key, d.sourceRef) AS focus, p.productCode + ' given' AS detail,
       [ek IN [s.key, arm.key, reg.key, pv.key, p.key] WHERE ek IS NOT NULL] AS evidence;

// dose-error-no-deviation: Wrong product given with no study-drug deviation recorded
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'}), (d)-[:PRODUCT_GIVEN]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= d.doseStartOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= d.doseStartOn AND px.effectiveFrom > pv.effectiveFrom }
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(rb:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv) WHERE (rb)-[:REGIMEN_PRODUCT]->(p) }
  AND NOT EXISTS { MATCH (dev:ProtocolDeviation)-[:RELATED_DOSE]->(d), (dev)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_STUDY_DRUG'}) }
RETURN DISTINCT 'Violation' AS severity, 'dose-error-no-deviation' AS rule, coalesce(d.key, d.sourceRef) AS focus, p.productCode + ' given, no deviation' AS detail,
       [ek IN [s.key, arm.key, reg.key, pv.key, p.key] WHERE ek IS NOT NULL] AS evidence;

// dose-above-planned: Dose higher than the regimen allows
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'}), (d)-[:PRODUCT_GIVEN]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= d.doseStartOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= d.doseStartOn AND px.effectiveFrom > pv.effectiveFrom }
  AND (reg)-[:REGIMEN_PRODUCT]->(p) AND d.doseUnit = reg.doseUnit AND d.doseAmount > reg.plannedDose
RETURN DISTINCT 'Violation' AS severity, 'dose-above-planned' AS rule, coalesce(d.key, d.sourceRef) AS focus, toString(d.doseAmount) + ' ' + d.doseUnit + ', planned ' + toString(reg.plannedDose) + ' ' + reg.doseUnit AS detail,
       [ek IN [s.key, reg.key, pv.key] WHERE ek IS NOT NULL] AS evidence;

// dose-reduction-unexplained: Dose lower than planned with no adverse event or deviation explaining it
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'}), (d)-[:PRODUCT_GIVEN]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= d.doseStartOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= d.doseStartOn AND px.effectiveFrom > pv.effectiveFrom }
  AND (reg)-[:REGIMEN_PRODUCT]->(p) AND d.doseUnit = reg.doseUnit AND d.doseAmount < reg.plannedDose
  AND NOT EXISTS { MATCH (ae:AdverseEvent)-[:EXPERIENCED_BY]->(s) WHERE ae.startedOn <= d.doseStartOn AND EXISTS { MATCH (ae)-[:ACTION_TAKEN]->(:ActionTaken {code: 'DOSE_REDUCED'}) } }
  AND NOT EXISTS { MATCH (dev:ProtocolDeviation)-[:RELATED_DOSE]->(d), (dev)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_STUDY_DRUG'}) }
RETURN DISTINCT 'Warning' AS severity, 'dose-reduction-unexplained' AS rule, coalesce(d.key, d.sourceRef) AS focus, toString(d.doseAmount) + ' ' + d.doseUnit + ', planned ' + toString(reg.plannedDose) + ' ' + reg.doseUnit AS detail,
       [ek IN [s.key, reg.key, pv.key] WHERE ek IS NOT NULL] AS evidence;

// dose-unit-differs: Dose recorded in a different unit from the regimen
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'}), (d)-[:PRODUCT_GIVEN]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= d.doseStartOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= d.doseStartOn AND px.effectiveFrom > pv.effectiveFrom }
  AND (reg)-[:REGIMEN_PRODUCT]->(p) AND d.doseUnit <> reg.doseUnit
RETURN DISTINCT 'Warning' AS severity, 'dose-unit-differs' AS rule, coalesce(d.key, d.sourceRef) AS focus, d.doseUnit + ', regimen uses ' + reg.doseUnit AS detail,
       [ek IN [s.key, reg.key, pv.key] WHERE ek IS NOT NULL] AS evidence;

// dose-dates-reversed: Dose period ends before it starts
MATCH (d:DoseAdministration) WHERE d.doseEndOn < d.doseStartOn
RETURN 'Violation' AS severity, 'dose-dates-reversed' AS rule, coalesce(d.key, d.sourceRef) AS focus, toString(d.doseStartOn) + ' to ' + toString(d.doseEndOn) AS detail,
       [] AS evidence;

// dose-periods-overlap: Two dose periods of the same product overlap
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)<-[:DOSED_SUBJECT]-(b:DoseAdministration), (d)-[:PRODUCT_GIVEN]->(p)<-[:PRODUCT_GIVEN]-(b),
      (d)-[:DOSE_STATUS]->(g:DoseStatus {code: 'DOSE_GIVEN'})<-[:DOSE_STATUS]-(b)
WHERE b.key < d.key AND (d.doseEndOn IS NULL OR d.doseEndOn >= b.doseStartOn) AND (b.doseEndOn IS NULL OR b.doseEndOn >= d.doseStartOn)
RETURN DISTINCT 'Warning' AS severity, 'dose-periods-overlap' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'overlaps ' + b.key AS detail,
       [ek IN [b.key] WHERE ek IS NOT NULL] AS evidence;

// missed-dose-no-reason: Dose not given with no reason recorded
MATCH (d:DoseAdministration)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_NOT_GIVEN'}) WHERE size(coalesce(d.doseReason, '')) = 0
RETURN 'Warning' AS severity, 'missed-dose-no-reason' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'not given ' + toString(d.doseStartOn) AS detail,
       [] AS evidence;

// dose-after-withdrawal: Dosing continued after the subject withdrew
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE coalesce(d.doseEndOn, d.doseStartOn) > s.withdrawnOn
RETURN 'Violation' AS severity, 'dose-after-withdrawal' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'to ' + toString(coalesce(d.doseEndOn, d.doseStartOn)) + ', withdrew ' + toString(s.withdrawnOn) AS detail,
       [ek IN [s.key] WHERE ek IS NOT NULL] AS evidence;

// dose-after-death: Dose recorded after the subject's death
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)<-[:EXPERIENCED_BY]-(a:AdverseEvent)-[:AE_OUTCOME]->(:AeOutcome {code: 'FATAL'}), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE coalesce(d.doseEndOn, d.doseStartOn) > a.endedOn
RETURN DISTINCT 'Violation' AS severity, 'dose-after-death' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'to ' + toString(coalesce(d.doseEndOn, d.doseStartOn)) + ', death ' + toString(a.endedOn) AS detail,
       [ek IN [a.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// dose-after-drug-withdrawn: New dosing after an adverse event that stopped study drug
MATCH (d:DoseAdministration)-[:DOSED_SUBJECT]->(s)<-[:EXPERIENCED_BY]-(a:AdverseEvent)-[:ACTION_TAKEN]->(:ActionTaken {code: 'DRUG_WITHDRAWN'}), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE d.doseStartOn > a.endedOn
RETURN DISTINCT 'Violation' AS severity, 'dose-after-drug-withdrawn' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'started ' + toString(d.doseStartOn) + ', drug withdrawn after ' + a.preferredTerm AS detail,
       [ek IN [a.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// expired-kit-dosed: Dose taken from a kit after its expiry date
MATCH (d:DoseAdministration)-[:FROM_KIT]->(k), (d)-[:DOSE_STATUS]->(:DoseStatus {code: 'DOSE_GIVEN'})
WHERE coalesce(d.doseEndOn, d.doseStartOn) > k.expiresOn
RETURN 'Violation' AS severity, 'expired-kit-dosed' AS rule, coalesce(d.key, d.sourceRef) AS focus, 'kit ' + k.kitNumber + ' expired ' + toString(k.expiresOn) AS detail,
       [ek IN [k.key] WHERE ek IS NOT NULL] AS evidence;

// expired-kit-dispensed: Kit dispensed after its expiry date
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'})
WHERE r.recordedOn > k.expiresOn
RETURN 'Violation' AS severity, 'expired-kit-dispensed' AS rule, coalesce(k.key, k.sourceRef) AS focus, 'dispensed ' + toString(r.recordedOn) + ', expired ' + toString(k.expiresOn) AS detail,
       [ek IN [r.key] WHERE ek IS NOT NULL] AS evidence;

// quarantined-kit-dispensed: Kit dispensed while in quarantine
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'})
WHERE r.recordedOn >= k.quarantinedOn AND (k.releasedOn IS NULL OR k.releasedOn > r.recordedOn)
RETURN 'Violation' AS severity, 'quarantined-kit-dispensed' AS rule, coalesce(k.key, k.sourceRef) AS focus, 'dispensed ' + toString(r.recordedOn) + ', quarantined ' + toString(k.quarantinedOn) AS detail,
       [ek IN [r.key] WHERE ek IS NOT NULL] AS evidence;

// kit-dispensed-twice: Same kit dispensed to more than one subject
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'}), (r)-[:ACCOUNTABILITY_SUBJECT]->(s)
WITH k, collect(DISTINCT s.subjectKey) AS subjects, collect(DISTINCT s.key) AS subjectRecords WHERE size(subjects) > 1
RETURN 'Violation' AS severity, 'kit-dispensed-twice' AS rule, coalesce(k.key, k.sourceRef) AS focus, toString(size(subjects)) + ' subjects' AS detail,
       [ek IN subjectRecords WHERE ek IS NOT NULL] AS evidence;

// kit-dispensed-wrong-site: Kit dispensed to a subject at another site
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'}), (r)-[:ACCOUNTABILITY_SUBJECT]->(s)-[:ENROLLED_AT]->(e), (k)-[:HELD_AT]->(h)
WHERE e <> h
RETURN DISTINCT 'Violation' AS severity, 'kit-dispensed-wrong-site' AS rule, coalesce(k.key, k.sourceRef) AS focus, 'held at ' + h.siteId + ', subject at ' + e.siteId AS detail,
       [ek IN [r.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// kit-dispensed-not-received: Kit dispensed with no record that the site received it
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'})
WHERE NOT EXISTS { MATCH (x:AccountabilityRecord)-[:RECORD_OF_KIT]->(k) WHERE x.recordedOn <= r.recordedOn AND EXISTS { MATCH (x)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_RECEIVED'}) } }
RETURN 'Violation' AS severity, 'kit-dispensed-not-received' AS rule, coalesce(k.key, k.sourceRef) AS focus, 'dispensed ' + toString(r.recordedOn) + ', not received' AS detail,
       [ek IN [r.key] WHERE ek IS NOT NULL] AS evidence;

// kit-wrong-product: Kit dispensed to a subject whose arm does not get that product
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'}), (r)-[:ACCOUNTABILITY_SUBJECT]->(s)-[:ASSIGNED_ARM]->(arm), (k)-[:KIT_PRODUCT]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= r.recordedOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= r.recordedOn AND px.effectiveFrom > pv.effectiveFrom }
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(rb:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv) WHERE (rb)-[:REGIMEN_PRODUCT]->(p) }
RETURN DISTINCT 'Violation' AS severity, 'kit-wrong-product' AS rule, coalesce(k.key, k.sourceRef) AS focus, p.productCode + ' to ' + s.subjectKey AS detail,
       [ek IN [r.key, s.key, reg.key] WHERE ek IS NOT NULL] AS evidence;

// kit-over-returned: More units returned than were dispensed
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'}), (x:AccountabilityRecord)-[:RECORD_OF_KIT]->(k), (x)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_RETURNED'})
WHERE x.units > r.units
RETURN DISTINCT 'Violation' AS severity, 'kit-over-returned' AS rule, coalesce(k.key, k.sourceRef) AS focus, toString(r.units) + ' dispensed, ' + toString(x.units) + ' returned' AS detail,
       [ek IN [r.key, x.key] WHERE ek IS NOT NULL] AS evidence;

// kit-not-returned: Kit not returned by a subject who has finished or withdrawn
MATCH (r:AccountabilityRecord)-[:RECORD_OF_KIT]->(k:DrugKit), (r)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'}), (r)-[:ACCOUNTABILITY_SUBJECT]->(s)-[:SUBJECT_STATUS]->(st)
WHERE st.code IN ['COMPLETED', 'WITHDRAWN']
  AND NOT EXISTS { MATCH (x:AccountabilityRecord)-[:RECORD_OF_KIT]->(k), (x)-[:ACCOUNTABILITY_TYPE]->(t) WHERE t.code IN ['ACCT_RETURNED', 'ACCT_LOST'] AND (x)-[:ACCOUNTABILITY_SUBJECT]->(s) }
RETURN DISTINCT 'Warning' AS severity, 'kit-not-returned' AS rule, coalesce(k.key, k.sourceRef) AS focus, 'dispensed to ' + s.subjectKey + ' ' + toString(r.recordedOn) AS detail,
       [ek IN [r.key, s.key] WHERE ek IS NOT NULL] AS evidence;

// compliance-out-of-range: Kit compliance outside the protocol's range
MATCH (r:AccountabilityRecord)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'})
MATCH (r)-[:RECORD_OF_KIT]->(k:DrugKit)
MATCH (x:AccountabilityRecord)-[:RECORD_OF_KIT]->(k)
WHERE x.recordedOn > r.recordedOn AND x.units <= r.units AND (x)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_RETURNED'})
MATCH (r)-[:ACCOUNTABILITY_SUBJECT]->(s)<-[:ACCOUNTABILITY_SUBJECT]-(x)
MATCH (s)-[:ASSIGNED_ARM]->(arm), (k)-[:KIT_PRODUCT]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= r.recordedOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= r.recordedOn AND px.effectiveFrom > pv.effectiveFrom }
  AND (reg)-[:REGIMEN_PRODUCT]->(p)
WITH k, r, x, reg, 100 * (r.units - x.units) AS used, duration.inDays(r.recordedOn, x.recordedOn).days * reg.unitsPerDay AS due
WHERE (used < reg.minCompliancePercent * due OR used > reg.maxCompliancePercent * due)
RETURN DISTINCT 'Warning' AS severity, 'compliance-out-of-range' AS rule, coalesce(k.key, k.sourceRef) AS focus, toString(r.units - x.units) + ' used, ' + toString(due) + ' due' AS detail,
       [ek IN [r.key, x.key, reg.key] WHERE ek IS NOT NULL] AS evidence;

// compliance-no-deviation: Compliance outside the protocol's range with no study-drug deviation recorded
MATCH (r:AccountabilityRecord)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_DISPENSED'})
MATCH (r)-[:RECORD_OF_KIT]->(k:DrugKit)
MATCH (x:AccountabilityRecord)-[:RECORD_OF_KIT]->(k)
WHERE x.recordedOn > r.recordedOn AND x.units <= r.units AND (x)-[:ACCOUNTABILITY_TYPE]->(:AccountabilityType {code: 'ACCT_RETURNED'})
MATCH (r)-[:ACCOUNTABILITY_SUBJECT]->(s)<-[:ACCOUNTABILITY_SUBJECT]-(x)
MATCH (s)-[:ASSIGNED_ARM]->(arm), (k)-[:KIT_PRODUCT]->(p)
MATCH (arm)<-[:REGIMEN_FOR_ARM]-(reg:DosingRegimen)-[:REGIMEN_IN_VERSION]->(pv)
WHERE pv.effectiveFrom <= r.recordedOn
  AND NOT EXISTS { MATCH (arm)<-[:REGIMEN_FOR_ARM]-(:DosingRegimen)-[:REGIMEN_IN_VERSION]->(px) WHERE px.effectiveFrom <= r.recordedOn AND px.effectiveFrom > pv.effectiveFrom }
  AND (reg)-[:REGIMEN_PRODUCT]->(p)
WITH k, r, x, reg, 100 * (r.units - x.units) AS used, duration.inDays(r.recordedOn, x.recordedOn).days * reg.unitsPerDay AS due
WHERE (used < reg.minCompliancePercent * due OR used > reg.maxCompliancePercent * due)
  AND NOT EXISTS { MATCH (dev:ProtocolDeviation)-[:RELATED_KIT]->(k), (dev)-[:DEVIATION_CATEGORY]->(:DeviationCategory {code: 'DEV_STUDY_DRUG'}) }
RETURN DISTINCT 'Warning' AS severity, 'compliance-no-deviation' AS rule, coalesce(k.key, k.sourceRef) AS focus, toString(r.units - x.units) + ' used, ' + toString(due) + ' due' + ', no deviation' AS detail,
       [ek IN [r.key, x.key, reg.key] WHERE ek IS NOT NULL] AS evidence;
