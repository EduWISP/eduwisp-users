# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Verifica in due passaggi (ADR-0025): attivazione, verifica e codici di recupero.

- Il segreto TOTP è cifrato nel database (``cifratura``); i codici di recupero sono solo
  impronte.
- Dopo [TENTATIVI] errori la verifica si blocca per [BLOCCO]: contro chi prova a indovinare.
- Lo stesso codice TOTP non vale due volte.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import cifratura, totp
from .models import RecoveryCode, TwoFactor

TENTATIVI = 5
BLOCCO = timedelta(minutes=15)
CODICI_RECUPERO = 10
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CONTESTO = "eduwisp_users.TwoFactor.secret"


class Bloccata(Exception):
    """Troppi tentativi sbagliati: riprovare più tardi."""

    def __init__(self, fino):
        super().__init__("Troppi tentativi")
        self.fino = fino


def attiva(user) -> bool:
    tf = TwoFactor.objects.filter(user=user).first()
    return tf is not None and tf.active


def _impronta(codice: str) -> str:
    pulito = codice.strip().upper().replace("-", "").replace(" ", "")
    return hashlib.sha256(pulito.encode()).hexdigest()


def inizia(user):
    """Nuovo segreto, non ancora attivo: (segreto, uri otpauth).

    Si può ripetere finché non si conferma."""
    tf = TwoFactor.objects.filter(user=user).first()
    if tf is not None and tf.active:
        raise ValueError("La verifica in due passaggi è già attiva.")
    segreto = totp.nuovo_segreto()
    TwoFactor.objects.update_or_create(
        user=user,
        defaults={
            "secret_encrypted": cifratura.cifra(segreto, _CONTESTO),
            "confirmed_at": None,
            "last_step": -1,
            "failed_attempts": 0,
            "locked_until": None,
        },
    )
    return segreto, totp.uri(segreto, user.get_username())


def in_attesa(user):
    """(segreto, uri) dell'attivazione iniziata e non ancora confermata, oppure None.

    Serve alla pagina web, che mostra di nuovo il QR se il primo codice è sbagliato."""
    tf = TwoFactor.objects.filter(user=user, confirmed_at__isnull=True).first()
    if tf is None:
        return None
    segreto = cifratura.decifra(tf.secret_encrypted, _CONTESTO)
    return segreto, totp.uri(segreto, user.get_username())


@transaction.atomic
def conferma(user, codice, adesso=None):
    """Primo codice giusto: la verifica diventa attiva. Restituisce i codici di recupero
    (mostrati una volta sola), oppure None se il codice è sbagliato."""
    tf = TwoFactor.objects.select_for_update().filter(user=user, confirmed_at__isnull=True).first()
    if tf is None:
        return None
    passo = totp.verifica(cifratura.decifra(tf.secret_encrypted, _CONTESTO), codice, adesso)
    if passo is None:
        return None
    tf.confirmed_at = timezone.now()
    tf.last_step = passo
    tf.save(update_fields=["confirmed_at", "last_step"])
    return nuovi_codici_recupero(user)


def nuovi_codici_recupero(user):
    RecoveryCode.objects.filter(user=user).delete()
    codici = []
    for _ in range(CODICI_RECUPERO):
        c = "".join(secrets.choice(_ALFABETO) for _ in range(10))
        codici.append(f"{c[:5]}-{c[5:]}")
    RecoveryCode.objects.bulk_create(
        RecoveryCode(user=user, code_hash=_impronta(c)) for c in codici
    )
    return codici


def verifica(user, codice, adesso=None) -> bool:
    """Codice TOTP o codice di recupero. Solleva [Bloccata] dopo troppi errori.

    L'eccezione parte fuori dalla transazione, così il blocco resta salvato."""
    ok, bloccata_fino = _verifica(user, codice, adesso)
    if bloccata_fino is not None:
        raise Bloccata(bloccata_fino)
    return ok


@transaction.atomic
def _verifica(user, codice, adesso):
    tf = TwoFactor.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    if tf is None:
        return False, None
    ora = timezone.now()
    if tf.locked_until and tf.locked_until > ora:
        return False, tf.locked_until
    passo = totp.verifica(
        cifratura.decifra(tf.secret_encrypted, _CONTESTO), codice, adesso, tf.last_step
    )
    ok = passo is not None
    if ok:
        tf.last_step = passo
    else:
        impronta = _impronta(codice or "")
        recupero = next(
            (
                r
                for r in RecoveryCode.objects.select_for_update().filter(
                    user=user, used_at__isnull=True
                )
                if hmac.compare_digest(r.code_hash, impronta)
            ),
            None,
        )
        if recupero is not None:
            recupero.used_at = ora
            recupero.save(update_fields=["used_at"])
            ok = True
    if ok:
        tf.failed_attempts = 0
        tf.locked_until = None
    else:
        tf.failed_attempts += 1
        if tf.failed_attempts >= TENTATIVI:
            tf.failed_attempts = 0
            tf.locked_until = ora + BLOCCO
    tf.save(update_fields=["last_step", "failed_attempts", "locked_until"])
    if not ok and tf.locked_until and tf.locked_until > ora:
        return False, tf.locked_until
    return ok, None


def codici_recupero_rimasti(user) -> int:
    return RecoveryCode.objects.filter(user=user, used_at__isnull=True).count()


def disattiva(user):
    """Solo dopo una verifica riuscita, o dall'amministratore per un telefono perso."""
    TwoFactor.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()
