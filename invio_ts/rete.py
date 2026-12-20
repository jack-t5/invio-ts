"""Unico modulo dell'app che usa la rete: invio del file e scarico degli esiti dal Sistema TS.

Parla SOLO con gli indirizzi ufficiali del Sistema TS (vedi HOST_AMMESSI), tramite i web service
documentati nel kit 730P ver. 20240214 (specifiche WS asincrono v2.5 e "IndicazioniTecniche.pdf"):
  - inviaFileMtom: invio dello .zip (MTOM), autenticazione Basic (CF + password Sistema TS),
    pincode cifrato con SanitelCF.cer, cfProprietario IN CHIARO nella richiesta;
  - EsitoInvii / RicevutaPdf / DettaglioErrori: esito, ricevuta PDF e CSV errori dato il protocollo.
Non viene scritto nessun log. Le credenziali non vengono mai incluse nei messaggi di errore.
"""
from __future__ import annotations

import base64
import re
import ssl
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from lxml import etree

from .errori import ErroreApp

HOST_AMMESSI = {"invioss730p.sanita.finanze.it", "invioss730ptest.sanita.finanze.it"}
BASE = {
    "produzione": "https://invioSS730p.sanita.finanze.it",
    "test": "https://invioSS730pTest.sanita.finanze.it",
}
PERCORSI = {
    "invio": "/InvioTelematicoSS730pMtomWeb/InvioTelematicoSS730pMtomPort",
    "esito": "/EsitoStatoInviiWEB/EsitoInvioDatiSpesa730Service",
    "errori": "/EsitoStatoInviiWEB/DettaglioErrori730Service",
    "pdf": "/Ricevute730ServiceWeb/ricevutePdf",
}
NS_INVIO = "http://ejb.invioTelematicoSS730p.sanita.finanze.it/"
NS = {"esito": "http://esitoinvio.p730.sanita.sogei.it/",
      "pdf": "http://ricevutapdf.p730.sanita.sogei.it/",
      "errori": "http://dettaglioerrori.p730.sanita.sogei.it/"}
OPERAZIONE = {"esito": "EsitoInvii", "pdf": "RicevutaPdf", "errori": "DettaglioErrori"}
_PARSER = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False)
_RE_ENVELOPE = re.compile(rb"<([A-Za-z0-9_]+:)?Envelope\b.*?</([A-Za-z0-9_]+:)?Envelope>", re.S)


@dataclass
class Credenziali:
    cf: str          # codice fiscale (= utente del Sistema TS)
    password: str    # password del Sistema TS (non SPID)
    pincode: str     # pincode in chiaro: viene cifrato prima dell'invio


@dataclass
class RicevutaInvio:
    codice: str
    descrizione: str
    protocollo: str
    data: str
    id_errore: str | None

    @property
    def accolto(self) -> bool:
        return self.codice == "000"


STATI_FINALI = {2: "elaborato correttamente", 3: "elaborato con errori o segnalazioni",
                5: "scartato in fase di elaborazione", 9: "scartato in fase di accoglienza"}


