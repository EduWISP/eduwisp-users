# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Importazione dei comuni (codice catastale, nome, provincia, regione, CAP) da un CSV.

Riconosce le intestazioni dell'elenco dei comuni dell'ISTAT, dell'archivio storico dei comuni
di ANPR (con i comuni soppressi), dell'elenco degli Stati esteri e di un CSV semplice
(``codice_catastale;nome;provincia;regione;cap;soppresso_il``). Separatore «;» o «,»,
codifica UTF-8 o Latin-1. Aggiorna i comuni che ci sono già e aggiunge i nuovi; non cancella
nulla (un comune sparito dall'elenco può essere quello di nascita di qualcuno).
"""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

from django.db import transaction

from .models import Municipality

CODICE = re.compile(r"^[A-Z]\d{3}$")
CAP = re.compile(r"^\d{5}$")
MASSIMO_BYTE = 5 * 1024 * 1024
MASSIMO_ERRORI = 50

COLONNE = {
    "code": [
        "codice_catastale",
        "codice catastale",
        "codice catastale del comune",
        "codicecatastale",
        "codcatastale",
        "belfiore",
        "codice belfiore",
        "codice at",
        "codice",
    ],
    "name": [
        "nome",
        "comune",
        "denominazione",
        "denominazione in italiano",
        "denominazione (italiana e straniera)",
        "denominazione it",
        "denominazione_it",
        "denominazione italiana",
        "stato",
    ],
    "province": [
        "provincia",
        "sigla",
        "sigla automobilistica",
        "sigla provincia",
        "siglaprovincia",
    ],
    "region": ["regione", "denominazione regione"],
    "postal_codes": ["cap", "c.a.p.", "codice postale"],
    "valid_from": ["dataistituzione", "data istituzione"],
    "abolished_on": [
        "soppresso_il",
        "soppresso il",
        "data soppressione",
        "data di soppressione",
        "datacessazione",
    ],
}


def _chiave(testo):
    t = unicodedata.normalize("NFKC", testo or "").strip().strip("\ufeff").lower()
    return re.sub(r"\s+", " ", t)


def confronto(nome):
    """Nome senza accenti, apostrofi e spazi in più, per confrontare quello scritto a mano."""
    t = unicodedata.normalize("NFD", nome or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


@dataclass
class Esito:
    nuovi: int = 0
    aggiornati: int = 0
    invariati: int = 0
    errori: list = field(default_factory=list)

    @property
    def righe_valide(self):
        return self.nuovi + self.aggiornati + self.invariati


def _testo(contenuto: bytes) -> str:
    if len(contenuto) > MASSIMO_BYTE:
        raise ValueError("Il file supera 5 MB.")
    for codifica in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return contenuto.decode(codifica)
        except UnicodeDecodeError:
            continue
    raise ValueError("Codifica del file non riconosciuta.")


def _data(valore):
    v = (valore or "").strip()
    if not v or v.startswith("9999"):
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"data non valida «{v}»")


MINUSCOLE = {
    "a",
    "al",
    "con",
    "d",
    "da",
    "de",
    "dei",
    "del",
    "della",
    "delle",
    "dello",
    "di",
    "e",
    "in",
    "nel",
    "sopra",
    "sotto",
    "su",
    "sul",
    "sulla",
}


def _da_maiuscolo(nome):
    """«ALA' DEI SARDI» → «Ala' dei Sardi»: maiuscola a ogni parola tranne le preposizioni."""
    parti = re.split(r"(\s+|['’-])", nome.lower())
    for i, p in enumerate(parti):
        if p and p[0].isalpha() and (i == 0 or p not in MINUSCOLE):
            parti[i] = p[0].upper() + p[1:]
    return "".join(parti)


def leggi(contenuto: bytes):
    """Restituisce (righe pulite, errori). Ogni riga è un dizionario con i campi del modello."""
    testo = _testo(contenuto)
    try:
        dialetto = csv.Sniffer().sniff(testo[:4096], delimiters=";,\t")
    except csv.Error:
        dialetto = csv.excel
        dialetto.delimiter = ";"
    lettore = csv.reader(io.StringIO(testo), dialetto)
    intestazione = [_chiave(c) for c in next(lettore, [])]
    posizioni = {}
    for campo, nomi in COLONNE.items():
        for nome in nomi:
            if nome in intestazione:
                posizioni[campo] = intestazione.index(nome)
                break
    if "code" not in posizioni or "name" not in posizioni:
        raise ValueError(
            "Servono almeno le colonne del codice catastale e del nome "
            "(per esempio «codice_catastale» e «nome»)."
        )
    # L'archivio di ANPR ha anche i comuni soppressi ma province a volte più vecchie di quelle
    # dell'ISTAT: da lì si aggiungono solo i comuni che mancano, senza toccare gli altri.
    solo_aggiunta = "codcatastale" in intestazione
    righe, errori = {}, []
    for numero, riga in enumerate(lettore, start=2):
        if not any(c.strip() for c in riga):
            continue

        def cella(campo, riga=riga):
            i = posizioni.get(campo)
            return riga[i].strip() if i is not None and i < len(riga) else ""

        codice = cella("code").upper()
        if codice in ("ND", ""):
            continue  # comune storico senza codice catastale: non serve al codice fiscale
        try:
            if not CODICE.match(codice):
                raise ValueError(f"codice catastale non valido «{codice}»")
            nome = cella("name")
            if not nome:
                raise ValueError("nome mancante")
            provincia = cella("province").upper()
            if codice.startswith("Z"):
                provincia = provincia or "EE"
            if provincia and not re.fullmatch(r"[A-Z]{2}", provincia):
                raise ValueError(f"sigla di provincia non valida «{provincia}»")
            caps = [c for c in re.split(r"[\s,;/-]+", cella("postal_codes")) if c]
            if any(not CAP.match(c) for c in caps):
                raise ValueError(f"CAP non valido «{cella('postal_codes')}»")
            if nome.isupper():
                # ANPR scrive i nomi in maiuscolo: «SANT'ANGELO» diventa «Sant'Angelo».
                nome = _da_maiuscolo(nome)
            inizio = _data(cella("valid_from"))
            prima = righe.get(codice)
            # Nell'archivio storico lo stesso codice compare più volte: vale la riga più recente.
            if prima and inizio and prima["_inizio"] and inizio < prima["_inizio"]:
                continue
            righe[codice] = {
                "_inizio": inizio,
                "_solo_aggiunta": solo_aggiunta,
                "code": codice,
                "name": nome[:120],
                "province": provincia,
                "region": cella("region")[:60],
                "postal_codes": ",".join(dict.fromkeys(caps)),
                "abolished_on": _data(cella("abolished_on")),
            }
        except ValueError as e:
            if len(errori) < MASSIMO_ERRORI:
                errori.append(f"riga {numero}: {e}")
    for r in righe.values():
        r.pop("_inizio")
    return list(righe.values()), errori


@transaction.atomic
def importa(contenuto: bytes, *, prova: bool = False) -> Esito:
    """Importa il CSV; con ``prova`` conta soltanto, senza salvare nulla."""
    righe, errori = leggi(contenuto)
    esito = Esito(errori=errori)
    esistenti = {
        m.code: m for m in Municipality.objects.filter(code__in=[r["code"] for r in righe])
    }
    nuovi, cambiati = [], []
    campi = ["name", "province", "region", "postal_codes", "abolished_on"]
    for r in righe:
        m = esistenti.get(r["code"])
        solo_aggiunta = r.pop("_solo_aggiunta")
        if m is not None and solo_aggiunta:
            esito.invariati += 1
            continue
        if m is None:
            nuovi.append(Municipality(**r))
            continue
        # Un campo vuoto nel file non cancella quello già scritto (per esempio i CAP).
        diversi = [c for c in campi if r[c] not in ("", None) and getattr(m, c) != r[c]]
        if diversi:
            for c in diversi:
                setattr(m, c, r[c])
            cambiati.append(m)
        else:
            esito.invariati += 1
    esito.nuovi, esito.aggiornati = len(nuovi), len(cambiati)
    if not prova:
        Municipality.objects.bulk_create(nuovi, batch_size=500)
        for m in cambiati:
            m.save()
    return esito


def da_codice(codice):
    """Il comune o lo Stato con questo codice catastale, o ``None``."""
    return Municipality.objects.filter(code=(codice or "").upper()).first()


def tabella_vuota():
    return not Municipality.objects.exists()
