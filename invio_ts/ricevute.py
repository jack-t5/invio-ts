"""Importazione delle ricevute/esiti scaricati dal portale (PDF e CSV degli errori)."""
from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path

from .errori import ErroreApp
from .lettori.comune import a_data


def leggi_csv_esito(path: Path) -> list[dict]:
    try:
        dati = Path(path).read_bytes()
    except Exception:  # noqa: BLE001
        raise ErroreApp("RICEVUTA_ILLEGGIBILE") from None
    return righe_csv_esito(dati)


def righe_csv_esito(dati: bytes) -> list[dict]:
    """Righe: {piva, anno, numero, codice}. Il CSV contiene anche il CF del proprietario, che si ignora.
    Accetta anche il CSV compresso in .zip (così lo restituisce il web service)."""
    try:
        if dati[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(dati)) as z:
                nomi = [n for n in z.namelist() if n.lower().endswith(".csv")]
                dati = z.read(nomi[0]) if nomi else b""
        testo = dati.decode("utf-8-sig", errors="replace")
        righe = list(csv.reader(io.StringIO(testo), delimiter=";"))
    except Exception:  # noqa: BLE001
        raise ErroreApp("RICEVUTA_ILLEGGIBILE") from None
    if not righe:
        raise ErroreApp("RICEVUTA_ILLEGGIBILE")
    intest = [c.strip().upper() for c in righe[0]]
    if len(righe) == 1 and not any(intest):
        return []

    def idx(nome):
        try:
            return intest.index(nome)
        except ValueError:
            raise ErroreApp("RICEVUTA_ILLEGGIBILE") from None
    i_piva, i_data, i_num, i_cod = idx("PARTITA IVA"), idx("DATA EMISSIONE"), idx("DOCUMENTO FISCALE NUMERO"), idx("CODICE ERRORE")
    i_desc = intest.index("DESCRIZIONE ERRORE") if "DESCRIZIONE ERRORE" in intest else None
    out = []
    for r in righe[1:]:
        if len(r) <= max(i_piva, i_data, i_num, i_cod):
            continue
        d = a_data(r[i_data].strip())
        if not d:
            continue
        desc = r[i_desc].strip()[:200] if i_desc is not None and len(r) > i_desc else ""
        out.append({"piva": r[i_piva].strip(), "anno": d.year, "numero": r[i_num].strip(), "codice": r[i_cod].strip().upper(),
                    "descrizione": desc})
    return out


def leggi_pdf_esito(path: Path) -> dict:
    from .lettori.pdf import testo_pdf
    try:
        testo, _ = testo_pdf(path)
    except Exception:  # noqa: BLE001
        raise ErroreApp("RICEVUTA_ILLEGGIBILE") from None
    t = " ".join(testo.split()).upper()
    # «Il file risulta …» (ricevute vecchie) oppure «L'invio risulta …» (ricevute attuali)
    m = re.search(r"(?:IL FILE|L.INVIO)\s+RISULTA\s+(NON ACCOLTO|SCARTATO|ACCOLTO)", t)
    prot = re.search(r"PROTOCOLL\w*\s+DAL SISTEMA CENTRALE CON IL NUMERO\s+(\d+)", t) or re.search(r"PROTOCOLLO\s+(\d{8,})", t)
    if not m:
        raise ErroreApp("RICEVUTA_ILLEGGIBILE")
    return {"accolto": m.group(1) == "ACCOLTO", "protocollo": prot.group(1) if prot else None}


def applica_esito(registro, id_invio: str | None, pdf: Path | None = None, csv_path: Path | None = None) -> dict:
    """Aggiorna il registro. Ritorna un riepilogo anonimo."""
    riep = {"accolte": 0, "scartate": [], "avvisi": [], "file_accolto": None, "protocollo": None, "non_trovate": 0}
    inv = registro.invii.get(id_invio) if id_invio else None
    if inv and inv.get("stato") == "generato":
        registro.conferma_invio(id_invio)
    if pdf:
        e = leggi_pdf_esito(pdf)
        riep["file_accolto"], riep["protocollo"] = e["accolto"], e["protocollo"]
        if inv:
            inv["protocollo"] = e["protocollo"]
            inv["stato"] = "accolto" if e["accolto"] else "scartato"
            for k in inv["documenti"]:
                if e["accolto"]:
                    registro.esito_documento(k, "accolta", None)
                else:
                    registro.esito_documento(k, "scartata", "FILE_SCARTATO")
                    riep["scartate"].append((k.split("|")[-1], "FILE_SCARTATO"))
            if e["accolto"]:
                riep["accolte"] = len(inv["documenti"])
    if csv_path:
        for r in leggi_csv_esito(csv_path):
            k = f"{r['piva']}|{r['anno']}|{r['numero']}"
            if r["codice"].startswith("E"):
                ok = registro.esito_documento(k, "scartata", r["codice"])
                riep["scartate"].append((r["numero"], r["codice"]))
                if pdf and ok and riep["accolte"]:
                    riep["accolte"] -= 1
            else:
                ok = registro.esito_documento(k, "accolta_avviso", r["codice"])
                riep["avvisi"].append((r["numero"], r["codice"]))
            if not ok:
                riep["non_trovate"] += 1
    registro.salva()
    return riep


def applica_esito_ws(registro, id_invio: str, stato: int, protocollo: str | None, csv_bytes: bytes | None) -> dict:
    """Applica l'esito scaricato dal web service (stato 2/3/5/9 + eventuale CSV). Riepilogo anonimo."""
    riep = {"accolte": 0, "scartate": [], "avvisi": [], "file_accolto": stato in (2, 3), "protocollo": protocollo,
            "non_trovate": 0, "descrizioni": {}}
    inv = registro.invii.get(id_invio)
    if inv is None:
        raise ErroreApp("INVIO_SCONOSCIUTO")
    if inv.get("stato") == "generato":
        registro.conferma_invio(id_invio)
    inv["protocollo"] = protocollo or inv.get("protocollo")
    righe = righe_csv_esito(csv_bytes) if csv_bytes else []
    codici = {f"{r['piva']}|{r['anno']}|{r['numero']}": r["codice"] for r in righe}
    riep["descrizioni"] = {r["codice"]: r["descrizione"] for r in righe if r["descrizione"]}
    for k, info in inv["documenti"].items():
        if stato in (5, 9):
            registro.esito_documento(k, "scartata", "FILE_SCARTATO")
            riep["scartate"].append((info.get("numero", k.split("|")[-1]), "FILE_SCARTATO"))
            continue
        cod = codici.pop(k, None)
        if cod and cod.startswith("E"):
            registro.esito_documento(k, "scartata", cod)
            riep["scartate"].append((info.get("numero"), cod))
        elif cod:
            registro.esito_documento(k, "accolta_avviso", cod)
            riep["avvisi"].append((info.get("numero"), cod))
        else:
            registro.esito_documento(k, "accolta", None)
            riep["accolte"] += 1
    riep["non_trovate"] = len(codici)
    inv["stato"] = "accolto" if stato in (2, 3) else "scartato"
    registro.salva()
    return riep
