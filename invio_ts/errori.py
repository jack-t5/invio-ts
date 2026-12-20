"""Codici di errore e gestione sicura delle eccezioni (senza valori personali)."""
from __future__ import annotations

import functools

MESSAGGI = {
    # importazione
    "XML_ILLEGGIBILE": "File XML non leggibile o non è una FatturaPA",
    "P7M_ILLEGGIBILE": "File firmato .p7m non leggibile",
    "XML_NON_FATTURA": "File XML che non è una fattura (es. ricevuta SdI): ignorato",
    "ZIP_ILLEGGIBILE": "Archivio .zip non leggibile",
    "PDF_ILLEGGIBILE": "PDF non leggibile",
    "PDF_DATI_INCOMPLETI": "Dal PDF non si ricavano tutti i dati: completali a mano",
    "REPORT_ILLEGGIBILE": "Report fatture non leggibile",
    "REPORT_COLONNE": "Nel report mancano colonne necessarie (numero, data o totale)",
    "CARTACEO_ILLEGGIBILE": "Excel del blocco cartaceo non leggibile",
    "CARTACEO_COLONNE": "L'Excel del cartaceo non ha le colonne del modello",
    "CARTACEO_RIGA": "Riga del cartaceo con dati mancanti o non validi",
    # unione fonti
    "DUPLICATO_ELIMINATO": "Fattura presente più volte (identica): tenuta una sola copia",
    "DUPLICATO_DIVERSO": "Stesso numero fattura con dati diversi: controlla",
    "DIFFERENZA_FONTI": "Le fonti (XML, report, PDF) riportano dati diversi",
    "FONTE_PDF": "Dati presi dal PDF (manca l'XML): verificali",
    "FONTE_SOLO_REPORT": "Fattura presente solo nel report: verificala",
    "OPPOSIZIONE_DA_CAUSALE": "Nella fattura è indicata l'opposizione del paziente",
    "TOTALE_INCOERENTE": "Le cifre dentro la fattura non tornano tra loro: controlla l'importo (doppio clic sulla riga)",
    "BOLLO_ESCLUSO": "Marca da bollo esclusa dall'importo",
    "VERIFICA_DATA_PAGAMENTO": "Scadenza di pagamento nell'anno successivo: controlla la data di pagamento",
    "CORRETTA_A_MANO": "Modificata a mano nella tabella",
    # controlli
    "CF_NON_VALIDO": "Codice fiscale del paziente non valido",
    "CF_MANCANTE": "Manca il codice fiscale del paziente (e non c'è opposizione)",
    "CF_UGUALE_EMITTENTE": "Il codice fiscale del paziente coincide con il tuo",
    "PAGATA_ALTRO_ANNO": "Data di pagamento fuori dall'anno dell'invio",
    "PAGAMENTO_ANTICIPATO": "Pagata prima della data fattura (segnalato al Sistema TS)",
    "IMPORTO_NON_VALIDO": "Importo mancante, zero o troppo alto",
    "NUMERO_NON_VALIDO": "Numero fattura con caratteri non ammessi dal Sistema TS",
    "DUPLICATO_NUMERO": "Numero fattura ripetuto nell'invio",
    "DESTINATARIO_NON_PERSONA": "Cliente azienda o ente (non persona fisica): non va inviata al Sistema TS",
    "DATA_PAGAMENTO_FUTURA": "Data di pagamento nel futuro: il Sistema TS la scarterebbe",
    "IVA_APPLICATA": "Fattura con IVA: controlla che sia una prestazione sanitaria (altrimenti escludila)",
    "PAGAMENTO_MISTO": "Più modalità di pagamento diverse: indica tu se è tracciato",
    "TRACCIATO_MANCANTE": "Indica se il pagamento è tracciato (sì/no)",
    "GIA_INVIATA": "Già inviata in precedenza",
    "NOTA_DI_CREDITO": "Nota di credito: non si invia come spesa",
    "STORNATA_DA_NOTA_CREDITO": "Annullata da una nota di credito",
    "NOTA_CREDITO_PARZIALE": "Nota di credito parziale: va gestita a mano sul portale",
    "DA_CANCELLARE": "Già inviata e poi stornata: verrà inviata una cancellazione",
    "NON_SELEZIONATA": "Non selezionata per l'invio",
    # generazione
    "IMPOSTAZIONI_MANCANTI": "Completa le impostazioni (codice fiscale e partita IVA)",
    "CF_EMITTENTE_NON_VALIDO": "Il tuo codice fiscale nelle impostazioni non è valido",
    "PIVA_NON_VALIDA": "La partita IVA nelle impostazioni non è valida",
    "CERTIFICATO_SCADUTO": "Il certificato di cifratura è scaduto: scaricane uno nuovo dal portale",
    "CERTIFICATO_ILLEGGIBILE": "Certificato di cifratura non leggibile",
    "XSD_NON_VALIDO": "Il file generato non rispetta lo schema ufficiale",
    "NESSUNA_FATTURA": "Nessuna fattura da inviare",
    "ZIP_TROPPO_GRANDE": "Il file supera i 5 MB: dividi l'invio per periodo",
    "SCRITTURA_FALLITA": "Impossibile scrivere il file nella cartella degli invii",
    # ricevute
    "RICEVUTA_ILLEGGIBILE": "Ricevuta non leggibile",
    "RICEVUTA_SCARTATA": "Il Sistema TS ha scartato il documento",
    "RICEVUTA_AVVISO": "Accolto con avviso dal Sistema TS",
    # invio al Sistema TS
    "WS_CREDENZIALI": "Il Sistema TS ha rifiutato codice fiscale o password (se è scaduta, cambiala entrando sul portale con le credenziali)",
    "WS_PINCODE": "Il Sistema TS ha rifiutato il pincode (password giusta, pincode sbagliato)",
    "WS_CONNESSIONE": "Impossibile collegarsi al Sistema TS: controlla la connessione a internet",
    "WS_RIFIUTATO": "Il Sistema TS ha rifiutato la richiesta",
    "WS_RISPOSTA_ILLEGGIBILE": "Risposta del Sistema TS non comprensibile",
    "WS_NOME_FILE": "Nome del file non accettato dal Sistema TS",
    "WS_AMBIENTE": "Ambiente di invio non valido",
    "WS_HOST_NON_AMMESSO": "Indirizzo non ammesso: l'app parla solo con il Sistema TS",
    "WS_FILE_SCARTATO": "Il Sistema TS non ha accolto il file",
    "INVIO_SCONOSCIUTO": "Invio non trovato nel registro",
    "NESSUN_PROTOCOLLO": "Questo invio non ha un protocollo: non è stato spedito dall'app",
    "CREDENZIALI_MANCANTI": "Inserisci password e pincode del Sistema TS",
    # struttura
    "STRUTTURA_FILE_SALTATO": "File non analizzabile, saltato",
}


