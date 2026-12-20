from decimal import Decimal

import pytest

from invio_ts.errori import ErroreApp
from invio_ts.lettori.cartaceo import COLONNE, crea_modello, leggi_cartaceo
from invio_ts.lettori.comune import a_decimale, tracciato_da_testo
from invio_ts.lettori.fatturapa import leggi_xml
from invio_ts.lettori.pdf import leggi_pdf
from invio_ts.lettori.report import leggi_report

D = Decimal


def _xml(dati, n):
    return leggi_xml(dati / "xml" / f"Fattura di esempio - FNN {n}.xml")[0]


def test_xml_seduta_60_enpap_incluso(dati_finti):
    f = _xml(dati_finti, 1)
    assert (f.numero, f.totale, f.bollo, f.tracciato) == ("FNN 1", D("60.00"), D("0"), True)


def test_xml_contanti_non_tracciato(dati_finti):
    assert _xml(dati_finti, 2).tracciato is False


def test_xml_750_con_bollo_escluso(dati_finti):
    f = _xml(dati_finti, 4)
    assert f.totale == D("750.00") and f.bollo == D("2.00")
    assert "BOLLO_ESCLUSO" in f.avvisi


def test_xml_opposizione_da_causale(dati_finti):
    assert _xml(dati_finti, 5).opposizione is True


def test_xml_nota_di_credito(dati_finti):
    f = _xml(dati_finti, 9)
    assert f.nota_credito and f.rif_fattura == "FNN 8"


def test_xml_scadenza_anno_successivo(dati_finti):
    assert "VERIFICA_DATA_PAGAMENTO" in _xml(dati_finti, 10).avvisi


def test_xml_illeggibile(tmp_path):
    p = tmp_path / "rotto.xml"
    p.write_text("<FatturaElettronica><non chiuso")
    with pytest.raises(ErroreApp) as e:
        leggi_xml(p)
    assert e.value.codice == "XML_ILLEGGIBILE"


def test_xml_non_fattura(tmp_path):
    p = tmp_path / "IT0_RC_001.xml"
    p.write_text("<RicevutaConsegna><IdentificativoSdI>1</IdentificativoSdI></RicevutaConsegna>")
    with pytest.raises(ErroreApp) as e:
        leggi_xml(p)
    assert e.value.codice == "XML_NON_FATTURA"


def test_import_tollerante_zip_ricevute_sdi_sottocartelle(tmp_path, dati_finti, atteso):
    """Gli XML dentro uno .zip, in sottocartelle, con ricevute SdI mescolate: stesso risultato."""
    import zipfile
    from invio_ts.importazione import importa_cartella
    cart = tmp_path / "in"
    (cart / "sotto").mkdir(parents=True)
    with zipfile.ZipFile(cart / "download_aruba.zip", "w") as z:
        for p in (dati_finti / "xml").glob("*.xml"):
            z.write(p, f"fatture/{p.name}")
        z.writestr("fatture/IT0_RC_001.xml", "<RicevutaConsegna/>")
        z.writestr("../fuori.xml", "<x/>")                 # percorso pericoloso: ignorato
    for p in dati_finti.glob("*.xlsx"):
        (cart / "sotto" / p.name).write_bytes(p.read_bytes())
    (cart / "rotto.zip").write_bytes(b"non sono uno zip")
    es = importa_cartella(cart, atteso["emittente_cf"])
    assert es.conteggi["xml"] == 10 and es.conteggi["report"] == 1 and es.conteggi["cartaceo"] == 1
    assert es.conteggi["ignorati"] == 1                      # la ricevuta SdI
    assert [c for c, _ in es.problemi] == ["ZIP_ILLEGGIBILE"]
    assert es.sullo_schermo == [("ZIP_ILLEGGIBILE", "rotto.zip")]
    assert not (tmp_path / "fuori.xml").exists()
    assert len(es.fatture) == 17   # FNN 7 qui arriva solo dal report (niente PDF): c'è comunque


