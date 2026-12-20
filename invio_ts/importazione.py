"""Legge tutta la cartella scelta e riconosce da sé il tipo di ogni file.

Tollerante: sottocartelle, archivi .zip (anche annidati), file firmati .p7m,
ricevute/notifiche SdI (ignorate), fogli .xlsx/.xls/.csv riconosciuti dalle colonne.
"""
from __future__ import annotations

import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .errori import ErroreApp, codice_per_eccezione
from .lettori import cartaceo as mod_cartaceo
from .lettori.cartaceo import leggi_cartaceo
from .lettori.fatturapa import leggi_xml
from .lettori.pdf import leggi_pdf
from .lettori.report import leggi_report
from .lettori.tabelle import leggi_righe, trova_intestazione
from .unione import unisci

ESTENSIONI_TABELLE = (".xlsx", ".xlsm", ".xls", ".csv")
MAX_ZIP_ESTRATTO = 300 * 1024 * 1024


@dataclass
class EsitoImportazione:
    fatture: list = field(default_factory=list)
    conteggi: dict = field(default_factory=lambda: {"xml": 0, "report": 0, "pdf": 0, "cartaceo": 0, "ignorati": 0})
    problemi: list = field(default_factory=list)   # (codice, descrizione anonima) -> per il rapporto
    sullo_schermo: list = field(default_factory=list)  # (codice, nome file) -> solo per la finestra dell'app


def _e_cartaceo(path: Path) -> bool:
    try:
        righe = leggi_righe(path)
    except Exception:  # noqa: BLE001
        return False
    i, _ = trova_intestazione(righe, mod_cartaceo.SINONIMI, ("numero", "data", "totale", "opposizione"))
    return i is not None


def _elenca(cartella: Path, tmp: Path, profondita=0):
    """Tutti i file, con gli .zip estratti in una cartella temporanea (cancellata alla fine)."""
    for p in sorted(cartella.rglob("*")):
        if not p.is_file() or p.name.startswith((".", "~$")) or "__MACOSX" in p.parts:
            continue
        if p.suffix.lower() == ".zip" and profondita < 3:
            dest = tmp / f"zip{len(list(tmp.iterdir()))}"
            try:
                with zipfile.ZipFile(p) as z:
                    if sum(i.file_size for i in z.infolist()) > MAX_ZIP_ESTRATTO:
                        yield ("ZIP_TROPPO_GRANDE", p)
                        continue
                    for info in z.infolist():   # niente percorsi assoluti o con ".."
                        nome = Path(info.filename)
                        if info.is_dir() or nome.is_absolute() or ".." in nome.parts:
                            continue
                        z.extract(info, dest)
            except Exception:  # noqa: BLE001
                yield ("ZIP_ILLEGGIBILE", p)
                continue
            yield from _elenca(dest, tmp, profondita + 1)
        else:
            yield (None, p)


def importa_cartella(cartella: Path, cf_emittente: str | None = None) -> EsitoImportazione:
    es = EsitoImportazione()
    xml, report, pdf, cart = [], [], [], []
    n = 0
    with tempfile.TemporaryDirectory(prefix="inviots_") as t:
        for problema, p in _elenca(Path(cartella), Path(t)):
            n += 1
            suf = p.suffix.lower()
            nome = p.name.lower()
            dove = f"file n. {n} ({suf or 'senza estensione'})"
            if problema:
                es.problemi.append((problema, dove))
                es.sullo_schermo.append((problema, p.name))
                continue
            try:
                if suf == ".xml" or nome.endswith(".xml.p7m") or suf == ".p7m":
                    try:
                        xml += leggi_xml(p)
                        es.conteggi["xml"] += 1
                    except ErroreApp as e:
                        if e.codice == "XML_NON_FATTURA":   # ricevute SdI, metadati: si ignorano
                            es.conteggi["ignorati"] += 1
                        else:
                            raise
                elif suf == ".pdf":
                    pdf += leggi_pdf(p, cf_emittente)
                    es.conteggi["pdf"] += 1
                elif suf in ESTENSIONI_TABELLE:
                    if _e_cartaceo(p):
                        f, err = leggi_cartaceo(p)
                        cart += f
                        es.problemi += [(e.split()[0], f"Excel cartaceo, {e.split(' ', 1)[1]}") for e in err]
                        es.sullo_schermo += [(e.split()[0], f"{p.name}, {e.split(' ', 1)[1]}") for e in err]
                        es.conteggi["cartaceo"] += 1
                    else:
                        report += leggi_report(p)
                        es.conteggi["report"] += 1
                else:
                    es.conteggi["ignorati"] += 1
            except ErroreApp as e:
                es.problemi.append((e.codice, dove + (f", fattura {e.numero}" if e.numero else "")))
                es.sullo_schermo.append((e.codice, p.name))
            except Exception as e:  # noqa: BLE001
                es.problemi.append((codice_per_eccezione(e), dove))
                es.sullo_schermo.append((codice_per_eccezione(e), p.name))
    es.fatture = unisci(xml, report, pdf, cart)
    return es
