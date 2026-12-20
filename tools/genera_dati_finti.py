"""Genera le fatture FINTE di test in test_data/.

Tutti i dati qui sono inventati: emittente con P.IVA e CF marcati come finti,
pazienti inesistenti con codici fiscali costruiti apposta (carattere di
controllo corretto, tranne il caso di test "CF non valido").

Uso:  .venv/bin/python tools/genera_dati_finti.py
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "test_data"
PREFISSO = "Fattura di esempio"

# ---------------------------------------------------------------- codici

_DISPARI = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                    [1, 0, 5, 7, 9, 13, 15, 17, 19, 21] +
                    [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]))
_PARI = {**{str(i): i for i in range(10)}, **{c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}}
_MESI = "ABCDEHLMPRST"


def carattere_controllo_cf(primi15: str) -> str:
    s = sum((_DISPARI if i % 2 == 0 else _PARI)[c] for i, c in enumerate(primi15.upper()))
    return chr(ord("A") + s % 26)


def _consonanti(s): return [c for c in s.upper() if c.isalpha() and c not in "AEIOU"]
def _vocali(s): return [c for c in s.upper() if c in "AEIOU"]


def _codice_cognome(c):
    return "".join((_consonanti(c) + _vocali(c) + ["X"] * 3)[:3])


def _codice_nome(n):
    cons = _consonanti(n)
    if len(cons) >= 4:
        cons = [cons[0], cons[2], cons[3]]
    return "".join((cons + _vocali(n) + ["X"] * 3)[:3])


def codice_fiscale(cognome, nome, nascita: date, femmina: bool, comune="H501") -> str:
    giorno = nascita.day + (40 if femmina else 0)
    base = f"{_codice_cognome(cognome)}{_codice_nome(nome)}{nascita.year % 100:02d}{_MESI[nascita.month - 1]}{giorno:02d}{comune}"
    return base + carattere_controllo_cf(base)


def partita_iva(primi10: str) -> str:
    s = 0
    for i, ch in enumerate(primi10):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        s += d
    return primi10 + str((10 - s % 10) % 10)


# ---------------------------------------------------------------- dati

EMITTENTE = {
    "nome": "Paola", "cognome": "Provaroli",
    "piva": partita_iva("9999999999"),                       # FINTA
    "cf": codice_fiscale("Provaroli", "Paola", date(1980, 1, 1), True),  # FINTO
    "indirizzo": "Via dei Dati Finti 1", "cap": "00100", "comune": "Roma", "prov": "RM",
    "albo": "Ordine degli Psicologi del Lazio n. 00000 (FINTO)",
}

PAZIENTI = {
    "A": ("Verdolini", "Giulia", date(1985, 3, 12), True),
    "B": ("Fintini", "Marco", date(1978, 11, 2), False),
    "C": ("Provetti", "Elena", date(1992, 7, 25), True),
    "D": ("Inventato", "Luca", date(1969, 5, 30), False),
    "E": ("Esempini", "Sara", date(2001, 9, 9), True),
    "F": ("Simulati", "Paolo", date(1958, 12, 17), False),
}


def cf_paziente(k):
    c, n, d, f = PAZIENTI[k]
    return codice_fiscale(c, n, d, f)


def cf_non_valido(k):
    cf = cf_paziente(k)
    sbagliato = "A" if cf[-1] != "A" else "B"
    return cf[:-1] + sbagliato


D = Decimal
CENT = D("0.01")


def scorpora(totale: Decimal):
    """Totale comprensivo ENPAP 2% -> (imponibile, contributo)."""
    imponibile = (totale / D("1.02")).quantize(CENT, ROUND_HALF_UP)
    return imponibile, totale - imponibile


MP = {"contanti": "MP01", "bonifico": "MP05", "carta": "MP08"}


@dataclass
class Fattura:
    numero: str
    data: date
    paziente: str
    totale: Decimal          # comprensivo ENPAP, escluso bollo
    pagamento: str           # contanti / bonifico / carta
    data_pagamento: date | None = None   # solo informativa (scadenza nel XML)
    bollo: bool = False
    opposizione: bool = False
    cf_errato: bool = False
    tipo: str = "TD01"       # TD04 = nota di credito
    rif_fattura: str | None = None
    descrizione: str = "Seduta di consulenza psicologica"
    formati: tuple = ("xml", "pdf", "report")
    note_test: list = field(default_factory=list)

    @property
    def cf(self):
        return cf_non_valido(self.paziente) if self.cf_errato else cf_paziente(self.paziente)

    @property
    def nome_paziente(self):
        c, n, *_ = PAZIENTI[self.paziente]
        return n, c


FATTURE = [
    Fattura("FNN 1", date(2026, 1, 15), "A", D("60.00"), "carta", note_test=["seduta 60 € con ENPAP incluso (58,82 + 1,18)", "tracciato SI (carta)"]),
    Fattura("FNN 2", date(2026, 2, 3), "B", D("60.00"), "contanti", note_test=["tracciato NO (contanti)", "nel report il totale è diverso (59,00): differenza tra fonti"]),
    Fattura("FNN 3", date(2026, 3, 10), "A", D("60.00"), "bonifico", note_test=["tracciato SI (bonifico)", "XML duplicato: due file con lo stesso numero"]),
    Fattura("FNN 4", date(2026, 4, 20), "C", D("750.00"), "bonifico", bollo=True, descrizione="Percorso di 12 sedute di psicoterapia", note_test=["percorso 750 € con marca da bollo 2 €"]),
    Fattura("FNN 5", date(2026, 5, 6), "D", D("60.00"), "carta", opposizione=True, note_test=["paziente con opposizione: CF da non inviare"]),
    Fattura("FNN 6", date(2026, 6, 11), "E", D("60.00"), "carta", cf_errato=True, note_test=["codice fiscale non valido (carattere di controllo errato)"]),
    Fattura("FNN 7", date(2026, 7, 2), "F", D("60.00"), "contanti", formati=("pdf", "report"), note_test=["solo PDF + report, manca l'XML"]),
    Fattura("FNN 8", date(2026, 9, 14), "B", D("60.00"), "bonifico", note_test=["fattura stornata dalla nota di credito FNN 9"]),
    Fattura("FNN 9", date(2026, 9, 20), "B", D("60.00"), "bonifico", tipo="TD04", rif_fattura="FNN 8", descrizione="Storno integrale fattura FNN 8 (seduta non svolta)", note_test=["nota di credito TD04 che annulla FNN 8"]),
    Fattura("FNN 10", date(2026, 12, 18), "C", D("60.00"), "bonifico", data_pagamento=date(2027, 1, 8), note_test=["fattura di dicembre 2026 pagata a gennaio 2027: NON va nell'invio 2026"]),
    Fattura("FNN 11", date(2026, 10, 5), "E", D("60.00"), "carta", formati=("report",), note_test=["presente solo nel report (né XML né PDF)"]),
]

# blocco cartaceo: (numero, data fattura, data pagamento, paziente, totale, tracciato, opposizione, note)
CARTACEO = [
    ("1/2026", date(2026, 1, 20), date(2026, 1, 20), "F", D("60.00"), "NO", "NO", None, ["cartaceo, contanti"]),
    ("2/2026", date(2026, 2, 17), date(2026, 2, 17), "D", D("60.00"), "SI", "SI", None, ["cartaceo con opposizione"]),
    ("3/2026", date(2026, 3, 24), date(2026, 3, 24), "A", D("60.00"), "SI", "NO", None, ["cartaceo duplicato: riga ripetuta"]),
    ("3/2026", date(2026, 3, 24), date(2026, 3, 24), "A", D("60.00"), "SI", "NO", None, ["(seconda riga identica)"]),
    ("4/2026", date(2026, 4, 28), date(2026, 4, 28), "E", D("60.00"), "SI", "NO", "errato", ["cartaceo con CF non valido"]),
    ("5/2026", date(2026, 12, 22), date(2027, 1, 12), "B", D("60.00"), "SI", "NO", None, ["cartaceo dicembre 2026 pagato gennaio 2027: escluso dal 2026"]),
    ("6/2026", date(2026, 11, 4), date(2026, 11, 2), "C", D("60.00"), "SI", "NO", None, ["pagato 2 giorni prima della fattura: serve flagPagamentoAnticipato=1"]),
]

# ---------------------------------------------------------------- XML FatturaPA


def xml_fattura(f: Fattura, progressivo: int) -> str:
    e = EMITTENTE
    imp, enpap = scorpora(f.totale)
    nome, cognome = f.nome_paziente
    bollo = D("2.00") if f.bollo else D("0")
    tot_doc = f.totale + bollo
    scad = (f.data_pagamento or f.data).isoformat()
    causale = ""
    if f.opposizione:
        causale = "<Causale>Il paziente si oppone alla trasmissione dei dati al Sistema TS</Causale>"
    rif = ""
    if f.rif_fattura:
        rif = f"<DatiFattureCollegate><IdDocumento>{escape(f.rif_fattura)}</IdDocumento></DatiFattureCollegate>"
    dati_bollo = "<DatiBollo><BolloVirtuale>SI</BolloVirtuale><ImportoBollo>2.00</ImportoBollo></DatiBollo>" if f.bollo else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- DATI FINTI PER TEST: emittente, P.IVA, codici fiscali e pazienti sono inventati -->
<p:FatturaElettronica xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2" xmlns:ds="http://www.w3.org/2000/09/xmldsig#" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" versione="FPR12">
  <FatturaElettronicaHeader>
    <DatiTrasmissione>
      <IdTrasmittente><IdPaese>IT</IdPaese><IdCodice>{e['cf']}</IdCodice></IdTrasmittente>
      <ProgressivoInvio>{progressivo:05d}</ProgressivoInvio>
      <FormatoTrasmissione>FPR12</FormatoTrasmissione>
      <CodiceDestinatario>0000000</CodiceDestinatario>
    </DatiTrasmissione>
    <CedentePrestatore>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>{e['piva']}</IdCodice></IdFiscaleIVA>
        <CodiceFiscale>{e['cf']}</CodiceFiscale>
        <Anagrafica><Nome>{e['nome']}</Nome><Cognome>{e['cognome']}</Cognome></Anagrafica>
        <AlboProfessionale>Psicologi</AlboProfessionale>
        <RegimeFiscale>RF19</RegimeFiscale>
      </DatiAnagrafici>
      <Sede><Indirizzo>{e['indirizzo']}</Indirizzo><CAP>{e['cap']}</CAP><Comune>{e['comune']}</Comune><Provincia>{e['prov']}</Provincia><Nazione>IT</Nazione></Sede>
    </CedentePrestatore>
    <CessionarioCommittente>
      <DatiAnagrafici>
        <CodiceFiscale>{f.cf}</CodiceFiscale>
        <Anagrafica><Nome>{nome}</Nome><Cognome>{cognome}</Cognome></Anagrafica>
      </DatiAnagrafici>
      <Sede><Indirizzo>Via Inventata 10</Indirizzo><CAP>00100</CAP><Comune>Roma</Comune><Provincia>RM</Provincia><Nazione>IT</Nazione></Sede>
    </CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali>
      <DatiGeneraliDocumento>
        <TipoDocumento>{f.tipo}</TipoDocumento>
        <Divisa>EUR</Divisa>
        <Data>{f.data.isoformat()}</Data>
        <Numero>{escape(f.numero)}</Numero>
        {dati_bollo}
        <DatiCassaPrevidenziale>
          <TipoCassa>TC21</TipoCassa>
          <AlCassa>2.00</AlCassa>
          <ImportoContributoCassa>{enpap}</ImportoContributoCassa>
          <ImponibileCassa>{imp}</ImponibileCassa>
          <AliquotaIVA>0.00</AliquotaIVA>
          <Natura>N2.2</Natura>
        </DatiCassaPrevidenziale>
        <ImportoTotaleDocumento>{tot_doc}</ImportoTotaleDocumento>
        {causale}
      </DatiGeneraliDocumento>
      {rif}
    </DatiGenerali>
    <DatiBeniServizi>
      <DettaglioLinee>
        <NumeroLinea>1</NumeroLinea>
        <Descrizione>{escape(f.descrizione)}</Descrizione>
        <Quantita>1.00</Quantita>
        <PrezzoUnitario>{imp}</PrezzoUnitario>
        <PrezzoTotale>{imp}</PrezzoTotale>
        <AliquotaIVA>0.00</AliquotaIVA>
        <Natura>N2.2</Natura>
      </DettaglioLinee>
      <DatiRiepilogo>
        <AliquotaIVA>0.00</AliquotaIVA>
        <Natura>N2.2</Natura>
        <ImponibileImporto>{f.totale}</ImponibileImporto>
        <Imposta>0.00</Imposta>
        <RiferimentoNormativo>Operazione in franchigia da IVA ai sensi dell'art. 1, commi 54-89, L. 190/2014 (regime forfettario)</RiferimentoNormativo>
      </DatiRiepilogo>
    </DatiBeniServizi>
    <DatiPagamento>
      <CondizioniPagamento>TP02</CondizioniPagamento>
      <DettaglioPagamento>
        <ModalitaPagamento>{MP[f.pagamento]}</ModalitaPagamento>
        <DataScadenzaPagamento>{scad}</DataScadenzaPagamento>
        <ImportoPagamento>{tot_doc}</ImportoPagamento>
      </DettaglioPagamento>
    </DatiPagamento>
  </FatturaElettronicaBody>
</p:FatturaElettronica>
"""


