"""Bot WhatsApp : reçoit les messages transmis par le webhook, les traite un par un par conversation, répond.

    message Meta → (note vocale : téléchargement, OGG → WAV, transcription wolof) → Conversation.traiter → envoi

Le numéro de téléphone ne sert qu'à répondre : il n'est ni journalisé ni gardé. La mémoire de conversation, la limite
de débit et les statistiques utilisent un hachage salé du numéro (HMAC-SHA256).
"""

import asyncio
import base64
import hashlib
import hmac
import logging
import time
from collections import OrderedDict

from ..erreurs import ErreurApi
from ..routes.voix import espace_voix, transcrire, voix_francais, voix_wolof
from . import audio
from . import textes as tx
from .conversation import (
    DUREE_SESSION_S,
    Conversation,
    Entrant,
    Resultat,
    Session,
    voix_active,
)
from .journal import Journal
from .meta import Audio, ClientMeta, Sortie, Texte, charge_utile
from .twilio import ClientTwilio

log = logging.getLogger(__name__)
SESSIONS_MAX = 20_000
DEJA_VUS_MAX = 5_000  # Meta renvoie un message tant qu'il n'a pas eu de réponse 200 : on ne le traite qu'une fois


def actif_meta(p) -> bool:
    return all((p.whatsapp_verify_token.get_secret_value(), p.whatsapp_app_secret.get_secret_value(),
                p.whatsapp_access_token.get_secret_value(), p.whatsapp_phone_number_id))


def actif_twilio(p) -> bool:
    return all((p.twilio_account_sid, p.twilio_auth_token.get_secret_value(), p.twilio_whatsapp_from))


def actif(p) -> bool:
    return actif_twilio(p) or actif_meta(p)


def url_medias_twilio(p) -> str:
    """…/whatsapp/twilio → …/whatsapp/media (adresse publique des notes vocales envoyées)."""
    return p.twilio_webhook_url.rstrip("/").rsplit("/", 1)[0] + "/media" if p.twilio_webhook_url else ""


def client_par_defaut(p):
    if actif_twilio(p):
        return ClientTwilio(p.twilio_api_url, p.twilio_account_sid, p.twilio_auth_token.get_secret_value(),
                            p.twilio_whatsapp_from, url_medias_twilio(p))
    return ClientMeta(p.whatsapp_graph_url, p.whatsapp_access_token.get_secret_value(), p.whatsapp_phone_number_id)


