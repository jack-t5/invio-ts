"""Impostazioni e registro delle fatture inviate, salvati solo in locale.

Il registro contiene solo numero, data e stato delle fatture: nessun dato del paziente.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

STATI_INVIATA = ("inviata", "accolta", "accolta_avviso", "manuale")

DOCUMENTI = Path.home() / "Documents"
CARTELLA_IMPORT_PREDEFINITA = str(DOCUMENTI / "Fatture TS dati")
CARTELLA_INVII_PREDEFINITA = str(DOCUMENTI / "Fatture TS invii")


def cartella_dati() -> Path:
    p = Path(os.environ.get("INVIO_TS_DATI") or Path.home() / "Library" / "Application Support" / "Invio TS")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _scrivi_json(path: Path, dati):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


@dataclass
class Impostazioni:
    cf: str = ""
    piva: str = ""
    anno: int = 2026
    cartella_import: str = CARTELLA_IMPORT_PREDEFINITA
    cartella_invii: str = CARTELLA_INVII_PREDEFINITA
    certificato: str = ""   # vuoto = certificato incluso nell'app

    @classmethod
    def carica(cls) -> "Impostazioni":
        p = cartella_dati() / "impostazioni.json"
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
            except Exception:  # noqa: BLE001
                pass
        return cls()

    def salva(self):
        _scrivi_json(cartella_dati() / "impostazioni.json", asdict(self))

    @property
    def complete(self) -> bool:
        return bool(self.cf and self.piva)


class Correzioni:
    """Modifiche fatte a mano nella tabella, ricordate tra un'importazione e l'altra.
    Si salvano solo: data pagamento, tracciato, opposizione, inclusione, importo. Mai il codice fiscale."""
    CAMPI = ("data_pagamento", "tracciato", "opposizione", "selezionata", "totale")

    def __init__(self):
        self._p = cartella_dati() / "correzioni.json"
        try:
            self.dati = json.loads(self._p.read_text(encoding="utf-8")) if self._p.exists() else {}
        except Exception:  # noqa: BLE001
            self.dati = {}

    def ricorda(self, piva: str, f, originale: dict):
        """originale: valori prima della modifica; si salvano solo i campi cambiati."""
        k = f"{piva}|{'C' if f.cartacea else 'E'}|{f.chiave}"
        rec = self.dati.get(k, {})
        for c in self.CAMPI:
            v = getattr(f, c)
            if c in rec or v != originale.get(c):
                rec[c] = v.isoformat() if hasattr(v, "isoformat") else (str(v) if c == "totale" and v is not None else v)
        if rec:
            self.dati[k] = rec
            _scrivi_json(self._p, self.dati)

    def applica(self, piva: str, fatture):
        from datetime import date
        from decimal import Decimal
        for f in fatture:
            rec = self.dati.get(f"{piva}|{'C' if f.cartacea else 'E'}|{f.chiave}")
            if not rec:
                continue
            for c, v in rec.items():
                if c == "data_pagamento":
                    v = date.fromisoformat(v) if v else None
                elif c == "totale":
                    v = Decimal(v) if v is not None else None
                setattr(f, c, v)
            f.avviso("CORRETTA_A_MANO")


@dataclass
class Registro:
    """documenti: chiave 'piva|anno|numero' -> {numero, data, stato, invio, codice}
    invii: id -> {file, creato, documenti: [chiavi], operazioni, stato}"""
    documenti: dict = field(default_factory=dict)
    invii: dict = field(default_factory=dict)

    @staticmethod
    def _path() -> Path:
        return cartella_dati() / "registro_inviate.json"

    @classmethod
    def carica(cls) -> "Registro":
        p = cls._path()
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return cls(documenti=d.get("documenti", {}), invii=d.get("invii", {}))
            except Exception:  # noqa: BLE001
                pass
        return cls()

    def salva(self):
        _scrivi_json(self._path(), {"documenti": self.documenti, "invii": self.invii})

    @staticmethod
    def chiave(piva: str, f) -> str:
        return f"{piva}|{f.chiave}"

    def stato(self, piva: str, f) -> str | None:
        r = self.documenti.get(self.chiave(piva, f))
        return r["stato"] if r else None

    def gia_inviata(self, piva: str, f) -> bool:
        return self.stato(piva, f) in STATI_INVIATA

    def segna(self, piva: str, f, stato: str, invio: str | None = None, codice: str | None = None):
        self.documenti[self.chiave(piva, f)] = {
            "numero": f.numero_ts, "data": f.data.isoformat(), "stato": stato,
            "invio": invio, "codice": codice, "aggiornato": datetime.now().isoformat(timespec="seconds"),
        }

    def togli(self, piva: str, f):
        self.documenti.pop(self.chiave(piva, f), None)

    def registra_invio(self, id_invio: str, file: str, documenti: dict, operazioni: dict):
        """documenti: chiave -> {numero, data}"""
        self.invii[id_invio] = {"file": file, "creato": datetime.now().isoformat(timespec="seconds"),
                                "documenti": documenti, "operazioni": operazioni, "stato": "generato"}

    def conferma_invio(self, id_invio: str):
        """L'utente ha caricato il file sul portale: le fatture contano come inviate."""
        inv = self.invii[id_invio]
        inv["stato"] = "caricato"
        for k, info in inv["documenti"].items():
            stato = "cancellata" if inv.get("operazioni", {}).get(k) == "C" else "inviata"
            self.documenti[k] = {**info, "stato": stato, "invio": id_invio, "codice": None,
                                 "aggiornato": datetime.now().isoformat(timespec="seconds")}

    def esito_documento(self, chiave: str, stato: str, codice: str | None):
        rec = self.documenti.get(chiave)
        if rec is None:
            return False
        rec.update(stato=stato, codice=codice, aggiornato=datetime.now().isoformat(timespec="seconds"))
        return True
