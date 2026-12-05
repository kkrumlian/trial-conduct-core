"""Load CDISC ODM XML (1.3.x and 2.0) into Trial Conduct: study metadata and clinical data.

Checked against the official CDISC schemas (validation/check_odm_schema.py validates the synthetic files with the
XSDs bundled in the odmlib package). Both namespaces are handled by matching local element names.

Metadata
  Study (1.3: GlobalVariables/ProtocolName; 2.0: @ProtocolName)         -> ct:Study
  MetaDataVersion                                                        -> ct:ProtocolVersion
  StudyEventDef (+ 1.3 FormRef / 2.0 ItemGroupRef to a Form group)       -> ct:PlannedVisit (+ expectsForm)
  1.3 FormDef / 2.0 ItemGroupDef Type="Form"                             -> ct:FormDefinition
  ItemGroupDef (+ ItemRef Mandatory)                                     -> ct:ItemGroupDefinition + ct:ItemRef
  ItemDef (DataType, Question, CodeListRef, RangeCheck, 1.3 MeasurementUnitRef) -> ct:ItemDefinition
  CodeList / CodeListItem / EnumeratedItem; MeasurementUnit              -> ct:CodeList / ct:CodeListItem; ct:MeasurementUnit
  2.0 Protocol/StudyStructure/Arm, Epoch                                 -> ct:Arm, ct:Epoch
  2.0 Protocol/StudyTimings/StudyTiming/RelativeTimingConstraint         -> ct:TimingConstraint (offsets in days)
  2.0 StudyEventGroupDef @ArmOID @EpochOID                               -> forArm / inEpoch on its visits
  AdminData Location (site) + MetaDataVersionRef @EffectiveDate          -> ct:Site; earliest date -> effectiveFrom
  AdminData User (Investigator)                                          -> ct:Investigator
Clinical data
  SubjectData + SiteRef                                                  -> ct:StudySubject, enrolledAt
  StudyEventData                                                         -> ct:VisitOccurrence (protocol version = ClinicalData/@MetaDataVersionOID)
  1.3 FormData / 2.0 top-level ItemGroupData (the form)                  -> ct:FormInstance
  ItemGroupData (nested in 2.0) / ItemData (1.3 @Value, 2.0 Value element) -> ct:ItemValue
  AuditRecord (+ ItemData @TransactionType)                              -> ct:AuditRecord
  2.0 Query on ItemData (@OID, @State, Value, AuditRecord)               -> ct:DataQuery
The visit date comes from a designated item (default I.VISDAT); a visit whose I.VISDONE item is 'N' is 'not done'.
Not mapped yet: Signature, Annotation, ReferenceData, Association, queries on subjects/visits/item groups, 2.0
measurement units (no longer referenced from ItemDef), absolute/transition/duration timing constraints, workflows.
Usage as a script: python loaders/odm.py file.xml [...] [--ttl out.ttl]
"""
import os, re, sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date

TYPE_MAP = {"Scheduled": "VisitScheduled", "Unscheduled": "VisitUnscheduled", "Common": "VisitCommon"}
DT_MAP = {"text": "TypeText", "string": "TypeText", "integer": "TypeInteger", "float": "TypeFloat", "double": "TypeFloat",
          "decimal": "TypeFloat", "date": "TypeDate", "datetime": "TypeDateTime", "partialDate": "TypeDate",
          "incompleteDate": "TypeDate", "boolean": "TypeBoolean"}
TX_MAP = {"Insert": "TxInsert", "Update": "TxUpdate", "Remove": "TxRemove", "Upsert": "TxUpsert", "Context": "TxContext"}
QSTATE = {"Candidate": "QueryOpen", "Open": "QueryOpen", "Answered": "QueryAnswered", "Closed": "QueryClosed",
          "Resolved": "QueryClosed", "Cancelled": "QueryClosed"}


def ln(el):
    return el.tag.split("}")[-1]


