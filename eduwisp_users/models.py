# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from .secrets import hash_secret, new_secret


class Organization(models.Model):
    """Tenant: un istituto o una rete di istituti. I dati di tenant diversi sono separati."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField("nome", max_length=200)
    slug = models.SlugField("identificativo", unique=True)
    is_active = models.BooleanField("attiva", default=True)
    created_at = models.DateTimeField("creata il", auto_now_add=True)

    class Meta:
        verbose_name = "organizzazione"
        verbose_name_plural = "organizzazioni"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Role(models.TextChoices):
    """Ruoli negli istituti (ADR-0018).

    L'amministratore di sistema non è un ruolo di istituto: è un account di piattaforma
    (``is_superuser``) che vede e configura tutti gli istituti.
    """

    SCHOOL_ADMIN = "school_admin", "amministratore dell'istituto"
    IT_ADMIN = "it_admin", "amministratore IT"
    TEACHER = "teacher", "docente"
    GUARDIAN = "guardian", "genitore o tutore"


class Membership(models.Model):
    """Appartenenza di un utente a un'organizzazione, con un ruolo."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField("ruolo", max_length=32, choices=Role.choices)
    # Stesso ruolo e stessi permessi del dirigente: cambia solo il titolo mostrato.
    is_deputy = models.BooleanField(
        "vicepreside",
        default=False,
        help_text="solo per chi dirige l'istituto: vede e fa tutto ciò che fa il dirigente",
    )
    created_at = models.DateTimeField("creata il", auto_now_add=True)

    class Meta:
        verbose_name = "appartenenza"
        verbose_name_plural = "appartenenze"
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="membership_unica")
        ]

    def __str__(self):
        titolo = "vicepreside" if self.is_deputy_head else self.get_role_display()
        return f"{self.user} — {self.organization} ({titolo})"

    @property
    def is_deputy_head(self):
        return self.role == Role.SCHOOL_ADMIN and self.is_deputy

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if self.is_deputy and self.role != Role.SCHOOL_ADMIN:
            raise ValidationError(
                {"is_deputy": "Il vicepreside ha il ruolo «amministratore dell'istituto»."}
            )


class OrganizationOwned(models.Model):
    """Base astratta per i modelli che appartengono a un'organizzazione (tenant)."""

    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, verbose_name="organizzazione"
    )

    class Meta:
        abstract = True

    #: Campi ForeignKey che devono appartenere alla stessa organizzazione.
    same_organization_fields: tuple[str, ...] = ()

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        errors = {}
        for name in self.same_organization_fields:
            related = getattr(self, name, None)
            if related is not None and related.organization_id != self.organization_id:
                errors[name] = "Deve appartenere alla stessa organizzazione."
        if errors:
            raise ValidationError(errors)


class TwoFactor(models.Model):
    """Verifica in due passaggi con TOTP (ADR-0025). Il segreto è cifrato nel database."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_factor"
    )
    secret_encrypted = models.TextField(editable=False)
    confirmed_at = models.DateTimeField("attivata il", null=True, blank=True)
    last_step = models.BigIntegerField(default=-1, editable=False)
    failed_attempts = models.PositiveSmallIntegerField(default=0, editable=False)
    locked_until = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "verifica in due passaggi"
        verbose_name_plural = "verifiche in due passaggi"

    def __str__(self):
        return f"Verifica in due passaggi di {self.user}"

    @property
    def active(self):
        return self.confirmed_at is not None


class RecoveryCode(models.Model):
    """Codice di recupero monouso, salvato solo come impronta."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery_codes"
    )
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "codice di recupero"
        verbose_name_plural = "codici di recupero"

    def __str__(self):
        return f"Codice di recupero di {self.user}"


DURATA_TOKEN_APP = timedelta(days=30)


