"""Regenerate the rule regression fixtures in tests/bad/ and tests/good/.

Every bad file is the same clean base study with exactly one change, so a failing test points at one rule.
The first line of each bad file is '# expect: <message fragment>' (read by run_tests.py).
Usage: python validation/tests/build_tests.py
"""
from pathlib import Path
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, XSD

HERE = Path(__file__).parent
CT = Namespace("https://w3id.org/open-ct/ontology#")
EX = Namespace("https://example.org/ct-test/")
D = lambda s: Literal(s, datatype=XSD.date)
I = lambda n: Literal(n, datatype=XSD.integer)
B = lambda b: Literal(b, datatype=XSD.boolean)

BASE = """
@prefix ct: <https://w3id.org/open-ct/ontology#> . @prefix ex: <https://example.org/ct-test/> . @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:site a ct:Site ; ct:siteId "S1" ; ct:participatesIn ex:study .
ex:study a ct:Study ; ct:studyId "T-1" ; ct:hasProtocolVersion ex:pv1 ; ct:hasArm ex:armA, ex:armB ; ct:hasEpoch ex:epS, ex:epT .
ex:pv1 a ct:ProtocolVersion ; ct:versionId "v1" ; ct:effectiveFrom "2026-01-01"^^xsd:date ; ct:key "PV|T-1|v1" .
ex:armA a ct:Arm ; ct:oid "ARM.A" ; ct:key "ARM|T-1|A" .  ex:armB a ct:Arm ; ct:oid "ARM.B" ; ct:key "ARM|T-1|B" .
ex:epS a ct:Epoch ; ct:epochType ct:EpochScreening ; ct:key "EP|T-1|S" .  ex:epT a ct:Epoch ; ct:epochType ct:EpochTreatment ; ct:key "EP|T-1|T" .
ex:vS a ct:PlannedVisit ; ct:oid "SE.SCR" ; ct:visitType ct:VisitScheduled ; ct:inEpoch ex:epS ; ct:inProtocolVersion ex:pv1 ; ct:expectsForm ex:f ; ct:key "VIS|T-1|v1|SE.SCR" .
ex:vB a ct:PlannedVisit ; ct:oid "SE.BL" ; ct:visitType ct:VisitScheduled ; ct:inEpoch ex:epT ; ct:isAnchor true ; ct:inProtocolVersion ex:pv1 ; ct:expectsForm ex:f ; ct:key "VIS|T-1|v1|SE.BL" .
ex:vW a ct:PlannedVisit ; ct:oid "SE.W2" ; ct:visitType ct:VisitScheduled ; ct:inEpoch ex:epT ; ct:inProtocolVersion ex:pv1 ; ct:expectsForm ex:f ; ct:key "VIS|T-1|v1|SE.W2" .
ex:tS a ct:TimingConstraint ; ct:constrains ex:vS ; ct:relativeTo ex:vB ; ct:targetOffsetDays -14 ; ct:earliestOffsetDays -21 ; ct:latestOffsetDays -1 ; ct:key "TC|T-1|v1|SE.SCR" .
ex:tW a ct:TimingConstraint ; ct:constrains ex:vW ; ct:relativeTo ex:vB ; ct:targetOffsetDays 14 ; ct:earliestOffsetDays 12 ; ct:latestOffsetDays 16 ; ct:key "TC|T-1|v1|SE.W2" .
ex:act a ct:PlannedActivity ; ct:oid "ACT.VS" ; ct:collectedOn ex:f ; ct:key "ACT|T-1|v1|VS" .
ex:saS a ct:ScheduledActivity ; ct:atVisit ex:vS ; ct:ofActivity ex:act ; ct:key "SA|S" .
ex:saB a ct:ScheduledActivity ; ct:atVisit ex:vB ; ct:ofActivity ex:act ; ct:key "SA|B" .
ex:saW a ct:ScheduledActivity ; ct:atVisit ex:vW ; ct:ofActivity ex:act ; ct:key "SA|W" .
ex:f a ct:FormDefinition ; ct:oid "F.VS" ; ct:hasItemGroup ex:ig ; ct:key "FORM|T-1|v1|F.VS" .
ex:ig a ct:ItemGroupDefinition ; ct:oid "IG.VS" ; ct:hasItemRef ex:irS, ex:irP ; ct:key "IG|T-1|v1|IG.VS" .
ex:irS a ct:ItemRef ; ct:refersTo ex:iS ; ct:mandatory true ; ct:key "IR|S" .
ex:irP a ct:ItemRef ; ct:refersTo ex:iP ; ct:mandatory false ; ct:key "IR|P" .
ex:iS a ct:ItemDefinition ; ct:oid "I.SYSBP" ; ct:dataType ct:TypeInteger ; ct:rangeLow 60.0 ; ct:rangeHigh 250.0 ; ct:key "ITEM|SYSBP" .
ex:iP a ct:ItemDefinition ; ct:oid "I.PERF" ; ct:dataType ct:TypeText ; ct:usesCodeList ex:cl ; ct:key "ITEM|PERF" .
ex:cl a ct:CodeList ; ct:oid "CL.NY" ; ct:hasCodeListItem ex:clN, ex:clY ; ct:key "CL|NY" .
ex:clN a ct:CodeListItem ; ct:codedValue "N" ; ct:key "CLI|N" .  ex:clY a ct:CodeListItem ; ct:codedValue "Y" ; ct:key "CLI|Y" .
ex:s a ct:StudySubject ; ct:studyId "T-1" ; ct:subjectKey "1001" ; ct:inStudy ex:study ; ct:enrolledAt ex:site ; ct:assignedArm ex:armA ;
    ct:subjectStatus ct:SubjectCompleted ; ct:referenceStartDate "2026-02-17"^^xsd:date .
ex:c a ct:InformedConsent ; ct:consentOf ex:s ; ct:signedOn "2026-02-01"^^xsd:date ; ct:consentedVersion ex:pv1 ; ct:key "IC|T-1|1001|v1" .
"""
VISITS = {"S": ("vS", "2026-02-03", -14), "B": ("vB", "2026-02-17", 0), "W": ("vW", "2026-03-03", 14)}


