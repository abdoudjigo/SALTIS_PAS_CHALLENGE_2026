"""WhatsApp par Twilio : même bot, autre passerelle que l'API Cloud de Meta.

Le bot fabrique ses messages au format de Meta (meta.charge_utile) ; ce client les traduit pour l'API Messages de Twilio :

    texte                    → Body (coupé en morceaux de 1 600 caractères, limite de Twilio)
    boutons / liste          → texte numéroté (« 1. Wolof ») ; la réponse « 1 » ou « wolof » redevient le choix
    demande de position      → texte (l'agriculteur partage sa position par 📎)
    note vocale              → MediaUrl : l'OGG est servi quelques minutes par GET /whatsapp/media/<jeton>.ogg

Dans l'autre sens, le formulaire reçu par le webhook (From, Body, MediaUrl0, Latitude…) devient un message au format de
Meta, traité par Bot._message comme avant.

Signature des requêtes reçues (X-Twilio-Signature) : base64(HMAC-SHA1(jeton d'authentification, URL + paramètres triés)).
"""

import base64
import hashlib
import hmac
import logging
import secrets
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from urllib.parse import urlencode, urlsplit

log = logging.getLogger(__name__)
DELAI_S = 15
MEDIA_MAX = 5 * 1024 * 1024
CORPS_MAX = 1600            # limite de Twilio pour un message WhatsApp
MEDIA_DUREE_S = 15 * 60     # une note vocale envoyée reste téléchargeable 15 minutes (Twilio la récupère tout de suite)
MEDIAS_MAX = 200
CHOIX_DUREE_S = 24 * 3600
CHOIX_MAX = 20_000
HOTES_MEDIAS = ("api.twilio.com",)  # MediaUrl0 reçu : seule adresse vers laquelle part le jeton d'authentification


def signature_valide(jeton: str, url: str, params: dict[str, str], entete: str | None) -> bool:
    if not jeton or not entete:
        return False
    donnees = url + "".join(k + params[k] for k in sorted(params))
    attendu = base64.b64encode(hmac.new(jeton.encode(), donnees.encode(), hashlib.sha1).digest())
    return hmac.compare_digest(attendu, entete.encode("utf-8", "replace"))


def numero_depuis(adresse: str) -> str:
    """« whatsapp:+221770000001 » → « 221770000001 » (même forme que chez Meta : le hachage reste le même)."""
    n = adresse.removeprefix("whatsapp:").strip().removeprefix("+")
    return n if n.isdigit() and 6 <= len(n) <= 15 else ""


def media_autorise(adresse: str) -> bool:
    try:
        u = urlsplit(adresse)
        port = u.port
    except ValueError:
        return False
    return (u.scheme == "https" and port in (None, 443) and not u.username
            and (u.hostname or "").lower() in HOTES_MEDIAS)


def _couper(texte: str, n: int = CORPS_MAX) -> list[str]:
    """Coupe aux paragraphes, puis aux lignes, puis net : chaque morceau fait au plus n caractères."""
    morceaux, courant = [], ""
    for ligne in texte.split("\n"):
        while len(ligne) > n:
            if courant:
                morceaux.append(courant)
                courant = ""
            morceaux.append(ligne[:n])
            ligne = ligne[n:]
        essai = f"{courant}\n{ligne}" if courant else ligne
        if len(essai) > n:
            morceaux.append(courant)
            courant = ligne
        else:
            courant = essai
    if courant.strip():
        morceaux.append(courant)
    return [m.strip("\n") for m in morceaux if m.strip()]


def _cle(numero: str) -> str:
    return hashlib.sha256(numero.encode()).hexdigest()  # pas de numéro en clair, même en mémoire