class Bot:
    def __init__(self, app, client: ClientMeta | None = None, journal: Journal | None = None):
        p = app.state.parametres
        self.app = app
        self.client = client or client_par_defaut(p)
        self.journal = journal or Journal(p.whatsapp_journal_dossier, p.whatsapp_conservation_jours)
        self.conversation = Conversation(app, self.journal)
        self._sel = (p.whatsapp_sel.get_secret_value() or p.whatsapp_app_secret.get_secret_value()
                     or p.twilio_auth_token.get_secret_value()).encode()
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._verrous: dict[str, asyncio.Lock] = {}
        self._deja_vus: OrderedDict[str, None] = OrderedDict()

    def hacher(self, numero: str) -> str:
        return hmac.new(self._sel, numero.encode(), hashlib.sha256).hexdigest()[:32]

    def _session(self, cle: str) -> Session:
        maintenant = time.monotonic()
        s = self._sessions.get(cle)
        if s is None or maintenant - s.vu > DUREE_SESSION_S:
            s = Session()
        s.vu = maintenant
        self._sessions[cle] = s
        self._sessions.move_to_end(cle)
        while len(self._sessions) > SESSIONS_MAX:
            ancienne, _ = self._sessions.popitem(last=False)
            self._verrous.pop(ancienne, None)
        return s

    # ---- Réception -----------------------------------------------------------------------------------------
    async def recevoir(self, corps: dict) -> None:
        """Corps du webhook : entry[].changes[].value.messages[] (les accusés de lecture « statuses » sont ignorés)."""
        for entree in corps.get("entry", []) if isinstance(corps, dict) else []:
            for changement in entree.get("changes", []):
                valeur = changement.get("value", {})
                if changement.get("field") != "messages" or not isinstance(valeur, dict):
                    continue
                for message in valeur.get("messages", []) or []:
                    try:
                        await self._message(message)
                    except Exception:
                        log.exception("Message WhatsApp non traité (type %s)", message.get("type"))

    async def recevoir_message(self, m: dict) -> None:
        """Un message déjà au format de Meta (passerelle Twilio : traduit par ClientTwilio.message)."""
        try:
            await self._message(m)
        except Exception:
            log.exception("Message WhatsApp non traité (type %s)", m.get("type"))

    async def _message(self, m: dict) -> None:
        mid, numero = m.get("id"), m.get("from")
        if not mid or not numero or mid in self._deja_vus:
            return
        self._deja_vus[mid] = None
        while len(self._deja_vus) > DEJA_VUS_MAX:
            self._deja_vus.popitem(last=False)
        cle = self.hacher(numero)
        if self.app.state.limites["whatsapp"].attente(cle):
            return  # au-delà de la limite par numéro : silence (pas de boucle de messages)
        verrou = self._verrous.setdefault(cle, asyncio.Lock())
        async with verrou:  # les messages d'une même personne sont traités dans l'ordre
            s = self._session(cle)
            await asyncio.to_thread(self.client.marquer_lu, mid)
            entrant = await self._entrant(m, numero, s)
            if entrant is None:
                return
            try:
                r = await self.conversation.traiter(cle, s, entrant)
            except Exception:
                log.exception("Réponse WhatsApp impossible")
                r = Resultat([Texte(tx.INDISPONIBLE[s.langue or tx.WO])], None, compris=False)
            if r.effacer:
                self._sessions.pop(cle, None)
                self.journal.effacer(cle)
            else:
                self.journal.statistique(cle, "audio" if entrant.transcrit else entrant.type, r.fonctionnalite, r.compris, s.langue)
            for sortie in r.sorties:
                await self.envoyer(numero, sortie)
            if voix_active(s) and not r.effacer:
                if s.langue == tx.FR and r.texte_fr:
                    await self._dire(numero, r.texte_fr, tx.FR)
                elif s.langue != tx.FR and r.texte_wo:
                    await self._dire(numero, r.texte_wo, tx.WO)

    async def envoyer(self, numero: str, sortie: Sortie) -> None:
        await asyncio.to_thread(self.client.envoyer, charge_utile(numero, sortie))

    async def _entrant(self, m: dict, numero: str, s: Session) -> Entrant | None:
        genre = m.get("type")
        if genre == "text":
            return Entrant("texte", texte=str(m.get("text", {}).get("body", ""))[:500])
        if genre == "interactive":
            rep = m.get("interactive", {})
            choix = (rep.get("button_reply") or rep.get("list_reply") or {}).get("id", "")
            return Entrant("choix", choix=str(choix)[:40])
        if genre == "button":  # réponse rapide d'un modèle de message
            return Entrant("texte", texte=str(m.get("button", {}).get("text", ""))[:500])
        if genre == "location":
            pos = m.get("location", {})
            try:
                return Entrant("position", latitude=float(pos["latitude"]), longitude=float(pos["longitude"]))
            except (KeyError, TypeError, ValueError):
                return Entrant("position")
        if genre == "audio":
            texte = await self._ecouter(numero, s, str(m.get("audio", {}).get("id", "")))
            return Entrant("texte", texte=texte, transcrit=True) if texte else None
        if genre in ("reaction", "unsupported", "system", "ephemeral", "request_welcome"):
            return None
        return Entrant("autre")  # image, vidéo, autocollant, document, contact : « je comprends le texte, la voix… »

    async def _ecouter(self, numero: str, s: Session, media_id: str) -> str | None:
        """Note vocale → texte wolof. En cas d'échec, l'agriculteur reçoit un message clair et None est rendu."""
        lg = s.langue or tx.WO

        async def dire(textes: dict[str, str]) -> None:
            await self.envoyer(numero, Texte(textes[lg]))

        if not audio.disponible() or not media_id:
            await dire(tx.VOIX_INDISPONIBLE)
            return None
        octets = await asyncio.to_thread(self.client.telecharger, media_id)
        if not octets:
            await dire(tx.AUDIO_ILLISIBLE)
            return None
        try:
            wav = await asyncio.to_thread(audio.vers_wav, octets)
        except audio.AudioIllisible:
            await dire(tx.AUDIO_ILLISIBLE)
            return None
        try:  # pas de « J'écoute… » : la réponse et sa note vocale suffisent
            texte = (await transcrire(self.app, espace_voix(self.app), wav, ".wav")).strip()
        except ErreurApi as exc:
            await dire({"audio_illisible": tx.AUDIO_ILLISIBLE, "voix_occupee": tx.VOIX_OCCUPEE}.get(exc.code, tx.VOIX_INDISPONIBLE))
            return None
        if not texte:
            await dire(tx.RIEN_ENTENDU)
            return None
        return texte

    async def _dire(self, numero: str, texte: str, langue: str = tx.WO) -> None:
        """Réponse vocale (par défaut, menu 9 pour la couper) dans la langue de la conversation, toujours après le texte.
        Échec : le texte suffit, rien n'est envoyé."""
        if not audio.disponible():
            return
        try:
            if langue == tx.FR:
                son = await voix_francais(self.app, texte[:700])
            else:
                son = base64.b64decode(await voix_wolof(self.app, texte[:700]))
            ogg = await asyncio.to_thread(audio.vers_ogg, son)
        except (ErreurApi, audio.AudioIllisible, ValueError) as exc:
            log.info("Réponse vocale WhatsApp non produite : %s", getattr(exc, "code", type(exc).__name__))
            return
        media_id = await asyncio.to_thread(self.client.televerser, ogg)
        if media_id:
            await self.envoyer(numero, Audio(media_id))