def base():
    g = Graph().parse(data=BASE, format="turtle")
    for k, (v, d, day) in VISITS.items():
        o, fi, val = EX["o" + k], EX["fi" + k], EX["val" + k]
        g.add((o, RDF.type, CT.VisitOccurrence)); g.add((o, CT.forSubject, EX.s)); g.add((o, CT.occurrenceOf, EX[v]))
        g.add((o, CT.visitStatus, CT.VisitCompleted)); g.add((o, CT.visitDate, D(d))); g.add((o, CT.studyDay, I(day)))
        g.add((o, CT.repeatKey, Literal("1"))); g.add((o, CT.key, Literal(f"VO|T-1|1001|{k}|1")))
        g.add((fi, RDF.type, CT.FormInstance)); g.add((fi, CT.instanceOf, EX.f)); g.add((fi, CT.collectedAt, o))
        g.add((fi, CT.key, Literal(f"FI|T-1|1001|{k}|F.VS"))); g.add((fi, CT.hasItemValue, val))
        g.add((val, RDF.type, CT.ItemValue)); g.add((val, CT.valueFor, EX.iS)); g.add((val, CT.value, Literal("128")))
        g.add((val, CT.key, Literal(f"IV|T-1|1001|{k}|I.SYSBP")))
    return g


def sub(g, s, p, o):
    g.remove((s, p, None)); g.add((s, p, o))


def node(g, s, cls, key, *po):
    g.add((s, RDF.type, cls)); g.add((s, CT.key, Literal(key)))
    for p, o in po:
        g.add((s, p, o))


def add_pv2(g, eff):
    node(g, EX.pv2, CT.ProtocolVersion, "PV|T-1|v2", (CT.versionId, Literal("v2")), (CT.effectiveFrom, D(eff)), (CT.supersedes, EX.pv1))
    g.add((EX.study, CT.hasProtocolVersion, EX.pv2))


def m_window(g): sub(g, EX.tW, CT.earliestOffsetDays, I(15))
def m_cross(g):
    add_pv2(g, "2026-12-01")
    node(g, EX.vX, CT.PlannedVisit, "VIS|T-1|v2|SE.W4", (CT.oid, Literal("SE.W4")), (CT.visitType, CT.VisitUnscheduled), (CT.inProtocolVersion, EX.pv2))
    node(g, EX.tX, CT.TimingConstraint, "TC|T-1|v2|SE.W4", (CT.constrains, EX.vX), (CT.relativeTo, EX.vB),
         (CT.targetOffsetDays, I(28)), (CT.earliestOffsetDays, I(26)), (CT.latestOffsetDays, I(30)))
def m_notiming(g):
    node(g, EX.vX, CT.PlannedVisit, "VIS|T-1|v1|SE.W8", (CT.oid, Literal("SE.W8")), (CT.visitType, CT.VisitScheduled), (CT.inProtocolVersion, EX.pv1))
def m_noanchor(g):
    add_pv2(g, "2026-12-01")
    node(g, EX.vX, CT.PlannedVisit, "VIS|T-1|v2|SE.X", (CT.oid, Literal("SE.X")), (CT.visitType, CT.VisitScheduled), (CT.inProtocolVersion, EX.pv2))
