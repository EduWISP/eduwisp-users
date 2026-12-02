# Changelog — eduwisp-users

## Non rilasciato / Unreleased

- Vicepreside: stesso ruolo e stessi permessi del dirigente, con il proprio titolo (`Membership.is_deputy`). / *Deputy head: same permissions as the head teacher.*
- Creazione del repository (fase di progettazione). / *Repository created (design phase).*
- Licenza AGPL-3.0-or-later con termini aggiuntivi (sezione 7), publiccode.yml e controllo DCO. / *AGPL-3.0-or-later licence with additional terms, publiccode.yml and DCO check.*
- Prototipo v0: organizzazioni, appartenenze con ruolo, isolamento tra tenant, attribuzione nell'interfaccia. / *v0 prototype: organisations, role memberships, tenant isolation, UI attribution.*
- Menu dell'amministrazione e validazioni limitati agli oggetti della propria organizzazione (`same_organization_fields`). / *Admin choices and validation restricted to the user's organisation.*
- Ruolo `guardian` («genitore o tutore») per l'accesso delle famiglie (ADR-0018). / *`guardian` role for family access (ADR-0018).*
- Sicurezza (ADR-0025): cifratura dei campi sensibili (AES-256-GCM, chiavi a rotazione), verifica in due passaggi con TOTP e codici di recupero, blocco dopo 5 errori, nessun riuso dei codici; analisi CodeQL, pip-audit e regole di sicurezza di ruff nella CI. / *Security: field encryption, TOTP two-step verification, CodeQL, pip-audit.*
