# Fonti degli elenchi dei comuni

| File | Fonte | Scaricato | Licenza |
|---|---|---|---|
| `comuni-istat.csv` | ISTAT, «Elenco dei comuni italiani» (<https://www.istat.it/storage/codici-unita-amministrative/Elenco-comuni-italiani.csv>) | 30 dicembre 2026 | CC BY 4.0 (ISTAT) |
| `comuni-anpr-storico.csv` | Ministero dell'Interno, ANPR, archivio storico dei comuni (<https://www.anagrafenazionale.interno.it/wp-content/uploads/ANPR_archivio_comuni.csv>) | 30 dicembre 2026 | dati aperti ANPR |
| `comuni-esempio.csv` | scritto a mano: 10 comuni con CAP e 7 Stati esteri | — | AGPL-3.0-or-later |

I file sono copiati senza modifiche. `manage.py eduwisp_comuni --ufficiali` li importa in quest'ordine:

1. ANPR, per i comuni soppressi;
2. ISTAT, che ha la precedenza su province e nomi dei comuni attivi;
3. l'esempio, per gli Stati esteri.

Per aggiornarli si riscaricano gli stessi indirizzi.
