"""Lettura delle fatture elettroniche FatturaPA (FPR12), anche firmate .p7m."""
from __future__ import annotations

import re
import subprocess
from decimal import Decimal
from pathlib import Path

from lxml import etree

from ..errori import ErroreApp
from ..modelli import Fattura
from .comune import a_data, a_decimale, tracciato_da_testo

_PARSER = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False, huge_tree=False, recover=False)
_OPPOSIZIONE = re.compile(r"\boppo(ne|sizione|sto|sta)\b", re.I)


def _contenuto_p7m(path: Path) -> bytes:
    dati = path.read_bytes()
    # 1) openssl di sistema (estrae il contenuto senza verificare la firma)
    for cmd in (["/usr/bin/openssl", "smime", "-verify", "-noverify", "-inform", "DER", "-in", str(path)],
                ["/usr/bin/openssl", "cms", "-verify", "-noverify", "-inform", "DER", "-in", str(path)]):
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=20)
            if r.returncode == 0 and b"FatturaElettronica" in r.stdout:
                return r.stdout
        except Exception:  # noqa: BLE001
            pass
    # 2) ripiego: l'XML è contenuto in chiaro dentro la busta
    try:
        import base64
        if not dati.startswith(b"0"):  # p7m in base64
            dati = base64.b64decode(dati, validate=False)
    except Exception:  # noqa: BLE001
        pass
    i = dati.find(b"<?xml")
    j = dati.rfind(b"FatturaElettronica>")
    if i >= 0 and j > i:
        return dati[i:j + len("FatturaElettronica>")]
    raise ErroreApp("P7M_ILLEGGIBILE")


def _t(nodo, xpath):
    r = nodo.xpath(xpath)
    if not r:
        return None
    v = r[0]
    return (v.text if hasattr(v, "text") else str(v)) or None


def _ln(nome):
    return f"*[local-name()='{nome}']"


