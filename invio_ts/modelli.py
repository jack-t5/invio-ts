"""Modello dati di una fattura, comune a tutte le fonti."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .codici import numero_ts

FONTI = ("xml", "report", "pdf", "cartaceo")


@dataclass
class Fattura:
    numero: str                      # come scritto sul documento (es. "FNN 1", "1/2026")
    data: date
    cf: str | None = None            # codice fiscale del paziente
    totale: Decimal | None = None    # importo della spesa, ENPAP compreso, bollo escluso
    bollo: Decimal = Decimal("0")
    data_pagamento: date | None = None   # se None si usa la data fattura
    tracciato: bool | None = None
    opposizione: bool = False
    nota_credito: bool = False
    rif_fattura: str | None = None   # per le note di credito
    cartacea: bool = False
    fonti: list = field(default_factory=list)
    avvisi: list = field(default_factory=list)   # codici (vedi errori.MESSAGGI)
    differenze: list = field(default_factory=list)  # nomi dei campi diversi tra le fonti
    stornata: bool = False           # annullata da una nota di credito
    # stato calcolato dai controlli
    escluso: str | None = None       # codice motivo esclusione
    errori: list = field(default_factory=list)
    selezionata: bool = True
    operazione: str = "I"            # I = inserimento, C = cancellazione
    pagamento_anticipato: bool = False
    natura: str | None = None        # Natura IVA letta dalla fattura (es. N2.2); None = N2.2
    destinatario_non_persona: bool = False
    importi_xml: dict = field(default_factory=dict, repr=False)  # dettaglio importi letti dall'XML (solo schermo)   # cliente azienda/ente: la spesa non va al Sistema TS
    _file: list = field(default_factory=list, repr=False)  # percorsi, mai mostrati nei rapporti

    @property
    def numero_ts(self) -> str:
        return numero_ts(self.numero)

    @property
    def data_pag(self) -> date:
        return self.data_pagamento or self.data

    @property
    def chiave(self) -> str:
        """Chiave univoca: numero + anno di emissione (la numerazione riparte ogni anno)."""
        return f"{self.data.year}|{self.numero_ts}"

    def avviso(self, codice: str):
        if codice not in self.avvisi:
            self.avvisi.append(codice)

    def __repr__(self):  # niente dati personali nemmeno in debug
        return f"Fattura({self.numero!r}, {self.data.isoformat()})"