def m_actorphan(g): node(g, EX.act2, CT.PlannedActivity, "ACT|T-1|v1|LB", (CT.oid, Literal("ACT.LB")))
def m_emptyform(g): node(g, EX.f2, CT.FormDefinition, "FORM|T-1|v1|F.EMPTY", (CT.oid, Literal("F.EMPTY")))
def m_preconsent(g): sub(g, EX.c, CT.signedOn, D("2026-02-10"))
def m_outdated(g): add_pv2(g, "2026-02-25")
def m_noarm(g): g.remove((EX.s, CT.assignedArm, None))
def m_screenfail(g): sub(g, EX.s, CT.subjectStatus, CT.SubjectScreenFailed)
def m_oow_reported(g):
    sub(g, EX.oW, CT.studyDay, I(20)); sub(g, EX.oW, CT.visitDate, D("2026-03-09"))
    node(g, EX.dev, CT.ProtocolDeviation, "DEV|1", (CT.deviationOf, EX.s), (CT.deviationCategory, CT.DevVisitWindow), (CT.relatedVisit, EX.oW),
         (CT.deviationClass, CT.DevNotImportant))
def m_oow(g): sub(g, EX.oW, CT.studyDay, I(20)); sub(g, EX.oW, CT.visitDate, D("2026-03-09"))
def m_missed(g):
    sub(g, EX.s, CT.subjectStatus, CT.SubjectEnrolled)
    for t in [EX.oW, EX.fiW, EX.valW]:
        g.remove((t, None, None)); g.remove((None, None, t))
def m_wrongarm(g): g.add((EX.vW, CT.forArm, EX.armB))
def m_withdrawn(g): g.add((EX.s, CT.withdrawnOn, D("2026-02-20")))
def m_duplicate(g):
    node(g, EX.oW2, CT.VisitOccurrence, "VO|T-1|1001|W|2", (CT.forSubject, EX.s), (CT.occurrenceOf, EX.vW), (CT.visitStatus, CT.VisitNotDone),
         (CT.repeatKey, Literal("2")))
def m_noform(g):
    for t in [EX.fiW, EX.valW]:
        g.remove((t, None, None)); g.remove((None, None, t))
def m_nomandatory(g):
    g.remove((EX.valW, None, None)); g.remove((None, None, EX.valW))
    node(g, EX.valW2, CT.ItemValue, "IV|T-1|1001|W|I.PERF", (CT.valueFor, EX.iP), (CT.value, Literal("Y")))
    g.add((EX.fiW, CT.hasItemValue, EX.valW2))
def m_codelist(g):
    node(g, EX.valW2, CT.ItemValue, "IV|T-1|1001|W|I.PERF", (CT.valueFor, EX.iP), (CT.value, Literal("MAYBE")))
    g.add((EX.fiW, CT.hasItemValue, EX.valW2))
def m_range(g): sub(g, EX.valW, CT.value, Literal("300"))
def m_noreason(g):
    node(g, EX.au, CT.AuditRecord, "AU|1", (CT.transactionType, CT.TxUpdate), (CT.changedBy, Literal("U1")),
         (CT.changedAt, Literal("2026-03-04T10:00:00", datatype=XSD.dateTime)))
    g.add((EX.valW, CT.hasAudit, EX.au))
def m_oldquery(g):
    node(g, EX.q, CT.DataQuery, "Q|1", (CT.raisedOn, EX.valW), (CT.queryStatus, CT.QueryOpen), (CT.openedOn, D("2026-09-01")))
# deviations
def dev(g, n, cat, cls, *po):
    node(g, EX["dev" + n], CT.ProtocolDeviation, f"DEV|T-1|{n}", (CT.deviationOf, EX.s), (CT.deviationCategory, cat), *po)
    if cls is not None:
        g.add((EX["dev" + n], CT.deviationClass, cls))
def m_preconsent_unreported(g): m_preconsent(g)
def m_preconsent_reported(g):
    m_preconsent(g); dev(g, "1", CT.DevConsent, CT.DevImportant, (CT.relatedVisit, EX.oS))
def m_unclassified(g): dev(g, "1", CT.DevProcedure, None)
def m_devdates(g): dev(g, "1", CT.DevProcedure, CT.DevNotImportant, (CT.occurredOn, D("2026-03-05")), (CT.reportedOn, D("2026-03-01")))
def m_devopen(g): dev(g, "1", CT.DevEligibility, CT.DevImportant, (CT.reportedOn, D("2026-10-01")))
def m_devinwindow(g): dev(g, "1", CT.DevVisitWindow, CT.DevNotImportant, (CT.relatedVisit, EX.oW))
def m_devmisseddone(g): dev(g, "1", CT.DevMissedVisit, CT.DevNotImportant, (CT.relatedPlannedVisit, EX.vW))
# adverse events
def ae(g, n, term="Headache", start="2026-03-05", end="2026-03-08", sev=CT.SevMild, caus=CT.CausNotRelated, out=CT.OutRecovered,
       serious=False, crit=(), aware=None, expected=None):
    e = EX["ae" + n]
    node(g, e, CT.AdverseEvent, f"AE|T-1|1001|{n}", (CT.experiencedBy, EX.s), (CT.aeId, Literal(n)), (CT.verbatimTerm, Literal(term.lower())),
         (CT.preferredTerm, Literal(term)), (CT.startedOn, D(start)), (CT.serious, B(serious)))
    for p, v in ((CT.endedOn, end and D(end)), (CT.aeSeverity, sev), (CT.causality, caus), (CT.aeOutcome, out), (CT.awareOn, aware and D(aware)),
                 (CT.expected, None if expected is None else B(expected))):
        if v is not None:
            g.add((e, p, v))
    for c in crit:
        g.add((e, CT.seriousnessCriterion, c))
