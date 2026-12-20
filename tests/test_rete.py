"""Invio al Sistema TS: costruzione delle richieste e lettura delle risposte (senza rete),
più una prova reale facoltativa sull'ambiente di TEST ufficiale con l'utenza di prova del kit
(si attiva con INVIO_TS_PROVA_RETE=1)."""
import base64
import io
import os
import re
import time
import zipfile
from email import message_from_bytes
from pathlib import Path

import pytest
from lxml import etree

from invio_ts.archivio import Registro
from invio_ts.errori import ErroreApp
from invio_ts.rete import ClientTS, Credenziali
from invio_ts.ricevute import applica_esito_ws, righe_csv_esito

KIT = Path(__file__).parent.parent / "specifiche/kit/kit730P_ver_20240214/SoggettoPsicologo/UtenzeTestPsicologo.txt"
CRED = Credenziali(cf="PRVPLA80A41H501P", password="Segreta!1", pincode="1234567890")


def _soap(corpo: str) -> bytes:
    return (f'<S:Envelope xmlns:S="http://schemas.xmlsoap.org/soap/envelope/"><S:Body>{corpo}</S:Body></S:Envelope>').encode()


class ClientFinto(ClientTS):
    def __init__(self, risposte, **k):
        super().__init__(CRED, lambda s: "CIFRATO(" + s + ")", ambiente="test", **k)
        self.risposte = list(risposte)
        self.richieste = []

    def _post(self, chiave, corpo, content_type):
        self.richieste.append((chiave, corpo, content_type))
        r = self.risposte.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_invio_mtom(tmp_path):
    z = tmp_path / "InvioTS_spese2026_prova.zip"
    z.write_bytes(b"PK\x03\x04contenuto-finto")
    risp = _soap('<ns2:inviaFileMtomResponse xmlns:ns2="http://ejb.invioTelematicoSS730p.sanita.finanze.it/"><return>'
                 '<codiceEsito>000</codiceEsito><dataAccoglienza>20-12-2026 10:00:00</dataAccoglienza>'
                 '<descrizioneEsito>in attesa</descrizioneEsito><dimensioneFileAllegato>20</dimensioneFileAllegato>'
                 '<nomeFileAllegato>x.zip</nomeFileAllegato><protocollo>26122000000000001</protocollo></return>'
                 '</ns2:inviaFileMtomResponse>')
    c = ClientFinto([b"--uuid\r\nContent-Type: application/xop+xml\r\n\r\n" + risp + b"\r\n--uuid--"])
    r = c.invia_zip(z)
    assert r.accolto and r.protocollo == "26122000000000001"
    chiave, corpo, ct = c.richieste[0]
    assert chiave == "invio" and ct.startswith("multipart/related") and 'type="application/xop+xml"' in ct
    msg = message_from_bytes(b"Content-Type: " + ct.encode() + b"\r\n\r\n" + corpo)
    parti = msg.get_payload()
    env = etree.fromstring(parti[0].get_payload(decode=True))
    t = lambda n: env.xpath(f"//*[local-name()='{n}']")[0]  # noqa: E731
    assert t("nomeFileAllegato").text == z.name
    assert t("pincodeInvianteCifrato").text == "CIFRATO(1234567890)"     # pincode cifrato
    assert t("cfProprietario").text == CRED.cf                          # cf proprietario in chiaro
    cid = t("Include").get("href")[4:]
    assert parti[1]["Content-ID"] == f"<{cid}>"
    assert parti[1].get_payload(decode=True) == z.read_bytes()
    # ordine richiesto dallo schema
    figli = [etree.QName(e).localname for e in t("inviaFileMtom")]
    assert figli == ["nomeFileAllegato", "pincodeInvianteCifrato", "datiProprietario",
                     "opzionale1", "opzionale2", "opzionale3", "documento"]
    assert b"Segreta!1" not in corpo                                    # la password non va nel corpo


def test_nome_file_non_valido(tmp_path):
    z = tmp_path / "a.zip"
    z.write_bytes(b"PK")
    with pytest.raises(ErroreApp) as e:
        ClientFinto([]).invia_zip(z)
    assert e.value.codice == "WS_NOME_FILE"


def test_fault_e_credenziali(tmp_path):
    z = tmp_path / "InvioTS_spese2026_prova.zip"
    z.write_bytes(b"PK")
    c = ClientFinto([_soap("<S:Fault><faultcode>S:Client</faultcode><faultstring>cvc-particle 2.1</faultstring></S:Fault>")])
    with pytest.raises(ErroreApp) as e:
        c.invia_zip(z)
    assert e.value.codice == "WS_RIFIUTATO" and "cvc-particle" in str(e.value)
    assert "Segreta" not in str(e.value)


def _esito(dettaglio):
    return _soap('<ns2:EsitoInviiResponse xmlns:ns2="http://esitoinvio.p730.sanita.sogei.it/"><DatiOutputRichiesta>'
                 f'<esitoChiamata>0</esitoChiamata>{dettaglio}</DatiOutputRichiesta></ns2:EsitoInviiResponse>')


