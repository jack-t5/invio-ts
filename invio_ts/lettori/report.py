"""Report 'fatture emesse' esportato da Aruba (.xls / .xlsx / .csv).

I nomi delle colonne sono stimati: andranno confermati con la modalità Struttura.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from ..errori import ErroreApp
from ..modelli import Fattura
from .comune import a_data, a_decimale, tracciato_da_testo
from .tabelle import leggi_righe, norm, trova_intestazione

SINONIMI = {
    "numero": ["numero", "numero documento", "n. documento", "num. documento", "n. fattura", "numero fattura", "n."],
    "data": ["data documento", "data fattura", "data emissione", "data"],
    "cf": ["codice fiscale cliente", "codice fiscale", "cf cliente", "c.f."],
    "totale": ["totale documento", "importo totale", "totale", "importo"],
    "pagamento": ["modalita pagamento", "modalita di pagamento", "pagamento"],
    "tipo": ["tipo documento", "tipologia documento", "tipo"],
}


def leggi_report(path: Path) -> list[Fattura]:
    try:
        righe = leggi_righe(path)
    except Exception:  # noqa: BLE001
        raise ErroreApp("REPORT_ILLEGGIBILE") from None
    i, m = trova_intestazione(righe, SINONIMI, ("numero", "data", "totale"))
    if i is None:
        raise ErroreApp("REPORT_COLONNE")
    out = []
    for riga in righe[i + 1:]:
        def val(campo):
            k = m.get(campo)
            return riga[k] if k is not None and k < len(riga) else None
        numero = val("numero")
        data = a_data(val("data"))
        if numero in (None, "") or data is None:
            continue
        numero = str(numero).strip()
        if numero.endswith(".0"):  # numeri letti come float da Excel
            numero = numero[:-2]
        tipo = norm(val("tipo"))
        f = Fattura(numero=numero, data=data, cf=(str(val("cf")).strip() or None) if val("cf") else None,
                    totale=a_decimale(val("totale")), fonti=["report"],
                    nota_credito=("credito" in tipo or tipo == "td04"))
        f.tracciato = tracciato_da_testo(val("pagamento"))
        f._file.append(str(path))
        out.append(f)
    return out
