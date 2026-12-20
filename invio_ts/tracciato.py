"""Costruzione dell'XML per il Sistema TS, cifratura, validazione XSD e creazione dello .zip.

Riferimenti: NOTE_TRACCIATO.md (schema 730_precompilata.xsd, kit 20240214).
"""
from __future__ import annotations

import base64
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from lxml import etree

from .codici import cf_valido, normalizza_cf, piva_valida
from .errori import ErroreApp

RISORSE = Path(__file__).resolve().parent / "risorse"
XSD = RISORSE / "730_precompilata.xsd"
CERT = RISORSE / "SanitelCF.cer"
MAX_ZIP = 5 * 1024 * 1024
_PARSER = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False)


# ------------------------------------------------------------------ cifratura

class Cifratore:
    def __init__(self, percorso_cert: str | Path | None = None, adesso: datetime | None = None):
        from cryptography import x509
        try:
            dati = Path(percorso_cert or CERT).read_bytes()
            cert = x509.load_pem_x509_certificate(dati) if b"BEGIN CERTIFICATE" in dati else x509.load_der_x509_certificate(dati)
        except Exception:  # noqa: BLE001
            raise ErroreApp("CERTIFICATO_ILLEGGIBILE") from None
        try:
            scadenza = cert.not_valid_after_utc
        except AttributeError:  # cryptography vecchie
            scadenza = cert.not_valid_after.replace(tzinfo=timezone.utc)
        self.scadenza = scadenza
        if (adesso or datetime.now(timezone.utc)) > scadenza:
            raise ErroreApp("CERTIFICATO_SCADUTO")
        self._chiave = cert.public_key()

    def cifra(self, testo: str) -> str:
        """RSA con padding PKCS#1 v1.5, risultato in Base64 (Disciplinare tecnico §3)."""
        from cryptography.hazmat.primitives.asymmetric import padding
        return base64.b64encode(self._chiave.encrypt(testo.encode("ascii"), padding.PKCS1v15())).decode("ascii")


def scadenza_certificato(percorso_cert: str | Path | None = None) -> datetime | None:
    try:
        return Cifratore(percorso_cert, adesso=datetime(2000, 1, 1, tzinfo=timezone.utc)).scadenza
    except ErroreApp:
        return None


# ------------------------------------------------------------------ XML

def _el(padre, nome, testo=None):
    e = etree.SubElement(padre, nome)
    if testo is not None:
        e.text = str(testo)
    return e


def costruisci_xml(fatture, cf_emittente: str, piva: str, cifra) -> bytes:
    """fatture: già controllate (escluso is None). cifra: funzione str -> str."""
    cf_emittente = normalizza_cf(cf_emittente)
    if not cf_emittente or not piva:
        raise ErroreApp("IMPOSTAZIONI_MANCANTI")
    if not cf_valido(cf_emittente):
        raise ErroreApp("CF_EMITTENTE_NON_VALIDO")
    if not piva_valida(piva):
        raise ErroreApp("PIVA_NON_VALIDA")
    if not fatture:
        raise ErroreApp("NESSUNA_FATTURA")

    xsi = "http://www.w3.org/2001/XMLSchema-instance"
    radice = etree.Element("precompilata", nsmap={"xsi": xsi})
    radice.set(f"{{{xsi}}}noNamespaceSchemaLocation", "730_precompilata.xsd")
    prop = _el(radice, "proprietario")
    _el(prop, "cfProprietario", cifra(cf_emittente))

    for f in fatture:
        d = _el(radice, "documentoSpesa")
        ids = _el(d, "idSpesa")
        _el(ids, "pIva", piva)
        _el(ids, "dataEmissione", f.data.isoformat())
        nd = _el(ids, "numDocumentoFiscale")
        _el(nd, "dispositivo", 1)
        _el(nd, "numDocumento", f.numero_ts)
        _el(d, "dataPagamento", f.data_pag.isoformat())
        if f.pagamento_anticipato:
            _el(d, "flagPagamentoAnticipato", 1)
        _el(d, "flagOperazione", f.operazione)
        if not f.opposizione:
            _el(d, "cfCittadino", cifra(normalizza_cf(f.cf)))
        _el(d, "pagamentoTracciato", "SI" if f.tracciato else "NO")
        _el(d, "tipoDocumento", "F")
        _el(d, "flagOpposizione", 1 if f.opposizione else 0)
        v = _el(d, "voceSpesa")
        _el(v, "tipoSpesa", "SP")
        _el(v, "importo", f"{f.totale:.2f}")       # totale ENPAP compreso, bollo escluso
        _el(v, "naturaIVA", f.natura or "N2.2")   # natura della fattura; forfettario = N2.2
    return etree.tostring(radice, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def valida_xsd(xml: bytes) -> list[str]:
    """Ritorna l'elenco degli errori (solo riga e tipo, senza valori)."""
    schema = etree.XMLSchema(etree.parse(str(XSD), _PARSER))
    doc = etree.fromstring(xml, _PARSER)
    if schema.validate(doc):
        return []
    return [f"riga {e.line}: {e.type_name}" for e in schema.error_log]


# ------------------------------------------------------------------ zip

def nome_file(anno: int, adesso: datetime | None = None) -> str:
    adesso = adesso or datetime.now()
    return f"InvioTS_spese{anno}_{adesso:%Y%m%d_%H%M%S}.zip"   # 6-60 caratteri, finisce in .zip


def scrivi_zip(xml: bytes, cartella: Path, nome_zip: str) -> Path:
    try:
        cartella.mkdir(parents=True, exist_ok=True)
        dest = cartella / nome_zip
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(nome_zip[:-4] + ".xml", xml)
    except Exception:  # noqa: BLE001
        raise ErroreApp("SCRITTURA_FALLITA") from None
    if dest.stat().st_size > MAX_ZIP:
        dest.unlink()
        raise ErroreApp("ZIP_TROPPO_GRANDE")
    return dest


def genera(fatture, cf_emittente, piva, anno, cartella: Path, cert=None, adesso=None) -> tuple[Path, list[str]]:
    """Ritorna (percorso zip, errori XSD). Se ci sono errori XSD lo zip NON viene scritto."""
    cifr = Cifratore(cert)
    xml = costruisci_xml(fatture, cf_emittente, piva, cifr.cifra)
    errori = valida_xsd(xml)
    if errori:
        return None, errori
    return scrivi_zip(xml, cartella, nome_file(anno, adesso)), []