def test_xml_p7m_ripiego(tmp_path, dati_finti):
    """Busta .p7m simulata: XML in chiaro dentro dati binari."""
    xml = (dati_finti / "xml" / "Fattura di esempio - FNN 1.xml").read_bytes()
    p = tmp_path / "IT0_1.xml.p7m"
    p.write_bytes(b"0\x82\x10\x00garbage" + xml + b"\x00\x00firma")
    f = leggi_xml(p)[0]
    assert f.numero == "FNN 1" and f.totale == D("60.00")


def test_report(dati_finti):
    righe = {f.numero: f for f in leggi_report(next(dati_finti.glob("*report*")))}
    assert len(righe) == 11
    assert righe["FNN 2"].totale == D("59.00")       # differenza voluta
    assert righe["FNN 4"].totale == D("752.00")      # bollo compreso nel report
    assert righe["FNN 9"].nota_credito
    assert righe["FNN 7"].tracciato is False


def test_pdf(dati_finti):
    f = leggi_pdf(dati_finti / "pdf" / "Fattura di esempio - FNN 4.pdf", "PRVPLA80A41H501P")[0]
    assert (f.numero, f.totale, f.bollo, f.tracciato) == ("FNN 4", D("750.00"), D("2.00"), True)
    assert f.cf and f.cf != "PRVPLA80A41H501P"       # il CF dell'emittente non va scambiato per il paziente


def test_pdf_nota_credito(dati_finti):
    f = leggi_pdf(dati_finti / "pdf" / "Fattura di esempio - FNN 9.pdf")[0]
    assert f.nota_credito and f.rif_fattura == "FNN 8"


def test_cartaceo(dati_finti):
    fs, errori = leggi_cartaceo(next(dati_finti.glob("*cartaceo*")))
    assert errori == []
    assert len(fs) == 7
    r2 = [f for f in fs if f.numero == "2/2026"][0]
    assert r2.opposizione and r2.tracciato
    r1 = [f for f in fs if f.numero == "1/2026"][0]
    assert r1.tracciato is False


def test_modello_cartaceo_vuoto_e_rileggibile(tmp_path):
    from openpyxl import load_workbook
    p = tmp_path / "modello.xlsx"
    crea_modello(p)
    assert [c.value for c in load_workbook(p).active[1]] == COLONNE
    assert leggi_cartaceo(p) == ([], [])


def test_cartaceo_riga_incompleta(tmp_path):
    from openpyxl import load_workbook
    p = tmp_path / "c.xlsx"
    crea_modello(p)
    wb = load_workbook(p)
    ws = wb.active
    ws["A2"], ws["E2"], ws["F2"], ws["G2"] = "7/2026", 60, "SI", "NO"
    wb.save(p)
    fs, err = leggi_cartaceo(p)
    assert fs == [] and err == ["CARTACEO_RIGA riga 2"]


@pytest.mark.parametrize("v,att", [("60,00", "60.00"), ("1.234,56", "1234.56"), (60, "60.00"), ("€ 750,00", "750.00"), ("", None)])
def test_importi(v, att):
    r = a_decimale(v)
    assert (str(r) if r is not None else None) == att


@pytest.mark.parametrize("v,att", [("MP01", False), ("MP05", True), ("MP08", True), ("Contanti", False), ("Bonifico", True), ("boh", None)])
def test_tracciato(v, att):
    assert tracciato_da_testo(v) is att


# ------------------------------------------------------------------ audit: casi limite FatturaPA
def _variante(tmp_path, dati, sostituzioni):
    testo = (dati / "xml" / "Fattura di esempio - FNN 1.xml").read_text(encoding="utf-8")
    for a, b in sostituzioni:
        assert a in testo, a
        testo = testo.replace(a, b)
    p = tmp_path / "variante.xml"
    p.write_text(testo, encoding="utf-8")
    return leggi_xml(p)[0]


_DP = "<DettaglioPagamento>\n        <ModalitaPagamento>MP08</ModalitaPagamento>"


def test_enpap_e_natura_dalla_fattura(dati_finti):
    f = _xml(dati_finti, 1)
    assert f.totale == D("60.00") and f.natura == "N2.2" and not f.destinatario_non_persona


@pytest.mark.parametrize("mp,att", [("MP01", False), ("MP04", False), ("MP05", True), ("MP08", True),
                                    ("MP02", True), ("MP23", True), ("MP14", None), ("MP22", None), ("MP99", None)])