def kids(el, name):
    return [c for c in el if ln(c) == name] if el is not None else []


def kid(el, name):
    return next((c for c in el if ln(c) == name), None) if el is not None else None


def text_of(el):
    """Text of an element, looking inside TranslatedText children (Question, Decode, Symbol)."""
    if el is None:
        return None
    tt = kid(el, "TranslatedText")
    return ((tt.text if tt is not None else el.text) or "").strip() or None


def iso_days(s):
    """ISO 8601 duration ('P14D', 'P2W', '-P3D') -> integer days."""
    if not s:
        return None
    m = re.fullmatch(r"(-?)P(?:(\d+)W)?(?:(\d+)D)?(?:T.*)?", s.strip())
    if not m:
        return None
    n = int(m.group(2) or 0) * 7 + int(m.group(3) or 0)
    return -n if m.group(1) else n


def ts(s):
    return datetime.fromisoformat(s.strip().replace("Z", "+00:00")) if s and s.strip() else None


class OdmLoader:
    def __init__(self, b=None, visit_date_item="I.VISDAT", visit_done_item="I.VISDONE", study_id=None):
        self.b = b or Builder()
        self.vdi, self.vdone, self.forced_study = visit_date_item, visit_done_item, study_id
        self.study_ids = {}          # Study OID -> study ID (protocol name)
        self.form_groups = set()     # (study, version, OID) of ODM 2.0 ItemGroupDefs with Type="Form"
        self.audit_n = 0
        self.stats = {"subjects": 0, "visits": 0, "forms": 0, "values": 0, "audits": 0, "queries": 0}

    def load(self, path):
        root = ET.parse(path).getroot()
        src = os.path.basename(path)
        for study in kids(root, "Study"):
            self.study(study, src)
        for admin in kids(root, "AdminData"):
            self.admin(admin, admin.get("StudyOID"), src)
        for cd in kids(root, "ClinicalData"):
            self.clinical(cd, src)
        return self

    def sid(self, study_oid):
        return self.forced_study or self.study_ids.get(study_oid, study_oid)

    # ----------------------------------------------------------- metadata
    def study(self, st, src):
        gv = kid(st, "GlobalVariables")
        name = st.get("ProtocolName") or (kid(gv, "ProtocolName").text if kid(gv, "ProtocolName") is not None else None)
        desc = kid(gv, "StudyDescription")
        sid = self.forced_study or (name or st.get("OID")).strip()
        self.study_ids[st.get("OID")] = sid
        b = self.b
        s = b.node("Study", f"STUDY|{sid}", source=f"{src}#Study/{st.get('OID')}", studyId=sid,
                   title=desc.text.strip() if desc is not None and desc.text else None)
        for mdv in kids(st, "MetaDataVersion"):
            ver = mdv.get("OID")
            pv = b.node("ProtocolVersion", f"PV|{sid}|{ver}", source=f"{src}#MetaDataVersion/{ver}", versionId=ver, name=mdv.get("Name"))
            b.link(s, "hasProtocolVersion", pv)
            units = {}
            for mu in (e for e in st.iter() if ln(e) == "MeasurementUnit"):
                units[mu.get("OID")] = b.node("MeasurementUnit", f"MU|{sid}|{ver}|{mu.get('OID')}", oid=mu.get("OID"),
                                              name=mu.get("Name"), symbol=text_of(kid(mu, "Symbol")))
            igdefs = {ig.get("OID"): ig for ig in kids(mdv, "ItemGroupDef")}
            forms = {oid for oid, ig in igdefs.items() if ig.get("Type") == "Form"}
            self.form_groups |= {(sid, ver, f) for f in forms}
            proto = kid(mdv, "Protocol")
            order = {r.get("StudyEventOID"): int(r.get("OrderNumber")) for r in (kids(proto, "StudyEventRef") if proto is not None else [])
                     if r.get("OrderNumber")}
            for g in kids(mdv, "StudyEventGroupDef"):
                order.update({r.get("StudyEventOID"): int(r.get("OrderNumber")) for r in kids(g, "StudyEventRef") if r.get("OrderNumber")})
            if proto is not None:
                self.design_v2(proto, sid, ver, s, src)
            for se in kids(mdv, "StudyEventDef"):
                oid = se.get("OID")
                vi = iri(f"VIS|{sid}|{ver}|{oid}")
                known_type = b.g.value(vi, CT.visitType)  # a FHIR schedule loaded first is more specific (ET/RT)
                v = b.node("PlannedVisit", f"VIS|{sid}|{ver}|{oid}", source=f"{src}#StudyEventDef/{oid}", oid=oid,
                           name=se.get("Name"), repeating=se.get("Repeating") == "Yes", orderNumber=order.get(oid),
                           visitType=None if known_type is not None else CT[TYPE_MAP.get(se.get("Type"), "VisitScheduled")])
                b.link(v, "inProtocolVersion", pv)
                for fr in kids(se, "FormRef"):                                   # ODM 1.3
                    b.link(v, "expectsForm", iri(f"FORM|{sid}|{ver}|{fr.get('FormOID')}"))
                for gr in kids(se, "ItemGroupRef"):                              # ODM 2.0: forms are item groups
                    if gr.get("ItemGroupOID") in forms or not forms:
                        b.link(v, "expectsForm", iri(f"FORM|{sid}|{ver}|{gr.get('ItemGroupOID')}"))
            for g in kids(mdv, "StudyEventGroupDef"):                             # ODM 2.0 arm / epoch per visit group
                for r in kids(g, "StudyEventRef"):
                    v = iri(f"VIS|{sid}|{ver}|{r.get('StudyEventOID')}")
                    if g.get("EpochOID"):
                        b.link(v, "inEpoch", iri(f"EP|{sid}|{g.get('EpochOID')}"))
                    if g.get("ArmOID"):
                        b.link(v, "forArm", iri(f"ARM|{sid}|{g.get('ArmOID')}"))
            for fd in kids(mdv, "FormDef"):                                       # ODM 1.3
                f = b.node("FormDefinition", f"FORM|{sid}|{ver}|{fd.get('OID')}", source=f"{src}#FormDef/{fd.get('OID')}",
                           oid=fd.get("OID"), name=fd.get("Name"))
                b.link(f, "inProtocolVersion", pv)
                for r in kids(fd, "ItemGroupRef"):
                    b.link(f, "hasItemGroup", iri(f"IG|{sid}|{ver}|{r.get('ItemGroupOID')}"))
            for oid, ig in igdefs.items():
                rep = ig.get("Repeating")
                if oid in forms:                                                  # ODM 2.0 form
                    f = b.node("FormDefinition", f"FORM|{sid}|{ver}|{oid}", source=f"{src}#ItemGroupDef/{oid}", oid=oid, name=ig.get("Name"))
                    b.link(f, "inProtocolVersion", pv)
                    for gid in self._descendant_groups(oid, igdefs):
                        b.link(f, "hasItemGroup", iri(f"IG|{sid}|{ver}|{gid}"))
                    if not kids(ig, "ItemRef"):
                        continue  # a form holding only nested groups is not an item group itself
                g = b.node("ItemGroupDefinition", f"IG|{sid}|{ver}|{oid}", oid=oid, name=ig.get("Name"),
                           repeating=rep not in (None, "No"))
                for r in kids(ig, "ItemRef"):
                    ir = b.node("ItemRef", f"IR|{sid}|{ver}|{oid}|{r.get('ItemOID')}",
                                mandatory=r.get("Mandatory") == "Yes", orderNumber=int(r.get("OrderNumber")) if r.get("OrderNumber") else None)
                    b.link(ir, "refersTo", iri(f"ITEM|{sid}|{ver}|{r.get('ItemOID')}"))
                    b.link(g, "hasItemRef", ir)
            for idf in kids(mdv, "ItemDef"):
                lo = hi = None
                for rc in kids(idf, "RangeCheck"):
                    cv = kid(rc, "CheckValue")
                    try:
                        val = float(cv.text)
                    except (TypeError, ValueError, AttributeError):
                        continue
                    if rc.get("Comparator") in ("GE", "GT"): lo = val
                    if rc.get("Comparator") in ("LE", "LT"): hi = val
                i = b.node("ItemDefinition", f"ITEM|{sid}|{ver}|{idf.get('OID')}", source=f"{src}#ItemDef/{idf.get('OID')}",
                           oid=idf.get("OID"), name=idf.get("Name"), question=text_of(kid(idf, "Question")),
                           dataType=CT[DT_MAP.get(idf.get("DataType"), "TypeText")], rangeLow=lo, rangeHigh=hi)
                clr, mur = kid(idf, "CodeListRef"), kid(idf, "MeasurementUnitRef")
                if clr is not None:
                    b.link(i, "usesCodeList", iri(f"CL|{sid}|{ver}|{clr.get('CodeListOID')}"))
                if mur is not None and mur.get("MeasurementUnitOID") in units:
                    b.link(i, "unit", units[mur.get("MeasurementUnitOID")])
            for cl in kids(mdv, "CodeList"):
                c = b.node("CodeList", f"CL|{sid}|{ver}|{cl.get('OID')}", oid=cl.get("OID"), name=cl.get("Name"))
                for it in kids(cl, "CodeListItem") + kids(cl, "EnumeratedItem"):
                    ci = b.node("CodeListItem", f"CLI|{sid}|{ver}|{cl.get('OID')}|{it.get('CodedValue')}",
                                codedValue=it.get("CodedValue"), decode=text_of(kid(it, "Decode")))
                    b.link(c, "hasCodeListItem", ci)

    @staticmethod
    def _descendant_groups(oid, igdefs, seen=None):
        """Item groups nested under an ODM 2.0 form (sections, repeating tables), plus the form itself if it holds items."""
        seen = seen or set()
        ig, out = igdefs.get(oid), []
        if ig is None or oid in seen:
            return out
        seen.add(oid)
        if kids(ig, "ItemRef"):
            out.append(oid)
        for r in kids(ig, "ItemGroupRef"):
            out += OdmLoader._descendant_groups(r.get("ItemGroupOID"), igdefs, seen)
        return out

    def design_v2(self, proto, sid, ver, s, src):
        """ODM 2.0 study structure and visit timing."""
        b = self.b
        ss = kid(proto, "StudyStructure")
        for arm in kids(ss, "Arm"):
            b.link(s, "hasArm", b.node("Arm", f"ARM|{sid}|{arm.get('OID')}", oid=arm.get("OID"), name=arm.get("Name")))
        for ep in kids(ss, "Epoch"):
            b.link(s, "hasEpoch", b.node("Epoch", f"EP|{sid}|{ep.get('OID')}", oid=ep.get("OID"), name=ep.get("Name")))
        timings = [t for ts_ in kids(proto, "StudyTimings") for t in kids(ts_, "StudyTiming")] + kids(proto, "StudyTiming")
        for timing in timings:
            for rtc in kids(timing, "RelativeTimingConstraint"):
                succ, pred = rtc.get("SuccessorOID"), rtc.get("PredecessorOID")
                tgt = iso_days(rtc.get("TimepointRelativeTarget"))
                if tgt is None or not succ or not pred:
                    continue
                pre, post = iso_days(rtc.get("TimepointPreWindow")) or 0, iso_days(rtc.get("TimepointPostWindow")) or 0
                t = b.node("TimingConstraint", f"TC|{sid}|{ver}|{succ}", source=f"{src}#RelativeTimingConstraint/{rtc.get('OID')}",
                           targetOffsetDays=tgt, earliestOffsetDays=tgt - pre, latestOffsetDays=tgt + post)
                b.link(t, "constrains", iri(f"VIS|{sid}|{ver}|{succ}"))
                b.link(t, "relativeTo", iri(f"VIS|{sid}|{ver}|{pred}"))

    def admin(self, admin, study_oid, src):
        b = self.b
        sid = self.sid(study_oid)
        for loc in kids(admin, "Location"):
            if loc.get("LocationType", "Site") != "Site":
                continue
            site = b.node("Site", f"SITE|{loc.get('OID')}", source=f"{src}#Location/{loc.get('OID')}", siteId=loc.get("OID"), name=loc.get("Name"))
            b.link(site, "participatesIn", iri(f"STUDY|{sid}"))
            for ref in kids(loc, "MetaDataVersionRef"):  # earliest site effective date = the version's effective date
                d = parse_date(ref.get("EffectiveDate"))
                pv = iri(f"PV|{self.sid(ref.get('StudyOID'))}|{ref.get('MetaDataVersionOID')}")
                cur = b.g.value(pv, CT.effectiveFrom)
                if d and (cur is None or d < cur.toPython()):
                    b.node("ProtocolVersion", f"PV|{self.sid(ref.get('StudyOID'))}|{ref.get('MetaDataVersionOID')}",
                           versionId=ref.get("MetaDataVersionOID"), effectiveFrom=d)
        for u in kids(admin, "User"):
            if u.get("UserType") == "Investigator":
                full = text_of(kid(u, "FullName")) or " ".join(x.text for x in (kid(u, "FirstName"), kid(u, "LastName"), kid(u, "GivenName"), kid(u, "FamilyName"))
                                                         if x is not None and x.text)
                b.node("Investigator", f"INV|{u.get('OID')}", investigatorId=u.get("OID"), name=full or None)

    # ----------------------------------------------------------- clinical data
    def clinical(self, cd, src):
        b = self.b
        sid, ver = self.sid(cd.get("StudyOID")), cd.get("MetaDataVersionOID")
        for sd in kids(cd, "SubjectData"):
            key = sd.get("SubjectKey")
            site_ref = kid(sd, "SiteRef") or kid(sd, "LocationRef")
            subj = b.node("StudySubject", f"SUBJ|{sid}|{key}", source=f"{src}#SubjectData/{key}", studyId=sid, subjectKey=key)
            b.link(subj, "inStudy", iri(f"STUDY|{sid}"))
            if site_ref is not None:
                b.link(subj, "enrolledAt", iri(f"SITE|{site_ref.get('LocationOID')}"))
            self.stats["subjects"] += 1
            for se in kids(sd, "StudyEventData"):
                self.visit(se, subj, sid, ver, key, src)

    @staticmethod
    def forms_of(se):
        """Yield (form OID, form repeat key, [(item group OID, group repeat key, ItemData)]) for both ODM shapes."""
        for fd in kids(se, "FormData"):                                    # ODM 1.3: StudyEventData/FormData/ItemGroupData/ItemData
            yield fd.get("FormOID"), fd.get("FormRepeatKey") or "1", [
                (igd.get("ItemGroupOID"), igd.get("ItemGroupRepeatKey") or "1", idt) for igd in kids(fd, "ItemGroupData") for idt in kids(igd, "ItemData")]
        for top in kids(se, "ItemGroupData"):                              # ODM 2.0: the top-level item group is the form

            def walk(g):
                for c in g:
                    if ln(c) == "ItemData":
                        yield g.get("ItemGroupOID"), g.get("ItemGroupRepeatKey") or "1", c
                    elif ln(c) == "ItemGroupData":
                        yield from walk(c)
            yield top.get("ItemGroupOID"), top.get("ItemGroupRepeatKey") or "1", list(walk(top))

    def visit(self, se, subj, sid, ver, key, src):
        b = self.b
        oid, rk = se.get("StudyEventOID"), se.get("StudyEventRepeatKey") or "1"
        forms = list(self.forms_of(se))
        values = {idt.get("ItemOID"): self.value_of(idt) for _f, _r, items in forms for _g, _gr, idt in items}
        vdate = parse_date(values.get(self.vdi))
        done = values.get(self.vdone, "Y") != "N"
        o = b.node("VisitOccurrence", f"VO|{sid}|{key}|{oid}|{rk}", source=f"{src}#SubjectData/{key}/StudyEventData/{oid}/{rk}", repeatKey=rk,
                   visitDate=vdate, visitStatus=CT.VisitCompleted if done else CT.VisitNotDone)
        b.link(o, "forSubject", subj)
        b.link(o, "occurrenceOf", iri(f"VIS|{sid}|{ver}|{oid}"))  # amendment data arrives in a ClinicalData block for that version
        self.stats["visits"] += 1
        for form_oid, frk, items in forms:
            fi = b.node("FormInstance", f"FI|{sid}|{key}|{oid}|{rk}|{form_oid}|{frk}", source=f"{src}#.../{form_oid}")
            b.link(fi, "instanceOf", iri(f"FORM|{sid}|{ver}|{form_oid}"))
            b.link(fi, "collectedAt", o)
            self.stats["forms"] += 1
            for ig_oid, igrk, idt in items:
                ioid = idt.get("ItemOID")
                ivkey = f"IV|{sid}|{key}|{oid}|{rk}|{form_oid}|{ig_oid}|{igrk}|{ioid}"
                tx = idt.get("TransactionType")
                iv = b.node("ItemValue", ivkey, value=None if tx == "Remove" else self.value_of(idt))
                if tx == "Remove":
                    b.g.remove((iv, CT.value, None))
                b.link(iv, "valueFor", iri(f"ITEM|{sid}|{ver}|{ioid}"))
                b.link(fi, "hasItemValue", iv)
                self.stats["values"] += 1
                ar = kid(idt, "AuditRecord")
                if ar is not None:
                    self.audit_n += 1
                    user, when, why = kid(ar, "UserRef"), kid(ar, "DateTimeStamp"), kid(ar, "ReasonForChange")
                    a = b.node("AuditRecord", f"AU|{ivkey}|{self.audit_n}", transactionType=CT[TX_MAP.get(tx or "Insert", "TxInsert")],
                               changedBy=user.get("UserOID") if user is not None else None,
                               changedAt=ts(when.text) if when is not None else None,
                               reasonForChange=(why.text or "").strip() if why is not None else None)
                    b.link(iv, "hasAudit", a)
                    self.stats["audits"] += 1
                for qe in kids(idt, "Query"):                                 # ODM 2.0 native queries
                    opened = [ts(kid(x, "DateTimeStamp").text) for x in kids(qe, "AuditRecord") if kid(x, "DateTimeStamp") is not None]
                    last = ts(qe.get("LastUpdateDatetime"))
                    status = QSTATE.get(qe.get("State"), "QueryOpen")
                    q = b.node("DataQuery", f"Q|{sid}|{qe.get('OID')}", source=f"{src}#Query/{qe.get('OID')}", queryStatus=CT[status],
                               openedOn=(min(opened) if opened else last).date() if (opened or last) else None,
                               closedOn=last.date() if status == "QueryClosed" and last else None, text=text_of(kid(qe, "Value")))
                    b.link(q, "raisedOn", iv)
                    self.stats["queries"] += 1

    @staticmethod
    def value_of(idt):
        if idt.get("Value") is not None:
            return idt.get("Value")
        vals = [(v.text or "").strip() for v in kids(idt, "Value")]
        return vals[0] if vals else None


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--ttl")
    a = ap.parse_args()
    L = OdmLoader()
    for f in a.files:
        L.load(f)
    print(f"{len(L.b.g)} triples; {L.stats}")
    if a.ttl:
        L.b.g.serialize(a.ttl, format="turtle")
