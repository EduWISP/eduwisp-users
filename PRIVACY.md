# Privacy — eduwisp-users

Documento vivo: va aggiornato a ogni modifica che riguarda dati personali. Riferimenti: [Quadro normativo](https://eduwisp.org/docs/sicurezza-privacy/quadro-normativo/), [Requisiti di conformità](https://eduwisp.org/docs/requisiti/requisiti/#requisiti-di-conformità).

## Dati personali previsti

- Dati identificativi e di contatto di personale, studenti e genitori/tutori (minimi necessari).
- Credenziali (solo in forma protetta) e fattori di autenticazione.
- Ruoli, appartenenze e deleghe.
- Log di accesso.

## Verifica in due passaggi (ADR-0025)

| Dato | Finalità | Conservazione | Chi vi accede |
|---|---|---|---|
| Segreto TOTP, **cifrato** (AES-256-GCM, chiave fuori dal database) | Secondo passaggio dell'accesso | Finché la verifica è attiva | Nessuno: solo il server lo usa per controllare i codici |
| Impronte dei 10 codici di recupero | Accedere se si perde il telefono | Finché non vengono usati o rigenerati | Nessuno |
| Tentativi sbagliati e blocco temporaneo | Fermare chi prova a indovinare | 15 minuti | Nessuno |

## Da definire prima dello sviluppo

| Dato | Finalità | Base giuridica | Conservazione | Chi vi accede |
|---|---|---|---|---|
| | | | | |

---

🇬🇧 *Expected personal data:*

- *Identification and contact data of staff, students and parents/guardians (minimum necessary).*
- *Credentials (protected form only) and authentication factors.*
- *Roles, memberships and delegations.*
- *Access logs.*
