#!/bin/bash
# Load the synthetic study into the ArcadeDB server (wipes the database first). Needs ARCADEDB_PASSWORD (see graphdb.py).
cd "$(dirname "$0")/.." && python3 loaders/load_dataset.py --fhir synth/out/fhir --odm "synth/out/odm/*.xml" \
  --ctms synth/out/ctms --in irt=synth/out/irt --in fhir-med=synth/out/fhir-med --in sdtm=synth/out/sdtm --in fhir-ae=synth/out/fhir-ae --in safety=synth/out/safety --db --reset "$@"
