"""Controlli formali su codice fiscale, partita IVA e numero documento."""
from __future__ import annotations

import re

_DISPARI = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                    [1, 0, 5, 7, 9, 13, 15, 17, 19, 21,
                     1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]))
_PARI = {**{str(i): i for i in range(10)}, **{c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}}

# 16 caratteri; le posizioni numeriche possono essere sostituite per omocodia (LMNPQRSTUV)
_CF_RE = re.compile(r"^[A-Z]{6}[0-9LMNPQRSTUV]{2}[ABCDEHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]$")
NUM_DOC_RE = re.compile(r"^[A-Za-z0-9_./\\\-]{1,20}$")  # numDocType dell'XSD ufficiale


def normalizza_cf(cf: str | None) -> str | None:
    if cf is None:
        return None
    cf = re.sub(r"\s+", "", str(cf)).upper()
    return cf or None


def cf_valido(cf: str | None) -> bool:
    cf = normalizza_cf(cf)
    if not cf or not _CF_RE.match(cf):
        return False
    s = sum((_DISPARI if i % 2 == 0 else _PARI)[c] for i, c in enumerate(cf[:15]))
    return chr(ord("A") + s % 26) == cf[15]


def piva_valida(piva: str | None) -> bool:
    if not piva or not re.fullmatch(r"\d{11}", piva):
        return False
    s = 0
    for i, ch in enumerate(piva[:10]):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        s += d
    return (10 - s % 10) % 10 == int(piva[10])


def numero_ts(numero: str) -> str:
    """Numero documento per il Sistema TS: senza spazi (decisione 20/12/2026)."""
    return re.sub(r"\s+", "", str(numero or ""))


def numero_ts_valido(numero: str) -> bool:
    return bool(NUM_DOC_RE.match(numero_ts(numero)))


def chiave_ordinamento(numero: str):
    """Ordina 'FNN 2' prima di 'FNN 10' e '2/2026' prima di '10/2026'."""
    parti = re.split(r"(\d+)", numero_ts(numero))
    return [int(p) if p.isdigit() else p.upper() for p in parti]
