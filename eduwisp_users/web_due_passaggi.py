# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Verifica in due passaggi dal browser (ADR-0025).

- ``LoginConCodice``: dopo la password giusta, chi ha la verifica attiva non entra
  subito. La sessione ricorda solo chi sta accedendo, per 5 minuti, finché non arriva il
  codice dell'app di autenticazione o un codice di recupero. La usano le due
  amministrazioni (/school/ e /family/) quando il portale non c'è.
- ``sicurezza``: pagina per attivare o spegnere la verifica e per avere nuovi codici di
  recupero, come nell'app Genitore.
"""

import time
from io import BytesIO

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters

from . import due_passaggi
from .auth import is_read_only_account
from .models import AppToken

CHIAVE = "eduwisp_accesso_in_corso"
VALIDITA = 300
TROPPI = _("Troppi codici sbagliati: riprova tra 15 minuti.")


def _dopo_sicuro(request, url):
    if url and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return url
    return "/"


class LoginConCodice(LoginView):
    """LoginView che chiede anche il codice a chi ha la verifica attiva."""

    def form_valid(self, form):
        user = form.get_user()
        if not due_passaggi.attiva(user):
            return super().form_valid(form)
        self.request.session.cycle_key()
        self.request.session[CHIAVE] = {
            "utente": user.pk,
            "backend": user.backend,
            "dopo": _dopo_sicuro(self.request, self.get_success_url()),
            "il": time.time(),
        }
        return redirect("eduwisp_users:accedi_codice")


@sensitive_post_parameters("codice")
@csrf_protect
@never_cache
def accedi_codice(request):
    in_corso = request.session.get(CHIAVE)
    if not in_corso or time.time() - in_corso["il"] > VALIDITA:
        request.session.pop(CHIAVE, None)
        return render(request, "eduwisp_users/accedi_codice.html", {"scaduto": True})
    errore = None
    if request.method == "POST":
        user = get_user_model().objects.filter(pk=in_corso["utente"], is_active=True).first()
        try:
            ok = user is not None and due_passaggi.verifica(
                user, request.POST.get("codice", "")[:20]
            )
        except due_passaggi.Bloccata:
            request.session.pop(CHIAVE, None)
            return render(
                request, "eduwisp_users/accedi_codice.html", {"errore": TROPPI, "scaduto": True}
            )
        if ok:
            request.session.pop(CHIAVE, None)
            login(request, user, backend=in_corso["backend"])
            return redirect(_dopo_sicuro(request, in_corso["dopo"]))
        errore = _("Codice non corretto.")
    return render(request, "eduwisp_users/accedi_codice.html", {"errore": errore})


def _qr_svg(uri):
    """QR dell'indirizzo otpauth, come SVG in linea: niente file né servizi esterni."""
    import segno

    out = BytesIO()
    segno.make(uri, error="m").save(
        out,
        kind="svg",
        scale=5,
        border=2,
        xmldecl=False,
        svgns=True,
        title=gettext("QR per l'app di autenticazione"),
    )
    return out.getvalue().decode()


@sensitive_post_parameters("codice")
@login_required
@never_cache
def sicurezza(request):
    user = request.user
    ctx = {"sola_lettura": is_read_only_account(user)}
    if request.method == "POST" and not ctx["sola_lettura"]:
        azione = request.POST.get("azione", "")
        codice = request.POST.get("codice", "")[:20]
        if azione == "inizia" and not due_passaggi.attiva(user):
            due_passaggi.inizia(user)
        elif azione == "conferma":
            codici = due_passaggi.conferma(user, codice)
            if codici is None:
                ctx["errore"] = _("Codice non corretto: controlla l'ora del telefono e riprova.")
            else:
                # I telefoni collegati avevano solo la password: devono rifare l'accesso.
                AppToken.objects.filter(user=user, revoked=False).update(revoked=True)
                ctx["codici_recupero"] = codici
        elif azione in ("disattiva", "nuovi-codici") and due_passaggi.attiva(user):
            try:
                ok = due_passaggi.verifica(user, codice)
            except due_passaggi.Bloccata:
                ok, ctx["errore"] = False, TROPPI
            if ok and azione == "disattiva":
                due_passaggi.disattiva(user)
                ctx["conferma"] = _("Verifica in due passaggi spenta.")
            elif ok:
                ctx["codici_recupero"] = due_passaggi.nuovi_codici_recupero(user)
            elif "errore" not in ctx:
                ctx["errore"] = _("Codice non corretto.")
        elif azione == "annulla" and not due_passaggi.attiva(user):
            due_passaggi.disattiva(user)
    ctx["attiva"] = due_passaggi.attiva(user)
    ctx["codici_rimasti"] = due_passaggi.codici_recupero_rimasti(user) if ctx["attiva"] else 0
    attesa = None if ctx["attiva"] else due_passaggi.in_attesa(user)
    if attesa:
        segreto, uri = attesa
        ctx["segreto"] = " ".join(segreto[i : i + 4] for i in range(0, len(segreto), 4))
        ctx["uri"] = uri
        ctx["qr"] = _qr_svg(uri)
    return render(request, "eduwisp_users/sicurezza.html", ctx)