class ClientTwilio:
    """Appels bloquants (urllib) : à lancer dans un fil. Jamais de numéro ni de jeton dans les journaux."""

    def __init__(self, url_api: str, sid: str, jeton: str, expediteur: str, url_medias: str):
        self.url = f"{url_api.rstrip('/')}/Accounts/{sid}/Messages.json"
        self._auth = "Basic " + base64.b64encode(f"{sid}:{jeton}".encode()).decode()
        self.expediteur = expediteur if expediteur.startswith("whatsapp:") else f"whatsapp:{expediteur}"
        self.url_medias = url_medias.rstrip("/")
        self._medias: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._choix: OrderedDict[str, tuple[float, list[tuple[str, str]]]] = OrderedDict()

    # ---- Envoi ----------------------------------------------------------------------------------------------
    def _requete(self, url: str, data: bytes | None = None) -> bytes | None:
        req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
        # En-tête non transmis lors d'une redirection : le média reçu redirige vers un stockage hors de Twilio
        req.add_unredirected_header("Authorization", self._auth)
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=DELAI_S) as r:  # adresses fixées par la configuration ou vérifiées
                return r.read(MEDIA_MAX + 1)
        except urllib.error.HTTPError as exc:
            log.warning("API Twilio : erreur %s (%s)", exc.code, exc.read(2000).decode(errors="replace")[:300])
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            log.warning("API Twilio injoignable : %s", type(exc).__name__)
        return None

    def _poster(self, numero: str, corps: str = "", media: str = "") -> bool:
        champs = {"From": self.expediteur, "To": f"whatsapp:+{numero}"}
        if corps:
            champs["Body"] = corps
        if media:
            champs["MediaUrl"] = media
        return self._requete(self.url, urlencode(champs).encode()) is not None

    def envoyer(self, charge: dict) -> bool:
        """Charge au format de Meta (meta.charge_utile) → un ou plusieurs messages Twilio."""
        numero, genre = str(charge.get("to", "")), charge.get("type")
        if genre == "audio":
            jeton = charge.get("audio", {}).get("id", "")
            return bool(jeton) and self._poster(numero, media=f"{self.url_medias}/{jeton}.ogg")
        if genre == "text":
            texte = charge["text"]["body"]
        elif genre == "interactive":
            texte = self._interactif(numero, charge["interactive"])
        else:
            return False
        ok = True
        for morceau in _couper(texte):  # tous les morceaux, même si l'un échoue
            ok = self._poster(numero, morceau) and ok
        return ok

    def _interactif(self, numero: str, i: dict) -> str:
        corps = i.get("body", {}).get("text", "")
        if i.get("type") == "location_request_message":
            return f"{corps}\n\n📎 ➜ 📍"
        if i.get("type") == "button":
            options = [(b["reply"]["id"], b["reply"]["title"], "") for b in i["action"]["buttons"]]
        else:
            options = [(r["id"], r["title"], r.get("description", "")) for s in i["action"]["sections"] for r in s["rows"]]
        self._retenir(numero, [(ident, titre) for ident, titre, _ in options])
        lignes = [f"*{n}.* {titre}" + (f" — {desc}" if desc else "") for n, (_, titre, desc) in enumerate(options, 1)]
        return corps + "\n\n" + "\n".join(lignes)

    def _retenir(self, numero: str, options: list[tuple[str, str]]) -> None:
        cle = _cle(numero)
        self._choix[cle] = (time.monotonic(), options)
        self._choix.move_to_end(cle)
        while len(self._choix) > CHOIX_MAX:
            self._choix.popitem(last=False)

    def marquer_lu(self, message_id: str) -> None:
        """Twilio n'expose pas l'accusé de lecture WhatsApp : rien à faire."""

    def televerser(self, octets: bytes, type_mime: str = "audio/ogg") -> str | None:
        """Garde la note vocale en mémoire ; Twilio la télécharge par GET /whatsapp/media/<jeton>.ogg."""
        if not self.url_medias or len(octets) > MEDIA_MAX:
            return None
        self._purger_medias()
        jeton = secrets.token_hex(16)
        self._medias[jeton] = (time.monotonic(), octets)
        while len(self._medias) > MEDIAS_MAX:
            self._medias.popitem(last=False)
        return jeton

    def _purger_medias(self) -> None:
        limite = time.monotonic() - MEDIA_DUREE_S
        while self._medias and next(iter(self._medias.values()))[0] < limite:
            self._medias.popitem(last=False)

    def media(self, jeton: str) -> bytes | None:
        self._purger_medias()
        trouve = self._medias.get(jeton)
        return trouve[1] if trouve else None

    # ---- Réception ------------------------------------------------------------------------------------------
    def telecharger(self, adresse: str) -> bytes | None:
        """Note vocale reçue (MediaUrl0) : le jeton ne part que vers api.twilio.com, jamais vers la redirection."""
        if not media_autorise(adresse):
            log.warning("Adresse de média Twilio refusée (hôte inattendu)")
            return None
        octets = self._requete(adresse)
        return octets if octets is not None and len(octets) <= MEDIA_MAX else None

    def message(self, f: dict[str, str]) -> dict | None:
        """Formulaire du webhook → message au format de Meta (ou None : accusé, numéro illisible…)."""
        mid, numero = f.get("MessageSid", ""), numero_depuis(f.get("From", ""))
        if not mid or not numero:
            return None
        base = {"id": mid, "from": numero}
        attendus = self._choix.pop(_cle(numero), None)  # un choix numéroté ne vaut que pour le message qui suit
        if f.get("Latitude") and f.get("Longitude"):
            return {**base, "type": "location", "location": {"latitude": f["Latitude"], "longitude": f["Longitude"]}}
        if f.get("NumMedia", "0") not in ("", "0"):
            if f.get("MediaContentType0", "").startswith("audio/"):
                return {**base, "type": "audio", "audio": {"id": f.get("MediaUrl0", "")}}
            return {**base, "type": "image"}  # image, vidéo, document : « je comprends le texte et la voix »
        if f.get("ButtonPayload"):
            return {**base, "type": "interactive", "interactive": {"button_reply": {"id": f["ButtonPayload"][:40]}}}
        texte = f.get("Body", "")
        if attendus and time.monotonic() - attendus[0] < CHOIX_DUREE_S:
            n = texte.strip().strip("*.").casefold()
            for rang, (ident, titre) in enumerate(attendus[1], 1):
                if n == str(rang) or n == titre.casefold():
                    return {**base, "type": "interactive", "interactive": {"button_reply": {"id": ident}}}
        return {**base, "type": "text", "text": {"body": texte}}
