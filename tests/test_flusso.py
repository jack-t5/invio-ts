"""Test end-to-end: import -> unione -> controlli -> XML -> zip, confrontati con test_data/atteso.json."""
import base64
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from lxml import etree

from invio_ts.archivio import Registro
from invio_ts.controlli import controlla, da_inviare
from invio_ts.errori import ErroreApp
from invio_ts.tracciato import CERT, Cifratore, costruisci_xml, genera, nome_file, valida_xsd


def _per_numero(fatture):
    return {f.numero_ts: f for f in fatture}


def test_importazione_conteggi(importate):
    assert importate.conteggi == {"xml": 10, "report": 1, "pdf": 10, "cartaceo": 1, "ignorati": 1}
    assert importate.problemi == []


def test_fatture_da_inviare_come_atteso(controllate, atteso):
    inv = _per_numero(da_inviare(controllate))
    assert sorted(inv) == sorted(atteso["da_inviare"])
    for n, att in atteso["da_inviare"].items():
        f = inv[n]
        assert str(f.totale) == att["importo"], n
        assert ("SI" if f.tracciato else "NO") == att["tracciato"], n
        assert f.opposizione == att["opposizione"], n
        if "avviso" in att:
            assert att["avviso"] in f.avvisi, n
        assert f.pagamento_anticipato == att.get("pagamento_anticipato", False), n


def test_esclusioni_come_atteso(controllate, atteso):
    esclusi = {f.numero_ts: f.escluso for f in controllate if f.escluso}
    assert set(esclusi) == set(atteso["esclusi"])
    for n, motivo in atteso["esclusi"].items():
        assert esclusi[n] == motivo.split()[0], n


def test_dicembre_pagata_gennaio_senza_correzione_e_segnalata(importate):
    """Senza correzione la data pagamento = data fattura: l'app deve almeno avvisare."""
    assert "VERIFICA_DATA_PAGAMENTO" in _per_numero(importate.fatture)["FNN10"].avvisi


def test_differenza_tra_fonti(controllate):
    f = _per_numero(controllate)["FNN2"]
    assert "DIFFERENZA_FONTI" in f.avvisi and f.differenze == ["totale"]


def test_duplicato_numero_tra_elettronica_e_cartacea(importate, atteso):
    from invio_ts.modelli import Fattura
    doppione = Fattura("FNN 1", date(2026, 1, 15), cf=atteso["emittente_cf"], totale=Decimal("60.00"),
                       tracciato=True, cartacea=True, fonti=["cartaceo"])
    fatture = importate.fatture + [doppione]
    controlla(fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], Registro.carica())
    assert "DUPLICATO_NUMERO" in _per_numero([f for f in fatture if not f.cartacea])["FNN1"].errori


def test_duplicato_con_dati_diversi_blocca(dati_finti, atteso, tmp_path):
    import shutil
    from invio_ts.importazione import importa_cartella
    shutil.copytree(dati_finti, tmp_path / "td")
    p = tmp_path / "td" / "xml" / "Fattura di esempio - FNN 3 (copia).xml"
    p.write_text(p.read_text(encoding="utf-8").replace("<ImportoTotaleDocumento>60.00", "<ImportoTotaleDocumento>61.00")
                 .replace("<ImponibileImporto>60.00", "<ImponibileImporto>61.00"), encoding="utf-8")
    es = importa_cartella(tmp_path / "td", atteso["emittente_cf"])
    controlla(es.fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], Registro.carica())
    assert _per_numero(es.fatture)["FNN3"].escluso == "DUPLICATO_DIVERSO"


def test_gia_inviate_escluse(importate, atteso):
    reg = Registro.carica()
    f1 = _per_numero(importate.fatture)["FNN1"]
    reg.segna(atteso["emittente_piva"], f1, "manuale")
    controlla(importate.fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], reg)
    assert f1.escluso == "GIA_INVIATA"


def test_storno_di_fattura_gia_inviata_genera_cancellazione(importate, atteso):
    reg = Registro.carica()
    f8 = _per_numero(importate.fatture)["FNN8"]
    reg.segna(atteso["emittente_piva"], f8, "inviata")
    controlla(importate.fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], reg)
    assert f8.escluso is None and f8.operazione == "C"


def _xml_generato(controllate, atteso):
    return costruisci_xml(da_inviare(controllate), atteso["emittente_cf"], atteso["emittente_piva"], Cifratore().cifra)


def test_xml_valido_contro_xsd_ufficiale(controllate, atteso):
    assert valida_xsd(_xml_generato(controllate, atteso)) == []


