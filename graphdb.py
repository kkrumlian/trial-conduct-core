"""Connection to the ArcadeDB server that the Python tools (loaders, rule checks, verifier, MCP server) use.

ArcadeDB (Apache 2.0) speaks the Bolt protocol when its Bolt plugin is on, so we connect with the Bolt driver
published as the `neo4j` Python package (also Apache 2.0); it is only the client, no Neo4j server is involved.
Start a server with the Bolt plugin as shown in README.md, then set:

  ARCADEDB_URI       bolt://localhost:7687
  ARCADEDB_USER      root
  ARCADEDB_PASSWORD  (required)
  ARCADEDB_DATABASE  trialconduct
"""
import os

from neo4j import GraphDatabase

URI = os.environ.get("ARCADEDB_URI", "bolt://localhost:7687")
USER = os.environ.get("ARCADEDB_USER", "root")
DATABASE = os.environ.get("ARCADEDB_DATABASE", "trialconduct")


class _Driver:
    """A Bolt driver whose sessions open the Trial Conduct database unless told otherwise."""

    def __init__(self, drv):
        self._drv = drv

    def session(self, **kw):
        kw.setdefault("database", DATABASE)
        return self._drv.session(**kw)

    def close(self):
        self._drv.close()

    def __getattr__(self, name):
        return getattr(self._drv, name)


def driver():
    if "ARCADEDB_PASSWORD" not in os.environ:
        raise SystemExit("Set ARCADEDB_PASSWORD (and ARCADEDB_URI if the server isn't on bolt://localhost:7687); see graphdb.py.")
    return _Driver(GraphDatabase.driver(URI, auth=(USER, os.environ["ARCADEDB_PASSWORD"]), notifications_min_severity="OFF"))


def configured():
    return bool(os.environ.get("ARCADEDB_PASSWORD"))
