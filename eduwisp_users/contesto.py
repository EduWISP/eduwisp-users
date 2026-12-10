# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Chi guarda e con quale ruolo (ADR-0018, ADR-0022).

Parte indipendente dalla scuola: lavora solo sulle appartenenze (Membership).
I moduli che hanno anche le classi (eduwisp_api/eduwisp_school) estendono
`contesto_base` aggiungendo le parti scolastiche.
"""

from dataclasses import dataclass, field

from .models import Membership, Role

RUOLI = {
    Role.SCHOOL_ADMIN: "Dirigente",
    Role.TEACHER: "Docente",
    Role.GUARDIAN: "Famiglia",
}
PRIORITA = [Role.SCHOOL_ADMIN, Role.TEACHER, Role.GUARDIAN]


def nome_ruolo(membership):
    """Titolo mostrato: il vicepreside ha gli stessi permessi del dirigente."""
    if membership is None:
        return ""
    return "Vicepreside" if membership.is_deputy_head else RUOLI.get(membership.role, "")


@dataclass
class Contesto:
    viewer: object
    user: object
    membership: Membership | None
    vedi_come: bool = False
    coordinate: list = field(default_factory=list)

    @property
    def role(self):
        return self.membership.role if self.membership else None

    @property
    def organization(self):
        return self.membership.organization if self.membership else None


def appartenenze(user):
    return list(
        Membership.objects.select_related("organization")
        .filter(user=user, role__in=PRIORITA, organization__is_active=True)
        .order_by("organization__name")
    )


def contesto_base(request):
    """Contesto senza le parti scolastiche (le classi coordinate le aggiunge chi ha la scuola)."""
    token = request.auth
    if token is not None and token.view_as_id and request.user.is_superuser:
        m = Membership.objects.select_related("user", "organization").get(pk=token.view_as_id)
        return Contesto(request.user, m.user, m, vedi_come=True)
    elenco = appartenenze(request.user)
    scelta = request.query_params.get("membership")
    m = next((x for x in elenco if str(x.pk) == scelta), None)
    if m is None and elenco:
        m = sorted(elenco, key=lambda x: PRIORITA.index(x.role))[0]
    return Contesto(request.user, request.user, m)