@dataclass
class Esito:
    pronto: bool            # False = elaborazione ancora in corso (stato 0/1) o esito non disponibile
    stato: int | None
    descrizione: str
    inviati: int = 0
    accolti: int = 0
    avvisi: int = 0
    errori: int = 0
    codice: str | None = None   # codice dell'esito negativo (es. WS09)

    @property
    def file_scartato(self) -> bool:
        return self.stato in (5, 9)


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class ClientTS:
    def __init__(self, credenziali: Credenziali, cifra, ambiente: str = "produzione", timeout: int = 90):
        if ambiente not in BASE:
            raise ErroreApp("WS_AMBIENTE")
        self.cred = credenziali
        self.cifra = cifra
        self.base = BASE[ambiente]
        self.timeout = timeout
        self._ssl = ssl.create_default_context()
        if ambiente == "test":   # l'ambiente di prova usa una CA di test Sogei, accettata solo lì
            self._ssl = ssl.create_default_context(cafile=str(Path(__file__).parent / "risorse" / "SogeiCATest_solo_ambiente_prova.pem"))

    # -------------------------------------------------------------- trasporto
    def _post(self, chiave: str, corpo: bytes, content_type: str) -> bytes:
        url = self.base + PERCORSI[chiave]
        if (urlparse(url).hostname or "").lower() not in HOST_AMMESSI:   # difesa in profondità
            raise ErroreApp("WS_HOST_NON_AMMESSO")
        auth = base64.b64encode(f"{self.cred.cf}:{self.cred.password}".encode()).decode()
        req = urllib.request.Request(url, data=corpo, method="POST", headers={
            "Content-Type": content_type, "SOAPAction": '""', "Authorization": f"Basic {auth}",
            "MIME-Version": "1.0", "User-Agent": "InvioTS"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ErroreApp("WS_CREDENZIALI") from None
            dati = e.read() if hasattr(e, "read") else b""
            fault = self._fault(dati)
            if fault and "autenticazione" in fault.lower():
                raise ErroreApp("WS_CREDENZIALI") from None
            err = ErroreApp("WS_RIFIUTATO")
            err.dettaglio = f"HTTP {e.code}" + (f" – {fault}" if fault else "")
            raise err from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroreApp("WS_CONNESSIONE") from None

    @staticmethod
    def _envelope(dati: bytes):
        m = _RE_ENVELOPE.search(dati)
        if not m:
            raise ErroreApp("WS_RISPOSTA_ILLEGGIBILE")
        try:
            return etree.fromstring(m.group(0), _PARSER)
        except Exception:  # noqa: BLE001
            raise ErroreApp("WS_RISPOSTA_ILLEGGIBILE") from None

    @classmethod
    def _fault(cls, dati: bytes) -> str | None:
        try:
            env = cls._envelope(dati)
        except ErroreApp:
            return None
        fs = env.xpath("//*[local-name()='faultstring']/text()")
        return fs[0][:300] if fs else None

    @staticmethod
    def _testo(nodo, nome):
        r = nodo.xpath(f".//*[local-name()='{nome}']/text()")
        return r[0].strip() if r else None

    # -------------------------------------------------------------- invio
    def invia_zip(self, zip_path: Path) -> RicevutaInvio:
        zip_path = Path(zip_path)
        nome = zip_path.name
        if not (6 <= len(nome) <= 60 and nome.lower().endswith(".zip") and nome.isascii()):
            raise ErroreApp("WS_NOME_FILE")
        dati_zip = zip_path.read_bytes()
        confine = f"----=_InvioTS_{uuid.uuid4().hex}"
        cid = f"{uuid.uuid4().hex}@inviots"
        envelope = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ejb="{NS_INVIO}">
<soapenv:Header/>
<soapenv:Body>
<ejb:inviaFileMtom>
<nomeFileAllegato>{_xml_escape(nome)}</nomeFileAllegato>
<pincodeInvianteCifrato>{self.cifra(self.cred.pincode)}</pincodeInvianteCifrato>
<datiProprietario><cfProprietario>{_xml_escape(self.cred.cf)}</cfProprietario></datiProprietario>
<opzionale1></opzionale1><opzionale2></opzionale2><opzionale3></opzionale3>
<documento><inc:Include href="cid:{cid}" xmlns:inc="http://www.w3.org/2004/08/xop/include"/></documento>
</ejb:inviaFileMtom>
</soapenv:Body>
</soapenv:Envelope>""".encode("utf-8")
        corpo = b"".join([
            f"--{confine}\r\n".encode(),
            b'Content-Type: application/xop+xml; charset=UTF-8; type="text/xml"\r\n',
            b"Content-Transfer-Encoding: 8bit\r\n",
            b"Content-ID: <rootpart@inviots>\r\n\r\n",
            envelope, b"\r\n",
            f"--{confine}\r\n".encode(),
            b"Content-Type: application/zip\r\n",
            b"Content-Transfer-Encoding: binary\r\n",
            f"Content-ID: <{cid}>\r\n".encode(),
            f'Content-Disposition: attachment; name="{nome}"\r\n\r\n'.encode(),
            dati_zip, b"\r\n",
            f"--{confine}--\r\n".encode(),
        ])
        ct = (f'multipart/related; type="application/xop+xml"; start="<rootpart@inviots>"; '
              f'start-info="text/xml"; boundary="{confine}"')
        env = self._envelope(self._post("invio", corpo, ct))
        fault = env.xpath("//*[local-name()='faultstring']/text()")
        if fault:
            err = ErroreApp("WS_RIFIUTATO")
            err.dettaglio = fault[0][:300]
            raise err
        ret = env.xpath("//*[local-name()='return']")
        if not ret:
            raise ErroreApp("WS_RISPOSTA_ILLEGGIBILE")
        r = ret[0]
        return RicevutaInvio(codice=self._testo(r, "codiceEsito") or "", descrizione=self._testo(r, "descrizioneEsito") or "",
                             protocollo=self._testo(r, "protocollo") or "", data=self._testo(r, "dataAccoglienza") or "",
                             id_errore=self._testo(r, "idErrore"))

    # -------------------------------------------------------------- esiti
    def _richiesta_esiti(self, chiave: str, protocollo: str):
        corpo = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:x="{NS[chiave]}">
<soapenv:Header/>
<soapenv:Body>
<x:{OPERAZIONE[chiave]}>
<DatiInputRichiesta>
<pinCode>{self.cifra(self.cred.pincode)}</pinCode>
<protocollo>{_xml_escape(protocollo)}</protocollo>
<opzionale1></opzionale1><opzionale2></opzionale2><opzionale3></opzionale3>
</DatiInputRichiesta>
</x:{OPERAZIONE[chiave]}>
</soapenv:Body>
</soapenv:Envelope>""".encode("utf-8")
        env = self._envelope(self._post(chiave, corpo, "text/xml; charset=UTF-8"))
        out = env.xpath("//*[local-name()='DatiOutputRichiesta']")
        if not out:
            fault = env.xpath("//*[local-name()='faultstring']/text()")
            err = ErroreApp("WS_RIFIUTATO" if fault else "WS_RISPOSTA_ILLEGGIBILE")
            err.dettaglio = fault[0][:300] if fault else None
            raise err
        return out[0]

    def _negativo(self, out):
        neg = out.xpath(".//*[local-name()='dettaglioEsitoNegativo']")
        if neg:
            return (self._testo(neg[0], "codice") or "", self._testo(neg[0], "descrizione") or "")
        return None

    def esito(self, protocollo: str) -> Esito:
        out = self._richiesta_esiti("esito", protocollo)
        pos = out.xpath(".//*[local-name()='dettagliEsito']")
        if pos:
            d = pos[0]
            n = lambda k: int(self._testo(d, k) or 0)  # noqa: E731
            stato = self._testo(d, "stato")
            st = int(stato) if stato and stato.isdigit() else None
            return Esito(pronto=st in STATI_FINALI, stato=st,
                         descrizione=self._testo(d, "descrizione") or "", inviati=n("nInviati"),
                         accolti=n("nAccolti"), avvisi=n("nWarnings"), errori=n("nErrori"))
        neg = self._negativo(out)
        return Esito(pronto=False, stato=None, codice=neg[0] if neg else None,
                     descrizione=(f"[{neg[0]}] {neg[1]}" if neg else (self._testo(out, "descrizioneEsito") or "")))

    def prova_accesso(self) -> None:
        """Verifica CF, password e pincode senza inviare nulla: chiede l'esito di un protocollo inesistente.
        Risposta attesa con credenziali giuste: WS09 «protocollo non esiste»."""
        e = self.esito("00000000000000000")
        if e.codice == "WS07":
            raise ErroreApp("WS_PINCODE")
        if e.codice not in ("WS09", None) or (e.codice is None and not e.pronto and not e.descrizione):
            err = ErroreApp("WS_RIFIUTATO")
            err.dettaglio = e.descrizione[:300]
            raise err

    def _binario(self, chiave: str, protocollo: str, tag: str) -> bytes | None:
        out = self._richiesta_esiti(chiave, protocollo)
        b = self._testo(out, tag)
        if b:
            return base64.b64decode(b)
        inc = out.xpath(f".//*[local-name()='{tag}']/*[local-name()='Include']")
        if inc:   # risposta MTOM: il contenuto è in una parte separata (non previsto, gestito per sicurezza)
            raise ErroreApp("WS_RISPOSTA_ILLEGGIBILE")
        return None

    def ricevuta_pdf(self, protocollo: str) -> bytes | None:
        return self._binario("pdf", protocollo, "pdf")

    def dettaglio_errori(self, protocollo: str) -> bytes | None:
        return self._binario("errori", protocollo, "csv")
