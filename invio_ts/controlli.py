"""Controlli prima della generazione: decide cosa si invia e cosa no, e perché."""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal

from .codici import cf_valido, normalizza_cf, numero_ts_valido

_MAX = Decimal("99999.99")
_AVVISI_CONTROLLO = ("PAGAMENTO_ANTICIPATO", "CF_UGUALE_EMITTENTE", "DA_CANCELLARE")


def controlla(fatture, anno: int, piva: str, cf_emittente: str, registro, oggi: date | None = None) -> None:
    """Imposta su ogni fattura: escluso (motivo), errori, operazione, pagamento_anticipato.
    Si può richiamare più volte, dopo ogni modifica fatta a mano nella tabella."""
    oggi = oggi or date.today()
    conteggio = Counter(f.chiave.upper() for f in fatture if not f.nota_credito)

    for f in fatture:
        f.errori = [e for e in f.errori if e == "DUPLICATO_DIVERSO"]
        f.avvisi = [a for a in f.avvisi if a not in _AVVISI_CONTROLLO]
        f.escluso = None
        f.operazione = "I"
        f.pagamento_anticipato = False
        stato = registro.stato(piva, f)

        if f.nota_credito:
            f.escluso = "NOTA_DI_CREDITO"
            continue
        if getattr(f, "destinatario_non_persona", False):
            f.escluso = "DESTINATARIO_NON_PERSONA"
            continue
        if getattr(f, "stornata", False):
            if stato == "cancellata":
                f.escluso = "GIA_INVIATA"
                continue
            if registro.gia_inviata(piva, f):
                f.operazione = "C"
                f.avviso("DA_CANCELLARE")
            else:
                f.escluso = "STORNATA_DA_NOTA_CREDITO"
                continue
        elif registro.gia_inviata(piva, f):
            f.escluso = "GIA_INVIATA"
            continue

        if f.data_pag.year != anno and f.operazione == "I":
            f.escluso = "PAGATA_ALTRO_ANNO"
            continue

        if not f.opposizione:
            if not f.cf:
                f.errori.append("CF_MANCANTE")
            elif not cf_valido(f.cf):
                f.errori.append("CF_NON_VALIDO")
            elif normalizza_cf(f.cf) == normalizza_cf(cf_emittente):
                f.avviso("CF_UGUALE_EMITTENTE")
        if f.totale is None or f.totale <= 0 or f.totale > _MAX:
            f.errori.append("IMPORTO_NON_VALIDO")
        if not numero_ts_valido(f.numero):
            f.errori.append("NUMERO_NON_VALIDO")
        if conteggio[f.chiave.upper()] > 1:
            f.errori.append("DUPLICATO_NUMERO")
        if f.tracciato is None:
            f.errori.append("TRACCIATO_MANCANTE")
        if f.data_pag > oggi:
            f.errori.append("DATA_PAGAMENTO_FUTURA")   # scarto Sistema TS: pagamento dopo la data d'invio
        if f.data_pag < f.data:
            f.pagamento_anticipato = True
            f.avviso("PAGAMENTO_ANTICIPATO")
        if f.errori:
            f.escluso = f.errori[0]


def da_inviare(fatture):
    return [f for f in fatture if f.escluso is None and f.selezionata]
