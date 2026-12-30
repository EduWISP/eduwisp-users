# Changelog — eduwisp-users

## Non rilasciato / Unreleased

- Pagine e messaggi segnati da tradurre: accesso con il codice, sicurezza dell'account, nuova password, importazione dei comuni (ADR-0049). *Pages and messages marked for translation.*
- Elenchi ufficiali inclusi: comuni ISTAT (7.896) e archivio storico ANPR con i comuni soppressi (1.968 in più); `eduwisp_comuni --ufficiali` li importa con gli Stati esteri dell'esempio. Da ANPR si aggiungono solo i comuni che mancano; i nomi in maiuscolo diventano «Abbadia sopra Adda». Fonti e licenze in `dati/FONTI.md`. *Official ISTAT and ANPR lists bundled, abolished municipalities included.*

- Comuni e Stati esteri con codice catastale, provincia, regione e CAP: importazione da CSV (formati ISTAT o semplice) dall'amministrazione scuola e famiglia, con prova prima di salvare, correzione a mano e comando `eduwisp_comuni`. Servono al controllo del luogo di nascita nel codice fiscale. *Municipalities and foreign states with cadastral code, province, region and postal codes: CSV import from the admin, manual edits, `eduwisp_comuni` command.*

- Firma delle azioni dal telefono (ADR-0047): chiave pubblica ECDSA P-256 per token (`api/app/v1/chiave`, una sola, non sostituibile), verifica di firma, ora e riuso con `firma.verifica()`; periodo di passaggio di 30 giorni (`EDUWISP_FIRMA_OBBLIGATORIA_DAL`). / *Phone-signed actions.*

- Notifiche immediate (ADR-0046): le app registrano il proprio indirizzo UnifiedPush del ntfy di questo server (`/api/v1/push`); `push.avvisa(utenti)` manda messaggi vuoti attraverso ntfy in locale. Solo indirizzi `https://<sito>/push/up…`. / *Immediate notifications through the server's own ntfy.*

- Codice di verifica, «Sicurezza» e nuova password: il meta referrer passa da `no-referrer` a `same-origin`. Con `no-referrer` Chrome inviava i moduli con `Origin: null` e Django li rifiutava come CSRF. Il referrer resta nascosto ai siti esterni.

- Verifica in due passaggi dal browser (ADR-0025): pagina `sicurezza/` per attivarla con il QR, spegnerla e avere nuovi codici di recupero; le amministrazioni `/school/` e `/family/` chiedono il codice anche senza il portale davanti (prima, sul server solo-famiglia, bastava la password). Nuova dipendenza: segno. / *Two-step verification from the browser: `sicurezza/` page with QR; both admin sites now ask for the code even without the portal (previously the password alone was enough on family-only servers).*

- Blocco dell'account dopo troppe password sbagliate (ADR-0040): con `EDUWISP_LOGIN_LOCK_ATTEMPTS` l'accesso si blocca, anche con la password giusta, finché il titolare non ne sceglie una nuova dal link ricevuto per email (`password/nuova/<token>/`); i telefoni collegati restano attivi durante il blocco e si scollegano al cambio; risposta unica che non rivela nulla; sblocco anche dal pannello. Backend `eduwisp_users.blocco.Backend`. / *Account lock after too many wrong passwords: unlocked by choosing a new password from an emailed link; linked phones keep working until the change; uniform response; admin unlock.*
- Vicepreside: stesso ruolo e stessi permessi del dirigente, con il proprio titolo (`Membership.is_deputy`). / *Deputy head: same permissions as the head teacher.*
- Creazione del repository (fase di progettazione). / *Repository created (design phase).*
- Licenza AGPL-3.0-or-later con termini aggiuntivi (sezione 7), publiccode.yml e controllo DCO. / *AGPL-3.0-or-later licence with additional terms, publiccode.yml and DCO check.*
- Prototipo v0: organizzazioni, appartenenze con ruolo, isolamento tra tenant, attribuzione nell'interfaccia. / *v0 prototype: organisations, role memberships, tenant isolation, UI attribution.*
- Menu dell'amministrazione e validazioni limitati agli oggetti della propria organizzazione (`same_organization_fields`). / *Admin choices and validation restricted to the user's organisation.*
- Ruolo `guardian` («genitore o tutore») per l'accesso delle famiglie (ADR-0018). / *`guardian` role for family access (ADR-0018).*
- Sicurezza (ADR-0025): cifratura dei campi sensibili (AES-256-GCM, chiavi a rotazione), verifica in due passaggi con TOTP e codici di recupero, blocco dopo 5 errori, nessun riuso dei codici; analisi CodeQL, pip-audit e regole di sicurezza di ruff nella CI. / *Security: field encryption, TOTP two-step verification, CodeQL, pip-audit.*
