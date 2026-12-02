# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""TOTP (RFC 6238, HMAC-SHA1, 6 cifre, 30 secondi): compatibile con le app di autenticazione
libere (Aegis, FreeOTP, …). Nessuna libreria esterna, nessun servizio di terzi."""

import base64
import hashlib
import hmac
import os
import struct
import time
from urllib.parse import quote

PASSO = 30
CIFRE = 6


def nuovo_segreto() -> str:
    """160 bit casuali in base32, come raccomanda la RFC 4226."""
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")


def _chiave(segreto: str) -> bytes:
    s = segreto.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def codice(segreto: str, passo: int) -> str:
    mac = hmac.new(_chiave(segreto), struct.pack(">Q", passo), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    n = struct.unpack(">I", mac[o : o + 4])[0] & 0x7FFFFFFF
    return str(n % 10**CIFRE).zfill(CIFRE)


def passo_attuale(adesso: float | None = None) -> int:
    return int((time.time() if adesso is None else adesso) // PASSO)


def verifica(segreto: str, valore: str, adesso: float | None = None, ultimo_passo: int = -1):
    """Il passo del codice valido (tolleranza di ±1 passo), oppure None.

    Un passo già usato (``ultimo_passo``) o precedente non vale più: lo stesso codice non si
    può riusare.
    """
    valore = (valore or "").strip().replace(" ", "")
    if len(valore) != CIFRE or not valore.isdigit():
        return None
    p = passo_attuale(adesso)
    for candidato in (p - 1, p, p + 1):
        if candidato > ultimo_passo and hmac.compare_digest(codice(segreto, candidato), valore):
            return candidato
    return None


def uri(segreto: str, account: str, emittente: str = "EduWISP") -> str:
    """``otpauth://`` per aprire il segreto direttamente nell'app di autenticazione."""
    etichetta = quote(f"{emittente}:{account}")
    return f"otpauth://totp/{etichetta}?secret={segreto}&issuer={quote(emittente)}&digits={CIFRE}&period={PASSO}"
