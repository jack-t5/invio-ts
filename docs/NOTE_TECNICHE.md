# Note tecniche sul tracciato del Sistema TS

> Appunti raccolti durante lo sviluppo, con i riferimenti ai documenti ufficiali (kit 730P ver. 20240214 e specifiche dei web service). Le «decisioni» sono quelle adottate dall'app; verificale per il tuo caso.


Documenti ufficiali scaricati da sistemats.it il 20/12/2026, salvati in `specifiche/`:

| Sigla | File | Cosa contiene |
|---|---|---|
| **[XSD]** | `specifiche/kit/kit730P_ver_20240214/ValidatoreXml/730_precompilata.xsd` | Schema ufficiale del file XML (kit per lo sviluppo ver. 20240214, l'ultimo pubblicato) |
| **[ES]** | `specifiche/kit/.../TracciatiWS/EsempiFileXmlInvioAsincrono/psicologo.xml` | File d'esempio ufficiale per gli psicologi |
| **[CER]** | `specifiche/kit/kit730P_ver_20240214/SanitelCF.cer` | Certificato pubblico per la cifratura |
| **[KIT]** | `specifiche/kit/.../IndicazioniTecniche.pdf`, `LEGGIMI.txt`, `changeLog.txt` | Note tecniche del kit |
| **[DT]** | `specifiche/DM_RGS_18_07_2023_AllegatoA.pdf` | Disciplinare tecnico (Allegato A al DM RGS 18/07/2023), il più recente sulla trasmissione |
| **[WS]** | `specifiche/WS_Asincrono_invio_20_12_2020.pdf` | Specifiche del servizio di invio file, v. 2.5 del 20/12/2020 |
| **[IO]** | `specifiche/Istruzioni_operative_Albi_Professionali.pdf` | Istruzioni operative per i professionisti sanitari, v. 1.1 dell'11/11/2019 |
| **[CAL]** | `specifiche/Calendario_2026.pdf` | Calendario delle scadenze per le spese 2026 |
| **[DM25]** | `specifiche/DM_RGS_29_10_2025.pdf` | Decreto RGS 29/10/2025, che rende l'invio annuale |
| **[ERR]** | `specifiche/Codici_errore_20_01_2021.pdf` | Codici di errore |
| **[RIC]** | `specifiche/Esempio_ricevuta.pdf`, `Esempio_file_ricevuta.csv` | Esempi di ricevuta |

## 0. Scadenza
- Spese **pagate** dal 01/01/2026 al 31/12/2026: invio **entro il 1° febbraio 2027**. Le modifiche sono ammesse fino all'8 febbraio 2027. [CAL] pag. 3
- Dal 2025 l'invio è **annuale**, entro il 31 gennaio dell'anno successivo. [DM25] art. 1, lett. b
- L'anno di riferimento lo decide la **data di pagamento**, non la data della fattura. [WS] pag. 17

## 1. Struttura del file
Radice `<precompilata>`. Dentro ci sono una sezione `<proprietario>` e uno o più `<documentoSpesa>`. [XSD], [DT] pag. 29-30

### Sezione proprietario (caso professionista)
| Campo | Valore | Fonte |
|---|---|---|
| `cfProprietario` | Il **mio** codice fiscale, **cifrato** | [WS] pag. 17; [ES] |
| `codiceRegione`, `codiceAsl`, `codiceSSA` | **Non si usano**: servono solo alle strutture | [WS] pag. 16-17 |

Se il codice fiscale manca o non corrisponde a quello registrato sul Sistema TS, viene scartato **tutto il file**. [DT] pag. 31

### Sezione documentoSpesa (una per fattura), nell'ordine imposto dall'XSD
| Campo | Obbl. | Valore per me | Fonte |
|---|---|---|---|
| `idSpesa/pIva` | sì | La mia P.IVA (11 cifre) | [XSD]; [WS] pag. 21 |
| `idSpesa/dataEmissione` | sì | Data della fattura, AAAA-MM-GG | [WS] pag. 21 |
| `idSpesa/numDocumentoFiscale/dispositivo` | sì | Sempre `1` per le fatture | [WS] pag. 21 |
| `idSpesa/numDocumentoFiscale/numDocumento` | sì | Numero della fattura (max 20 caratteri, univoco nell'anno) | [XSD]; [WS] pag. 21-22 |
| `idRimborso` | solo se `R` | Vedi §6 | [WS] pag. 20 |
| `dataPagamento` | sì | Data effettiva di pagamento | [WS] pag. 17 |
| `flagPagamentoAnticipato` | solo se pagato prima della fattura | `1` | [WS] pag. 17 |
| `flagOperazione` | sì | `I` (inserimento) per un invio nuovo | [WS] pag. 17-18 |
| `cfCittadino` | sì, se non c'è opposizione | Codice fiscale del paziente **cifrato** | [WS] pag. 18 |
| `pagamentoTracciato` | sì per SP | `SI` / `NO` | [WS] pag. 18 |
| `tipoDocumento` | sì | `F` (fattura) | [WS] pag. 18; [XSD] |
| `flagOpposizione` | sì (WS) | `0` oppure `1` | [WS] pag. 18 |
| `voceSpesa/tipoSpesa` | sì | `SP` | [DT] §2.7.1 pag. 15 |
| `voceSpesa/importo` | sì | Formato `58.82` (punto, 2 decimali, max 99999.99, sempre positivo) | [XSD]; [WS] pag. 20 |
| `voceSpesa/naturaIVA` | in alternativa ad `aliquotaIVA` | `N2.2` | [WS] pag. 20 |

Regole di controllo sui dati:
- `idSpesa` deve essere unico nel file; un documento già inviato in passato viene scartato. [DT] pag. 31
- `dataPagamento` deve essere uguale o successiva a `dataEmissione`. Se è precedente serve `flagPagamentoAnticipato=1`. [WS] pag. 17
- L'anno di pagamento deve essere quello in corso. Fa eccezione gennaio, quando si possono ancora inviare i pagamenti dell'anno precedente. [WS] pag. 17

## 2. Campi cifrati e modalità di cifratura
- Si cifrano **`cfProprietario`** e **`cfCittadino`**, e nient'altro nel file. [WS] pag. 17-18 ("Campo cifrato"); [KIT] IndicazioniTecniche
- Metodo: chiave pubblica **RSA** del certificato X.509 `SanitelCF.cer`, **padding PKCS#1 v1.5**, risultato in **Base64**. [DT] §3 pag. 28 e §4.4 pag. 63; [ES] (valori Base64)
- La cifratura PKCS#1 v1.5 è casuale: lo stesso codice fiscale dà ogni volta un testo diverso. È normale.
- ⚠️ **DA VERIFICARE**: il certificato nel kit **scade il 23/01/2027**, prima della scadenza del 1° febbraio 2027 (`openssl x509`: notAfter = Jan 23 15:27:17 2027 GMT). Se carico dopo il 23 gennaio probabilmente serve un certificato nuovo, che il portale pubblicherà. Ti propongo di caricare **prima del 23 gennaio 2027**, oppure di riscaricare il kit a fine gennaio.

## 3. Valori per una psicologa in forfettario
| Punto | Valore | Fonte / stato |
|---|---|---|
| Tipo documento | `F` | [WS] pag. 18 |
| Tipo spesa | `SP` (prestazioni sanitarie). Per gli psicologi è ammesso anche `AA`, che qui non serve | [DT] §2.7.1 |
| Natura IVA | `N2.2`, in alternativa ad `aliquotaIVA`. Per le fatture sono ammessi i valori da N1 a N7 con sottovalori (max 4 caratteri) | [WS] pag. 20. L'uso di N2.2 per il forfettario è la normativa IVA, non il Sistema TS |
| Contributo integrativo ENPAP 2% | **DECISO (20/12/2026): una sola voce SP con il totale, es. 60,00** — vedi §8. Contesto: Le specifiche dicono solo che `importo` è "l'importo di ogni singola spesa sostenuta" [WS] pag. 20 e che `AA` copre anche i "contributi... riportati nei documenti fiscali" [DT] pag. 35. Ci sono due strade: **(a)** un'unica voce SP da 60,00; **(b)** due voci, SP 58,82 + AA 1,18. Nessun documento ufficiale lo dice in modo esplicito. Scegli tu, sentito il commercialista o l'ENPAP |
| Marca da bollo 2 € | **DECISO: esclusa dall'importo** (le fatture reali non hanno bollo) — vedi §8. Contesto: Il tracciato non ne parla. Strade possibili: (a) esclusa, perché non è una spesa sanitaria; (b) inclusa nell'importo SP; (c) voce `AA` separata da 2,00. Anche qui decide il commercialista |
| Pagamento tracciato | `SI` per carta, bonifico, POS; `NO` per contanti. Obbligatorio per SP | [WS] pag. 18; [DT] pag. 32 |
| Opposizione del paziente | `flagOpposizione=1` e **`cfCittadino` assente**. Tutto il resto del documento va inviato comunque | [WS] pag. 18; [DT] pag. 31-32 |
| Numero fattura con spazio (es. "FNN 1") | **DECISO: si tolgono gli spazi → `FNN1`** — vedi §8. Contesto: L'XSD ammette solo lettere, cifre e `_ . / \ -` (max 20): **lo spazio non è ammesso** e il file verrebbe rifiutato. Opzioni: "FNN1", "FNN-1" oppure solo "1". Il numero deve restare univoco nell'anno e coerente con quello che il paziente vede in fattura. Come compare il numero nei tuoi XML Aruba (campo `Numero`) lo scopriamo con la modalità "Struttura" | [XSD] `numDocType` |

## 4. Fatture pagate in un anno diverso
Una fattura di dicembre 2026 pagata a gennaio 2027 rientra nelle spese **2027** e si invierà a gennaio 2028. [WS] pag. 17

## 5. Caricamento e credenziali
- Formato richiesto: un file **.zip** che contiene **un solo XML**. Max **5 MB**. Il nome dello .zip va da 6 a 60 caratteri e deve finire in `.zip` (es. `invio_2026_01.zip`). [WS] pag. 8-9, errori 101/102/108
- Il **pincode** serve per l'invio tramite **web service**, dove va cifrato con lo stesso certificato. Il pincode si stampa in PDF dall'area riservata al primo accesso. [WS] pag. 9 e 13-14; [IO] pag. 7; [DT] pag. 38 e 69
- ⚠️ **DA VERIFICARE, è il punto più importante**: le istruzioni ufficiali per i professionisti [IO] §2 pag. 8 prevedono due canali:
  1. l'**applicazione web** del portale, per inserire **una fattura alla volta**;
  2. i **web service** (sincrono o asincrono) per inviare il file .zip da un software, con credenziali di sistema e pincode.

  Nei documenti pubblici **non trovo una pagina del portale dove si carica a mano uno .zip** dopo l'accesso con SPID. Mi serve che tu controlli: entra nel portale con SPID → Spese sanitarie e guarda se c'è una voce tipo "Invio file" o "Upload". Se c'è, l'app resta com'è previsto. Se non c'è, le alternative sono:
  - (a) l'app invia lei lo .zip tramite web service, con il tuo pincode e le credenziali del Sistema TS. Però va contro la regola "nessuna chiamata di rete";
  - (b) inserimento manuale fattura per fattura dall'applicazione web (circa 186 fatture), con l'app che prepara un elenco ordinato da copiare;
  - (c) delega a un intermediario (commercialista) che carica lo .zip prodotto dall'app.
- Ricevute: l'esito arriva come **PDF** e, se ci sono errori, come **CSV** con i codici di errore. Si scaricano dall'area riservata. [IO] §3 pag. 10; [RIC]

- ✅ **VERIFICATO (20/12/2026)**: nel portale web (menu 730preWeb) **non c'è** il caricamento di un file .zip. C'è solo «Inserimento spese sanitarie», con un documento alla volta. **Decisione: l'app invia da sola con il web service asincrono** (`inviaFileMtom`), "invio in proprio", senza delega.
  - Autenticazione: HTTP Basic (CF + password Sistema TS, non SPID); `pincodeInvianteCifrato` = pincode cifrato con SanitelCF; `datiProprietario/cfProprietario` **in chiaro** nella richiesta [KIT IndicazioniTecniche].
  - Esiti: `EsitoInvii` (stato 0/1 in corso, 2 ok, 3 con errori/segnalazioni, 5/9 scartato), `RicevutaPdf`, `DettaglioErrori` (CSV compresso in .zip) [RIC].
  - **Prova sull'ambiente di TEST ufficiale riuscita** con dati finti e l'utenza di prova del kit: codice 000 + protocollo, stato 3, 12 inviati / 2 accolti / 10 avvisi W003 (CF finti non in anagrafe) / 0 errori; PDF e CSV scaricati. Vedi `tests/test_rete.py` (`INVIO_TS_PROVA_RETE=1`).
  - «Prova accesso» = esito di un protocollo inesistente: WS09 = credenziali OK, WS07 = pincode errato, fault "autenticazione" = password errata.
  - L'ambiente di test usa la CA "Sogei Certification Authority Test" (inclusa solo per quell'indirizzo); la produzione ha un certificato Sectigo pubblico verificato con i certificati di sistema.
  - Regola sulla rete modificata su richiesta dell'utente: l'app si collega **solo** agli host `invioSS730p(Test).sanita.finanze.it` e solo su sua azione.

## 6. Fatture annullate, note di credito, correzioni
- **Fattura annullata non ancora inviata**: non si invia.
- **Fattura già inviata e poi annullata**: si invia lo stesso `idSpesa` con `flagOperazione=C` (cancellazione). [DT] pag. 30-31
- **Fattura già inviata con dati sbagliati**: `flagOperazione=V`, che sostituisce tutti i dati. Il numero e la data della fattura però non si possono variare: in quel caso serve una cancellazione `C` seguita da un nuovo inserimento `I`. [DT] pag. 30
- **Nota di credito / rimborso al paziente**: `flagOperazione=R` con `idRimborso` uguale all'`idSpesa` della fattura originale, importo positivo e `dataPagamento` = data del documento di rimborso. È ammesso un solo rimborso per fattura. [WS] pag. 17 e 20; [DT] pag. 33. **DA VERIFICARE** se ti capita davvero, e se sì in quale forma.

## 7. Altre osservazioni
- Validazione: lo schema [XSD] va bene per un controllo locale con `lxml`, senza rete. L'XSD considera facoltativi alcuni campi che il [WS] dà come obbligatori (`pagamentoTracciato`, `tipoDocumento`, `flagOpposizione`): l'app li scrive sempre.
- Il kit più recente sul portale è del 14/02/2024. Non ci sono schemi più nuovi per il 2026: il DM 29/10/2025 cambia solo la scadenza e l'accesso dell'Agenzia, non il tracciato. [DM25]

## 8. Decisioni prese (20/12/2026)
| Punto | Decisione |
|---|---|
| Caricamento .zip dal portale | **Verificato**: nel portale web non c'è il caricamento di file; si usa il web service (§5) |
| ENPAP 2% | **Una sola voce SP con il totale della fattura, ENPAP compreso** (es. 60,00) |
| Marca da bollo | Le fatture reali sono tutte sedute singole sotto 77,47 €, quindi senza bollo. Se una fattura con bollo compare comunque, l'app **esclude i 2 € dall'importo** e lo segnala nel rapporto (scelta prudente, modificabile) |
| Numero fattura | Si tolgono gli spazi: "FNN 1" → `FNN1`. I numeri del cartaceo ("1/2026") restano invariati |
| Certificato | Caricare **entro il 22/01/2027** |
