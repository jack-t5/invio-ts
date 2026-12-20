"""Excel del blocco cartaceo (modello creato dall'app)."""
from __future__ import annotations

from pathlib import Path

from ..errori import ErroreApp
from ..modelli import Fattura
from .comune import a_data, a_decimale, a_si_no
from .tabelle import leggi_righe, trova_intestazione

COLONNE = ["Numero fattura", "Data fattura", "Data pagamento", "Codice fiscale paziente",
           "Importo totale", "Pagamento tracciato (SI/NO)", "Opposizione (SI/NO)"]

SINONIMI = {
    "numero": ["numero fattura", "numero", "n. fattura"],
    "data": ["data fattura", "data emissione"],
    "data_pag": ["data pagamento", "pagata il"],
    "cf": ["codice fiscale paziente", "codice fiscale", "cf"],
    "totale": ["importo totale", "importo", "totale"],
    "tracciato": ["pagamento tracciato", "tracciato"],
    "opposizione": ["opposizione"],
}


def crea_modello(path: Path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = "Blocco cartaceo"
    ws.append(COLONNE)
    for c in ws[1]:
        c.font = Font(bold=True)
    for col, w in zip("ABCDEFG", (16, 14, 16, 24, 14, 26, 20)):
        ws.column_dimensions[col].width = w
    dv = DataValidation(type="list", formula1='"SI,NO"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("F2:G1000")
    for r in range(2, 1001):
        ws[f"B{r}"].number_format = ws[f"C{r}"].number_format = "DD/MM/YYYY"
        ws[f"E{r}"].number_format = "#,##0.00"
        ws[f"A{r}"].number_format = ws[f"D{r}"].number_format = "@"
    ws.freeze_panes = "A2"
    wb.save(path)


def leggi_cartaceo(path: Path) -> tuple[list[Fattura], list[str]]:
    """Ritorna (fatture, errori). Gli errori sono 'CARTACEO_RIGA riga N'."""
    try:
        righe = leggi_righe(path)
    except Exception:  # noqa: BLE001
        raise ErroreApp("CARTACEO_ILLEGGIBILE") from None
    i, m = trova_intestazione(righe, SINONIMI, ("numero", "data", "totale"))
    if i is None:
        raise ErroreApp("CARTACEO_COLONNE")
    out, errori = [], []
    for n, riga in enumerate(righe[i + 1:], start=i + 2):
        def val(campo):
            k = m.get(campo)
            return riga[k] if k is not None and k < len(riga) else None
        if all(v in (None, "") for v in riga):
            continue
        numero, data = val("numero"), a_data(val("data"))
        totale = a_decimale(val("totale"))
        if numero in (None, "") or data is None or totale is None:
            errori.append(f"CARTACEO_RIGA riga {n}")
            continue
        numero = str(numero).strip()
        if numero.endswith(".0"):
            numero = numero[:-2]
        f = Fattura(numero=numero, data=data, cf=(str(val("cf")).strip() or None) if val("cf") else None,
                    totale=totale, data_pagamento=a_data(val("data_pag")),
                    tracciato=a_si_no(val("tracciato")), opposizione=bool(a_si_no(val("opposizione"))),
                    cartacea=True, fonti=["cartaceo"])
        f._file.append(f"{path}#riga{n}")
        out.append(f)
    return out, errori