class ErroreApp(Exception):
    """Eccezione con solo un codice: non porta mai valori dei dati."""

    def __init__(self, codice: str, numero: str | None = None):
        super().__init__(codice)
        self.codice = codice
        self.numero = numero
        self.dettaglio = None  # testo tecnico del Sistema TS, solo per lo schermo

    def __str__(self):
        msg = MESSAGGI.get(self.codice, self.codice)
        return (f"[{self.codice}] {msg}" + (f" (fattura {self.numero})" if self.numero else "")
                + (f"\nDettaglio: {self.dettaglio}" if self.dettaglio else ""))


def codice_per_eccezione(exc: BaseException) -> str:
    """Trasforma un'eccezione qualsiasi in un codice, senza il suo messaggio."""
    if isinstance(exc, ErroreApp):
        return exc.codice
    return "ERR_INTERNO_" + type(exc).__name__.upper()


def messaggio_sicuro(exc: BaseException) -> str:
    if isinstance(exc, ErroreApp):
        return str(exc)
    return f"[{codice_per_eccezione(exc)}] Errore imprevisto. Copia il rapporto e incollalo a chi ti assiste."


def protetto(codice_default: str):
    """Decoratore: qualsiasi eccezione diventa ErroreApp(codice) senza traceback."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **k):
            try:
                return fn(*a, **k)
            except ErroreApp:
                raise
            except Exception:  # noqa: BLE001 - voluto: nessun valore esce
                raise ErroreApp(codice_default) from None
        return wrapper
    return deco