class AppToken(models.Model):
    """Credenziale di un'app su un telefono (ADR-0022).

    Il server conserva solo l'impronta del segreto. Vive nel modulo di base
    perché serve sia alla scuola sia alla famiglia (ADR-0031).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="app_tokens",
        verbose_name="utente",
    )
    label = models.CharField("telefono", max_length=100, blank=True)
    secret_hash = models.CharField(max_length=64, editable=False)
    created_at = models.DateTimeField("creato il", auto_now_add=True)
    last_used_at = models.DateTimeField("ultimo uso", null=True, blank=True)
    expires_at = models.DateTimeField("scade il")
    revoked = models.BooleanField("revocato", default=False)
    view_as = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="«vedi come» attivo",
    )
    view_as_started_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "token di un'app"
        verbose_name_plural = "token delle app"
        ordering = ["-created_at"]
        # Nome tabella storico: la tabella era di eduwisp_api. Mantenuto per non
        # spostare i dati quando il modello passa al modulo di base (ADR-0031).
        db_table = "eduwisp_api_apptoken"

    def __str__(self):
        return f"{self.user} — {self.label or 'telefono'}"

    @classmethod
    def issue(cls, user, label=""):
        """Crea il token e restituisce (token, credenziale da consegnare all'app una volta)."""
        segreto = new_secret()
        token = cls.objects.create(
            user=user,
            label=label[:100],
            secret_hash=hash_secret(segreto),
            expires_at=timezone.now() + DURATA_TOKEN_APP,
        )
        return token, f"{token.pk}.{segreto}"

    @property
    def is_valid(self):
        return not self.revoked and timezone.now() < self.expires_at


class PasswordLock(models.Model):
    """Password sbagliate di seguito e blocco dell'account (ADR-0040).

    Dopo troppi errori l'account si blocca finché il titolare non sceglie una nuova
    password dal link ricevuto per email. Il token del link si conserva solo come hash.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_lock",
        verbose_name="utente",
    )
    failed_attempts = models.PositiveSmallIntegerField("tentativi sbagliati", default=0)
    locked_at = models.DateTimeField("bloccato il", null=True, blank=True)
    reset_token_hash = models.CharField(max_length=64, blank=True, default="", editable=False)
    reset_expires_at = models.DateTimeField("link valido fino al", null=True, blank=True)

    class Meta:
        verbose_name = "blocco per password sbagliate"
        verbose_name_plural = "blocchi per password sbagliate"

    def __str__(self):
        return f"Blocco di {self.user}"

    @property
    def locked(self):
        return self.locked_at is not None


class PushEndpoint(models.Model):
    """Indirizzo UnifiedPush di un'app sul ntfy di questo server (ADR-0046).

    Si conserva solo l'argomento casuale (``up…``): il server vi manda messaggi vuoti.
    """

    token = models.OneToOneField(
        AppToken, on_delete=models.CASCADE, related_name="push", verbose_name="app"
    )
    topic = models.CharField("argomento", max_length=80, unique=True)
    created_at = models.DateTimeField("registrato il", auto_now_add=True)

    class Meta:
        verbose_name = "indirizzo per le notifiche"
        verbose_name_plural = "indirizzi per le notifiche"

    def __str__(self):
        return f"Notifiche di {self.token}"


class SigningKey(models.Model):
    """Chiave pubblica di firma di un telefono (ADR-0047): la privata resta nel chip sicuro."""

    token = models.OneToOneField(
        AppToken, on_delete=models.CASCADE, related_name="chiave", verbose_name="telefono"
    )
    public_key = models.TextField("chiave pubblica (DER, base64)")
    created_at = models.DateTimeField("registrata il", auto_now_add=True)
    last_time = models.BigIntegerField("ultima ora firmata", default=0)

    class Meta:
        verbose_name = "chiave di firma"
        verbose_name_plural = "chiavi di firma"

    def __str__(self):
        return f"Chiave di firma di {self.token}"


class Municipality(models.Model):
    """Comuni italiani e Stati esteri con il loro codice catastale (codice Belfiore).

    Serve a controllare il luogo di nascita nel codice fiscale e a scrivere gli indirizzi. Si
    importa da un CSV (per esempio l'elenco dei comuni dell'ISTAT) e si corregge a mano
    dall'amministrazione. I comuni soppressi restano: chi è nato lì ha ancora quel codice.
    """

    code = models.CharField("codice catastale", max_length=4, unique=True)
    name = models.CharField("denominazione", max_length=120)
    province = models.CharField(
        "provincia", max_length=2, blank=True, help_text="Sigla, per esempio RM; EE per l'estero."
    )
    region = models.CharField("regione", max_length=60, blank=True)
    postal_codes = models.CharField(
        "CAP", max_length=400, blank=True, help_text="Uno o più, separati da virgola."
    )
    abolished_on = models.DateField("soppresso il", null=True, blank=True)
    updated_at = models.DateTimeField("aggiornato il", auto_now=True)

    class Meta:
        verbose_name = "comune o Stato estero"
        verbose_name_plural = "comuni e Stati esteri"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.province})" if self.province else self.name

    @property
    def is_foreign(self):
        return self.code.startswith("Z")
