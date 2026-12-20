"""Unisce le fatture lette dalle varie fonti, toglie i doppioni e segnala le differenze."""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal

from .codici import normalizza_cf, numero_ts
from .modelli import Fattura


def _firma(f: Fattura):
    return (f.data, normalizza_cf(f.cf), f.totale, f.bollo, f.tracciato, f.nota_credito, f.opposizione)


def _raggruppa(fatture):
    g = OrderedDict()
    for f in fatture:
        g.setdefault(f.chiave.upper(), []).append(f)
    return g


def _togli_doppioni(lista: list[Fattura]) -> Fattura:
    base = lista[0]
    for altra in lista[1:]:
        base._file += altra._file
        if _firma(altra) == _firma(base):
            base.avviso("DUPLICATO_ELIMINATO")
        else:
            base.avviso("DUPLICATO_DIVERSO")
            if "DUPLICATO_DIVERSO" not in base.errori:
                base.errori.append("DUPLICATO_DIVERSO")
    return base


def _confronta(base: Fattura, altra: Fattura) -> list[str]:
    diff = []
    if altra.data != base.data:
        diff.append("data")
    if altra.cf and base.cf and normalizza_cf(altra.cf) != normalizza_cf(base.cf):
        diff.append("codice fiscale")
    if altra.totale is not None and base.totale is not None:
        # il report Aruba riporta il totale documento, bollo compreso
        if altra.totale not in (base.totale, base.totale + base.bollo):
            diff.append("totale")
    if altra.tracciato is not None and base.tracciato is not None and altra.tracciato != base.tracciato:
        diff.append("pagamento")
    return diff


def unisci(xml: list[Fattura], report: list[Fattura], pdf: list[Fattura], cartaceo: list[Fattura]) -> list[Fattura]:
    risultato: list[Fattura] = []
    gx, gr, gp = _raggruppa(xml), _raggruppa(report), _raggruppa(pdf)
    for k in OrderedDict.fromkeys(list(gx) + list(gp) + list(gr)):
        if k in gx:
            base = _togli_doppioni(gx[k])
            altre = gr.get(k, []) + gp.get(k, [])
        elif k in gp:
            base = _togli_doppioni(gp[k])
            base.avviso("FONTE_PDF")
            altre = gr.get(k, [])
        else:
            base = _togli_doppioni(gr[k])
            base.avviso("FONTE_SOLO_REPORT")
            altre = []
        for altra in altre:
            for fonte in altra.fonti:
                if fonte not in base.fonti:
                    base.fonti.append(fonte)
            base._file += altra._file
            d = _confronta(base, altra)
            if d:
                base.avviso("DIFFERENZA_FONTI")
                base.differenze += [x for x in d if x not in base.differenze]
            if not base.cf and altra.cf:
                base.cf = altra.cf
            if base.tracciato is None and altra.tracciato is not None:
                base.tracciato = altra.tracciato
            if base.totale is None and altra.totale is not None:
                base.totale = altra.totale
            if altra.opposizione and not base.opposizione:
                base.opposizione = True
                base.avviso("OPPOSIZIONE_DA_CAUSALE")
        risultato.append(base)

    for lista in _raggruppa(cartaceo).values():
        risultato.append(_togli_doppioni(lista))

    _collega_note_credito(risultato)
    return risultato


def _collega_note_credito(fatture: list[Fattura]):
    per_numero = {}
    for f in fatture:
        if not f.nota_credito:
            per_numero.setdefault(f.numero_ts.upper(), []).append(f)
    for nc in fatture:
        if not nc.nota_credito or not nc.rif_fattura:
            continue
        candidati = per_numero.get(numero_ts(nc.rif_fattura).upper(), [])
        candidati = [c for c in candidati if c.data <= nc.data] or candidati
        if not candidati:
            continue
        orig = max(candidati, key=lambda c: c.data)
        if nc.totale is not None and orig.totale is not None and nc.totale + Decimal("0.005") >= orig.totale:
            orig.stornata = True
        else:
            orig.avviso("NOTA_CREDITO_PARZIALE")
            nc.avviso("NOTA_CREDITO_PARZIALE")
