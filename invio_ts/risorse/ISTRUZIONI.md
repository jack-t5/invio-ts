# Invio TS – istruzioni

## Le date da ricordare
- **Entro il 22 gennaio 2027** fai l'invio. Il certificato di cifratura incluso nell'app scade il 23 gennaio 2027.
- La scadenza di legge per le spese pagate nel 2026 è il **1° febbraio 2027**. Le correzioni sono ammesse fino all'8 febbraio.

## Come funziona, in breve
1. L'app legge le fatture dalla cartella.
2. Tu controlli e correggi.
3. L'app prepara il file e lo **invia lei** al Sistema TS, a tuo nome.
4. Dopo qualche minuto scarica l'esito e la ricevuta.

Non serve nessuna delega: è un invio "in proprio", come fanno i gestionali dei professionisti.

## 1. La prima volta
1. Apri l'app. Se il Mac dice che lo sviluppatore non è identificato:
   - chiudi il messaggio;
   - apri **Impostazioni di Sistema → Privacy e sicurezza**;
   - scorri in fondo e premi **«Apri comunque»** accanto a "Invio TS", poi conferma.
   Va fatto una volta sola.
2. Nella scheda **1. Impostazioni** scrivi il tuo codice fiscale e la tua partita IVA, poi premi **Salva**.
3. Per tenere l'app nel Dock: mentre è aperta, fai clic con il tasto destro sulla sua icona nel Dock → **Opzioni → Mantieni nel Dock**.

## 2. Le credenziali del Sistema TS (servono per inviare)
Per inviare non basta SPID: servono le **credenziali del Sistema TS**, cioè:
- **codice fiscale**;
- **password**, quella con cui entri sul portale scegliendo "codice fiscale e password";
- **pincode** di 10 cifre.

**Se non le hai:**
1. Vai su **sistemats.it → Professionisti sanitari → Modalità di accesso → Accesso tramite credenziali → Richiesta credenziali**.
2. Compila il modulo. Chiede:
   - codice fiscale;
   - numero e scadenza della tessera sanitaria;
   - partita IVA;
   - PEC;
   - numero di iscrizione all'albo.
3. Le istruzioni arrivano via **PEC**.
4. Al primo accesso al portale con codice fiscale e password:
   - cambi la password;
   - imposti le domande di sicurezza;
   - stampi o salvi il PDF con il **pincode**.

**Per controllare che funzionino:** nella scheda **3. Invia** premi **«Prova accesso (non invia nulla)»** e scrivi password e pincode.
- «Accesso riuscito» → è tutto pronto.
- Errore su password → controlla di usare la password del Sistema TS, non quella di SPID. La password scade periodicamente: in quel caso entra sul portale con codice fiscale e password, cambiala e riprova.
- Errore sul pincode → controlla le 10 cifre sul PDF del pincode.

Password e pincode **non vengono mai salvati**. L'app li tiene in memoria finché resta aperta: se la chiudi, te li richiede.

## 3. Preparare i file
Metti tutto nella cartella **Documenti → Fatture TS dati**. Puoi creare sottocartelle: l'app le legge tutte.

- **Fatture elettroniche (XML) scaricate da Aruba.** Vanno bene anche i file firmati `.p7m` e gli archivi `.zip` così come li scarichi.
- **Report delle fatture emesse** esportato da Aruba (Excel o CSV). Serve come controllo.
- **PDF delle fatture.** Vengono usati solo per le fatture di cui manca l'XML.
- **Excel del blocco cartaceo.** Crealo con il pulsante «Crea modello Excel per il cartaceo» nella scheda 2 e compila una riga per ogni fattura cartacea:
  - numero (es. 1/2026);
  - data della fattura;
  - data di pagamento;
  - codice fiscale del paziente;
  - importo totale;
  - pagamento tracciato SI/NO (NO = contanti);
  - opposizione SI/NO.

