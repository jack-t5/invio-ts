"""Rapporto ANONIMO: solo numeri fattura, date, conteggi, totali e codici di errore."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from . import __version__
from .codici import chiave_ordinamento
from .errori import MESSAGGI


def _eur(x: Decimal) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _elenco(numeri):
    return ", ".join(sorted(numeri, key=chiave_ordinamento))


def crea_rapporto(fatture, anno: int, problemi_import=(), zip_nome: str | None = None, errori_xsd=()) -> str:
    inviate = [f for f in fatture if f.escluso is None and f.selezionata]
    ins = [f for f in inviate if f.operazione == "I"]
    canc = [f for f in inviate if f.operazione == "C"]
    righe = [
        f"RAPPORTO INVIO TS - spese {anno}",
        f"Creato il {datetime.now():%d/%m/%Y %H:%M} - app v{__version__}",
        "",
        f"Fatture lette in totale: {len(fatture)} (elettroniche {sum(not f.cartacea for f in fatture)}, cartacee {sum(f.cartacea for f in fatture)})",
        f"Fatture nel file: {len(inviate)} (inserimenti {len(ins)}, cancellazioni {len(canc)})",
        f"Totale importi inseriti: {_eur(sum((f.totale for f in ins), Decimal('0')))}",
        f"  di cui con pagamento tracciato: {sum(1 for f in ins if f.tracciato)}, in contanti: {sum(1 for f in ins if not f.tracciato)}",
        f"  con opposizione del paziente: {sum(1 for f in ins if f.opposizione)}",
        f"  pagate prima della data fattura: {sum(1 for f in ins if f.pagamento_anticipato)}",
    ]
    if zip_nome:
        righe.append(f"File creato: {zip_nome}")

    esclusi = defaultdict(list)
    for f in fatture:
        if f.escluso:
            esclusi[f.escluso].append(f.numero_ts)
        elif not f.selezionata:
            esclusi["NON_SELEZIONATA"].append(f.numero_ts)
    righe += ["", f"ESCLUSE: {sum(len(v) for v in esclusi.values())}"]
    for cod in sorted(esclusi):
        righe.append(f"  [{cod}] {MESSAGGI.get(cod, cod)}: {len(esclusi[cod])} -> {_elenco(esclusi[cod])}")

    avvisi = defaultdict(list)
    for f in fatture:
        for a in f.avvisi:
            avvisi[a].append(f.numero_ts + (f" ({'/'.join(f.differenze)})" if a == "DIFFERENZA_FONTI" and f.differenze else ""))
    if avvisi:
        righe += ["", "AVVISI:"]
        for cod in sorted(avvisi):
            righe.append(f"  [{cod}] {MESSAGGI.get(cod, cod)}: {_elenco(avvisi[cod])}")

    if problemi_import:
        righe += ["", "PROBLEMI DI IMPORTAZIONE:"]
        righe += [f"  [{c}] {MESSAGGI.get(c, c)} - {d}" for c, d in problemi_import]
    if errori_xsd:
        righe += ["", "ERRORI DI VALIDAZIONE XSD:"] + [f"  {e}" for e in errori_xsd]
    return "\n".join(righe)
