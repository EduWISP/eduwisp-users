# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Importa comuni e Stati esteri da un CSV: ``manage.py eduwisp_comuni file.csv [--prova]``.

Senza file importa l'esempio incluso (pochi comuni, per la demo). Con ``--ufficiali`` importa
gli elenchi ufficiali inclusi nel modulo: ANPR (comuni soppressi), ISTAT (comuni attivi) e gli
Stati esteri dell'esempio. Vedi ``dati/FONTI.md``.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from eduwisp_users import comuni

DATI = Path(comuni.__file__).resolve().parent / "dati"
ESEMPIO = DATI / "comuni-esempio.csv"
UFFICIALI = [DATI / "comuni-anpr-storico.csv", DATI / "comuni-istat.csv", ESEMPIO]


class Command(BaseCommand):
    help = "Importa comuni e Stati esteri (codice catastale, nome, provincia, CAP) da un CSV."

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", default=str(ESEMPIO))
        parser.add_argument(
            "--ufficiali", action="store_true", help="elenchi ufficiali ISTAT e ANPR inclusi"
        )
        parser.add_argument("--prova", action="store_true", help="conta soltanto, non salva")

    def handle(self, *args, **opzioni):
        file = UFFICIALI if opzioni["ufficiali"] else [Path(opzioni["file"])]
        for percorso in file:
            try:
                esito = comuni.importa(percorso.read_bytes(), prova=opzioni["prova"])
            except (OSError, ValueError) as e:
                raise CommandError(f"{percorso.name}: {e}") from e
            for errore in esito.errori:
                self.stderr.write(errore)
            self._scrivi(esito, opzioni, percorso.name if len(file) > 1 else "")

    def _scrivi(self, esito, opzioni, nome):
        self.stdout.write(
            f"{nome + ': ' if nome else ''}"
            f"{'Prova: ' if opzioni['prova'] else ''}nuovi {esito.nuovi}, aggiornati "
            f"{esito.aggiornati}, invariati {esito.invariati}, scartate {len(esito.errori)}"
        )