# ---------------------------------------------------------------- PDF


def fmt_eur(x: Decimal) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def pdf_fattura(f: Fattura, path: Path):
    e = EMITTENTE
    imp, enpap = scorpora(f.totale)
    nome, cognome = f.nome_paziente
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"{PREFISSO} - {f.numero}")
    W, H = A4
    y = H - 20 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(20 * mm, y, f"Dott.ssa {e['nome']} {e['cognome']}")
    c.setFont("Helvetica", 9)
    for riga in ["Psicologa - Psicoterapeuta", e["albo"], f"{e['indirizzo']} - {e['cap']} {e['comune']} ({e['prov']})",
                 f"P.IVA {e['piva']} (FINTA)  -  C.F. {e['cf']} (FINTO)"]:
        y -= 5 * mm
        c.drawString(20 * mm, y, riga)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20 * mm, 30 * mm, "DOCUMENTO FINTO GENERATO PER TEST - NON VALIDO AI FINI FISCALI")

    c.setFont("Helvetica-Bold", 11)
    titolo = "NOTA DI CREDITO" if f.tipo == "TD04" else "FATTURA"
    c.drawString(120 * mm, H - 20 * mm, f"{titolo} N. {f.numero}")
    c.setFont("Helvetica", 10)
    c.drawString(120 * mm, H - 26 * mm, f"Data: {f.data.strftime('%d/%m/%Y')}")
    if f.rif_fattura:
        c.drawString(120 * mm, H - 32 * mm, f"Rif. fattura {f.rif_fattura}")

    y = H - 60 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Spett.le")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, y - 5 * mm, f"{nome} {cognome}")
    c.drawString(20 * mm, y - 10 * mm, "Via Inventata 10 - 00100 Roma (RM)")
    c.drawString(20 * mm, y - 15 * mm, f"C.F. {f.cf}")

    y = H - 95 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Descrizione")
    c.drawRightString(190 * mm, y, "Importo")
    c.line(20 * mm, y - 2 * mm, 190 * mm, y - 2 * mm)
    c.setFont("Helvetica", 10)
    righe = [(f.descrizione, imp), ("Contributo integrativo ENPAP 2%", enpap)]
    if f.bollo:
        righe.append(("Imposta di bollo assolta in modo virtuale", D("2.00")))
    for testo, val in righe:
        y -= 7 * mm
        c.drawString(20 * mm, y, testo)
        c.drawRightString(190 * mm, y, fmt_eur(val))
    y -= 4 * mm
    c.line(120 * mm, y, 190 * mm, y)
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 11)
    c.drawString(120 * mm, y, "TOTALE")
    c.drawRightString(190 * mm, y, fmt_eur(f.totale + (D("2.00") if f.bollo else 0)))

    c.setFont("Helvetica", 8.5)
    y -= 15 * mm
    for riga in ["Operazione in franchigia da IVA ai sensi dell'art. 1, commi 54-89, L. 190/2014 (regime forfettario).",
                 "Prestazione sanitaria esente da IVA. Compenso non soggetto a ritenuta d'acconto.",
                 f"Modalità di pagamento: {f.pagamento}."]:
        c.drawString(20 * mm, y, riga)
        y -= 5 * mm
    if f.opposizione:
        c.drawString(20 * mm, y, "Il paziente si oppone alla trasmissione dei dati al Sistema Tessera Sanitaria.")
    c.showPage()
    c.save()