## 4. Controllare le fatture
1. Scheda **2. Fatture** → premi **«Importa fatture dalla cartella»**. Se qualche file non si legge, compare una finestra con l'elenco: di solito sono file che non sono fatture.
2. Guarda la colonna **Stato**:
   - **nero** = pronta da inviare;
   - **arancione** = da controllare (es. fonti diverse, data di pagamento da verificare);
   - **rosso** = errore: la fattura NON verrà inviata finché non la correggi;
   - **grigio** = esclusa (già inviata, pagata in un altro anno, nota di credito…).
3. Correggi dove serve: **doppio clic** su una riga. Si può cambiare la data di pagamento, se il pagamento è tracciato, l'opposizione, se includerla nell'invio. Le correzioni restano salvate anche se reimporti.
   - Fattura di dicembre pagata a gennaio: scrivi la data vera di pagamento. Passerà all'anno dopo.
   - Codice fiscale sbagliato: correggilo anche nel file d'origine (Aruba o Excel cartaceo).
4. **Hai già inserito alcune fatture a mano sul portale?** Premi **«Già inviate fino a…»** e scrivi l'ultima fattura già inserita, per esempio `FNN 120` per le elettroniche e `15/2026` per il cartaceo. Così l'app non le manda due volte.

## 5. Inviare
1. Scheda **3. Invia** → **«1. Controlla e prepara il file»**. Leggi il rapporto: numero di fatture, totale, escluse e perché.
2. Se è tutto giusto → **«2. Invia al Sistema TS»**. Conferma, poi scrivi password e pincode se te li chiede.
3. Dopo pochi secondi compare **«Inviato»** con il **numero di protocollo**. Vuol dire che il Sistema TS ha ricevuto il file. Le fatture risultano inviate.

## 6. Leggere l'esito
1. Dopo qualche minuto vai nella scheda **4. Ricevute**, scegli l'invio e premi **«Aggiorna esito e scarica ricevuta»**.
   - Se dice «ancora in elaborazione», riprova più tardi.
2. La **ricevuta PDF** viene salvata accanto al file inviato, in **Documenti → Fatture TS invii**. Tienila: è la prova dell'invio.
3. Il significato degli esiti:
   - **accolte**: tutto a posto;
   - **accolte con avviso** (codici che iniziano con **W**): sono valide, non devi fare nulla;
   - **scartate** (codici che iniziano con **E**): tornano «da inviare». Correggile nella scheda 2 e rifai i due passi della scheda 3: il nuovo file conterrà solo quelle.

## 7. Se qualcosa non va
- Ogni errore ha un **codice tra parentesi quadre**, per esempio [WS_CREDENZIALI]. Puoi comunicarlo a chi ti assiste: non contiene dati personali.
- Premi **«Copia rapporto»** nella scheda 3 e condividilo con chi ti assiste (un tecnico, un assistente AI…). Il rapporto **non contiene dati dei pazienti**, solo numeri di fattura, conteggi e codici.
- Se l'app non legge bene un tuo file: scheda **«Struttura (per chiedere aiuto)»** → scegli la cartella → **Copia**. Rileggi il testo e poi condividilo. Contiene solo la forma dei file, con i dati sostituiti da segnaposto come [TESTO 16].
- Non mandare mai a nessuno i file veri delle fatture, né la password o il pincode.
- **Internet:** l'app si collega solo quando premi «Invia», «Prova accesso» o «Aggiorna esito», e solo agli indirizzi ufficiali del Sistema TS. Nient'altro.

## 8. L'anno prossimo
1. In **Impostazioni** cambia l'anno (es. 2027).
2. Svuota o archivia la cartella **Fatture TS dati** e mettici i file del nuovo anno.
3. Se l'app segnala il **certificato scaduto**, scarica la versione aggiornata dell'app o seleziona il nuovo certificato in Impostazioni. Il certificato arriva dal "kit per lo sviluppo" sul sito sistemats.it.
4. Il registro delle fatture già inviate resta salvato sul Mac.