def rep(g, n, k, to, day, typ=CT.ReportInitial):
    node(g, EX[f"rep{n}{k}"], CT.SafetyReport, f"SR|T-1|{n}{k}", (CT.reportOf, EX["ae" + n]), (CT.reportRecipient, to), (CT.reportType, typ),
         (CT.submittedOn, D(day)))
SAE = dict(serious=True, crit=[CT.SerHospitalization], aware="2026-03-06")
def m_aepreconsent(g): ae(g, "1", start="2026-01-20", end="2026-01-22")
def m_aeends(g): ae(g, "1", end="2026-03-01")
def m_aenocaus(g): ae(g, "1", caus=None)
def m_aenosev(g): ae(g, "1", sev=None)
def m_aedup(g): ae(g, "1"); ae(g, "2", start="2026-03-07", end="2026-03-09")
def m_aenoend(g): ae(g, "1", end=None)
def m_aeongoingend(g): ae(g, "1", out=CT.OutNotRecovered)
def m_saenocrit(g): ae(g, "1", serious=True, aware="2026-03-06"); rep(g, "1", "a", CT.RecipientSponsor, "2026-03-06")
def m_critnotserious(g): ae(g, "1", crit=[CT.SerHospitalization])
def m_fatalnotserious(g):
    ae(g, "1", out=CT.OutFatal)
def m_fatal(g, end="2026-03-08", crit=(CT.SerDeath,), out=CT.OutFatal):
    ae(g, "1", end=end, out=out, serious=True, crit=crit, aware="2026-03-06", sev=CT.SevSevere)
    rep(g, "1", "a", CT.RecipientSponsor, "2026-03-07")
def m_fatalnocrit(g): m_fatal(g, crit=(CT.SerHospitalization,))
def m_critnotfatal(g): m_fatal(g, out=CT.OutRecovered)
def m_fatalactive(g): m_fatal(g); sub(g, EX.s, CT.subjectStatus, CT.SubjectEnrolled)
def m_visitafterdeath(g): m_fatal(g, end="2026-03-01"); sub(g, EX.ae1, CT.startedOn, D("2026-02-28"))
def m_noaware(g): ae(g, "1", **{**SAE, "aware": None}); rep(g, "1", "a", CT.RecipientSponsor, "2026-03-06")
def m_saenotreported(g): ae(g, "1", **SAE); rep(g, "1", "a", CT.RecipientEthics, "2026-03-07")
def m_saelate_dev(g):
    ae(g, "1", **SAE); rep(g, "1", "a", CT.RecipientSponsor, "2026-03-09")
    dev(g, "1", CT.DevSafetyReporting, CT.DevImportant, (CT.relatedAdverseEvent, EX.ae1))
def m_saelate(g): ae(g, "1", **SAE); rep(g, "1", "a", CT.RecipientSponsor, "2026-03-09")
def m_noexpected(g): ae(g, "1", **SAE, caus=CT.CausPossible); rep(g, "1", "a", CT.RecipientSponsor, "2026-03-07")
def m_susar15(g): m_noexpected(g); g.add((EX.ae1, CT.expected, B(False)))
def m_susar7(g):  # regulator told on day 10: inside 15 days but not the 7 days for life-threatening events
    m_susar15(g); g.add((EX.ae1, CT.seriousnessCriterion, CT.SerLifeThreatening)); rep(g, "1", "b", CT.RecipientRegulator, "2026-03-17")
# dosing: products P1 (arm A, 25 mg) and P2 (arm B, 50 mg), one kit of P1 dispensed at baseline and returned at week 2
DEC = lambda x: Literal(str(x), datatype=XSD.decimal)
def drug(g):
    for n, arm, amt in (("1", EX.armA, "25.0"), ("2", EX.armB, "50.0")):
        node(g, EX["p" + n], CT.InvestigationalProduct, f"IP|T-1|P{n}", (CT.productCode, Literal("P" + n)))
        node(g, EX["reg" + n], CT.DosingRegimen, f"REG|T-1|v1|{n}", (CT.regimenForArm, arm), (CT.regimenInVersion, EX.pv1), (CT.regimenProduct, EX["p" + n]),
             (CT.plannedDose, DEC(amt)), (CT.doseUnit, Literal("mg")), (CT.unitsPerDay, I(1)), (CT.minCompliancePercent, I(80)), (CT.maxCompliancePercent, I(120)))
def dose(g, n="1", start="2026-02-17", end="2026-03-02", prod="p1", amt="25.0", unit="mg", status=CT.DoseGiven):
    node(g, EX["dose" + n], CT.DoseAdministration, f"DOSE|T-1|1001|{n}", (CT.dosedSubject, EX.s), (CT.doseId, Literal(n)), (CT.doseStatus, status),
         (CT.doseStartOn, D(start)), (CT.productGiven, EX[prod]), (CT.doseAmount, DEC(amt)), (CT.doseUnit, Literal(unit)))
    if end: g.add((EX["dose" + n], CT.doseEndOn, D(end)))