def leggi_xml(path: Path) -> list[Fattura]:
    try:
        dati = _contenuto_p7m(path) if path.suffix.lower() == ".p7m" else path.read_bytes()
        radice = etree.fromstring(dati, _PARSER)
    except ErroreApp:
        raise
    except Exception:  # noqa: BLE001
        raise ErroreApp("XML_ILLEGGIBILE") from None
    if etree.QName(radice).localname != "FatturaElettronica":
        raise ErroreApp("XML_NON_FATTURA")

    cess = radice.xpath(f".//{_ln('CessionarioCommittente')}/{_ln('DatiAnagrafici')}")
    cf = (_t(cess[0], f"{_ln('CodiceFiscale')}") or "").strip().upper() or None if cess else None
    # Il Sistema TS vuole il CF di una persona fisica (16 caratteri). Un cliente azienda/ente
    # (solo P.IVA, CF numerico di 11 cifre, o Denominazione al posto di Nome/Cognome) non va inviato.
    non_persona = False
    if cess:
        denominazione = _t(cess[0], f"{_ln('Anagrafica')}/{_ln('Denominazione')}")
        non_persona = (cf is None and bool(_t(cess[0], f"{_ln('IdFiscaleIVA')}/{_ln('IdCodice')}"))) \
            or (cf is not None and cf.isdigit()) or (bool(denominazione) and not (cf and len(cf) == 16))

    fatture = []
    for body in radice.xpath(_ln("FatturaElettronicaBody")):
        g = body.xpath(f"{_ln('DatiGenerali')}/{_ln('DatiGeneraliDocumento')}")
        if not g:
            raise ErroreApp("XML_ILLEGGIBILE")
        g = g[0]
        numero = _t(g, _ln("Numero"))
        data = a_data(_t(g, _ln("Data")))
        if not numero or not data:
            raise ErroreApp("XML_ILLEGGIBILE")
        tipo = _t(g, _ln("TipoDocumento")) or "TD01"
        tot_doc = a_decimale(_t(g, _ln("ImportoTotaleDocumento")))
        bollo = a_decimale(_t(g, f"{_ln('DatiBollo')}/{_ln('ImportoBollo')}")) or Decimal("0")

        # spesa = somma dei riepiloghi, escluse le righe N1 (es. rimborso bollo, anticipazioni).
        # Il contributo integrativo ENPAP (DatiCassaPrevidenziale, TC21) per le regole FatturaPA è già
        # compreso nell'ImponibileImporto del riepilogo con la stessa Natura: non va sommato di nuovo.
        spesa = Decimal("0")
        trovati = False
        nature, con_iva = set(), False
        for r in body.xpath(f"{_ln('DatiBeniServizi')}/{_ln('DatiRiepilogo')}"):
            natura = (_t(r, _ln("Natura")) or "").upper()
            imp = a_decimale(_t(r, _ln("ImponibileImporto"))) or Decimal("0")
            iva = a_decimale(_t(r, _ln("Imposta"))) or Decimal("0")
            if natura.startswith("N1"):
                continue
            if natura:
                nature.add(natura)
            elif (a_decimale(_t(r, _ln("AliquotaIVA"))) or Decimal("0")) > 0:
                con_iva = True
            spesa += imp + iva
            trovati = True
        linee = sum((a_decimale(_t(x, _ln("PrezzoTotale"))) or Decimal("0")
                     for x in body.xpath(f"{_ln('DatiBeniServizi')}/{_ln('DettaglioLinee')}")), Decimal("0"))
        cassa = sum((a_decimale(_t(x, _ln("ImportoContributoCassa"))) or Decimal("0")
                     for x in g.xpath(_ln("DatiCassaPrevidenziale"))), Decimal("0"))
        pagamenti = [a_decimale(x.text) for x in
                     body.xpath(f"{_ln('DatiPagamento')}/{_ln('DettaglioPagamento')}/{_ln('ImportoPagamento')}")]
        pagato = sum((x for x in pagamenti if x is not None), Decimal("0")) if any(pagamenti) else None
        f = Fattura(numero=numero.strip(), data=data, cf=cf, bollo=bollo,
                    nota_credito=(tipo == "TD04"), fonti=["xml"], destinatario_non_persona=non_persona)
        if len(nature) == 1 and not con_iva:
            f.natura = nature.pop()
        if con_iva:
            f.avviso("IVA_APPLICATA")   # prestazione con IVA: di solito non sanitaria (es. formazione)
        f._file.append(str(path))
        f.importi_xml = {"righe": linee, "contributo ENPAP/cassa": cassa, "riepilogo IVA": spesa if trovati else None,
                         "totale documento": tot_doc, "importo pagamento": pagato, "bollo": bollo}
        # Importo da inviare = quanto ha pagato il paziente, bollo escluso. Si usa il totale del documento
        # (è il «totale» che mostra Aruba); se manca, l'importo del pagamento; per ultimo la somma dei riepiloghi.
        # Se le cifre interne della fattura non tornano, la riga diventa arancione.
        candidati = []
        if tot_doc is not None:
            candidati.append(tot_doc - bollo if tot_doc > bollo else tot_doc)
        if pagato is not None:
            candidati.append(pagato - bollo if pagato > bollo else pagato)
        if trovati:
            candidati.append(spesa)
        if candidati:
            f.totale = candidati[0]
            if len(set(candidati)) > 1:
                f.avviso("TOTALE_INCOERENTE")
        if bollo:
            f.avviso("BOLLO_ESCLUSO")

        mps = {(x.text or "").strip().upper() for x in
               body.xpath(f"{_ln('DatiPagamento')}/{_ln('DettaglioPagamento')}/{_ln('ModalitaPagamento')}")} - {""}
        esiti = {tracciato_da_testo(m) for m in mps}
        # più modalità discordanti (es. parte contanti e parte bonifico) o codice dubbio: decide l'utente
        f.tracciato = esiti.pop() if len(esiti) == 1 else None
        if len(mps) > 1 and f.tracciato is None:
            f.avviso("PAGAMENTO_MISTO")
        scad = a_data(_t(body, f"{_ln('DatiPagamento')}/{_ln('DettaglioPagamento')}/{_ln('DataScadenzaPagamento')}"))
        if scad and scad.year > data.year:
            f.avviso("VERIFICA_DATA_PAGAMENTO")

        causali = " ".join(x.text or "" for x in g.xpath(_ln("Causale")))
        if _OPPOSIZIONE.search(causali):
            f.opposizione = True
            f.avviso("OPPOSIZIONE_DA_CAUSALE")

        rif = _t(body, f"{_ln('DatiGenerali')}/{_ln('DatiFattureCollegate')}/{_ln('IdDocumento')}")
        if f.nota_credito and rif:
            f.rif_fattura = rif.strip()
        fatture.append(f)
    if not fatture:
        raise ErroreApp("XML_ILLEGGIBILE")
    return fatture
