"""Webhook de l'API WhatsApp Cloud (Meta) : vérification de l'abonnement et réception des messages.

    GET  /whatsapp/webhook   ?hub.mode=subscribe&hub.verify_token=…&hub.challenge=…   → le défi, en texte
    POST /whatsapp/webhook   corps signé (X-Hub-Signature-256)                         → 200 tout de suite, traitement après

Inactif (404) tant que WHATSAPP_VERIFY_TOKEN, WHATSAPP_APP_SECRET, WHATSAPP_ACCESS_TOKEN et WHATSAPP_PHONE_NUMBER_ID ne
sont pas remplis. Réglages et mise en service : docs/technique/bot-whatsapp.md.
"""

import hmac
import json
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.responses import PlainTextResponse

from ..erreurs import ErreurApi
from ..securite import limiter, lire_corps

CORPS_MAX = 256 * 1024
whatsapp = APIRouter(prefix="/whatsapp", tags=["WhatsApp"], include_in_schema=False)


def _bot(request: Request):
    from ..whatsapp.bot import (  # import différé : le bot importe les routes de la voix
        Bot,
        actif,
    )

    app = request.app
    if not actif(app.state.parametres):
        raise ErreurApi(404, "fonction_inactive", "Le bot WhatsApp n'est pas configuré sur ce serveur.")
    if getattr(app.state, "whatsapp_bot", None) is None:
        app.state.whatsapp_bot = Bot(app)
    return app.state.whatsapp_bot


@whatsapp.get("/webhook", response_class=PlainTextResponse)
async def verifier(
    request: Request,
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    jeton: Annotated[str, Query(alias="hub.verify_token", max_length=200)] = "",
    defi: Annotated[str, Query(alias="hub.challenge", max_length=200)] = "",
):
    """Meta vérifie l'adresse du webhook une fois, à l'enregistrement : il faut lui rendre le défi."""
    _bot(request)
    limiter(request, "admin")  # freine la recherche du jeton de vérification par essais successifs
    attendu = request.app.state.parametres.whatsapp_verify_token.get_secret_value()
    if mode != "subscribe" or not hmac.compare_digest(jeton.encode(), attendu.encode()):
        raise ErreurApi(403, "jeton_invalide", "Jeton de vérification invalide.")
    return PlainTextResponse(defi)


@whatsapp.post("/webhook")
async def recevoir(request: Request, taches: BackgroundTasks):
    """Répond 200 au plus vite (Meta renvoie sinon le message) ; le message est traité ensuite, hors de la requête."""
    from ..whatsapp.meta import signature_valide

    bot = _bot(request)
    corps = await lire_corps(request, CORPS_MAX, ErreurApi(413, "requete_trop_grosse", "Requête trop volumineuse."))
    secret = request.app.state.parametres.whatsapp_app_secret.get_secret_value()
    if not signature_valide(secret, corps, request.headers.get("x-hub-signature-256")):
        raise ErreurApi(401, "signature_invalide", "Signature Meta absente ou invalide.")
    try:
        donnees = json.loads(corps)
    except ValueError:
        raise ErreurApi(422, "corps_illisible", "JSON attendu.") from None
    taches.add_task(bot.recevoir, donnees)
    return {"recu": True}
