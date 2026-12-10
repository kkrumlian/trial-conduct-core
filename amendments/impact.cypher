// Amendment impact projections, shared by the app's What-If sandbox and amendments/verify_amend.py.
// Each query follows a "// name: description" line and ends with ";" on its own line end.
// Parameters: $study (study ID), $version (key of the new protocol version), $base (key of the version it supersedes),
//             $asOf (date the study is evaluated as of), $effective (the new version's effective date).
// "Active" subjects are enrolled or still in screening; study days count from the subject's day-0 visit.

// reconsent: active subjects with no consent to the new version (or a later one), with their site and next visit
MATCH (st:Study {studyId: $study})-[:HAS_PROTOCOL_VERSION]->(pv:ProtocolVersion {key: $version})
MATCH (s:StudySubject)-[:IN_STUDY]->(st), (s)-[:SUBJECT_STATUS]->(ss:SubjectStatus)
WHERE ss.code IN ['ENROLLED', 'SCREENING']
  AND NOT EXISTS { MATCH (c:InformedConsent)-[:CONSENT_OF]->(s), (c)-[:CONSENTED_VERSION]->(cv)
                   WHERE cv = pv OR EXISTS { MATCH (cv)-[:SUPERSEDES*1..]->(pv) } }
OPTIONAL MATCH (s)-[:ENROLLED_AT]->(site:Site)
OPTIONAL MATCH (c0:InformedConsent)-[:CONSENT_OF]->(s), (c0)-[:CONSENTED_VERSION]->(cv0)
WITH s, ss, site, pv, collect(DISTINCT cv0.versionId) AS consented,
     CASE WHEN s.referenceStartDate IS NULL THEN null ELSE duration.inDays(s.referenceStartDate, $asOf).days END AS today
OPTIONAL MATCH (v:PlannedVisit)-[:IN_PROTOCOL_VERSION]->(pv), (t:TimingConstraint)-[:CONSTRAINS]->(v), (t)-[:RELATIVE_TO]->(r)
WHERE r.isAnchor = true AND today IS NOT NULL AND t.latestOffsetDays >= today
  AND NOT EXISTS { MATCH (v)-[:FOR_ARM]->(arm) WHERE NOT (s)-[:ASSIGNED_ARM]->(arm) }
  AND NOT EXISTS { MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(px) WHERE px.oid = v.oid }
WITH s, ss, site, consented, today, v, t ORDER BY t.targetOffsetDays
WITH s, ss, site, consented, today, collect(v.oid) AS upcoming, collect(t.targetOffsetDays) AS targets
RETURN s.studyId + '|' + s.subjectKey AS subject, site.siteId AS site, ss.code AS status, consented,
       CASE WHEN size(upcoming) = 0 THEN null ELSE upcoming[0] END AS nextVisit,
       CASE WHEN size(targets) = 0 THEN null WHEN targets[0] < today THEN 0 ELSE targets[0] - today END AS daysToNext
ORDER BY daysToNext, subject;

// workload: remaining scheduled visits from the effective date on, and the procedures they hold, under each version
MATCH (s:StudySubject)-[:IN_STUDY]->(:Study {studyId: $study}), (s)-[:SUBJECT_STATUS]->(:SubjectStatus {code: 'ENROLLED'})
WHERE s.referenceStartDate IS NOT NULL
OPTIONAL MATCH (s)-[:ENROLLED_AT]->(site:Site)
WITH s, site, duration.inDays(s.referenceStartDate, $asOf).days AS today, duration.inDays(s.referenceStartDate, $effective).days AS eday
UNWIND [$base, $version] AS vk
MATCH (v:PlannedVisit)-[:IN_PROTOCOL_VERSION]->(:ProtocolVersion {key: vk}), (t:TimingConstraint)-[:CONSTRAINS]->(v), (t)-[:RELATIVE_TO]->(r)
WHERE r.isAnchor = true AND t.targetOffsetDays >= today AND t.targetOffsetDays >= eday
  AND NOT EXISTS { MATCH (v)-[:FOR_ARM]->(arm) WHERE NOT (s)-[:ASSIGNED_ARM]->(arm) }
  AND NOT EXISTS { MATCH (o:VisitOccurrence)-[:FOR_SUBJECT]->(s), (o)-[:OCCURRENCE_OF]->(px) WHERE px.oid = v.oid }
OPTIONAL MATCH (sa:ScheduledActivity)-[:AT_VISIT]->(v)
WITH site, s, vk, v, count(sa) AS procedures
RETURN site.siteId AS site, CASE WHEN vk = $version THEN 'new' ELSE 'old' END AS version, v.oid AS visit,
       count(s) AS visits, sum(procedures) AS procedures
ORDER BY site, visit, version;
