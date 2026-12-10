"""API WhatsApp Cloud de Meta, en direct (décision 3) : messages sortants, médias, signature des messages reçus.

Les messages du bot sont envoyés seulement en réponse, dans la fenêtre gratuite de 24 heures (décision 2) : aucun modèle
de message (« template ») payant n'est utilisé.
"""

import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
DELAI_S = 15
MEDIA_MAX = 5 * 1024 * 1024  # une note vocale de 30 s en Opus pèse ~100 Ko


# ---- Messages sortants -----------------------------------------------------------------------------------------
@dataclass
class Texte:
    corps: str


@dataclass
class Boutons:
    """3 boutons au plus, titre de 20 caractères au plus."""
    corps: str
    boutons: list[tuple[str, str]]


@dataclass
class Liste:
    """10 lignes au plus : (identifiant, titre ≤ 24, description ≤ 72)."""
    corps: str
    bouton: str
    lignes: list[tuple[str, str, str]] = field(default_factory=list)


@dataclass
class DemandePosition:
    corps: str


@dataclass
class Audio:
    """Note vocale déjà téléversée chez Meta."""
    media_id: str


Sortie = Texte | Boutons | Liste | DemandePosition | Audio


def _couper(texte: str, n: int) -> str:
    return texte if len(texte) <= n else texte[: n - 1] + "…"


def charge_utile(numero: str, s: Sortie) -> dict:
    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": numero}
    if isinstance(s, Texte):
        return {**base, "type": "text", "text": {"body": _couper(s.corps, 4096), "preview_url": False}}
    if isinstance(s, Audio):
        return {**base, "type": "audio", "audio": {"id": s.media_id}}
    if isinstance(s, Boutons):
        interactif = {"type": "button", "body": {"text": _couper(s.corps, 1024)}, "action": {"buttons": [
            {"type": "reply", "reply": {"id": i, "title": _couper(titre, 20)}} for i, titre in s.boutons[:3]]}}
    elif isinstance(s, Liste):
        interactif = {"type": "list", "body": {"text": _couper(s.corps, 1024)}, "action": {
            "button": _couper(s.bouton, 20),
            "sections": [{"title": _couper(s.bouton, 24), "rows": [
                {"id": i, "title": _couper(titre, 24), "description": _couper(desc, 72)} for i, titre, desc in s.lignes[:10]]}]}}
    else:
        interactif = {"type": "location_request_message", "body": {"text": _couper(s.corps, 1024)},
                      "action": {"name": "send_location"}}
    return {**base, "type": "interactive", "interactive": interactif}


# ---- Signature des messages reçus ------------------------------------------------------------------------------
def signature_valide(secret: str, corps: bytes, entete: str | None) -> bool:
    """En-tête X-Hub-Signature-256 = « sha256= » + HMAC-SHA256 du corps brut avec le secret de l'application."""
    if not secret or not entete or not entete.startswith("sha256="):
        return False
    attendu = hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()
    # Comparaison en octets : un en-tête non ASCII ferait lever TypeError à compare_digest (erreur 500 au lieu de 401)
    return hmac.compare_digest(attendu.encode(), entete.removeprefix("sha256=").encode("utf-8", "replace"))


HOTES_MEDIAS = (".fbsbx.com", ".fbcdn.net", ".whatsapp.net", ".facebook.com")


def media_autorise(adresse: str) -> bool:
    """Adresse de média rendue par la Graph API : HTTPS, port par défaut, hôte de Meta uniquement."""
    try:
        u = urlsplit(adresse)
        port = u.port
    except ValueError:
        return False
    hote = (u.hostname or "").lower()
    return u.scheme == "https" and port in (None, 443) and not u.username and any(hote.endswith(h) for h in HOTES_MEDIAS)


# ---- Client --------------------------------------------------------------------------------------------------
class ClientMeta:
    """Appels bloquants (urllib) : à lancer dans un fil (asyncio.to_thread). Jamais de numéro ni de jeton dans les journaux."""

    def __init__(self, url_graph: str, jeton: str, id_numero: str):
        self.url, self.jeton, self.id_numero = url_graph.rstrip("/"), jeton, id_numero

    def _requete(self, url: str, data: bytes | None = None, type_contenu: str | None = None) -> bytes | None:
        entetes = {"Authorization": f"Bearer {self.jeton}"}
        if type_contenu:
            entetes["Content-Type"] = type_contenu
        req = urllib.request.Request(url, data=data, headers=entetes, method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=DELAI_S) as r:  # adresse fixée par la configuration (Graph API)
                return r.read(MEDIA_MAX + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read(2000).decode(errors="replace")
            log.warning("API WhatsApp : erreur %s (%s)", exc.code, detail[:300])
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            log.warning("API WhatsApp injoignable : %s", type(exc).__name__)
        return None

    def envoyer(self, charge: dict) -> bool:
        return self._requete(f"{self.url}/{self.id_numero}/messages", json.dumps(charge).encode(), "application/json") is not None

    def marquer_lu(self, message_id: str) -> None:
        self.envoyer({"messaging_product": "whatsapp", "status": "read", "message_id": message_id})

    def telecharger(self, media_id: str) -> bytes | None:
        """Note vocale reçue : l'adresse du média (valable 5 minutes) puis son contenu, avec le même jeton."""
        if not media_id.isdigit():  # identifiant Meta : des chiffres seulement (pas de « ../ » ni de « ? » dans l'adresse)
            return None
        info = self._requete(f"{self.url}/{media_id}")
        try:
            adresse = json.loads(info or b"{}")["url"]
        except (ValueError, KeyError, TypeError):
            return None
        # Le jeton d'accès accompagne le téléchargement : il ne part que vers les serveurs de médias de Meta
        if not isinstance(adresse, str) or not media_autorise(adresse):
            log.warning("Adresse de média WhatsApp refusée (hôte inattendu)")
            return None
        octets = self._requete(adresse)
        return octets if octets is not None and len(octets) <= MEDIA_MAX else None

    def televerser(self, octets: bytes, type_mime: str = "audio/ogg") -> str | None:
        """Téléverse une note vocale (OGG/Opus) ; rend l'identifiant du média à envoyer."""
        limite = uuid.uuid4().hex
        morceaux = []
        for nom, valeur in (("messaging_product", "whatsapp"), ("type", type_mime)):
            morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
        morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="reponse.ogg"\r\n'
                        f"Content-Type: {type_mime}\r\n\r\n".encode() + octets + b"\r\n")
        morceaux.append(f"--{limite}--\r\n".encode())
        rendu = self._requete(f"{self.url}/{self.id_numero}/media", b"".join(morceaux), f"multipart/form-data; boundary={limite}")
        try:
            return json.loads(rendu or b"{}")["id"]
        except (ValueError, KeyError):
            return None
