# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Blocco dell'account dopo troppe password sbagliate (ADR-0040).

Pensato per il genitore: chi prova a indovinare la sua password può essere il figlio.

- Dopo ``EDUWISP_LOGIN_LOCK_ATTEMPTS`` password sbagliate di seguito l'account si blocca:
  nessun accesso, neanche con la password giusta, finché il titolare non ne sceglie una nuova
  dal link ricevuto per email. ``0`` (predefinito) spegne il blocco.
- I telefoni già collegati continuano a funzionare durante il blocco: il controllo
  familiare non si ferma. Si scollegano quando la password cambia.
- La risposta all'accesso è la stessa per password sbagliata e account bloccato, così non
  rivela chi è iscritto né se una password era giusta.
- Il link vale 24 ore; scaduto, il prossimo tentativo di accesso ne spedisce uno nuovo.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_login_failed
from django.core.mail import mail_admins, send_mail
from django.db import transaction
from django.dispatch import receiver
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from .models import AppToken, PasswordLock
from .secrets import hash_secret, new_secret

log = logging.getLogger(__name__)

VALIDITA_LINK = timedelta(hours=24)

MESSAGGIO = (
    "Nome utente o password non corretti. Dopo troppi tentativi sbagliati l'account si "
    "blocca e arriva un'email per scegliere una nuova password."
)
"""Unico messaggio per ogni accesso rifiutato."""


def soglia():
    try:
        return max(0, int(getattr(settings, "EDUWISP_LOGIN_LOCK_ATTEMPTS", 0)))
    except (TypeError, ValueError):
        return 0


def bloccato(user):
    return PasswordLock.objects.filter(user=user, locked_at__isnull=False).exists()


class Backend(ModelBackend):
    """Come ``ModelBackend``; in più rifiuta gli account bloccati e azzera il conteggio a ogni
    accesso riuscito."""

    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and not (soglia() and bloccato(user))

    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            PasswordLock.objects.filter(user=user, locked_at__isnull=True).exclude(
                failed_attempts=0
            ).update(failed_attempts=0)
        return user


def _utente(credenziali):
    User = get_user_model()
    nome = credenziali.get(User.USERNAME_FIELD) or credenziali.get("username")
    if not nome:
        return None
    return User._default_manager.filter(**{f"{User.USERNAME_FIELD}__iexact": str(nome)}).first()


def _link(request, token):
    try:
        percorso = reverse("eduwisp_users:password_nuova", args=[token])
    except NoReverseMatch:
        return None
    base = getattr(settings, "EDUWISP_PUBLIC_URL", "").rstrip("/")
    if base:
        return base + percorso
    if request is not None and hasattr(request, "build_absolute_uri"):
        return request.build_absolute_uri(percorso)
    return None


@receiver(user_login_failed, dispatch_uid="eduwisp_users.blocco")
def password_sbagliata(sender, credentials, request=None, **kwargs):
    if not soglia():
        return
    user = _utente(credentials or {})
    if user is None or not user.is_active:
        return
    token = None
    with transaction.atomic():
        blocco, _ = PasswordLock.objects.select_for_update().get_or_create(user=user)
        adesso = timezone.now()
        if not blocco.locked:
            blocco.failed_attempts += 1
            if blocco.failed_attempts >= soglia():
                blocco.locked_at = adesso
        if blocco.locked and (blocco.reset_expires_at is None or blocco.reset_expires_at <= adesso):
            # Primo blocco, oppure link scaduto: se ne spedisce uno nuovo.
            token = new_secret()
            blocco.reset_token_hash = hash_secret(token)
            blocco.reset_expires_at = adesso + VALIDITA_LINK
        blocco.save()
    if token:
        _avvisa(user, _link(request, token))


def _avvisa(user, link):
    if user.email and link:
        send_mail(
            "Account EduWISP bloccato: scegli una nuova password",
            f"Ciao {user.first_name or user.get_username()},\n\n"
            "qualcuno ha sbagliato più volte la password del tuo account EduWISP, che per "
            "sicurezza ora è bloccato. Potrebbe essere stato un tuo figlio, oppure un errore "
            "di battitura.\n\n"
            "I telefoni già collegati continuano a funzionare. Per accedere di nuovo scegli "
            "una nuova password da questo link, valido 24 ore:\n\n"
            f"{link}\n\n"
            "Dopo il cambio dovrai rifare l'accesso su ogni telefono con la nuova password.\n",
            None,
            [user.email],
            fail_silently=True,
        )
        return
    log.warning("Account %s bloccato senza email per lo sblocco", user.pk)
    mail_admins(
        "Account bloccato senza email",
        "Un account si è bloccato per troppe password sbagliate ma non ha un indirizzo email "
        "a cui spedire il link. Si sblocca dall'amministrazione, alla voce «Blocchi per "
        f"password sbagliate» (utente n. {user.pk}).",
        fail_silently=True,
    )


def da_token(token):
    """Il blocco ancora valido per questo token, o ``None``."""
    if not token or len(token) > 100:
        return None
    return (
        PasswordLock.objects.select_related("user")
        .filter(
            reset_token_hash=hash_secret(token),
            locked_at__isnull=False,
            reset_expires_at__gt=timezone.now(),
        )
        .first()
    )


def nuova_password(token, password):
    """Imposta la nuova password, toglie il blocco e scollega tutti i telefoni."""
    with transaction.atomic():
        blocco = da_token(token)
        if blocco is None:
            return False
        user = blocco.user
        user.set_password(password)
        user.save(update_fields=["password"])
        AppToken.objects.filter(user=user, revoked=False).update(revoked=True)
        sblocca(blocco)
    return True


def sblocca(blocco):
    blocco.failed_attempts = 0
    blocco.locked_at = None
    blocco.reset_token_hash = ""
    blocco.reset_expires_at = None
    blocco.save()