def test_xml_contenuto(controllate, atteso):
    x = etree.fromstring(_xml_generato(controllate, atteso))
    docs = {d.findtext("idSpesa/numDocumentoFiscale/numDocumento"): d for d in x.findall("documentoSpesa")}
    assert len(docs) == 11
    for n in ("FNN5", "2/2026"):  # opposizione: niente cfCittadino, flag = 1
        assert docs[n].find("cfCittadino") is None and docs[n].findtext("flagOpposizione") == "1"
    assert docs["FNN2"].findtext("pagamentoTracciato") == "NO"
    assert docs["FNN1"].findtext("pagamentoTracciato") == "SI"
    assert docs["FNN4"].findtext("voceSpesa/importo") == "750.00"   # bollo escluso
    assert docs["FNN1"].findtext("voceSpesa/importo") == "60.00"    # ENPAP compreso
    assert all(d.findtext("voceSpesa/tipoSpesa") == "SP" and d.findtext("voceSpesa/naturaIVA") == "N2.2"
               and d.findtext("tipoDocumento") == "F" and d.findtext("idSpesa/numDocumentoFiscale/dispositivo") == "1"
               for d in docs.values())
    assert docs["6/2026"].findtext("flagPagamentoAnticipato") == "1"
    assert docs["FNN1"].find("flagPagamentoAnticipato") is None


def test_nessun_codice_fiscale_in_chiaro(controllate, atteso):
    from invio_ts.codici import normalizza_cf
    xml = _xml_generato(controllate, atteso).decode()
    for f in controllate:
        if f.cf:
            assert normalizza_cf(f.cf) not in xml
    assert atteso["emittente_cf"] not in xml
    cf = etree.fromstring(xml.encode()).findtext("proprietario/cfProprietario")
    assert len(base64.b64decode(cf)) == 128        # RSA 1024 bit, come l esempio ufficiale psicologo.xml


def test_cifratura_pkcs1_v15_decifrabile_con_chiave_di_prova():
    """Verifica il formato con una chiave generata qui (quella vera ce l'ha solo il Sistema TS)."""
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    c = Cifratore.__new__(Cifratore)
    c._chiave = priv.public_key()
    assert priv.decrypt(base64.b64decode(c.cifra("PRVPLA80A41H501P")), padding.PKCS1v15()) == b"PRVPLA80A41H501P"


def test_certificato_scaduto_blocca():
    with pytest.raises(ErroreApp) as e:
        Cifratore(CERT, adesso=datetime(2030, 1, 1, tzinfo=timezone.utc))
    assert e.value.codice == "CERTIFICATO_SCADUTO"


def test_impostazioni_non_valide_bloccano(controllate, atteso):
    sel = da_inviare(controllate)
    for cf, piva, codice, fatt in [("PRVPLA80A41H501A", atteso["emittente_piva"], "CF_EMITTENTE_NON_VALIDO", sel),
                                   (atteso["emittente_cf"], "12345678901", "PIVA_NON_VALIDA", sel),
                                   (atteso["emittente_cf"], atteso["emittente_piva"], "NESSUNA_FATTURA", [])]:
        with pytest.raises(ErroreApp) as e:
            costruisci_xml(fatt, cf, piva, lambda s: s)
        assert e.value.codice == codice


def test_zip_generato_valido(controllate, atteso, tmp_path):
    z, err = genera(da_inviare(controllate), atteso["emittente_cf"], atteso["emittente_piva"], 2026, tmp_path,
                    adesso=datetime(2027, 1, 10, 9, 30))
    assert err == []
    assert 6 <= len(z.name) <= 60 and z.name.endswith(".zip")
    with zipfile.ZipFile(z) as zf:
        nomi = zf.namelist()
        assert len(nomi) == 1 and nomi[0].endswith(".xml")
        assert valida_xsd(zf.read(nomi[0])) == []
    assert z.stat().st_size < 5 * 1024 * 1024


def test_nome_file():
    assert nome_file(2026, datetime(2027, 1, 10, 9, 30, 5)) == "InvioTS_spese2026_20270110_093005.zip"


def test_audit_esclusioni_e_date(importate, atteso):
    from datetime import date
    from invio_ts.archivio import Registro
    from invio_ts.controlli import controlla
    f = next(x for x in importate.fatture if x.numero == "FNN 1")
    f.destinatario_non_persona = True
    g = next(x for x in importate.fatture if x.numero == "FNN 2")
    g.data_pagamento = date(2026, 12, 30)
    controlla(importate.fatture, 2026, atteso["emittente_piva"], atteso["emittente_cf"], Registro(), oggi=date(2026, 12, 20))
    assert f.escluso == "DESTINATARIO_NON_PERSONA"
    assert g.escluso == "DATA_PAGAMENTO_FUTURA"
