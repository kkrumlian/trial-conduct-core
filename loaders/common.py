"""Shared helpers for the Trial Conduct loaders: every loader writes ontology triples into one rdflib Graph.

Instance IRIs are derived from each record's key, so loading the same record twice (or from two sources, e.g. a
visit from the FHIR schedule and from ODM metadata) produces the same node.

Key conventions (ct:key), all scoped by study and, for design records, protocol version:
  PV|study|version            VIS|study|version|visitOID     TC|study|version|visitOID
  ACT|study|version|actOID    SA|study|version|visitOID|actOID
  FORM|study|version|formOID  IG|study|version|igOID   IR|study|version|igOID|itemOID   ITEM|study|version|itemOID
  CL|study|version|clOID      CLI|study|version|clOID|code   MU|study|version|muOID
  ARM|study|armOID   EP|study|epochOID   IC|study|subject|version   VO|study|subject|visitOID|repeat
  FI|...VO...|formOID|repeat   IV|...FI...|igOID|igRepeat|itemOID   AU|...IV...|n   DEV|study|id   Q|study|id
  AE|study|subject|aeId   SR|study|reportId
  IP|study|code   REG|study|version|arm|product   DOSE|study|subject|doseId   KIT|study|kitNumber   ACCT|study|recordId
"""
import hashlib, re
from datetime import date, datetime
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, XSD

CT = Namespace("https://w3id.org/open-ct/ontology#")
DATA = "https://w3id.org/open-ct/data/"


def iri(key):
    return URIRef(DATA + re.sub(r"[^A-Za-z0-9._~|-]", "_", key).replace("|", "/"))


def lit(v):
    if isinstance(v, bool):
        return Literal(v, datatype=XSD.boolean)
    if isinstance(v, int):
        return Literal(v, datatype=XSD.integer)
    if isinstance(v, float):
        return Literal(str(v), datatype=XSD.decimal)
    if isinstance(v, datetime):
        return Literal(v.isoformat(), datatype=XSD.dateTime)
    if isinstance(v, date):
        return Literal(v.isoformat(), datatype=XSD.date)
    return Literal(str(v))


class Builder:
    """Accumulates triples. node() creates/updates one record; link() adds an object property."""

    def __init__(self, g=None):
        self.g = g if g is not None else Graph()
        self.g.bind("ct", CT)

    def node(self, cls, key, source=None, **props):
        s = iri(key)
        self.g.add((s, RDF.type, CT[cls]))
        self.g.set((s, CT.key, Literal(key)))
        if source:
            self.g.set((s, CT.sourceRef, Literal(source)))
        for p, v in props.items():
            if v is None or v == "":
                continue
            if isinstance(v, URIRef):
                self.g.add((s, CT[p], v))
            else:
                self.g.set((s, CT[p], lit(v)))
        return s

    def link(self, s, p, o):
        if o is not None:
            self.g.add((s, CT[p], o))


def pseudonym(raw, salt="open-ct"):
    """One-way hash for any source identifier that could identify a person. Subject keys are already pseudonymous."""
    return hashlib.sha256(f"{salt}|{raw}".encode()).hexdigest()[:20]


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    return date.fromisoformat(s[:10]) if re.match(r"\d{4}-\d{2}-\d{2}", s) else None


def compute_study_days(g):
    """Set ct:referenceStartDate on each subject (its anchor visit date) and ct:studyDay on each dated visit."""
    anchors = {s for s in g.subjects(CT.isAnchor, Literal(True, datatype=XSD.boolean))}
    ref = {}
    for o in g.subjects(RDF.type, CT.VisitOccurrence):
        if g.value(o, CT.occurrenceOf) in anchors and g.value(o, CT.visitDate) is not None:
            subj = g.value(o, CT.forSubject)
            d = g.value(o, CT.visitDate).toPython()
            ref[subj] = min(d, ref.get(subj, d))
    for subj, d in ref.items():
        g.set((subj, CT.referenceStartDate, lit(d)))
    n = 0
    for o in g.subjects(RDF.type, CT.VisitOccurrence):
        subj, vd = g.value(o, CT.forSubject), g.value(o, CT.visitDate)
        if subj in ref and vd is not None:
            g.set((o, CT.studyDay, lit((vd.toPython() - ref[subj]).days)))
            n += 1
    return n
