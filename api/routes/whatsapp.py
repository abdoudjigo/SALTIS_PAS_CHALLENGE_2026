"""Webhooks du bot WhatsApp, par l'API Cloud de Meta ou par Twilio (une seule passerelle active ; Twilio prioritaire).

Meta   GET  /whatsapp/webhook   ?hub.mode=subscribe&hub.verify_token=…&hub.challenge=…   → le défi, en texte
       POST /whatsapp/webhook   corps signé (X-Hub-Signature-256)                         → 200 tout de suite, traitement après
Twilio POST /whatsapp/twilio    formulaire signé (X-Twilio-Signature)                     → TwiML vide tout de suite, traitement après
       GET  /whatsapp/media/<jeton>.ogg   note vocale envoyée, servie 15 minutes à Twilio

Meta : inactif (404) tant que WHATSAPP_VERIFY_TOKEN, WHATSAPP_APP_SECRET, WHATSAPP_ACCESS_TOKEN et WHATSAPP_PHONE_NUMBER_ID
ne sont pas remplis. Twilio : TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM. Mise en service :
docs/technique/bot-whatsapp.md.
"""

import hmac
import json
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Path, Query, Request
from fastapi.responses import PlainTextResponse, Response

from ..erreurs import ErreurApi
from ..securite import limiter, lire_corps

CORPS_MAX = 256 * 1024
whatsapp = APIRouter(prefix="/whatsapp", tags=["WhatsApp"], include_in_schema=False)


def _bot(request: Request, passerelle: str = "meta"):
    from ..whatsapp.bot import (  # import différé : le bot importe les routes de la voix
        Bot,
        actif_meta,
        actif_twilio,
    )

    app = request.app
    p = app.state.parametres
    if not (actif_twilio(p) if passerelle == "twilio" else actif_meta(p) and not actif_twilio(p)):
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


TWIML_VIDE = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


def _url_twilio(request: Request) -> str:
    """URL appelée par Twilio, celle que couvre la signature (derrière Caddy : schéma rendu par X-Forwarded-Proto)."""
    configuree = request.app.state.parametres.twilio_webhook_url
    if configuree:
        return configuree
    schema = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    return str(request.url.replace(scheme=schema))


@whatsapp.post("/twilio")
async def recevoir_twilio(request: Request, taches: BackgroundTasks):
    from urllib.parse import parse_qsl

    from ..whatsapp.twilio import signature_valide

    bot = _bot(request, "twilio")
    corps = await lire_corps(request, CORPS_MAX, ErreurApi(413, "requete_trop_grosse", "Requête trop volumineuse."))
    try:
        champs = dict(parse_qsl(corps.decode(), keep_blank_values=True, strict_parsing=False, max_num_fields=200))
    except (UnicodeDecodeError, ValueError):
        raise ErreurApi(422, "corps_illisible", "Formulaire attendu.") from None
    jeton = request.app.state.parametres.twilio_auth_token.get_secret_value()
    if not signature_valide(jeton, _url_twilio(request), champs, request.headers.get("x-twilio-signature")):
        raise ErreurApi(401, "signature_invalide", "Signature Twilio absente ou invalide.")
    message = bot.client.message(champs)
    if message is not None:
        taches.add_task(bot.recevoir_message, message)
    return Response(TWIML_VIDE, media_type="text/xml")


@whatsapp.get("/media/{jeton}.ogg")
async def media_twilio(request: Request, jeton: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]):
    """Note vocale de réponse, téléchargée par Twilio juste après l'envoi ; jeton aléatoire, durée de vie courte."""
    octets = _bot(request, "twilio").client.media(jeton)
    if octets is None:
        raise ErreurApi(404, "media_introuvable", "Média expiré ou inconnu.")
    return Response(octets, media_type="audio/ogg", headers={"Cache-Control": "no-store"})
