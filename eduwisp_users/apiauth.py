# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Accesso delle app mobili e rilascio del token (ADR-0022, ADR-0025).

Parte comune a scuola e famiglia: dipende solo da utenti, token e verifica in
due passaggi, mai dalla scuola. Le viste che mostrano menu e ruoli (`Io`) e il
«vedi come» restano a chi conosce il proprio contesto (eduwisp_api, eduwisp_family).
"""

from django.contrib.auth import authenticate, get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import blocco, due_passaggi, firma, push
from .auth import AppTokenAuthentication, SolaLettura
from .models import AppToken

SALE_SFIDA = "eduwisp-api.accedi.secondo-passaggio"
ERRATA = "Nome utente o password non corretti."
SFIDA_VALIDITA = 300


class BaseApp(APIView):
    """Base delle viste autenticate: sola lettura per i «vedi come», niente cache."""

    authentication_classes = [AppTokenAuthentication]
    permission_classes = [IsAuthenticated, SolaLettura]

    def finalize_response(self, request, response, *args, **kwargs):
        risposta = super().finalize_response(request, response, *args, **kwargs)
        risposta["Cache-Control"] = "no-store"  # dati di minori: niente copie nelle cache
        return risposta

    def handle_exception(self, exc):
        if isinstance(exc, Http404):
            return Response({"errore": "Non trovato."}, status=404)
        if isinstance(exc, ValidationError):
            return Response({"errore": " ".join(exc.messages)}, status=400)
        if isinstance(exc, PermissionDenied):
            return Response({"errore": str(exc) or "Operazione non consentita."}, status=403)
        return super().handle_exception(exc)


def rilascia_token(user, request):
    token, credenziale = AppToken.issue(user, str(request.data.get("telefono", "")))
    return Response(
        {"token": credenziale, "scade": token.expires_at.isoformat()},
        status=status.HTTP_201_CREATED,
    )


class Accedi(APIView):
    """Utente e password dell'istituto → token per questo telefono."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            request,
            username=str(request.data.get("username", ""))[:150],
            password=str(request.data.get("password", "")),
        )
        if user is None or not user.is_active:
            return Response({"errore": blocco.MESSAGGIO if blocco.soglia() else ERRATA}, status=401)
        if due_passaggi.attiva(user):
            # Secondo passaggio (ADR-0025): niente token finché non arriva il codice.
            sfida = signing.TimestampSigner(salt=SALE_SFIDA).sign(f"{user.pk}")
            return Response({"serve_codice": True, "sfida": sfida})
        return rilascia_token(user, request)


class AccediCodice(APIView):
    """Secondo passaggio: codice dell'app di autenticazione (o di recupero) → token."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            pk = signing.TimestampSigner(salt=SALE_SFIDA).unsign(
                str(request.data.get("sfida", "")), max_age=SFIDA_VALIDITA
            )
            user = get_user_model().objects.get(pk=int(pk), is_active=True)
        except (signing.BadSignature, ValueError, get_user_model().DoesNotExist):
            return Response(
                {"errore": "Accesso scaduto: inserisci di nuovo la password."}, status=401
            )
        try:
            ok = due_passaggi.verifica(user, str(request.data.get("codice", ""))[:20])
        except due_passaggi.Bloccata:
            return Response(
                {"errore": "Troppi codici sbagliati: riprova tra 15 minuti."}, status=429
            )
        if not ok:
            return Response({"errore": "Codice non corretto."}, status=401)
        return rilascia_token(user, request)


class Sicurezza(APIView):
    """Verifica in due passaggi dell'utente collegato (ADR-0025)."""

    authentication_classes = [AppTokenAuthentication]
    permission_classes = [IsAuthenticated, SolaLettura]

    def finalize_response(self, request, response, *args, **kwargs):
        risposta = super().finalize_response(request, response, *args, **kwargs)
        risposta["Cache-Control"] = "no-store"
        return risposta

    def get(self, request):
        return Response(
            {
                "totp_attivo": due_passaggi.attiva(request.user),
                "codici_recupero_rimasti": due_passaggi.codici_recupero_rimasti(request.user),
            }
        )

    def post(self, request, azione):
        user = request.user
        codice = str(request.data.get("codice", ""))[:20]
        if azione == "inizia":
            if due_passaggi.attiva(user):
                return Response({"errore": "La verifica è già attiva."}, status=400)
            segreto, uri = due_passaggi.inizia(user)
            return Response({"segreto": segreto, "uri": uri})
        if azione == "conferma":
            codici = due_passaggi.conferma(user, codice)
            if codici is None:
                return Response({"errore": "Codice non corretto."}, status=400)
            # Gli altri telefoni avevano solo la password: devono rifare l'accesso.
            AppToken.objects.filter(user=user, revoked=False).exclude(pk=request.auth.pk).update(
                revoked=True
            )
            return Response({"codici_recupero": codici})
        if azione in ("disattiva", "nuovi-codici"):
            try:
                ok = due_passaggi.verifica(user, codice)
            except due_passaggi.Bloccata:
                return Response(
                    {"errore": "Troppi codici sbagliati: riprova tra 15 minuti."}, status=429
                )
            if not ok:
                return Response({"errore": "Codice non corretto."}, status=400)
            if azione == "disattiva":
                due_passaggi.disattiva(user)
                return Response({"totp_attivo": False})
            return Response({"codici_recupero": due_passaggi.nuovi_codici_recupero(user)})
        return Response({"errore": "Non trovato."}, status=404)


class Chiave(BaseApp):
    """Chiave di firma del telefono (ADR-0047)."""

    def get(self, request):
        return Response(
            {
                "registrata": hasattr(request.auth, "chiave"),
                "obbligatoria_dal": firma.obbligatoria_dal().isoformat(),
            }
        )

    def put(self, request):
        firma.registra(request.auth, request.data.get("chiave"))
        return Response({"registrata": True})


class Push(BaseApp):
    """Notifiche immediate (ADR-0046): stato, registrazione e cancellazione dell'indirizzo."""

    def get(self, request):
        token = request.auth
        return Response(
            {
                "disponibili": push.attive(),
                "server": push.server(request.get_host()) if push.attive() else None,
                "attive": hasattr(token, "push"),
            }
        )

    def put(self, request):
        push.registra(request.auth, request.data.get("indirizzo"), request.get_host())
        return Response({"attive": True})

    def delete(self, request):
        push.togli(request.auth)
        return Response({"attive": False})
