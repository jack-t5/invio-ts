"""Privacy (rapporto, Struttura, errori, rete) e importazione delle ricevute."""
import ast
from pathlib import Path

import pytest

from invio_ts.archivio import Correzioni, Registro
from invio_ts.controlli import controlla, da_inviare
from invio_ts.errori import ErroreApp, messaggio_sicuro, protetto
from invio_ts.rapporto import crea_rapporto
from invio_ts.ricevute import applica_esito, leggi_pdf_esito
from invio_ts.struttura import genera_struttura

ROOT = Path(__file__).resolve().parent.parent
NOMI_FINTI = ["Verdolini", "Giulia", "Fintini", "Marco", "Provetti", "Elena", "Inventato", "Luca", "Esempini",
              "Sara", "Simulati", "Paolo", "Inventata", "Provaroli"]


def _dati_sensibili(controllate, atteso):
    cf = {f.cf for f in controllate if f.cf} | {atteso["emittente_cf"]}
    return cf | set(NOMI_FINTI) | {"Seduta di consulenza", "Percorso di 12 sedute"}


def test_rapporto_anonimo(controllate, atteso):
    r = crea_rapporto(controllate, 2026, [("CARTACEO_RIGA", "cartaceo, riga 5")], "InvioTS_x.zip")
    for s in _dati_sensibili(controllate, atteso):
        assert s not in r, s
    assert "Fatture nel file: 11" in r
    assert "1.350,00 €" in r
    assert "con opposizione del paziente: 2" in r
    assert "[CF_NON_VALIDO]" in r and "FNN6" in r and "4/2026" in r


def test_struttura_senza_dati(controllate, atteso, dati_finti):
    s = genera_struttura(dati_finti)
    for x in _dati_sensibili(controllate, atteso) - {"Seduta di consulenza"}:
        assert x not in s, x
    assert atteso["emittente_piva"] not in s
    assert "<CodiceFiscale>[CF]</CodiceFiscale>" in s
    assert "<TipoDocumento>TD01</TipoDocumento>" in s     # i codici tecnici restano
    assert "/FatturaElettronica/FatturaElettronicaBody" in s


def test_struttura_nomi_file_non_mostrati(tmp_path, dati_finti):
    import shutil
    shutil.copy(dati_finti / "xml" / "Fattura di esempio - FNN 1.xml", tmp_path / "Mario Rossi seduta.xml")
    assert "Rossi" not in genera_struttura(tmp_path)


def test_errori_senza_valori():
    @protetto("XML_ILLEGGIBILE")
    def esplode():
        int("PRVPLA80A41H501P")
    with pytest.raises(ErroreApp) as e:
        esplode()
    assert "PRVPLA80A41H501P" not in str(e.value) and e.value.__cause__ is None
    try:
        int("VRDGLI85C52H501H")
    except ValueError as exc:
        m = messaggio_sicuro(exc)
    assert "VRDGLI" not in m and "ERR_INTERNO_VALUEERROR" in m


def test_rete_solo_in_rete_py_e_solo_verso_il_sistema_ts():
    """La rete si usa solo in rete.py (invio al Sistema TS); nessun log; nessun indirizzo diverso da quelli ufficiali."""
    import re
    vietati = {"socket", "urllib", "http", "requests", "httpx", "ftplib", "smtplib", "telnetlib", "ssl", "logging"}
    for p in (ROOT / "invio_ts").rglob("*.py"):
        testo = p.read_text(encoding="utf-8")
        for url in re.findall(r"https?://[^\s\"'<>]+", testo):
            host = re.match(r"https?://([^/]+)", url).group(1).lower()
            assert host.endswith(".sanita.finanze.it") or host in ("www.w3.org", "schemas.xmlsoap.org") \
                or host.endswith(".sogei.it") or host.endswith(".finanze.it"), f"{p.name}: {url}"
        if p.name == "rete.py":
            continue
        albero = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(albero):
            nomi = [a.name for a in n.names] if isinstance(n, ast.Import) else ([n.module or ""] if isinstance(n, ast.ImportFrom) else [])
            for nome in nomi:
                assert nome.split(".")[0] not in vietati, f"{p.name}: {nome}"
        assert "print(" not in p.read_text(encoding="utf-8"), p.name