def acct(g, kit, n, typ, day, units, who=None):
    node(g, EX[f"acct{kit}{n}"], CT.AccountabilityRecord, f"ACCT|T-1|{kit}{n}", (CT.recordOfKit, EX[kit]), (CT.accountabilityType, typ),
         (CT.recordedOn, D(day)), (CT.units, I(units)))
    if who is not None: g.add((EX[f"acct{kit}{n}"], CT.accountabilitySubject, who))
def kit(g, name="k1", prod="p1", ret=16, received="2026-02-01", back="2026-03-03"):
    node(g, EX[name], CT.DrugKit, f"KIT|T-1|{name}", (CT.kitNumber, Literal(name)), (CT.kitProduct, EX[prod]), (CT.heldAt, EX.site),
         (CT.lotNumber, Literal("L1")), (CT.expiresOn, D("2027-01-01")))
    if received: acct(g, name, "a", CT.AcctReceived, received, 30)
    acct(g, name, "b", CT.AcctDispensed, "2026-02-17", 30, EX.s)
    if ret is not None: acct(g, name, "c", CT.AcctReturned, back, ret, EX.s)
def dosed(g): drug(g); dose(g); kit(g); g.add((EX.dose1, CT.fromKit, EX.k1))
def m_noregimen(g): drug(g); g.remove((EX.reg2, None, None))
def m_doseconsent(g): drug(g); dose(g, start="2026-01-20", end="2026-01-21")
def m_dosenoarm(g): drug(g); dose(g); sub(g, EX.s, CT.subjectStatus, CT.SubjectWithdrawn); g.remove((EX.s, CT.assignedArm, None))
def m_wrongprod(g): drug(g); dose(g, prod="p2", amt="50.0")
def m_wrongprod_dev(g): m_wrongprod(g); dev(g, "1", CT.DevStudyDrug, CT.DevImportant, (CT.relatedDose, EX.dose1), (CT.resolvedOn, D("2026-03-05")))
def m_overdose(g): drug(g); dose(g, amt="75.0")
def m_lowdose(g): drug(g); dose(g, amt="12.5")
def m_doseunit(g): drug(g); dose(g, amt="0.025", unit="g")
def m_dosedates(g): drug(g); dose(g, end="2026-02-10")
def m_doseoverlap(g): drug(g); dose(g); dose(g, "2", start="2026-03-01", end="2026-03-05")
def m_missednoreason(g): drug(g); dose(g, status=CT.DoseNotGiven)
def m_dosewithdrawn(g):
    drug(g); dose(g, end="2026-03-10"); sub(g, EX.s, CT.subjectStatus, CT.SubjectWithdrawn); g.add((EX.s, CT.withdrawnOn, D("2026-03-05")))
def m_dosedeath(g): good_fatal_base(g); drug(g); dose(g, end="2026-03-10")
def good_fatal_base(g):
    sub(g, EX.s, CT.subjectStatus, CT.SubjectWithdrawn); g.add((EX.s, CT.withdrawnOn, D("2026-03-20"))); m_fatal(g)
def m_dosestopped(g):
    drug(g); dose(g); dose(g, "2", start="2026-03-10", end="2026-03-12"); ae(g, "1"); g.add((EX.ae1, CT.actionTaken, CT.ActWithdrawn))
def m_expireddose(g): dosed(g); sub(g, EX.k1, CT.expiresOn, D("2026-02-25"))
def m_expireddisp(g): drug(g); kit(g); sub(g, EX.k1, CT.expiresOn, D("2026-02-10"))
def m_quarantine(g): drug(g); kit(g); g.add((EX.k1, CT.quarantinedOn, D("2026-02-10")))
def m_twice(g):
    drug(g); kit(g)
    node(g, EX.s2, CT.StudySubject, "SUBJ|T-1|1002", (CT.studyId, Literal("T-1")), (CT.subjectKey, Literal("1002")), (CT.inStudy, EX.study),
         (CT.enrolledAt, EX.site), (CT.subjectStatus, CT.SubjectScreening))
    acct(g, "k1", "z", CT.AcctDispensed, "2026-03-05", 16, EX.s2)
def m_kitsite(g):
    drug(g); kit(g); g.add((EX.site2, RDF.type, CT.Site)); g.add((EX.site2, CT.siteId, Literal("S2"))); sub(g, EX.k1, CT.heldAt, EX.site2)
def m_notreceived(g): drug(g); kit(g, received="2026-02-20")
def m_kitprod(g): drug(g); kit(g, prod="p2")
def m_overreturn(g): drug(g); kit(g, ret=31)
def m_notreturned(g): drug(g); kit(g, ret=None)
def m_lowcompl_dev(g):
    m_lowcompl(g); dev(g, "1", CT.DevStudyDrug, CT.DevNotImportant, (CT.relatedKit, EX.k1))