# ---------------------------------------------------------------- report Aruba

REPORT_COLONNE = ["Tipo documento", "Numero", "Data", "Cliente", "Partita IVA cliente", "Codice fiscale cliente",
                  "Imponibile", "IVA", "Totale documento", "Modalità pagamento", "Stato", "Data invio SdI"]


def report_xlsx(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Fatture emesse"
    ws.append(["DATI FINTI PER TEST"])
    ws.append(REPORT_COLONNE)
    for cell in ws[2]:
        cell.font = Font(bold=True)
    for f in FATTURE:
        if "report" not in f.formati:
            continue
        nome, cognome = f.nome_paziente
        totale = f.totale + (D("2.00") if f.bollo else 0)
        if f.numero == "FNN 2":
            totale = D("59.00")  # differenza voluta rispetto all'XML
        tipo = "Nota di credito" if f.tipo == "TD04" else "Fattura"
        ws.append([tipo, f.numero, f.data, f"{cognome} {nome}", "", f.cf, float(f.totale), 0.0, float(totale),
                   {"contanti": "Contanti", "bonifico": "Bonifico", "carta": "Carta di pagamento"}[f.pagamento],
                   "Consegnata", f.data])
    for row in ws.iter_rows(min_row=3):
        for cell in (row[2], row[11]):
            cell.number_format = "DD/MM/YYYY"
    wb.save(path)


# ---------------------------------------------------------------- cartaceo

CARTACEO_COLONNE = ["Numero fattura", "Data fattura", "Data pagamento", "Codice fiscale paziente",
                    "Importo totale", "Pagamento tracciato (SI/NO)", "Opposizione (SI/NO)"]


def cartaceo_xlsx(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Blocco cartaceo"
    ws.append(CARTACEO_COLONNE)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for num, dfatt, dpag, paz, tot, tracc, opp, cf_mod, _ in CARTACEO:
        cf = cf_non_valido(paz) if cf_mod == "errato" else cf_paziente(paz)
        ws.append([num, dfatt, dpag, cf, float(tot), tracc, opp])
    for row in ws.iter_rows(min_row=2):
        row[1].number_format = row[2].number_format = "DD/MM/YYYY"
        row[4].number_format = "#,##0.00"
    wb.save(path)


# ---------------------------------------------------------------- risultato atteso


def atteso():
    """Cosa deve fare l'app su questi dati (per i test della Fase 4)."""
    casi = {}
    for f in FATTURE:
        casi[f.numero] = {"fonte": f.formati, "note": f.note_test}
    for num, *_, note in CARTACEO:
        casi.setdefault(num, {"fonte": ["cartaceo"], "note": []})["note"] += note
    return {
        "anno": 2026,
        "emittente_piva": EMITTENTE["piva"],
        "emittente_cf": EMITTENTE["cf"],
        "da_inviare": {
            "FNN1": {"importo": "60.00", "tracciato": "SI", "opposizione": False},
            "FNN2": {"importo": "60.00", "tracciato": "NO", "opposizione": False, "avviso": "DIFFERENZA_FONTI"},
            "FNN3": {"importo": "60.00", "tracciato": "SI", "opposizione": False, "avviso": "DUPLICATO_ELIMINATO"},
            "FNN4": {"importo": "750.00", "tracciato": "SI", "opposizione": False, "avviso": "BOLLO_ESCLUSO"},
            "FNN5": {"importo": "60.00", "tracciato": "SI", "opposizione": True},
            "FNN7": {"importo": "60.00", "tracciato": "NO", "opposizione": False, "avviso": "FONTE_PDF"},
            "FNN11": {"importo": "60.00", "tracciato": "SI", "opposizione": False, "avviso": "FONTE_SOLO_REPORT"},
            "1/2026": {"importo": "60.00", "tracciato": "NO", "opposizione": False},
            "2/2026": {"importo": "60.00", "tracciato": "SI", "opposizione": True},
            "3/2026": {"importo": "60.00", "tracciato": "SI", "opposizione": False, "avviso": "DUPLICATO_ELIMINATO"},
            "6/2026": {"importo": "60.00", "tracciato": "SI", "opposizione": False, "pagamento_anticipato": True},
        },
        "esclusi": {
            "FNN6": "CF_NON_VALIDO",
            "4/2026": "CF_NON_VALIDO",
            "FNN8": "STORNATA_DA_NOTA_CREDITO",
            "FNN9": "NOTA_DI_CREDITO",
            "FNN10": "PAGATA_ALTRO_ANNO (dopo correzione data pagamento al 08/01/2027)",
            "5/2026": "PAGATA_ALTRO_ANNO",
        },
        "casi": casi,
        "nota_enpap": "importi qui al lordo ENPAP (60,00); da riallineare se si decide di inviare 58,82",
    }


# ---------------------------------------------------------------- main


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "xml").mkdir(parents=True)
    (OUT / "pdf").mkdir()
    for i, f in enumerate(FATTURE, start=1):
        if "xml" in f.formati:
            (OUT / "xml" / f"{PREFISSO} - {f.numero}.xml").write_text(xml_fattura(f, i), encoding="utf-8")
        if "pdf" in f.formati:
            pdf_fattura(f, OUT / "pdf" / f"{PREFISSO} - {f.numero}.pdf")
    # duplicato voluto: stessa fattura FNN 3 esportata due volte con nome diverso
    dup = next(f for f in FATTURE if f.numero == "FNN 3")
    (OUT / "xml" / f"{PREFISSO} - {dup.numero} (copia).xml").write_text(xml_fattura(dup, 99), encoding="utf-8")
    report_xlsx(OUT / f"{PREFISSO} - report fatture emesse 2026.xlsx")
    cartaceo_xlsx(OUT / f"{PREFISSO} - blocco cartaceo 2026.xlsx")
    (OUT / "atteso.json").write_text(json.dumps(atteso(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("Generati:", sum(1 for _ in OUT.rglob("*") if _.is_file()), "file in", OUT)


if __name__ == "__main__":
    main()