def test_registro_e_correzioni_senza_cf(controllate, atteso, cartella_dati_isolata):
    reg = Registro.carica()
    corr = Correzioni()
    for f in controllate:
        reg.segna(atteso["emittente_piva"], f, "manuale")
        corr.ricorda(atteso["emittente_piva"], f, {"selezionata": not f.selezionata})
    reg.salva()
    testo = "".join(p.read_text() for p in cartella_dati_isolata.glob("*.json"))
    for f in controllate:
        if f.cf:
            assert f.cf not in testo


ESEMPIO_UFFICIALE = ROOT / "specifiche" / "Esempio_ricevuta.pdf"


def _ricevuta_finta(cartella, esito="ACCOLTO", protocollo="26122012345678901"):
    """Ricevuta PDF finta con il testo delle ricevute attuali del Sistema TS."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    p = cartella / f"ricevuta_{esito.replace(' ', '_')}.pdf"
    c = canvas.Canvas(str(p), pagesize=A4)
    y = 780
    for riga in ["Il giorno 20/12/2026 alle ore 10:00:00,", "il dott. PROVA con codice fiscale XXXXXXXXXXXXXXXX",
                 "ha inviato il file InvioTS_spese2026_prova.zip",
                 f"protocollato dal sistema centrale con il numero {protocollo}",
                 "ed elaborato in data 20/12/2026 alle ore 10:00:01", f"L'invio risulta {esito}"]:
        c.drawString(60, y, riga)
        y -= 18
    c.save()
    return p


@pytest.mark.parametrize("esito,accolto", [("ACCOLTO", True), ("SCARTATO", False), ("NON ACCOLTO", False)])
def test_ricevuta_pdf_formato_attuale(tmp_path, esito, accolto):
    e = leggi_pdf_esito(_ricevuta_finta(tmp_path, esito))
    assert e == {"accolto": accolto, "protocollo": "26122012345678901"}


@pytest.mark.skipif(not ESEMPIO_UFFICIALE.exists(), reason="ricevuta di esempio ufficiale non presente (cartella specifiche/)")
def test_ricevuta_pdf_ufficiale_di_esempio():
    e = leggi_pdf_esito(ESEMPIO_UFFICIALE)
    assert e == {"accolto": True, "protocollo": "15102615222451190"}


def _invio_registrato(controllate, atteso):
    reg = Registro.carica()
    piva = atteso["emittente_piva"]
    sel = da_inviare(controllate)
    reg.registra_invio("inv1", "inv1.zip", {reg.chiave(piva, f): {"numero": f.numero_ts, "data": f.data.isoformat()} for f in sel},
                       {reg.chiave(piva, f): f.operazione for f in sel})
    return reg, sel


def test_ricevuta_csv_scarto_torna_da_inviare(controllate, atteso, tmp_path):
    reg, sel = _invio_registrato(controllate, atteso)
    csv = tmp_path / "esito.csv"
    csv.write_text("CF PROPRIETARIO; COD REGIONE; COD ASL; COD SSA; PARTITA IVA; DATA EMISSIONE; DOCUMENTO FISCALE DISPOSITIVO; "
                   "DOCUMENTO FISCALE NUMERO; TIPO SPESA; CODICE ERRORE; DESCRIZIONE ERRORE\r\n"
                   f"X;;;;{atteso['emittente_piva']};03/02/2026;1;FNN2;;E005;ERRORE\r\n"
                   f"X;;;;{atteso['emittente_piva']};15/01/2026;1;FNN1;;W003;AVVISO\r\n")
    r = applica_esito(reg, "inv1", csv_path=csv)
    assert r["scartate"] == [("FNN2", "E005")] and r["avvisi"] == [("FNN1", "W003")]
    controlla(controllate, 2026, atteso["emittente_piva"], atteso["emittente_cf"], reg)
    ancora = {f.numero_ts for f in da_inviare(controllate)}
    assert ancora == {"FNN2"}


def test_ricevuta_pdf_accolto_conferma_tutte(controllate, atteso, tmp_path):
    reg, sel = _invio_registrato(controllate, atteso)
    r = applica_esito(reg, "inv1", pdf=_ricevuta_finta(tmp_path))
    assert r["file_accolto"] is True and r["accolte"] == len(sel)
    controlla(controllate, 2026, atteso["emittente_piva"], atteso["emittente_cf"], reg)
    assert da_inviare(controllate) == []