def test_modalita_pagamento(tmp_path, dati_finti, mp, att):
    assert _variante(tmp_path, dati_finti, [("<ModalitaPagamento>MP08<", f"<ModalitaPagamento>{mp}<")]).tracciato is att


def test_senza_dati_pagamento_resta_da_decidere(tmp_path, dati_finti):
    f = _variante(tmp_path, dati_finti, [("<ModalitaPagamento>MP08</ModalitaPagamento>", ""),
                                         ("<DataScadenzaPagamento>2026-01-15</DataScadenzaPagamento>", "")])
    assert f.tracciato is None and f.data_pagamento is None   # data pagamento = data fattura, tracciato da chiedere


def test_pagamento_misto(tmp_path, dati_finti):
    f = _variante(tmp_path, dati_finti, [(_DP, "<DettaglioPagamento><ModalitaPagamento>MP01</ModalitaPagamento>"
                                               "<ImportoPagamento>30.00</ImportoPagamento></DettaglioPagamento>\n" + _DP)])
    assert f.tracciato is None and "PAGAMENTO_MISTO" in f.avvisi


def test_cliente_azienda_escluso(tmp_path, dati_finti):
    f = _variante(tmp_path, dati_finti, [
        ("<CodiceFiscale>VRDGLI85C52H501H</CodiceFiscale>", "<IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>12345678903</IdCodice></IdFiscaleIVA>"),
        ("<Nome>Giulia</Nome><Cognome>Verdolini</Cognome>", "<Denominazione>Ente Finto Srl</Denominazione>")])
    assert f.destinatario_non_persona and f.cf is None
    g = _variante(tmp_path, dati_finti, [("<CodiceFiscale>VRDGLI85C52H501H</CodiceFiscale>", "<CodiceFiscale>12345678903</CodiceFiscale>")])
    assert g.destinatario_non_persona


def test_iva_applicata_segnalata(tmp_path, dati_finti):
    f = _variante(tmp_path, dati_finti, [("<AliquotaIVA>0.00</AliquotaIVA>\n        <Natura>N2.2</Natura>\n        <ImponibileImporto>60.00",
                                          "<AliquotaIVA>22.00</AliquotaIVA>\n        <ImponibileImporto>60.00")])
    assert "IVA_APPLICATA" in f.avvisi and f.natura is None


@pytest.mark.parametrize("testo,att", [("Pagamento: bonifico bancario", True), ("Pagato in contanti", False),
                                       ("Pagamento: bonifico. Non si accettano pagamenti in contanti", None),
                                       ("Pagamento con carta di credito", True), ("Nessuna indicazione", None)])
def test_tracciato_da_pdf(testo, att):
    from invio_ts.lettori.pdf import _tracciato_pdf
    assert _tracciato_pdf(testo) is att


def test_enpap_non_contato_due_volte(tmp_path, dati_finti):
    """Riepilogo con ENPAP calcolato sopra i 60 € (61,20) ma totale documento 60: si invia 60 e si avvisa."""
    f = _variante(tmp_path, dati_finti, [("<ImponibileImporto>60.00</ImponibileImporto>", "<ImponibileImporto>61.20</ImponibileImporto>")])
    assert f.totale == D("60.00") and "TOTALE_INCOERENTE" in f.avvisi
    assert f.importi_xml["riepilogo IVA"] == D("61.20") and f.importi_xml["totale documento"] == D("60.00")


def test_senza_totale_documento_usa_importo_pagamento(tmp_path, dati_finti):
    f = _variante(tmp_path, dati_finti, [("<ImportoTotaleDocumento>60.00</ImportoTotaleDocumento>", ""),
                                         ("<ImponibileImporto>60.00</ImponibileImporto>", "<ImponibileImporto>61.20</ImponibileImporto>")])
    assert f.totale == D("60.00") and "TOTALE_INCOERENTE" in f.avvisi


def test_fattura_coerente_nessun_avviso(dati_finti):
    f = _xml(dati_finti, 1)
    assert f.totale == D("60.00") and "TOTALE_INCOERENTE" not in f.avvisi
    assert f.importi_xml["contributo ENPAP/cassa"] == D("1.18")
