"""Modalità "Struttura": descrive com'è fatto un file vero SENZA mostrarne i dati.

Ogni valore viene sostituito da un segnaposto ([TESTO 16], [DATA], [IMPORTO], [CF]...).
Restano solo: nomi dei tag XML, codici tecnici FatturaPA (es. TD01, MP05, N2.2),
numeri fattura, parole tipiche delle fatture presenti in un elenco fisso.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from lxml import etree

PAROLE_AMMESSE = set("""
fattura fatture nota note di del della delle dei degli al alla ai a da in con su per e ed il lo la le gli i un una non o
n n. nr nr. n° num num. numero numeri data date totale totali imponibile imposta iva aliquota natura codice codici fiscale
partita p.iva p. c.f. cf descrizione importo importi quantita quantità prezzo unitario contributo integrativo
enpap cassa previdenza bollo virtuale assolta modalita modalità pagamento pagamenti bonifico contanti carta pos
bancomat assegno iban scadenza cliente clienti spett.le spettabile destinatario cedente prestatore cessionario
committente regime forfettario operazione operazioni franchigia art art. comma commi legge l. esente esenzione
prestazione prestazioni sanitaria sanitarie seduta sedute psicologica psicologiche psicoterapia consulenza euro €
pagina pag. documento documenti emesso emessa emesse ai sensi dell dell' ritenuta acconto soggetto soggetta
sistema ts tessera opposizione oppone paziente pazienti trasmissione dati sede indirizzo via cap comune provincia
psicologa psicologo psicoterapeuta dott.ssa dott. dott ordine psicologi albo iscrizione tel. tel email e-mail pec rif
rif. riferimento storno percorso stato sdi invio inviata consegnata scartata tipo tipologia denominazione ragione
sociale nome cognome anno mese giorno incasso incassato pagato pagata saldo residuo id progressivo valuta divisa
riepilogo dettaglio linee linea causale note sezionale registro protocollo esito ricevuta xml pdf
""".split())

# tag FatturaPA il cui valore è un codice tecnico, non un dato personale
TAG_CODICI = {"TipoDocumento", "ModalitaPagamento", "Natura", "RegimeFiscale", "TipoCassa", "FormatoTrasmissione",
              "CondizioniPagamento", "Divisa", "BolloVirtuale", "AlCassa", "AliquotaIVA", "IdPaese", "Nazione",
              "Numero", "EsigibilitaIVA", "SoggettoEmittente", "TipoRitenuta", "RiferimentoAmministrazione"}
_CODICE_TECNICO = re.compile(r"^(TD\d\d|MP\d\d|TP\d\d|TC\d\d|RF\d\d|N\d(\.\d)?|FPR12|FPA12|EUR|IT|SI|NO|[A-Z]{2})$")

_RE_CF = re.compile(r"^[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]$", re.I)
_RE_DATA = re.compile(r"^\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}(T[\d:.+Z\-]+)?$")
_RE_IMPORTO = re.compile(r"^[€]?-?[\d.]*\d[.,]\d{2}[€]?$")
_RE_NUM = re.compile(r"^\d+$")


def segnaposto_valore(v) -> str:
    if v is None:
        return "[VUOTO]"
    s = str(v).strip()
    if not s:
        return "[VUOTO]"
    if _RE_CF.match(s):
        return "[CF]"
    if _RE_DATA.match(s) or type(v).__name__ in ("datetime", "date"):
        return "[DATA]"
    if _RE_IMPORTO.match(s) or isinstance(v, float):
        return "[IMPORTO]"
    if _RE_NUM.match(s) or isinstance(v, int):
        return f"[NUMERO {len(s)}]"
    if re.fullmatch(r"\d{11}", s):
        return "[PIVA]"
    return f"[TESTO {len(s)}]"


def anonimizza_testo(riga: str) -> str:
    out = []
    for tok in riga.split():
        t = tok.lower().strip(",;:()[]\"'")
        if t in PAROLE_AMMESSE or re.fullmatch(r"[-–—_/|.:€%*]+", tok):
            out.append(tok)
        else:
            out.append(segnaposto_valore(tok.strip(",;:()[]\"'")))
    return " ".join(out)


# ------------------------------------------------------------------ XML

def _struttura_xml(radice, livello=0, righe=None):
    righe = [] if righe is None else righe
    nome = etree.QName(radice).localname
    attr = " ".join(f'{etree.QName(k).localname}="[..]"' for k in radice.attrib)
    figli = [c for c in radice if isinstance(c.tag, str)]
    rientro = "  " * livello
    if figli:
        righe.append(f"{rientro}<{nome}{(' ' + attr) if attr else ''}>")
        for c in figli:
            _struttura_xml(c, livello + 1, righe)
        righe.append(f"{rientro}</{nome}>")
    else:
        testo = (radice.text or "").strip()
        if nome in TAG_CODICI and (_CODICE_TECNICO.match(testo) or nome == "Numero" or re.fullmatch(r"\d+\.\d{2}", testo)):
            val = testo
        else:
            val = segnaposto_valore(testo)
        righe.append(f"{rientro}<{nome}>{val}</{nome}>")
    return righe


def _percorsi(radice, base=""):
    p = f"{base}/{etree.QName(radice).localname}"
    yield p
    for c in radice:
        if isinstance(c.tag, str):
            yield from _percorsi(c, p)


# ------------------------------------------------------------------ principale

def genera_struttura(cartella: Path, max_esempi: int = 2) -> str:
    from .lettori.fatturapa import _contenuto_p7m, _PARSER
    from .lettori.pdf import testo_pdf
    from .lettori.tabelle import leggi_righe

    file = sorted(p for p in Path(cartella).rglob("*") if p.is_file() and not p.name.startswith((".", "~$")))
    est = Counter((p.suffix.lower() or "(nessuna)") for p in file)
    out = ["STRUTTURA DEI FILE (nessun dato reale: tutti i valori sono segnaposto)",
           f"File trovati: {len(file)} -> " + ", ".join(f"{k}: {v}" for k, v in sorted(est.items())), ""]

    xmls = [p for p in file if p.suffix.lower() == ".xml" or p.name.lower().endswith(".xml.p7m")]
    if xmls:
        conta = Counter()
        esempi = []
        illeggibili = 0
        for p in xmls:
            try:
                dati = _contenuto_p7m(p) if p.suffix.lower() == ".p7m" else p.read_bytes()
                r = etree.fromstring(dati, _PARSER)
            except Exception:  # noqa: BLE001
                illeggibili += 1
                continue
            conta.update(set(_percorsi(r)))
            if len(esempi) < max_esempi:
                esempi.append(_struttura_xml(r))
        out.append(f"=== XML: {len(xmls)} file ({sum(1 for p in xmls if p.suffix.lower()=='.p7m')} firmati .p7m, {illeggibili} illeggibili)")
        out.append("Percorsi dei tag e in quanti file compaiono:")
        out += [f"  {n:4d}  {k}" for k, n in sorted(conta.items())]
        for i, e in enumerate(esempi, 1):
            out += ["", f"--- Esempio XML {i}:"] + e
        out.append("")

    tab = [p for p in file if p.suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv")]
    for i, p in enumerate(tab, 1):
        out.append(f"=== Foglio {i} ({p.suffix.lower()})")
        try:
            righe = leggi_righe(p)
        except Exception:  # noqa: BLE001
            out.append("  [STRUTTURA_FILE_SALTATO] non leggibile")
            continue
        out.append(f"  righe: {len(righe)}, colonne max: {max((len(r) for r in righe), default=0)}")
        for n, r in enumerate(righe[:6], 1):
            celle = []
            for c in r:
                if isinstance(c, str) and not any(ch.isdigit() for ch in c):
                    celle.append(anonimizza_testo(c) or "[VUOTO]")
                else:
                    celle.append(segnaposto_valore(c))
            out.append(f"  riga {n}: " + " | ".join(celle))
        out.append("")

    pdfs = [p for p in file if p.suffix.lower() == ".pdf"]
    if pdfs:
        pagine = Counter()
        esempi = []
        for p in pdfs:
            try:
                testo, n = testo_pdf(p)
            except Exception:  # noqa: BLE001
                pagine["illeggibile"] += 1
                continue
            pagine[n] += 1
            if len(esempi) < max_esempi:
                esempi.append([anonimizza_testo(r) for r in testo.splitlines() if r.strip()])
        out.append(f"=== PDF: {len(pdfs)} file; pagine per file: " + ", ".join(f"{k} pag.: {v} file" for k, v in sorted(pagine.items(), key=str)))
        for i, e in enumerate(esempi, 1):
            out += [f"--- Esempio PDF {i}:"] + [f"  {r}" for r in e] + [""]
    return "\n".join(out)
