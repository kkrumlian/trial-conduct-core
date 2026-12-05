"""Pluggable import and export formats for Trial Conduct.

Every format is a small adapter class with the same interface, registered by name:

    Importer: name, title, stage, requires, sniff(path) -> bool, load(paths, builder, **options) -> notes
    Exporter: name, title, requires, extension, export(graph, out, **options) -> notes

The core (Builder, the model, rules, graph writer) never imports a format directly; loaders/load_dataset.py asks
the registry. To add a format, write a class in any module, decorate it with @register, and make the module
known by one of:
  - adding it to BUILTIN below (formats that ship with Trial Conduct),
  - the OPEN_CT_FORMATS environment variable (comma-separated module names on PYTHONPATH), or
  - a Python package entry point in the group "open_ct.formats".
Optional third-party libraries are named in `requires`; a format whose libraries are missing is listed as
unavailable instead of breaking the others.
"""
from .base import Importer, Exporter, register, importers, exporters, get_importer, get_exporter, detect, discover  # noqa: F401
