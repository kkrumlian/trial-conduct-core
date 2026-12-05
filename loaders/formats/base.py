"""Adapter interface and registry for Trial Conduct formats (see __init__.py)."""
import importlib, importlib.util, os

BUILTIN = ["formats.builtin", "formats.usdm4", "formats.openstudybuilder", "formats.safety_formats", "formats.dosing_formats"]
STAGE_DESIGN, STAGE_CLINICAL, STAGE_OPERATIONS = 10, 20, 30   # load order: design before data before CTMS facts (safety adds later stages)
_IMPORTERS, _EXPORTERS, _ERRORS = {}, {}, {}
_discovered = False


class Format:
    name = ""          # short id used on the command line, e.g. "usdm"
    title = ""         # one line for --list-formats
    requires = ()      # importable module names this format needs beyond the core (rdflib)

    @classmethod
    def missing(cls):
        return [m for m in cls.requires if importlib.util.find_spec(m) is None]


class Importer(Format):
    stage = STAGE_DESIGN

    def sniff(self, path):
        """Cheap check: does this file or folder look like this format? Used by --in auto=PATH."""
        return False

    def load(self, paths, builder, **options):
        """Add triples for the given files/folders to builder.g. Return a list of human-readable notes."""
        raise NotImplementedError


class Exporter(Format):
    extension = ""

    def export(self, graph, out, **options):
        """Write the graph (or the part this format covers) to the path `out`. Return a list of notes."""
        raise NotImplementedError


def register(cls):
    """Class decorator: add an Importer or Exporter subclass to the registry under cls.name."""
    target = _IMPORTERS if issubclass(cls, Importer) else _EXPORTERS if issubclass(cls, Exporter) else None
    if target is None or not cls.name:
        raise TypeError(f"{cls!r} must subclass Importer or Exporter and set name")
    if cls.name in target and target[cls.name] is not cls:
        raise ValueError(f"two formats are registered as {cls.name!r}: {target[cls.name]!r} and {cls!r}")
    target[cls.name] = cls
    return cls


def discover():
    """Import built-in, environment-listed and entry-point format modules once. Failures are kept, not raised."""
    global _discovered
    if _discovered:
        return
    _discovered = True
    mods = BUILTIN + [m.strip() for m in os.environ.get("OPEN_CT_FORMATS", "").split(",") if m.strip()]
    for m in mods:
        try:
            importlib.import_module(m)
        except Exception as e:  # a broken plugin must not take the others down
            _ERRORS[m] = f"{type(e).__name__}: {e}"
    try:
        from importlib.metadata import entry_points
        for ep in entry_points(group="open_ct.formats"):
            try:
                ep.load()
            except Exception as e:
                _ERRORS[ep.name] = f"{type(e).__name__}: {e}"
    except Exception:
        pass


def importers():
    discover(); return dict(_IMPORTERS)


def exporters():
    discover(); return dict(_EXPORTERS)


def load_errors():
    discover(); return dict(_ERRORS)


def _get(table, kind, name):
    discover()
    if name not in table:
        raise KeyError(f"no {kind} format {name!r}; available: {', '.join(sorted(table)) or 'none'}")
    cls = table[name]
    miss = cls.missing()
    if miss:
        raise RuntimeError(f"format {name!r} needs: pip install {' '.join(miss)}")
    return cls()


def get_importer(name):
    return _get(_IMPORTERS, "import", name)


def get_exporter(name):
    return _get(_EXPORTERS, "export", name)


def detect(path):
    """Name of the first available importer whose sniff() accepts path, or None."""
    for name, cls in sorted(importers().items(), key=lambda kv: (kv[1].stage, kv[0])):
        if not cls.missing() and cls().sniff(path):
            return name
    return None
