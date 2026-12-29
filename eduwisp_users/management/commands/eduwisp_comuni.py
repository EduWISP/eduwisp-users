# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Importa comuni e Stati esteri da un CSV: ``manage.py eduwisp_comuni file.csv [--prova]``.

Senza file importa l'esempio incluso (pochi comuni, per la demo).
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from eduwisp_users import comuni

ESEMPIO = Path(comuni.__file__).resolve().parent / "dati" / "comuni-esempio.csv"


class Command(BaseCommand):
    help = "Importa comuni e Stati esteri (codice catastale, nome, provincia, CAP) da un CSV."

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", default=str(ESEMPIO))
        parser.add_argument("--prova", action="store_true", help="conta soltanto, non salva")

    def handle(self, *args, **opzioni):
        try:
            contenuto = Path(opzioni["file"]).read_bytes()
            esito = comuni.importa(contenuto, prova=opzioni["prova"])
        except (OSError, ValueError) as e:
            raise CommandError(str(e)) from e
        for errore in esito.errori:
            self.stderr.write(errore)
        self.stdout.write(
            f"{'Prova: ' if opzioni['prova'] else ''}nuovi {esito.nuovi}, aggiornati "
            f"{esito.aggiornati}, invariati {esito.invariati}, scartate {len(esito.errori)}"
        )
