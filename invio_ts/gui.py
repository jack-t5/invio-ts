"""Interfaccia grafica (tkinter) di Invio TS. Tutta in italiano.

Sullo schermo i dati possono comparire (è lo schermo dell'utente).
Nei messaggi di errore e nel rapporto no: solo numeri fattura e codici.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tkinter as tk
import webbrowser
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .archivio import Correzioni, Impostazioni, Registro
from .codici import cf_valido, chiave_ordinamento, normalizza_cf, piva_valida
from .controlli import controlla, da_inviare
from .errori import MESSAGGI, ErroreApp, messaggio_sicuro
from .importazione import importa_cartella
from .lettori.cartaceo import crea_modello
from .lettori.comune import a_data
from .rapporto import crea_rapporto
from .rete import STATI_FINALI, ClientTS, Credenziali
from .ricevute import applica_esito, applica_esito_ws
from .struttura import genera_struttura
from .tracciato import Cifratore, genera, scadenza_certificato

PORTALE = "https://sistemats1.sanita.finanze.it/portale/web/guest/spese-sanitarie-professionisti-sanitari"
COLONNE = [("sel", "Invia", 50), ("numero", "Numero", 90), ("data", "Data fattura", 90), ("pag", "Pagata il", 90),
           ("cf", "Cod. fiscale paziente", 150), ("importo", "Importo", 80), ("tracciato", "Tracciato", 70),
           ("opp", "Opposiz.", 65), ("fonti", "Fonti", 110), ("stato", "Stato", 330)]


def _it(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def _eur(x: Decimal | None) -> str:
    if x is None:
        return ""
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Invio TS – spese sanitarie ({__version__})")
        self.geometry("1250x760")
        self.minsize(1000, 600)
        self.report_callback_exception = self._errore_callback
        self.imp = Impostazioni.carica()
        self.registro = Registro.carica()
        self.correzioni = Correzioni()
        self.fatture = []
        self.problemi = []
        self.ultimo_rapporto = ""
        self.ultimo_zip = None
        self.ultimo_invio = None
        self.credenziali = None   # password e pincode: solo in memoria, finché l'app resta aperta

        stile = ttk.Style(self)
        stile.configure("Titolo.TLabel", font=("Helvetica", 15, "bold"))
        stile.configure("Grande.TButton", font=("Helvetica", 13), padding=6)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self._tab_impostazioni()
        self._tab_fatture()
        self._tab_genera()
        self._tab_ricevute()
        self._tab_struttura()
        self._tab_istruzioni()
        if not self.imp.complete:
            self.nb.select(0)
            self.after(300, lambda: messagebox.showinfo(
                "Benvenuto", "Primo avvio: inserisci il tuo codice fiscale e la partita IVA, poi premi «Salva»."))
        else:
            self.nb.select(1)

    # ------------------------------------------------------------ errori
    def _errore_callback(self, exc_type, exc, tb):
        messagebox.showerror("Errore", messaggio_sicuro(exc))

    def _esegui(self, fn, *a, **k):
        try:
            return fn(*a, **k)
        except ErroreApp as e:
            messagebox.showerror("Attenzione", str(e))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Errore", messaggio_sicuro(e))
        return None

    # ------------------------------------------------------------ 1. impostazioni
    def _tab_impostazioni(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="1. Impostazioni")
        ttk.Label(f, text="I tuoi dati di emittente", style="Titolo.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        self.v_cf = tk.StringVar(value=self.imp.cf)
        self.v_piva = tk.StringVar(value=self.imp.piva)
        self.v_anno = tk.StringVar(value=str(self.imp.anno))
        self.v_cart = tk.StringVar(value=self.imp.cartella_import)
        self.v_invii = tk.StringVar(value=self.imp.cartella_invii)
        self.v_cert = tk.StringVar(value=self.imp.certificato)
        righe = [("Il tuo codice fiscale", self.v_cf, None), ("La tua partita IVA", self.v_piva, None),
                 ("Anno delle spese da inviare", self.v_anno, None),
                 ("Cartella con le fatture", self.v_cart, "cartella"),
                 ("Cartella dove salvare gli invii", self.v_invii, "cartella"),
                 ("Certificato di cifratura (vuoto = quello incluso)", self.v_cert, "file")]
        for i, (et, var, tipo) in enumerate(righe, start=1):
            ttk.Label(f, text=et).grid(row=i, column=0, sticky="w", pady=4)
            ttk.Entry(f, textvariable=var, width=70).grid(row=i, column=1, sticky="we", pady=4)
            if tipo:
                ttk.Button(f, text="Scegli…", command=lambda v=var, t=tipo: self._scegli(v, t)).grid(row=i, column=2, padx=6)
        self.l_cert = ttk.Label(f, text="")
        self.l_cert.grid(row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Button(f, text="Salva", style="Grande.TButton", command=self._salva_impostazioni).grid(row=9, column=0, sticky="w", pady=16)
        ttk.Label(f, foreground="#555", wraplength=900, justify="left", text=(
            "I dati restano solo su questo Mac (cartella Libreria/Application Support/Invio TS). "
            "L'app si collega a internet solo quando premi «Invia», «Prova accesso» o «Aggiorna esito», "
            "e solo agli indirizzi ufficiali del Sistema TS. Password e pincode non vengono mai salvati.")
        ).grid(row=10, column=0, columnspan=3, sticky="w")
        f.columnconfigure(1, weight=1)
        self._aggiorna_cert()

    def _scegli(self, var, tipo):
        if tipo == "cartella":
            p = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        else:
            p = filedialog.askopenfilename(filetypes=[("Certificato", "*.cer *.pem *.crt"), ("Tutti", "*")])
        if p:
            var.set(p)

    def _aggiorna_cert(self):
        sc = scadenza_certificato(self.imp.certificato or None)
        if sc is None:
            self.l_cert.config(text="⚠️ Certificato di cifratura non leggibile.", foreground="#b00")
            return
        giorni = (sc - datetime.now(timezone.utc)).days
        colore = "#b00" if giorni < 0 else ("#b60" if giorni < 45 else "#070")
        testo = f"Certificato di cifratura valido fino al {sc:%d/%m/%Y}"
        if giorni < 0:
            testo += " – SCADUTO: scarica quello nuovo dal portale e selezionalo qui sopra."
        elif giorni < 45:
            testo += f" (mancano {giorni} giorni: carica prima di quella data)."
        self.l_cert.config(text=testo, foreground=colore)

    def _salva_impostazioni(self):
        cf = normalizza_cf(self.v_cf.get()) or ""
        piva = self.v_piva.get().strip()
        if not cf_valido(cf):
            messagebox.showerror("Attenzione", MESSAGGI["CF_EMITTENTE_NON_VALIDO"])
            return
        if not piva_valida(piva):
            messagebox.showerror("Attenzione", MESSAGGI["PIVA_NON_VALIDA"])
            return
        try:
            anno = int(self.v_anno.get())
        except ValueError:
            messagebox.showerror("Attenzione", "Anno non valido")
            return
        self.imp = Impostazioni(cf=cf, piva=piva, anno=anno, cartella_import=self.v_cart.get().strip(),
                                cartella_invii=self.v_invii.get().strip(), certificato=self.v_cert.get().strip())
        self.imp.salva()
        self.v_cf.set(cf)
        self._aggiorna_cert()
        messagebox.showinfo("Fatto", "Impostazioni salvate.")
        self.nb.select(1)

    # ------------------------------------------------------------ 2. fatture
    def _tab_fatture(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="2. Fatture")
        alto = ttk.Frame(f)
        alto.pack(fill="x")
        ttk.Button(alto, text="📂 Importa fatture dalla cartella", style="Grande.TButton", command=self._importa).pack(side="left")
        ttk.Button(alto, text="Crea modello Excel per il cartaceo", command=self._modello).pack(side="left", padx=8)
        self.l_import = ttk.Label(alto, text="Nessuna fattura importata.")
        self.l_import.pack(side="left", padx=12)

        filtri = ttk.Frame(f)
        filtri.pack(fill="x", pady=6)
        ttk.Label(filtri, text="Dal").pack(side="left")
        self.v_dal = tk.StringVar()
        ttk.Entry(filtri, textvariable=self.v_dal, width=11).pack(side="left", padx=3)
        ttk.Label(filtri, text="al").pack(side="left")
        self.v_al = tk.StringVar()
        ttk.Entry(filtri, textvariable=self.v_al, width=11).pack(side="left", padx=3)
        ttk.Label(filtri, text="  Numero contiene").pack(side="left")
        self.v_cerca = tk.StringVar()
        ttk.Entry(filtri, textvariable=self.v_cerca, width=12).pack(side="left", padx=3)
        ttk.Label(filtri, text="  Mostra").pack(side="left")
        self.v_mostra = tk.StringVar(value="tutte")
        ttk.Combobox(filtri, textvariable=self.v_mostra, width=16, state="readonly",
                     values=["tutte", "da inviare", "escluse", "con avvisi", "elettroniche", "cartacee"]).pack(side="left", padx=3)
        ttk.Button(filtri, text="Filtra", command=self._ridisegna).pack(side="left", padx=6)
        ttk.Button(filtri, text="Togli filtri", command=self._togli_filtri).pack(side="left")

        corpo = ttk.Frame(f)
        corpo.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(corpo, columns=[c[0] for c in COLONNE], show="headings", selectmode="extended")
        for k, t, w in COLONNE:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w", stretch=(k == "stato"))
        sb = ttk.Scrollbar(corpo, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.tag_configure("escluso", foreground="#888")
        self.tree.tag_configure("errore", foreground="#b00")
        self.tree.tag_configure("avviso", foreground="#a60")
        self.tree.bind("<Double-1>", lambda e: self._modifica())

        az = ttk.Frame(f)
        az.pack(fill="x", pady=(6, 2))
        az2 = ttk.Frame(f)
        az2.pack(fill="x", pady=(0, 6))
        for testo, cmd in [("Modifica…", self._modifica), ("✓ Includi", lambda: self._imposta(selezionata=True)),
                           ("✗ Escludi", lambda: self._imposta(selezionata=False)),
                           ("Tracciato SÌ", lambda: self._imposta(tracciato=True)),
                           ("Tracciato NO", lambda: self._imposta(tracciato=False)),
                           ("Data pagamento…", self._data_pag_multipla)]:
            ttk.Button(az, text=testo, command=cmd).pack(side="left", padx=2)
        ttk.Label(az2, text="Fatture spedite in altro modo:").pack(side="left", padx=(2, 6))
        ttk.Button(az2, text="Segna come già inviate", command=lambda: self._segna_inviate(True)).pack(side="left", padx=2)
        ttk.Button(az2, text="Togli da «già inviate»", command=lambda: self._segna_inviate(False)).pack(side="left", padx=2)
        ttk.Button(az2, text="Già inviate fino a…", command=self._inviate_fino_a).pack(side="left", padx=2)
        self.l_somma = ttk.Label(f, text="", font=("Helvetica", 13, "bold"))
        self.l_somma.pack(anchor="w")
        ttk.Label(f, foreground="#555", text="Suggerimento: seleziona più righe con ⌘ o ⇧, poi usa i pulsanti. Doppio clic su una riga per modificarla.").pack(anchor="w")

    def _modello(self):
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=f"Blocco cartaceo {self.imp.anno}.xlsx",
                                         initialdir=self.imp.cartella_import, filetypes=[("Excel", "*.xlsx")])
        if p:
            self._esegui(crea_modello, Path(p))
            subprocess.run(["open", "-R", p], check=False)

    def _importa(self):
        if not self.imp.complete:
            messagebox.showwarning("Attenzione", MESSAGGI["IMPOSTAZIONI_MANCANTI"])
            self.nb.select(0)
            return
        cart = Path(self.imp.cartella_import)
        if not cart.is_dir():
            p = filedialog.askdirectory(title="Scegli la cartella con le fatture")
            if not p:
                return
            cart = Path(p)
        self.config(cursor="watch")
        self.update()
        try:
            es = self._esegui(importa_cartella, cart, self.imp.cf)
        finally:
            self.config(cursor="")
        if es is None:
            return
        self.fatture, self.problemi = es.fatture, es.problemi
        self.sullo_schermo = es.sullo_schermo
        self.correzioni.applica(self.imp.piva, self.fatture)
        c = es.conteggi
        self.l_import.config(text=f"Letti: {c['xml']} XML, {c['pdf']} PDF, {c['report']} report, {c['cartaceo']} Excel cartaceo"
                                  + (f" – {len(self.problemi)} file con problemi" if self.problemi else ""))
        self._ricontrolla()
        if es.sullo_schermo:
            self._mostra_problemi_import(es.sullo_schermo)

    def _mostra_problemi_import(self, voci):
        w = tk.Toplevel(self)
        w.title("File che non ho potuto leggere")
        w.transient(self)
        ttk.Label(w, padding=10, wraplength=640, justify="left", text=(
            "Questi file sono stati saltati. Spesso è normale (file che non sono fatture). "
            "Se uno di questi è una fattura vera, aprilo per controllarlo; se non capisci il motivo, "
            "comunica a chi ti assiste SOLO il codice tra parentesi quadre, non il nome del file.")).pack(anchor="w")
        t = tk.Text(w, width=90, height=min(20, len(voci) + 2), font=("Menlo", 12))
        for cod, nome in voci:
            t.insert("end", f"[{cod}] {MESSAGGI.get(cod, '')}\n      {nome}\n")
        t.config(state="disabled")
        t.pack(padx=10, fill="both", expand=True)
        ttk.Button(w, text="Chiudi", command=w.destroy).pack(pady=8)
        w.update_idletasks()
        w.geometry(f"+{self.winfo_rootx() + 80}+{self.winfo_rooty() + 80}")
        w.lift()
        w.focus_force()

    def _ricontrolla(self):
        controlla(self.fatture, self.imp.anno, self.imp.piva, self.imp.cf, self.registro)
        self._ridisegna()

    def _togli_filtri(self):
        self.v_dal.set("")
        self.v_al.set("")
        self.v_cerca.set("")
        self.v_mostra.set("tutte")
        self._ridisegna()

    def _visibile(self, f) -> bool:
        dal, al = a_data(self.v_dal.get()), a_data(self.v_al.get())
        if dal and f.data < dal or al and f.data > al:
            return False
        cerca = self.v_cerca.get().strip().upper().replace(" ", "")
        if cerca and cerca not in f.numero_ts.upper():
            return False
        m = self.v_mostra.get()
        invia = f.escluso is None and f.selezionata
        return {"tutte": True, "da inviare": invia, "escluse": not invia, "con avvisi": bool(f.avvisi),
                "elettroniche": not f.cartacea, "cartacee": f.cartacea}[m]

    def _stato(self, f) -> tuple[str, str]:
        if f.escluso:
            return MESSAGGI.get(f.escluso, f.escluso), ("errore" if f.errori else "escluso")
        if not f.selezionata:
            return "Non selezionata", "escluso"
        testo = "Da inviare" + (" (CANCELLAZIONE)" if f.operazione == "C" else "")
        if f.avvisi:
            testo += " – " + "; ".join(MESSAGGI.get(a, a) + (f" ({', '.join(f.differenze)})" if a == "DIFFERENZA_FONTI" else "")
                                       for a in f.avvisi)
            return testo, "avviso"
        return testo, ""

    def _ridisegna(self):
        self.tree.delete(*self.tree.get_children())
        ordinate = sorted(enumerate(self.fatture), key=lambda x: (x[1].cartacea, x[1].data.year, chiave_ordinamento(x[1].numero)))
        for i, f in ordinate:
            if not self._visibile(f):
                continue
            stato, tag = self._stato(f)
            invia = f.escluso is None and f.selezionata
            self.tree.insert("", "end", iid=str(i), tags=(tag,), values=(
                "✓" if invia else "", f.numero, _it(f.data), _it(f.data_pag), f.cf or ("(opposizione)" if f.opposizione else ""),
                _eur(f.totale), {True: "SÌ", False: "NO", None: "?"}[f.tracciato], "SÌ" if f.opposizione else "",
                "+".join(f.fonti), stato))
        sel = da_inviare(self.fatture)
        tot = sum((f.totale for f in sel if f.operazione == "I"), Decimal("0"))
        self.l_somma.config(text=f"Da inviare: {len(sel)} fatture – totale {_eur(tot)} €    "
                                 f"(escluse: {len(self.fatture) - len(sel)})")

    def _selezionate(self):
        return [self.fatture[int(i)] for i in self.tree.selection()]

    def _imposta(self, **campi):
        sel = self._selezionate()
        if not sel:
            messagebox.showinfo("Nessuna riga", "Seleziona prima una o più righe nella tabella.")
            return
        for f in sel:
            orig = {c: getattr(f, c) for c in Correzioni.CAMPI}
            for k, v in campi.items():
                setattr(f, k, v)
            self.correzioni.ricorda(self.imp.piva, f, orig)
        self._ricontrolla()

    def _data_pag_multipla(self):
        sel = self._selezionate()
        if not sel:
            messagebox.showinfo("Nessuna riga", "Seleziona prima una o più righe nella tabella.")
            return
        s = _chiedi(self, "Data di pagamento", f"Data di pagamento per {len(sel)} fatture (gg/mm/aaaa).\nLascia vuoto per usare la data della fattura:")
        if s is None:
            return
        d = a_data(s) if s.strip() else None
        if s.strip() and not d:
            messagebox.showerror("Attenzione", "Data non valida.")
            return
        self._imposta(data_pagamento=d)

    def _modifica(self):
        sel = self._selezionate()
        if len(sel) != 1:
            messagebox.showinfo("Una riga", "Seleziona una sola riga da modificare.")
            return
        orig = {c: getattr(sel[0], c) for c in Correzioni.CAMPI}
        DialogoFattura(self, sel[0])
        self.correzioni.ricorda(self.imp.piva, sel[0], orig)
        self._ricontrolla()

    def _segna_inviate(self, inviata: bool):
        sel = self._selezionate()
        if not sel:
            messagebox.showinfo("Nessuna riga", "Seleziona prima una o più righe nella tabella.")
            return
        for f in sel:
            if inviata:
                self.registro.segna(self.imp.piva, f, "manuale")
            else:
                self.registro.togli(self.imp.piva, f)
        self.registro.salva()
        self._ricontrolla()

    def _inviate_fino_a(self):
        s = _chiedi(self, "Già inviate fino a…",
                    "Scrivi il numero dell'ULTIMA fattura già caricata sul portale\n"
                    "(es. FNN 120 per le elettroniche, oppure 15/2026 per il cartaceo).\n"
                    "Tutte quelle con numero uguale o precedente verranno segnate come già inviate:")
        if not s or not s.strip():
            return
        limite = chiave_ordinamento(s)
        cartaceo = "/" in s
        n = 0
        for f in self.fatture:
            if f.cartacea != cartaceo or f.nota_credito or f.data.year != self.imp.anno:
                continue
            k = chiave_ordinamento(f.numero)
            try:
                if [type(x) for x in k] == [type(x) for x in limite] and k <= limite:
                    self.registro.segna(self.imp.piva, f, "manuale")
                    n += 1
            except TypeError:
                continue
        self.registro.salva()
        self._ricontrolla()
        messagebox.showinfo("Fatto", f"Segnate come già inviate: {n} fatture.")

    # ------------------------------------------------------------ 3. invia
    def _tab_genera(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="3. Invia")
        ttk.Label(f, text="Prepara il file e invialo al Sistema TS", style="Titolo.TLabel").pack(anchor="w")
        ttk.Label(f, wraplength=1100, justify="left", foreground="#555", text=(
            "Passo 1: «Controlla e prepara» crea il file .zip e mostra il rapporto qui sotto.  "
            "Passo 2: «Invia» lo spedisce al Sistema TS con le tue credenziali (codice fiscale, password e pincode del Sistema TS).")
        ).pack(anchor="w", pady=(2, 6))
        b1 = ttk.Frame(f)
        b1.pack(fill="x", pady=(0, 4))
        ttk.Button(b1, text="⚙️ 1. Controlla e prepara il file", style="Grande.TButton", command=self._genera).pack(side="left")
        ttk.Button(b1, text="📤 2. Invia al Sistema TS", style="Grande.TButton", command=self._invia).pack(side="left", padx=8)
        b2 = ttk.Frame(f)
        b2.pack(fill="x", pady=(0, 8))
        ttk.Button(b2, text="🔑 Prova accesso (non invia nulla)", command=self._prova_accesso).pack(side="left")
        ttk.Button(b2, text="Copia rapporto", command=self._copia_rapporto).pack(side="left", padx=6)
        ttk.Button(b2, text="Mostra il file nel Finder", command=self._mostra_zip).pack(side="left", padx=6)
        ttk.Button(b2, text="🌐 Apri il portale Sistema TS", command=lambda: webbrowser.open(PORTALE)).pack(side="left", padx=6)
        self.t_rapporto = tk.Text(f, wrap="word", font=("Menlo", 12))
        self.t_rapporto.pack(fill="both", expand=True)
        self.t_rapporto.insert("1.0", "Qui comparirà il rapporto (anonimo: solo numeri fattura, conteggi e codici).")

    def _genera(self):
        if not self.fatture:
            messagebox.showinfo("Nessuna fattura", "Prima importa le fatture (scheda 2).")
            return
        self._ricontrolla()
        sel = da_inviare(self.fatture)
        if not sel:
            messagebox.showwarning("Attenzione", MESSAGGI["NESSUNA_FATTURA"])
            return
        errori_rossi = [f for f in self.fatture if f.errori and f.selezionata]
        if errori_rossi and not messagebox.askyesno("Fatture con errori",
                f"{len(errori_rossi)} fatture hanno errori e NON saranno nel file (vedi tabella, righe rosse).\n"
                f"Nel file ci saranno {len(sel)} fatture. Continuo?"):
            return
        res = self._esegui(genera, sel, self.imp.cf, self.imp.piva, self.imp.anno, Path(self.imp.cartella_invii),
                           self.imp.certificato or None)
        if res is None:
            return
        zip_path, err = res
        self.ultimo_rapporto = crea_rapporto(self.fatture, self.imp.anno, self.problemi,
                                             zip_path.name if zip_path else None, err)
        self.t_rapporto.delete("1.0", "end")
        self.t_rapporto.insert("1.0", self.ultimo_rapporto)
        if err:
            messagebox.showerror("Attenzione", MESSAGGI["XSD_NON_VALIDO"] + ". Copia il rapporto e incollalo a chi ti assiste.")
            return
        self.ultimo_zip = zip_path
        self.ultimo_invio = zip_path.stem
        self.registro.registra_invio(self.ultimo_invio, zip_path.name,
                                     {self.registro.chiave(self.imp.piva, f): {"numero": f.numero_ts, "data": f.data.isoformat()} for f in sel},
                                     {self.registro.chiave(self.imp.piva, f): f.operazione for f in sel})
        self.registro.invii[self.ultimo_invio]["percorso"] = str(zip_path)
        self.registro.salva()
        self._aggiorna_invii()
        messagebox.showinfo("File pronto",
                            f"Creato {zip_path.name} con {len(sel)} fatture "
                            f"(totale {_eur(sum((f.totale for f in sel), Decimal('0')))} €).\n\n"
                            "Controlla il rapporto. Se è tutto giusto, premi «2. Invia al Sistema TS».")

    # ---- credenziali e invio
    def _chiedi_credenziali(self) -> Credenziali | None:
        if self.credenziali:
            return self.credenziali
        if not self.imp.complete:
            messagebox.showwarning("Attenzione", MESSAGGI["IMPOSTAZIONI_MANCANTI"])
            self.nb.select(0)
            return None
        d = DialogoCredenziali(self, self.imp.cf)
        if d.risultato:
            self.credenziali = d.risultato
        return self.credenziali

    def _client(self):
        cred = self._chiedi_credenziali()
        if not cred:
            return None
        cifr = self._esegui(Cifratore, self.imp.certificato or None)
        if cifr is None:
            return None
        return ClientTS(cred, cifr.cifra, ambiente="produzione")

    def _in_rete(self, fn, *a):
        """Esegue una chiamata al Sistema TS con il cursore di attesa; credenziali rifiutate = dimenticate."""
        self.config(cursor="watch")
        self.update()
        try:
            return fn(*a)
        except ErroreApp as e:
            if e.codice in ("WS_CREDENZIALI", "WS_PINCODE"):
                self.credenziali = None
            messagebox.showerror("Sistema TS", str(e))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Errore", messaggio_sicuro(e))
        finally:
            self.config(cursor="")
        return None

    def _prova_accesso(self):
        c = self._client()
        if c and self._in_rete(lambda: (c.prova_accesso(), True)[1]):
            messagebox.showinfo("Accesso riuscito",
                                "Codice fiscale, password e pincode sono giusti.\nNon è stato inviato nessun dato.")

    def _invio_da_spedire(self):
        if self.ultimo_invio and self.registro.invii.get(self.ultimo_invio, {}).get("stato") == "generato":
            return self.ultimo_invio
        pronti = [k for k, v in self.registro.invii.items() if v.get("stato") == "generato" and v.get("percorso")
                  and Path(v["percorso"]).exists()]
        return max(pronti, key=lambda k: self.registro.invii[k]["creato"]) if pronti else None

    def _invia(self):
        id_inv = self._invio_da_spedire()
        if not id_inv:
            messagebox.showinfo("Nessun file da inviare", "Prima premi «1. Controlla e prepara il file».")
            return
        inv = self.registro.invii[id_inv]
        zip_path = Path(inv["percorso"])
        if not messagebox.askyesno("Conferma invio",
                f"Sto per inviare al Sistema TS il file\n{zip_path.name}\ncon {len(inv['documenti'])} fatture.\n\n"
                "È l'invio vero (non una prova). Procedo?"):
            return
        c = self._client()
        if not c:
            return
        r = self._in_rete(c.invia_zip, zip_path)
        if r is None:
            return
        if not r.accolto:
            messagebox.showerror("Sistema TS", f"{MESSAGGI['WS_FILE_SCARTATO']}.\nCodice {r.codice}: {r.descrizione}")
            return
        self.registro.conferma_invio(id_inv)
        inv["protocollo"] = r.protocollo
        inv["data_invio"] = r.data
        inv["stato"] = "spedito"
        self.registro.salva()
        self._ricontrolla()
        self._aggiorna_invii(id_inv)
        self.t_rapporto.insert("end", f"\n\nINVIATO il {r.data} – protocollo {r.protocollo}\n")
        messagebox.showinfo("Inviato",
                            f"Il Sistema TS ha ricevuto il file.\nProtocollo: {r.protocollo}\n\n"
                            "Ora lo sta elaborando: tra qualche minuto vai nella scheda «4. Ricevute» "
                            "e premi «Aggiorna esito e scarica ricevuta».")
        self.nb.select(3)

    def _copia_rapporto(self):
        testo = self.ultimo_rapporto or (crea_rapporto(self.fatture, self.imp.anno, self.problemi) if self.fatture else "")
        if not testo.strip():
            messagebox.showinfo("Nessun rapporto", "Non c'è ancora un rapporto da copiare.\n"
                                "Prima importa le fatture (scheda 2), poi premi «1. Controlla e prepara il file».")
            return
        self.clipboard_clear()
        self.clipboard_append(testo)
        messagebox.showinfo("Copiato", "Rapporto copiato: puoi incollarlo dove ti serve (non contiene dati dei pazienti).")

    def _mostra_zip(self):
        if self.ultimo_zip and Path(self.ultimo_zip).exists():
            subprocess.run(["open", "-R", str(self.ultimo_zip)], check=False)
        else:
            subprocess.run(["open", self.imp.cartella_invii], check=False)

    # ------------------------------------------------------------ 4. ricevute
    def _tab_ricevute(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="4. Ricevute")
        ttk.Label(f, text="Esito degli invii", style="Titolo.TLabel").pack(anchor="w")
        ttk.Label(f, wraplength=1100, justify="left", foreground="#555", text=(
            "Scegli l'invio e premi «Aggiorna esito»: l'app chiede l'esito al Sistema TS, salva la ricevuta PDF accanto al file "
            "inviato e aggiorna le fatture. Le fatture scartate tornano «da inviare»: correggile e rifai i passi della scheda 3.")).pack(anchor="w", pady=4)
        r = ttk.Frame(f)
        r.pack(fill="x", pady=6)
        ttk.Label(r, text="Invio:").pack(side="left")
        self.v_invio = tk.StringVar()
        self.cb_invii = ttk.Combobox(r, textvariable=self.v_invio, width=75, state="readonly")
        self.cb_invii.pack(side="left", padx=6)
        ttk.Button(r, text="🔄 Aggiorna esito e scarica ricevuta", style="Grande.TButton", command=self._aggiorna_esito).pack(side="left", padx=4)
        r2 = ttk.Frame(f)
        r2.pack(fill="x", pady=(0, 6))
        ttk.Label(r2, text="Se hai scaricato la ricevuta dal portale:").pack(side="left")
        ttk.Button(r2, text="Importa ricevuta PDF…", command=lambda: self._ricevuta("pdf")).pack(side="left", padx=4)
        ttk.Button(r2, text="Importa CSV errori…", command=lambda: self._ricevuta("csv")).pack(side="left", padx=4)
        self.t_ric = tk.Text(f, wrap="word", font=("Menlo", 12), height=20)
        self.t_ric.pack(fill="both", expand=True, pady=6)
        self._aggiorna_invii()

    _STATI_INVIO = {"generato": "preparato, non inviato", "caricato": "segnato come inviato", "spedito": "inviato, in attesa di esito",
                    "accolto": "ACCOLTO", "scartato": "SCARTATO"}

    def _aggiorna_invii(self, scegli: str | None = None):
        ordinati = sorted(self.registro.invii.items(), key=lambda x: x[1]["creato"], reverse=True)
        voci = [f"{k}  –  {self._STATI_INVIO.get(v['stato'], v['stato'])}  –  {len(v['documenti'])} fatture"
                + (f"  –  prot. {v['protocollo']}" if v.get("protocollo") else "") for k, v in ordinati]
        self.cb_invii["values"] = voci
        corrente = self.v_invio.get().split("  –  ")[0]
        bersaglio = scegli or corrente
        scelta = next((v for v in voci if v.split("  –  ")[0] == bersaglio), voci[0] if voci else "")
        self.v_invio.set(scelta)

    def _aggiorna_esito(self):
        id_inv = self.v_invio.get().split("  –  ")[0]
        inv = self.registro.invii.get(id_inv)
        if not inv:
            messagebox.showinfo("Nessun invio", "Non ci sono ancora invii.")
            return
        prot = inv.get("protocollo")
        if not prot:
            messagebox.showwarning("Attenzione", MESSAGGI["NESSUN_PROTOCOLLO"] + ".")
            return
        c = self._client()
        if not c:
            return
        e = self._in_rete(c.esito, prot)
        if e is None:
            return
        if not e.pronto:
            messagebox.showinfo("Ancora in elaborazione",
                                f"Il Sistema TS non ha ancora finito ({e.descrizione or 'in elaborazione'}).\nRiprova tra qualche minuto.")
            return
        cartella = Path(inv.get("percorso", "")).parent if inv.get("percorso") else Path(self.imp.cartella_invii)
        pdf = self._in_rete(c.ricevuta_pdf, prot)
        if pdf:
            dest = cartella / f"Ricevuta_{prot}.pdf"
            dest.write_bytes(pdf)
            inv["ricevuta"] = str(dest)
        csv_b = self._in_rete(c.dettaglio_errori, prot) if (e.avvisi or e.errori or e.stato == 3) else None
        r = self._esegui(applica_esito_ws, self.registro, id_inv, e.stato, prot, csv_b)
        if r is None:
            return
        righe = [f"Invio {id_inv} – protocollo {prot}",
                 f"Esito: file {STATI_FINALI.get(e.stato, e.stato)}",
                 f"Fatture inviate {e.inviati}: accolte {e.accolti}, con avviso {e.avvisi}, scartate {e.errori}"]
        righe += self._righe_riepilogo(r)
        if pdf:
            righe.append(f"Ricevuta salvata: {cartella.name}/Ricevuta_{prot}.pdf")
        self.t_ric.insert("end", "\n".join(righe) + "\n\n")
        self.t_ric.see("end")
        self.registro.salva()
        self._aggiorna_invii(id_inv)
        if self.fatture:
            self._ricontrolla()
        if pdf and messagebox.askyesno("Esito scaricato", "Esito aggiornato. Vuoi aprire la ricevuta PDF?"):
            subprocess.run(["open", str(cartella / f"Ricevuta_{prot}.pdf")], check=False)

    @staticmethod
    def _righe_riepilogo(r) -> list[str]:
        righe = []
        if r["scartate"]:
            righe.append(f"Fatture SCARTATE ({len(r['scartate'])}), tornano «da inviare»:")
            desc = r.get("descrizioni", {})
            righe += [f"  {n}: [{c}] {desc.get(c) or MESSAGGI.get(c, '')}" for n, c in r["scartate"]]
        if r["avvisi"]:
            righe.append(f"Accolte con avviso ({len(r['avvisi'])}) – sono valide, nessuna azione necessaria:")
            righe += [f"  {n}: [{c}] {r.get('descrizioni', {}).get(c, '')}" for n, c in r["avvisi"]]
        if r["non_trovate"]:
            righe.append(f"Righe dell'esito non trovate nel registro: {r['non_trovate']}")
        return righe

    def _ricevuta(self, tipo):
        id_inv = self.v_invio.get().split("  –  ")[0] or None
        tipi = [("PDF", "*.pdf")] if tipo == "pdf" else [("CSV", "*.csv *.zip")]
        p = filedialog.askopenfilename(filetypes=tipi)
        if not p:
            return
        r = self._esegui(applica_esito, self.registro, id_inv, Path(p) if tipo == "pdf" else None, Path(p) if tipo == "csv" else None)
        if r is None:
            return
        righe = []
        if r["file_accolto"] is not None:
            righe.append(f"File {'ACCOLTO' if r['file_accolto'] else 'SCARTATO'}" + (f" – protocollo {r['protocollo']}" if r["protocollo"] else ""))
            righe.append(f"Fatture accolte: {r['accolte']}")
        righe += self._righe_riepilogo(r)
        self.t_ric.insert("end", "\n".join(righe) + "\n\n")
        self._aggiorna_invii()
        if self.fatture:
            self._ricontrolla()

    # ------------------------------------------------------------ struttura
    def _tab_struttura(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="Struttura (per chiedere aiuto)")
        ttk.Label(f, text="Modalità «Struttura»", style="Titolo.TLabel").pack(anchor="w")
        ttk.Label(f, wraplength=1000, justify="left", text=(
            "Crea una descrizione di com'è fatto un tuo file vero SENZA i dati: nomi, codici fiscali, importi e date "
            "vengono sostituiti da segnaposto come [TESTO 16] o [CF]. Rileggi il risultato prima di condividerlo con chi ti assiste.")).pack(anchor="w", pady=4)
        r = ttk.Frame(f)
        r.pack(fill="x", pady=6)
        ttk.Button(r, text="Scegli una cartella e genera…", command=self._struttura).pack(side="left")
        ttk.Button(r, text="Copia", command=lambda: (self.clipboard_clear(), self.clipboard_append(self.t_str.get("1.0", "end")))).pack(side="left", padx=6)
        ttk.Button(r, text="Salva su file…", command=self._salva_struttura).pack(side="left")
        self.t_str = tk.Text(f, wrap="none", font=("Menlo", 11))
        self.t_str.pack(fill="both", expand=True)

    def _struttura(self):
        p = filedialog.askdirectory(title="Cartella da descrivere", initialdir=self.imp.cartella_import)
        if not p:
            return
        s = self._esegui(genera_struttura, Path(p))
        if s is not None:
            self.t_str.delete("1.0", "end")
            self.t_str.insert("1.0", s)

    def _salva_struttura(self):
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="struttura.txt",
                                         initialdir=str(Path.home() / "Desktop"))
        if p:
            Path(p).write_text(self.t_str.get("1.0", "end"), encoding="utf-8")


    # ------------------------------------------------------------ istruzioni
    def _tab_istruzioni(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="📖 Istruzioni")
        t = tk.Text(f, wrap="word", font=("Helvetica", 14), padx=16, pady=10, spacing1=2, spacing3=4)
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        t.tag_configure("h1", font=("Helvetica", 22, "bold"), spacing1=6, spacing3=10)
        t.tag_configure("h2", font=("Helvetica", 17, "bold"), spacing1=14, spacing3=6)
        t.tag_configure("h3", font=("Helvetica", 15, "bold"), spacing1=8, spacing3=4)
        t.tag_configure("b", font=("Helvetica", 14, "bold"))
        t.tag_configure("li", lmargin1=18, lmargin2=36)
        try:
            testo = (Path(__file__).parent / "risorse" / "ISTRUZIONI.md").read_text(encoding="utf-8")
        except OSError:
            testo = "# Istruzioni non trovate"
        for riga in testo.splitlines():
            tag = ()
            m = re.match(r"^(#{1,3})\s+(.*)", riga)
            if m:
                riga, tag = m.group(2), ("h" + str(len(m.group(1))),)
            elif re.match(r"^\s*([-*]|\d+\.)\s+", riga):
                riga = re.sub(r"^\s*[-*]\s+", "•  ", riga)
                tag = ("li",)
            if riga.strip() in ("---", "***"):
                t.insert("end", "\n")
                continue
            parti = re.split(r"(\*\*[^*]+\*\*)", riga.replace("`", ""))
            for parte in parti:
                if parte.startswith("**") and parte.endswith("**"):
                    t.insert("end", parte[2:-2], tag + ("b",))
                else:
                    t.insert("end", parte, tag)
            t.insert("end", "\n", tag)
        t.config(state="disabled")


class DialogoCredenziali(tk.Toplevel):
    """Chiede password e pincode del Sistema TS. Restano solo in memoria; non vengono scritti da nessuna parte."""

    def __init__(self, app: App, cf: str):
        super().__init__(app)
        self.risultato = None
        self.cf = cf
        self.title("Credenziali Sistema TS")
        self.transient(app)
        self.resizable(False, False)
        c = ttk.Frame(self, padding=16)
        c.pack()
        ttk.Label(c, text="Accesso al Sistema TS", style="Titolo.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(c, wraplength=460, justify="left", foreground="#555", text=(
            "Servono le credenziali del Sistema TS (non SPID): la password che usi per entrare con "
            "«codice fiscale e password» e il pincode di 10 cifre. Restano solo in memoria finché l'app è aperta; "
            "non vengono salvate né mostrate a nessuno.")).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 10))
        ttk.Label(c, text="Codice fiscale").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Label(c, text=cf, font=("Menlo", 13)).grid(row=2, column=1, sticky="w", pady=3)
        self.v_pw = tk.StringVar()
        self.v_pin = tk.StringVar()
        ttk.Label(c, text="Password Sistema TS").grid(row=3, column=0, sticky="w", pady=3)
        e_pw = ttk.Entry(c, textvariable=self.v_pw, show="•", width=28)
        e_pw.grid(row=3, column=1, sticky="w", pady=3)
        ttk.Label(c, text="Pincode").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(c, textvariable=self.v_pin, show="•", width=28).grid(row=4, column=1, sticky="w", pady=3)
        ttk.Button(c, text="OK", command=self._ok).grid(row=6, column=0, pady=(12, 0), sticky="w")
        ttk.Button(c, text="Annulla", command=self.destroy).grid(row=6, column=1, pady=(12, 0), sticky="e")
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        _in_primo_piano(self, app)
        e_pw.focus_set()
        self.wait_window()

    def _ok(self):
        pw, pin = self.v_pw.get(), self.v_pin.get().strip()
        if not pw or not pin:
            messagebox.showerror("Attenzione", MESSAGGI["CREDENZIALI_MANCANTI"] + ".", parent=self)
            return
        if not pin.isdigit():
            messagebox.showerror("Attenzione", "Il pincode è fatto solo di cifre.", parent=self)
            return
        self.risultato = Credenziali(cf=self.cf, password=pw, pincode=pin)
        self.destroy()


class DialogoFattura(tk.Toplevel):
    def __init__(self, app: App, f):
        super().__init__(app)
        self.f = f
        self.title(f"Fattura {f.numero}")
        self.transient(app)
        self.resizable(False, False)
        c = ttk.Frame(self, padding=14)
        c.pack()
        ttk.Label(c, text=f"Fattura {f.numero} del {_it(f.data)} – importo {_eur(f.totale)} €").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        self.v_pag = tk.StringVar(value=_it(f.data_pagamento))
        self.v_tr = tk.StringVar(value={True: "SÌ", False: "NO", None: ""}[f.tracciato])
        self.v_opp = tk.BooleanVar(value=f.opposizione)
        self.v_sel = tk.BooleanVar(value=f.selezionata)
        self.v_cf = tk.StringVar(value=f.cf or "")
        self.v_imp = tk.StringVar(value=_eur(f.totale))
        campi = [("Data di pagamento (vuoto = data fattura)", ttk.Entry(c, textvariable=self.v_pag, width=14)),
                 ("Pagamento tracciato", ttk.Combobox(c, textvariable=self.v_tr, values=["SÌ", "NO"], state="readonly", width=6)),
                 ("Codice fiscale paziente (non viene ricordato:\ncorreggilo anche nel file d'origine)", ttk.Entry(c, textvariable=self.v_cf, width=22)),
                 ("Importo (€)", ttk.Entry(c, textvariable=self.v_imp, width=12)),
                 ("Il paziente si oppone all'invio", ttk.Checkbutton(c, variable=self.v_opp)),
                 ("Includi nell'invio", ttk.Checkbutton(c, variable=self.v_sel))]
        for i, (et, w) in enumerate(campi, start=1):
            ttk.Label(c, text=et).grid(row=i, column=0, sticky="w", pady=3)
            w.grid(row=i, column=1, sticky="w", pady=3)
        if f.importi_xml:
            righe = [f"{k}: {_eur(v)} €" for k, v in f.importi_xml.items() if v not in (None, Decimal("0"))]
            ttk.Label(c, foreground="#666", justify="left",
                      text="Importi letti dall'XML:\n  " + "\n  ".join(righe)).grid(
                row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(c, text="OK", command=self._ok).grid(row=10, column=0, pady=(12, 0), sticky="w")
        ttk.Button(c, text="Annulla", command=self.destroy).grid(row=10, column=1, pady=(12, 0), sticky="e")
        self.bind("<Escape>", lambda e: self.destroy())
        _in_primo_piano(self, app)
        self.wait_window()

    def _ok(self):
        from .lettori.comune import a_decimale
        s = self.v_pag.get().strip()
        d = a_data(s) if s else None
        if s and not d:
            messagebox.showerror("Attenzione", "Data di pagamento non valida (usa gg/mm/aaaa).", parent=self)
            return
        imp = a_decimale(self.v_imp.get())
        if imp is None:
            messagebox.showerror("Attenzione", "Importo non valido.", parent=self)
            return
        self.f.data_pagamento = d
        self.f.tracciato = {"SÌ": True, "NO": False}.get(self.v_tr.get())
        self.f.opposizione = self.v_opp.get()
        self.f.selezionata = self.v_sel.get()
        self.f.cf = normalizza_cf(self.v_cf.get())
        self.f.totale = imp
        self.destroy()


def _in_primo_piano(dlg: tk.Toplevel, padre: tk.Tk):
    """Centra il dialogo sulla finestra dell'app, lo porta davanti e gli dà il fuoco (su macOS può finire dietro)."""
    dlg.update_idletasks()
    w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
    x = padre.winfo_rootx() + max(0, (padre.winfo_width() - w) // 2)
    y = padre.winfo_rooty() + max(0, (padre.winfo_height() - h) // 3)
    dlg.geometry(f"+{x}+{y}")
    dlg.lift()
    dlg.attributes("-topmost", True)
    dlg.after(400, lambda: dlg.winfo_exists() and dlg.attributes("-topmost", False))
    dlg.focus_force()
    try:
        dlg.wait_visibility()
    except tk.TclError:
        pass
    dlg.grab_set()


def _chiedi(padre, titolo, testo):
    from tkinter import simpledialog
    return simpledialog.askstring(titolo, testo, parent=padre)


def avvia():
    def gancio(exc_type, exc, tb):  # nessun traceback con valori sul terminale
        sys.stderr.write(messaggio_sicuro(exc) + "\n")
    sys.excepthook = gancio
    App().mainloop()


if __name__ == "__main__":
    avvia()
