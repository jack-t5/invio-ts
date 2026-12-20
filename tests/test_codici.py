from invio_ts.codici import cf_valido, chiave_ordinamento, numero_ts, numero_ts_valido, piva_valida


def test_cf_valido_e_carattere_di_controllo():
    assert cf_valido("PRVPLA80A41H501P")
    assert cf_valido("prvpla80a41h501p")          # minuscole accettate
    assert not cf_valido("PRVPLA80A41H501A")      # controllo sbagliato
    assert not cf_valido("PRVPLA80A41H501")       # troppo corto
    assert not cf_valido(None)


def test_cf_omocodia():
    # stesso CF con l'ultima cifra del comune sostituita (1 -> M) e controllo ricalcolato
    from tools.genera_dati_finti import carattere_controllo_cf
    base = "PRVPLA80A41H50M"
    assert cf_valido(base + carattere_controllo_cf(base))


def test_piva():
    assert piva_valida("99999999990")
    assert not piva_valida("99999999991")
    assert not piva_valida("1234")


def test_numero_ts_senza_spazi():
    assert numero_ts("FNN 1") == "FNN1"
    assert numero_ts("1/2026") == "1/2026"
    assert numero_ts_valido("FNN 12")
    assert not numero_ts_valido("FNN#1")
    assert not numero_ts_valido("A" * 21)


def test_ordinamento_numerico():
    assert sorted(["FNN 10", "FNN 2", "FNN 1"], key=chiave_ordinamento) == ["FNN 1", "FNN 2", "FNN 10"]
    assert sorted(["10/2026", "2/2026"], key=chiave_ordinamento) == ["2/2026", "10/2026"]