def m_lowcompl(g): drug(g); kit(g, ret=20)
def m_highcompl(g): drug(g); kit(g, ret=12)
def m_dosenostart(g): dosed(g); g.remove((EX.dose1, CT.doseStartOn, None))
def m_kitnoproduct(g): dosed(g); g.remove((EX.k1, CT.kitProduct, None))
def m_acctnokit(g): dosed(g); g.remove((EX.acctk1c, CT.recordOfKit, None)); g.add((EX.acctk1d, RDF.type, CT.AccountabilityRecord))
def m_regnoarm(g): drug(g); g.remove((EX.study, CT.hasArm, EX.armB)); g.remove((EX.reg2, CT.regimenForArm, None))
# structural shape failures
def m_aenosubject(g): ae(g, "1"); g.remove((EX.ae1, CT.experiencedBy, None))
def m_aenoserious(g): ae(g, "1"); g.remove((EX.ae1, CT.serious, None))
def m_repnodate(g): m_saelate_dev(g); g.remove((EX.rep1a, CT.submittedOn, None))
def m_nosite(g): g.remove((EX.s, CT.enrolledAt, None))
def m_nolatest(g): g.remove((EX.tW, CT.latestOffsetDays, None))
def m_noversion(g): g.remove((EX.c, CT.consentedVersion, None))

