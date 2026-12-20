"""PDF delle fatture: solo come ultima risorsa, quando manca l'XML."""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from ..errori import ErroreApp
from ..modelli import Fattura
from .comune import a_data, a_decimale, tracciato_da_testo

_RE_NUM = re.compile(r"(NOTA\s+DI\s+CREDITO|FATTURA)\s*(?:N\.?|N°|NUM(?:ERO)?\.?)\s*:?\s*([A-Z0-9][A-Z0-9 /._\-]{0,24}?)\s*(?:DEL\b|$)", re.I | re.M)
_RE_DATA = re.compile(r"\bDATA\b[^\d\n]{0,15}(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4})", re.I)
_RE_DEL = re.compile(r"\bDEL\s+(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4})", re.I)
_RE_CF = re.compile(r"\b([A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z])\b")
_RE_TOT = re.compile(r"TOTALE(?:\s+(?:DOCUMENTO|FATTURA|DA\s+PAGARE))?\s*[:€]?\s*€?\s*([\d.]+,\d{2})", re.I)
_RE_BOLLO = re.compile(r"bollo[^\n]*?\n?\s*€?\s*(\d+,\d{2})", re.I)
_RE_RIF = re.compile(r"Rif\.?\s*fattura\s*(?:n\.?)?\s*([A-Z0-9][A-Z0-9 /._\-]{0,20})", re.I)
_RE_OPP = re.compile(r"\boppo(ne|sizione)\b", re.I)


def testo_pdf(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader
    r = PdfReader(str(path))
    return "\n".join((p.extract_text() or "") for p in r.pages), len(r.pages)


def leggi_pdf(path: Path, cf_emittente: str | None = None) -> list[Fattura]:
    try:
        testo, _ = testo_pdf(path)
    except Exception:  # noqa: BLE001
        raise ErroreApp("PDF_ILLEGGIBILE") from None
    mn = _RE_NUM.search(testo)
    if not mn:
        raise ErroreApp("PDF_DATI_INCOMPLETI")
    numero = mn.group(2).strip()
    nota = mn.group(1).upper().startswith("NOTA")
    md = _RE_DEL.search(testo[mn.start():mn.end() + 20]) or _RE_DATA.search(testo)
    data = a_data(md.group(1)) if md else None
    if not data:
        raise ErroreApp("PDF_DATI_INCOMPLETI", numero)
    cfs = [c for c in _RE_CF.findall(testo) if c != (cf_emittente or "").upper()]
    bollo = Decimal("0")
    mb = _RE_BOLLO.search(testo)
    if mb:
        bollo = a_decimale(mb.group(1)) or Decimal("0")
    mt = _RE_TOT.search(testo)
    totale = a_decimale(mt.group(1)) if mt else None
    if totale is not None and bollo:
        totale -= bollo
    f = Fattura(numero=numero, data=data, cf=cfs[0] if cfs else None, totale=totale, bollo=bollo,
                nota_credito=nota, fonti=["pdf"])
    f._file.append(str(path))
    f.tracciato = _tracciato_pdf(testo)
    if f.tracciato is None and re.search(r"\bcontanti\b", testo, re.I):
        f.avviso("PAGAMENTO_MISTO")
    if bollo:
        f.avviso("BOLLO_ESCLUSO")
    if _RE_OPP.search(testo):
        f.opposizione = True
        f.avviso("OPPOSIZIONE_DA_CAUSALE")
    if nota:
        mr = _RE_RIF.search(testo)
        if mr:
            f.rif_fattura = mr.group(1).strip()
    if not f.cf or f.totale is None:
        f.avviso("PDF_DATI_INCOMPLETI")
    return [f]


def _tracciato_pdf(testo: str):
    """Modalità di pagamento dal PDF. Decide solo se è univoca: se compaiono sia parole da contanti sia
    da pagamento tracciato (es. una frase fissa in fondo alla pagina), lascia decidere all'utente."""
    contanti = bool(re.search(r"\bcontant[ie]\b|\bMP01\b", testo, re.I))
    tracciato = bool(re.search(r"\bbonific\w*|\bcarta di (credito|debito)\b|\bPOS\b|\bbancomat\b|\bassegn\w*|"
                               r"\bpaypal\b|\bsatispay\b|\bMP(0[2-9]|1\d|2[0-3])\b", testo, re.I))
    if contanti and not tracciato:
        return False
    if tracciato and not contanti:
        return True
    return None