def test_esito_e_prova_accesso():
    pos = _esito("<esitiPositivi><dettagliEsito><protocollo>1</protocollo><dataInvio>x</dataInvio><stato>3</stato>"
                 "<descrizione>con errori</descrizione><nInviati>12</nInviati><nAccolti>2</nAccolti>"
                 "<nWarnings>9</nWarnings><nErrori>1</nErrori></dettagliEsito></esitiPositivi>")
    in_corso = _esito("<esitiPositivi><dettagliEsito><protocollo>1</protocollo><dataInvio>x</dataInvio><stato>1</stato>"
                      "<descrizione>in corso</descrizione><nInviati>0</nInviati><nAccolti>0</nAccolti>"
                      "<nWarnings>0</nWarnings><nErrori>0</nErrori></dettagliEsito></esitiPositivi>")
    neg = lambda c: _esito(f"<esitiNegativi><dettaglioEsitoNegativo><codice>{c}</codice>"  # noqa: E731
                           "<descrizione>x</descrizione></dettaglioEsitoNegativo></esitiNegativi>")
    c = ClientFinto([pos, in_corso, neg("WS09"), neg("WS07")])
    e = c.esito("1")
    assert e.pronto and e.stato == 3 and (e.inviati, e.accolti, e.avvisi, e.errori) == (12, 2, 9, 1)
    assert b"CIFRATO(1234567890)" in c.richieste[0][1]
    assert not c.esito("1").pronto
    c.prova_accesso()                          # WS09 = accesso riuscito
    with pytest.raises(ErroreApp) as x:
        c.prova_accesso()
    assert x.value.codice == "WS_PINCODE"


def test_host_ammessi():
    c = ClientTS(CRED, lambda s: s, ambiente="test")
    c.base = "https://example.com"
    with pytest.raises(ErroreApp) as e:
        c._post("esito", b"", "text/xml")
    assert e.value.codice == "WS_HOST_NON_AMMESSO"
    with pytest.raises(ErroreApp):
        ClientTS(CRED, lambda s: s, ambiente="altro")


def _csv_zip(righe):
    testo = ("CF PROPRIETARIO; COD REGIONE; COD ASL; COD SSA; PARTITA IVA; DATA EMISSIONE; DOCUMENTO FISCALE DISPOSITIVO; "
             "DOCUMENTO FISCALE NUMERO; TIPO SPESA; CODICE ERRORE; DESCRIZIONE ERRORE\n" + "\n".join(righe))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("1.csv", testo)
    return b.getvalue()


def test_applica_esito_ws():
    reg = Registro()
    docs = {f"99999999990|2026|FNN{i}": {"numero": f"FNN{i}", "data": "2026-01-15"} for i in (1, 2, 3)}
    reg.registra_invio("inv1", "inv1.zip", docs, {})
    csv_b = _csv_zip(["X;;;;99999999990;15/01/2026;1;FNN1;;W003;CF NON IN ARCHIVIO",
                      "X;;;;99999999990;15/01/2026;1;FNN2;;E005;ERRORE"])
    assert len(righe_csv_esito(csv_b)) == 2
    r = applica_esito_ws(reg, "inv1", 3, "P1", csv_b)
    assert r["accolte"] == 1 and r["avvisi"] == [("FNN1", "W003")] and r["scartate"] == [("FNN2", "E005")]
    assert reg.documenti["99999999990|2026|FNN2"]["stato"] == "scartata"
    assert reg.documenti["99999999990|2026|FNN3"]["stato"] == "accolta"
    assert reg.invii["inv1"]["stato"] == "accolto"
    reg.registra_invio("inv2", "inv2.zip", {"99999999990|2026|FNN4": {"numero": "FNN4", "data": "2026-01-15"}}, {})
    r = applica_esito_ws(reg, "inv2", 9, "P2", None)
    assert r["scartate"] == [("FNN4", "FILE_SCARTATO")] and reg.invii["inv2"]["stato"] == "scartato"


@pytest.mark.skipif(os.environ.get("INVIO_TS_PROVA_RETE") != "1", reason="prova reale sull'ambiente di test: INVIO_TS_PROVA_RETE=1")
def test_ambiente_di_prova_ufficiale(tmp_path, importate):
    """Invio vero all'ambiente di TEST del Sistema TS, con dati finti e l'utenza di prova pubblicata nel kit."""
    import invio_ts.tracciato as T
    from invio_ts.controlli import controlla, da_inviare
    kit = KIT.read_text()
    v = lambda k: re.search(rf"^{k}:\s*(\S+)", kit, re.M).group(1)  # noqa: E731
    cred = Credenziali(v("User"), v("Password"), v("Pincode"))
    piva = v("Partita iva")
    fatture = importate.fatture
    pref = time.strftime("T%H%M%S")
    for f in fatture:
        f.numero = f"{pref}-" + f.numero_ts.replace("/", "-")
    controlla(fatture, 2026, piva, cred.cf, Registro())
    orig = T.piva_valida
    T.piva_valida = lambda p: True    # la P.IVA dell'utenza di prova non ha il controllo formale
    try:
        z, err = T.genera(da_inviare(fatture), cred.cf, piva, 2026, tmp_path)
    finally:
        T.piva_valida = orig
    assert not err
    c = ClientTS(cred, T.Cifratore().cifra, ambiente="test")
    c.prova_accesso()
    r = c.invia_zip(z)
    assert r.accolto and r.protocollo
    for _ in range(12):
        time.sleep(10)
        e = c.esito(r.protocollo)
        if e.pronto:
            break
    assert e.pronto and e.stato in (2, 3) and e.errori == 0
    assert c.ricevuta_pdf(r.protocollo)[:4] == b"%PDF"
    righe = righe_csv_esito(c.dettaglio_errori(r.protocollo) or b"")
    assert all(x["codice"].startswith("W") for x in righe)
    assert base64  # noqa