BAD = {
    "timing-window-excludes-target": (m_window, "is outside its own window"),
    "timing-crosses-versions": (m_cross, "belongs to a different protocol version"),
    "visit-without-timing": (m_notiming, "has no timing constraint"),
    "no-anchor-visit": (m_noanchor, "no anchor visit to define day 0"),
    "activity-not-scheduled": (m_actorphan, "not scheduled at any visit"),
    "form-without-items": (m_emptyform, "nothing can be collected"),
    "data-before-consent": (m_preconsent_reported, "before any signed informed consent"),
    "consent-outdated": (m_outdated, "hasn't consented to it"),
    "randomized-without-arm": (m_noarm, "has no assigned arm"),
    "screen-failure-with-treatment-visit": (m_screenfail, "screen failure but has a visit in the treatment epoch"),
    "visit-out-of-window": (m_oow_reported, "the window is 12..16"),
    "out-of-window-not-reported": (m_oow, "no visit-window deviation was recorded"),
    "missed-visit-not-reported": (m_missed, "window closed"),
    "visit-wrong-arm": (m_wrongarm, "only for other arms"),
    "visit-after-withdrawal": (m_withdrawn, "after the subject withdrew"),
    "duplicate-visit-occurrence": (m_duplicate, "recorded more than once"),
    "missing-expected-form": (m_noform, "missing expected form F.VS"),
    "mandatory-item-missing": (m_nomandatory, "Mandatory item I.SYSBP has no value"),
    "value-not-in-codelist": (m_codelist, "'MAYBE' is not an allowed code"),
    "value-out-of-range": (m_range, "outside the plausible range"),
    "change-without-reason": (m_noreason, "no reason for change"),
    "query-open-too-long": (m_oldquery, "Query has been open for"),
    "pre-consent-visit-not-reported": (m_preconsent_unreported, "no consent deviation was recorded"),
    "deviation-not-classified": (m_unclassified, "not been classified"),
    "deviation-reported-before-it-happened": (m_devdates, "before it happened"),
    "important-deviation-open": (m_devopen, "Important deviation has been unresolved"),
    "window-deviation-but-in-window": (m_devinwindow, "inside its window 12..16"),
    "missed-deviation-but-visit-done": (m_devmisseddone, "this missed-visit deviation looks wrong"),
    "ae-before-consent": (m_aepreconsent, "before any signed consent; it may be medical history"),
    "ae-ends-before-start": (m_aeends, "before it started"),
    "ae-not-assessed-causality": (m_aenocaus, "has no causality assessment"),
    "ae-not-assessed-severity": (m_aenosev, "has no severity or grade"),
    "duplicate-ae": (m_aedup, "with overlapping dates"),
    "ae-outcome-resolved-no-end": (m_aenoend, "Outcome RECOVERED does not agree"),
    "ae-outcome-ongoing-with-end": (m_aeongoingend, "Outcome NOT_RECOVERED does not agree"),
    "sae-without-criteria": (m_saenocrit, "no seriousness criterion is recorded"),
    "seriousness-mismatch-criterion": (m_critnotserious, "not marked serious"),
    "seriousness-mismatch-fatal": (m_fatalnotserious, "not marked serious"),
    "fatal-outcome-mismatch-no-criterion": (m_fatalnocrit, "'results in death' criterion disagree"),
    "fatal-outcome-mismatch-no-outcome": (m_critnotfatal, "'results in death' criterion disagree"),
    "fatal-ae-subject-active": (m_fatalactive, "still in screening or enrolled"),
    "visit-after-death": (m_visitafterdeath, "after the subject's fatal event"),
    "sae-aware-date-missing": (m_noaware, "no date the site became aware"),
    "sae-not-reported": (m_saenotreported, "no report to the sponsor exists"),
    "sae-reported-late": (m_saelate_dev, "the sponsor was first told on 2026-03-09, 3 days later"),
    "sae-late-no-deviation": (m_saelate, "no safety-reporting deviation is linked"),
    "related-sae-no-expectedness": (m_noexpected, "expected or unexpected"),
    "susar-not-reported-15-day": (m_susar15, "within 15 days"),
    "susar-not-reported-7-day": (m_susar7, "within 7 days"),
    "arm-without-regimen": (m_noregimen, "Arm has no dosing regimen"),
    "dose-before-consent": (m_doseconsent, "Dose given on 2026-01-20, before any signed consent"),
    "dose-without-arm": (m_dosenoarm, "who has no assigned arm"),
    "dose-wrong-product": (m_wrongprod_dev, "is not in the regimen of the subject's arm."),
    "dose-error-no-deviation": (m_wrongprod, "no study-drug deviation is linked to the dose"),
    "dose-above-planned": (m_overdose, "is higher than the planned"),
    "dose-reduction-unexplained": (m_lowdose, "is lower than the planned"),
    "dose-unit-differs": (m_doseunit, "is recorded in g but the regimen uses mg"),
    "dose-dates-reversed": (m_dosedates, "before it started on 2026-02-17"),
    "dose-periods-overlap": (m_doseoverlap, "overlaps another period"),
    "missed-dose-no-reason": (m_missednoreason, "was not given and no reason"),
    "dose-after-withdrawal": (m_dosewithdrawn, "after the subject withdrew on 2026-03-05"),
    "dose-after-death": (m_dosedeath, "fatal event ended on 2026-03-08"),
    "dose-after-drug-withdrawn": (m_dosestopped, "with study drug withdrawn"),
    "expired-kit-dosed": (m_expireddose, "it expired on 2026-02-25"),
    "expired-kit-dispensed": (m_expireddisp, "but expired on 2026-02-10"),
    "quarantined-kit-dispensed": (m_quarantine, "while in quarantine since 2026-02-10"),
    "kit-dispensed-twice": (m_twice, "to more than one subject"),
    "kit-dispensed-wrong-site": (m_kitsite, "but was dispensed to a subject enrolled at"),
    "kit-dispensed-not-received": (m_notreceived, "with no receipt at the site"),
    "kit-wrong-product": (m_kitprod, "whose arm does not get its product"),
    "kit-over-returned": (m_overreturn, "returned 31 units of a kit that had 30"),
    "kit-not-returned": (m_notreturned, "never returned or recorded as lost"),
    "compliance-out-of-range": (m_lowcompl_dev, "outside 80% to 120%"),
    "compliance-out-of-range-high": (m_highcompl, "the number used is outside 80% to 120%"),
    "compliance-no-deviation": (m_lowcompl, "no study-drug deviation is linked to the kit"),
    "shape-dose-without-start": (m_dosenostart, "A dose needs one start date"),
    "shape-kit-without-product": (m_kitnoproduct, "contains exactly one product"),
    "shape-accountability-without-kit": (m_acctnokit, "about exactly one kit"),
    "shape-regimen-without-arm": (m_regnoarm, "for exactly one arm"),
    "shape-ae-without-subject": (m_aenosubject, "belongs to exactly one subject"),
    "shape-ae-without-seriousness": (m_aenoserious, "must be marked serious or not serious"),
    "shape-safety-report-without-date": (m_repnodate, "needs one submission date"),
    "shape-subject-without-site": (m_nosite, "enrolled at exactly one site"),
    "shape-timing-without-window": (m_nolatest, "integer latest offset"),
    "shape-consent-without-version": (m_noversion, "covers exactly one protocol version"),
}


def good_reconsent(g):
    add_pv2(g, "2026-02-25")
    node(g, EX.c2, CT.InformedConsent, "IC|T-1|1001|v2", (CT.consentOf, EX.s), (CT.signedOn, D("2026-02-26")), (CT.consentedVersion, EX.pv2))
def good_repeating(g):
    node(g, EX.vU, CT.PlannedVisit, "VIS|T-1|v1|SE.UNS", (CT.oid, Literal("SE.UNS")), (CT.visitType, CT.VisitUnscheduled),
         (CT.repeating, B(True)), (CT.inProtocolVersion, EX.pv1))
    for k in ("1", "2"):
        node(g, EX["oU" + k], CT.VisitOccurrence, f"VO|T-1|1001|SE.UNS|{k}", (CT.forSubject, EX.s), (CT.occurrenceOf, EX.vU),
             (CT.visitStatus, CT.VisitCompleted), (CT.visitDate, D(f"2026-03-1{k}")), (CT.repeatKey, Literal(k)))
