import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TEST_DATA = ROOT / "test_data"


@pytest.fixture(scope="session", autouse=True)
def dati_finti():
    """Rigenera sempre i dati finti, così i test non dipendono da modifiche manuali."""
    subprocess.run([sys.executable, str(ROOT / "tools" / "genera_dati_finti.py")], check=True, capture_output=True)
    return TEST_DATA


@pytest.fixture(scope="session")
def atteso(dati_finti):
    return json.loads((dati_finti / "atteso.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def cartella_dati_isolata(tmp_path, monkeypatch):
    """Impostazioni e registro dei test in una cartella temporanea, mai in quella reale."""
    monkeypatch.setenv("INVIO_TS_DATI", str(tmp_path / "dati"))
    return tmp_path / "dati"


@pytest.fixture
def importate(dati_finti, atteso):
    from invio_ts.importazione import importa_cartella
    return importa_cartella(dati_finti, atteso["emittente_cf"])


@pytest.fixture
def controllate(importate, atteso):
    from datetime import date
    from invio_ts.archivio import Registro
    from invio_ts.controlli import controlla
    for f in importate.fatture:
        if f.numero == "FNN 10":      # correzione che l'utente farà a mano nella tabella
            f.data_pagamento = date(2027, 1, 8)
    controlla(importate.fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], Registro.carica())
    return importate.fatture
