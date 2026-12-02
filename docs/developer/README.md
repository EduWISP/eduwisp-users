# Core e identità — documentazione per sviluppatori

*Da scrivere quando il modulo entra in sviluppo. / To be written when development starts.*

## Cifratura dei campi e verifica in due passaggi (ADR-0025)

- `eduwisp_users.cifratura`: `cifra(testo, contesto)` / `decifra(valore, contesto)`, AES-256-GCM. Chiavi in `settings.EDUWISP_CIPHER_KEYS` (lista base64 di 32 byte): la prima cifra, tutte decifrano, quindi per ruotare si mette la nuova in testa. Il `contesto` lega il valore al campo. Senza chiavi il server non parte.
- `eduwisp_users.totp`: TOTP RFC 6238 (SHA-1, 6 cifre, 30 s), senza librerie esterne; `uri()` per le app di autenticazione.
- `eduwisp_users.due_passaggi`:
  - `inizia` (segreto e URI), `conferma` (attiva la verifica e restituisce 10 codici di recupero);
  - `verifica` (TOTP o codice di recupero; lo stesso codice non vale due volte; blocco di 15 minuti dopo 5 errori, `Bloccata`);
  - `disattiva`.
- Amministrazione: chi amministra la piattaforma può solo **azzerare** la verifica di chi ha perso il telefono; il segreto non si vede mai.

🇬🇧 *Field encryption (AES-256-GCM, rotating keys in `EDUWISP_CIPHER_KEYS`) and TOTP two-step verification with recovery codes, replay protection and lockout.*