def good_missed_reported(g):
    m_missed(g)
    node(g, EX.dev, CT.ProtocolDeviation, "DEV|1", (CT.deviationOf, EX.s), (CT.deviationCategory, CT.DevMissedVisit), (CT.relatedPlannedVisit, EX.vW),
         (CT.deviationClass, CT.DevNotImportant))


def good_sae(g):
    """A related, unexpected, life-threatening event reported to the sponsor next day and the regulator within 7 days, with a follow-up,
    plus a serious event with a resolved important deviation linked to it."""
    ae(g, "1", serious=True, crit=[CT.SerLifeThreatening, CT.SerHospitalization], caus=CT.CausProbable, expected=False, aware="2026-03-06")
    rep(g, "1", "a", CT.RecipientSponsor, "2026-03-07")
    rep(g, "1", "b", CT.RecipientRegulator, "2026-03-14")
    rep(g, "1", "c", CT.RecipientSponsor, "2026-04-20", CT.ReportFollowUp)
    ae(g, "2", term="Syncope", serious=True, crit=[CT.SerHospitalization], caus=CT.CausUnlikely, aware="2026-03-06")
    rep(g, "2", "a", CT.RecipientSponsor, "2026-03-07")
    dev(g, "1", CT.DevSafetyReporting, CT.DevImportant, (CT.relatedAdverseEvent, EX.ae2), (CT.occurredOn, D("2026-03-07")),
        (CT.reportedOn, D("2026-03-12")), (CT.resolvedOn, D("2026-04-01")), (CT.correctiveAction, Literal("Site retrained on 24-hour reporting")))
def good_ae(g):
    """Two separate episodes of the same event, one ongoing event, one graded event with no severity."""
    ae(g, "1"); ae(g, "2", start="2026-04-01", end="2026-04-02")
    ae(g, "3", term="Rash", end=None, out=CT.OutNotRecovered)
    ae(g, "4", term="Nausea", sev=None)
    g.add((EX.ae4, CT.toxicityGrade, I(1)))
def good_fatal(g):
    sub(g, EX.s, CT.subjectStatus, CT.SubjectWithdrawn); g.add((EX.s, CT.withdrawnOn, D("2026-03-20")))
    m_fatal(g)

def good_dosing(g):
    """On plan; a reduced dose explained by an event; a missed dose with a reason; a quarantined kit released before use; a lost kit."""
    dosed(g); g.add((EX.k1, CT.quarantinedOn, D("2026-02-05"))); g.add((EX.k1, CT.releasedOn, D("2026-02-10")))
    ae(g, "1"); g.add((EX.ae1, CT.actionTaken, CT.ActReduced)); dose(g, "2", start="2026-03-09", end="2026-03-12", amt="12.5")
    dose(g, "3", start="2026-03-13", end="2026-03-13", status=CT.DoseNotGiven); g.add((EX.dose3, CT.doseReason, Literal("Subject forgot")))
    kit(g, "k2", ret=None); acct(g, "k2", "l", CT.AcctLost, "2026-03-03", 10, EX.s)
def good_amended_dose(g):
    """The amendment raises arm A's dose; each dose matches the version in force on its start date."""
    good_reconsent(g); drug(g); dose(g, end="2026-02-24")
    for n in ("1", "2"):
        node(g, EX["reg2" + n], CT.DosingRegimen, f"REG|T-1|v2|{n}", (CT.regimenForArm, EX.armA if n == "1" else EX.armB), (CT.regimenInVersion, EX.pv2),
             (CT.regimenProduct, EX["p" + n]), (CT.plannedDose, DEC("40.0")), (CT.doseUnit, Literal("mg")))
    dose(g, "2", start="2026-02-26", end="2026-03-02", amt="40.0")

GOOD = {"valid-study": lambda g: None, "valid-reconsent-after-amendment": good_reconsent,
        "valid-repeating-unscheduled-visit": good_repeating, "valid-missed-visit-with-deviation": good_missed_reported,
        "valid-adverse-events": good_ae, "valid-serious-event-reporting": good_sae, "valid-fatal-event": good_fatal,
        "valid-dosing": good_dosing, "valid-dose-change-by-amendment": good_amended_dose}

HEADER = "@prefix ct: <https://w3id.org/open-ct/ontology#> .\n@prefix ex: <https://example.org/ct-test/> .\n"
for d in ("bad", "good"):
    for f in (HERE / d).glob("*.ttl"):
        f.unlink()
for name, (fn, expect) in BAD.items():
    g = base(); fn(g); g.bind("ct", CT); g.bind("ex", EX)
    (HERE / "bad" / f"{name}.ttl").write_text(f"# expect: {expect}\n" + g.serialize(format="turtle"))
for name, fn in GOOD.items():
    g = base(); fn(g); g.bind("ct", CT); g.bind("ex", EX)
    (HERE / "good" / f"{name}.ttl").write_text(f"# valid: should produce no findings\n" + g.serialize(format="turtle"))
print(f"{len(BAD)} bad, {len(GOOD)} good fixtures written")
