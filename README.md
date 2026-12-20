<p align="center"><img src="assets/icona.png" width="128" alt="Invio TS"></p>

# Invio Tessera Sanitaria — Invio TS

**Invio TS** è un'app gratuita per macOS dedicata agli **psicologi italiani** e agli altri professionisti sanitari che devono inviare le spese sanitarie al **Sistema Tessera Sanitaria** ai fini del **730 precompilato**.

L'app è stata realizzata da **Twenty5 Srl** ed è attualmente in fase di sistemazione e sviluppo. Le funzionalità principali sono già operative e funzionano bene, mentre l'interfaccia grafica è ancora semplice e non completamente rifinita: migliorie estetiche e d'usabilità sono in arrivo.

Importa le fatture elettroniche FatturaPA, i report dei programmi di fatturazione, i PDF e i modelli Excel per le fatture cartacee, prepara il tracciato ufficiale e invia i dati al sistema **Tessera Sanitaria – 730** in modo diretto. Include controlli sulle fatture, sulla privacy e sull'opposizione del paziente, oltre alla gestione dell'esito e della ricevuta.

Legge le fatture che esporti dal tuo programma di fatturazione elettronica:
- XML FatturaPA, anche firmati `.p7m` o dentro archivi `.zip`;
- report «fatture emesse» in Excel o CSV;
- PDF;
- un modello Excel per le fatture cartacee.

Poi controlla le fatture, prepara il file ufficiale e **lo invia direttamente** al web service del Sistema TS. Alla fine scarica l'esito e la ricevuta PDF.

> ⚠️ Progetto indipendente, non affiliato al MEF, a Sogei o al Sistema Tessera Sanitaria. È fornito "così com'è", senza garanzie: controlla sempre il rapporto prima di inviare e conserva le ricevute.

## Cosa fa
- **Importazione tollerante:** legge cartelle e sottocartelle, zip annidati e `.p7m`. Unisce le fonti, toglie i doppioni e segnala le differenze.
- **Controlli prima dell'invio:**
  - codici fiscali non validi;
  - fatture pagate in un altro anno;
  - note di credito e fatture stornate;
  - fatture già inviate;
  - clienti azienda (non persone fisiche);
  - date di pagamento future;
  - pagamento tracciato o in contanti;
  - opposizione del paziente.
- **File ufficiale:** XML validato con lo schema ufficiale `730_precompilata.xsd`. I codici fiscali sono cifrati con il certificato del Sistema TS (RSA PKCS#1 v1.5).
- **Invio diretto:** web service asincrono (MTOM) con le credenziali del Sistema TS, senza deleghe a intermediari.
- **Esito e ricevuta:** scarica la ricevuta PDF e l'elenco degli errori. Le fatture scartate tornano «da inviare».
- **Istruzioni dentro l'app,** passo per passo.

## Privacy
- Tutto viene elaborato **solo sul tuo Mac**: niente telemetria, niente aggiornamenti automatici, niente log.
- L'app si collega solo agli indirizzi ufficiali `invioSS730p.sanita.finanze.it` (e `invioSS730pTest…` per i test), e solo quando premi «Invia», «Prova accesso» o «Aggiorna esito».
- Password e pincode del Sistema TS **non vengono mai salvati**: restano in memoria finché l'app è aperta.
- Rapporti e messaggi di errore non contengono dati personali: solo numeri di fattura, conteggi e codici.
- La modalità «Struttura» descrive com'è fatto un tuo file sostituendo i dati con segnaposto, così puoi chiedere aiuto senza condividere dati dei pazienti.

L'invio dei dati al Sistema TS è un obbligo di legge (D.lgs. 175/2014): verifica che la tua informativa privacy lo citi.

## Cosa serve per inviare
Le **credenziali del Sistema TS**: codice fiscale, **password del Sistema TS** e **pincode**. SPID non basta, perché il web service non lo accetta.

Se entri solo con SPID, le richiedi su sistemats.it: Professionisti sanitari → Modalità di accesso → Accesso tramite credenziali → Richiesta credenziali. Arrivano via PEC. Al primo accesso imposti la password e stampi il pincode.

## Installazione
1. Scarica `Invio TS.app` dalla pagina **Releases** e spostala in Applicazioni.
2. La prima volta macOS può bloccarla («sviluppatore non identificato»). Vai in **Impostazioni di Sistema → Privacy e sicurezza**, premi **«Apri comunque»** accanto a "Invio TS" e conferma.
3. Apri l'app e leggi la scheda **📖 Istruzioni**.

## Sviluppo

Servono macOS e Python **3.10 o successivo, con Tk 8.6 o 9**. Il Python di sistema ha Tk 8.5, che non funziona sulle versioni recenti di macOS: usa Python da python.org oppure `uv python install 3.13`.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements-dev.txt
```

```bash
.venv/bin/python -m pytest
```

```bash
.venv/bin/python "Invio TS.py"
```

```bash
./build_app.sh
```

I test generano fatture **finte** in `test_data/` con `tools/genera_dati_finti.py`. Non usare mai fatture vere nel repository o nei test.

### Prova sull'ambiente di test ufficiale (facoltativa)
1. Scarica dal sito del Sistema TS il «kit 730P» per gli sviluppatori.
2. Scompattalo in `specifiche/kit/kit730P_ver_20240214/`.
3. Lancia il comando qui sotto: invia i dati finti usando l'utenza di prova pubblicata nel kit.

```bash
INVIO_TS_PROVA_RETE=1 .venv/bin/python -m pytest tests/test_rete.py
```

### Struttura del progetto
| Percorso | Contenuto |
|---|---|
| `invio_ts/lettori/` | lettura di XML/p7m FatturaPA, report del programma di fatturazione, PDF ed Excel cartaceo |
| `invio_ts/unione.py`, `controlli.py` | unione delle fonti e controlli prima dell'invio |
| `invio_ts/tracciato.py` | XML del Sistema TS, cifratura, validazione XSD, `.zip` |
| `invio_ts/rete.py` | l'unico modulo che usa la rete: invio, esito, ricevuta |
| `invio_ts/ricevute.py` | lettura degli esiti (PDF/CSV) e aggiornamento del registro |
| `invio_ts/gui.py` | interfaccia (tkinter) |
| `invio_ts/risorse/` | schema XSD ufficiale, certificato `SanitelCF.cer`, istruzioni per l'utente |
| `docs/NOTE_TECNICHE.md` | note tecniche sulle specifiche, con le fonti |

### Scadenza del certificato
Il certificato `SanitelCF.cer` incluso **scade il 23/01/2027**. Quando il Sistema TS ne pubblica uno nuovo, sostituisci `invio_ts/risorse/SanitelCF.cer`. In alternativa, ogni utente può selezionarlo nelle Impostazioni dell'app.

## Licenza
[MIT](LICENSE)

## Crediti

- **Twenty5 Srl** — sviluppo del progetto
- **jack-t5** — ideazione e sviluppo
- **GitHub Copilot** — sviluppo assistito
- **Claude** — sviluppo assistito
