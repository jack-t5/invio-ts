"""Lettura generica di fogli .xlsx / .xls / .csv come elenco di righe."""
from __future__ import annotations

import csv
import io
from pathlib import Path


def leggi_righe(path: Path) -> list[list]:
    suf = path.suffix.lower()
    if suf in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        righe = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        return righe
    if suf == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(path))
        sh = wb.sheet_by_index(0)
        righe = []
        for i in range(sh.nrows):
            riga = []
            for j in range(sh.ncols):
                c = sh.cell(i, j)
                if c.ctype == xlrd.XL_CELL_DATE:
                    riga.append(xlrd.xldate.xldate_as_datetime(c.value, wb.datemode))
                else:
                    riga.append(c.value)
            righe.append(riga)
        return righe
    if suf == ".csv":
        testo = path.read_bytes()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                t = testo.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        sep = ";" if t.count(";") >= t.count(",") else ","
        return [r for r in csv.reader(io.StringIO(t), delimiter=sep)]
    raise ValueError("formato")


def norm(s) -> str:
    return " ".join(str(s or "").lower().replace("à", "a").replace("è", "e").replace("ì", "i").split())


def trova_intestazione(righe: list[list], sinonimi: dict[str, list[str]], obbligatori: tuple, max_righe=15):
    """Trova la riga di intestazione e la mappa campo -> indice colonna."""
    for i, riga in enumerate(righe[:max_righe]):
        celle = [norm(c) for c in riga]
        mappa = {}
        for campo, nomi in sinonimi.items():
            for nome in nomi:  # i sinonimi sono in ordine di preferenza
                idx = next((k for k, c in enumerate(celle) if c == nome), None)
                if idx is None:
                    idx = next((k for k, c in enumerate(celle) if nome in c and k not in mappa.values()), None)
                if idx is not None and idx not in mappa.values():
                    mappa[campo] = idx
                    break
        if all(c in mappa for c in obbligatori):
            return i, mappa
    return None, None
