from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# Codici ModalitaPagamento FatturaPA (MP01–MP23).
MODALITA_NON_TRACCIATE = {"MP01", "MP04"}  # MP01 contanti, MP04 contanti presso Tesoreria
MODALITA_DUBBIE = {"MP14", "MP22"}         # quietanza erario, trattenuta su somme già riscosse: da decidere a mano


def a_decimale(v) -> Decimal | None:
    """Accetta 60, 60.0, '60,00', '1.234,56', '€ 60,00'."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return Decimal(str(round(float(v), 2))).quantize(Decimal("0.01"))
    if isinstance(v, Decimal):
        return v.quantize(Decimal("0.01"))
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def a_data(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19] if "T" in s else s, fmt).date()
        except ValueError:
            pass
    return None


def a_si_no(v) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().upper()
    if s in ("SI", "SÌ", "S", "X", "1", "VERO", "TRUE", "YES", "Y"):
        return True
    if s in ("NO", "N", "0", "FALSO", "FALSE", ""):
        return False if s else None
    return None


def tracciato_da_testo(s: str | None) -> bool | None:
    """Da 'Contanti' / 'Bonifico' / 'Carta' / codice MPxx."""
    if not s:
        return None
    t = str(s).strip().upper()
    if re.fullmatch(r"MP\d\d", t):
        if t in MODALITA_DUBBIE or not ("MP01" <= t <= "MP23"):
            return None
        return t not in MODALITA_NON_TRACCIATE
    if "CONTANT" in t:
        return False
    if any(k in t for k in ("BONIFIC", "CARTA", "POS", "BANCOMAT", "ASSEGN", "SATISPAY", "PAYPAL", "RID", "SDD", "TRACCIAT", "ELETTRONIC")):
        return True
    return None
