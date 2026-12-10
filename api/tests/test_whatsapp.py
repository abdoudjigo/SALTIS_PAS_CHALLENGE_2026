"""Bot WhatsApp : webhook signé, parcours conversationnel, données personnelles (client Meta simulé)."""

import hashlib
import hmac
import json

import pytest
from pydantic import SecretStr

from api.voix.redaction import anonymiser
from api.whatsapp import audio
from api.whatsapp.conversation import detecter_langue

from .test_previsions import client_ml  # noqa: F401 (fixture : marts + prévisions synthétiques)

URL = "/api/v1/whatsapp/webhook"
SECRET = "secret-app"
NUMERO = "221770000001"


class FauxMeta:
    def __init__(self):
        self.envois: list[dict] = []
        self.lus: list[str] = []

    def envoyer(self, charge):
        self.envois.append(charge)
        return True

    def marquer_lu(self, mid):
        self.lus.append(mid)

    def telecharger(self, media_id):
        return b"OggS-faux"

    def televerser(self, octets, type_mime="audio/ogg"):
        return "media-1"


@pytest.fixture
def bot(client_ml, monkeypatch, tmp_path):  # noqa: F811
    from api.whatsapp.bot import Bot

    p = client_ml.app.state.parametres
    for nom, valeur in (("whatsapp_verify_token", "jeton-verif"), ("whatsapp_app_secret", SECRET),
                        ("whatsapp_access_token", "jeton-acces")):
        monkeypatch.setattr(p, nom, SecretStr(valeur))
    monkeypatch.setattr(p, "whatsapp_phone_number_id", "123")
    monkeypatch.setattr(p, "whatsapp_journal_dossier", str(tmp_path))
    faux = FauxMeta()
    client_ml.app.state.whatsapp_bot = Bot(client_ml.app, client=faux)
    client_ml.faux, client_ml.journal = faux, tmp_path
    return client_ml


_compteur = iter(range(10_000))


def _poster(c, message: dict, signer: bool = True, numero: str = NUMERO):
    message = {"id": f"wamid.{next(_compteur)}", "from": numero, **message}
    corps = json.dumps({"object": "whatsapp_business_account", "entry": [{"changes": [
        {"field": "messages", "value": {"messaging_product": "whatsapp", "messages": [message]}}]}]}).encode()
    signature = "sha256=" + hmac.new(SECRET.encode(), corps, hashlib.sha256).hexdigest() if signer else "sha256=faux"
    return c.post(URL, content=corps, headers={"Content-Type": "application/json", "X-Hub-Signature-256": signature})


def _ecrire(c, texte: str, **kw) -> list[dict]:
    avant = len(c.faux.envois)
    assert _poster(c, {"type": "text", "text": {"body": texte}}, **kw).status_code == 200
    return c.faux.envois[avant:]


def _textes(envois: list[dict]) -> str:
    morceaux = []
    for e in envois:
        if e["type"] == "text":
            morceaux.append(e["text"]["body"])
        elif e["type"] == "interactive":
            morceaux.append(e["interactive"]["body"]["text"])
    return "\n".join(morceaux)


def test_inactif_sans_configuration(client_ml):  # noqa: F811
    assert client_ml.get(URL, params={"hub.mode": "subscribe"}).status_code == 404
    assert client_ml.post(URL, json={}).status_code == 404


def test_verification_et_signature(bot):
    ok = bot.get(URL, params={"hub.mode": "subscribe", "hub.verify_token": "jeton-verif", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    assert bot.get(URL, params={"hub.mode": "subscribe", "hub.verify_token": "faux", "hub.challenge": "42"}).status_code == 403
    r = _poster(bot, {"type": "text", "text": {"body": "bonjour"}}, signer=False)
    assert r.status_code == 401 and bot.faux.envois == []


def test_question_directe_reponse_immediate_avec_avis_et_source(bot):
    envois = _ecrire(bot, "Comment sera la pluie à Kolda en 2024 ?")
    assert all(e["to"] == NUMERO for e in envois)
    texte = _textes(envois)
    assert "IA externe" in envois[0]["text"]["body"]  # information au premier message
    assert "700 mm" in texte and "🌧️" in texte and "Source" not in texte and "tapez 0" not in texte  # réponse courte
    assert "IA externe" not in _textes(_ecrire(bot, "Et en 2023 ?"))  # avis donné une fois


def test_start_langue_puis_wolof(bot):
    envois = _ecrire(bot, "start")
    assert envois[-1]["interactive"]["type"] == "button"
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "interactive", "interactive": {"type": "button_reply", "button_reply": {"id": "langue:wo", "title": "Wolof"}}})
    envois = bot.faux.envois[avant:]
    assert "wolof" in _textes(envois) and envois[-1]["interactive"]["type"] == "list"
    assert len(envois[-1]["interactive"]["action"]["sections"][0]["rows"]) == 9
    texte = _textes(_ecrire(bot, "Comment sera la pluie à Kolda en 2024 ?"))
    assert "juróom-ñaari téeméer" in texte  # langue choisie : wolof, même pour une question en français


def test_lieu_demande_puis_memorise(bot):
    envois = _ecrire(bot, "Quand semer l'arachide en 2024 ?")
    assert envois[-1]["interactive"]["type"] == "location_request_message"
    texte = _textes(_ecrire(bot, "Kolda"))
    assert "11 au 20 juillet" in texte
    assert "11 au 20 juillet" in _textes(_ecrire(bot, "Quand semer l'arachide en 2024 ?"))  # lieu mémorisé


def test_position_partagee(bot):
    _ecrire(bot, "Quand semer l'arachide en 2024 ?")
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "location", "location": {"latitude": 12.9, "longitude": -14.95}})
    texte = _textes(bot.faux.envois[avant:])
    assert "Kolda" in texte and "11 au 20 juillet" in texte
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "location", "location": {"latitude": 48.85, "longitude": 2.35}})
    assert "hors du Sénégal" in _textes(bot.faux.envois[avant:])


def test_menu_a_numeros(bot):
    assert _ecrire(bot, "0")[-1]["interactive"]["type"] == "list"
    _ecrire(bot, "Kolda")
    envois = _ecrire(bot, "2")
    lignes = envois[-1]["interactive"]["action"]["sections"][0]["rows"]
    assert lignes[0]["id"] == "c:ARACHIDE"
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "interactive", "interactive": {"type": "list_reply", "list_reply": {"id": "c:ARACHIDE"}}})
    texte = _textes(bot.faux.envois[avant:])  # aucune langue dite : wolof d'abord
    assert texte.startswith("🌱 Ci Kolda, gerte gi") and "juillet" in texte


def test_hors_champ_et_cas_sensible_journalises_sans_numero(bot):
    texte = _textes(_ecrire(bot, "Combien coûte un mouton au marché ? Mon numéro est le 77 123 45 67"))
    assert "prise en compte" in texte
    texte = _textes(_ecrire(bot, "Mon champ est inondé, j'ai tout perdu"))
    assert "prise en compte" in texte
    questions = (bot.journal / "questions.jsonl").read_text()
    assert NUMERO not in questions and "77 123 45 67" not in questions and "[numéro]" in questions
    raisons = [json.loads(x)["raison"] for x in questions.splitlines()]
    assert raisons == ["hors_champ", "cas_sensible"]
    stats = (bot.journal / "statistiques.jsonl").read_text()
    assert NUMERO not in stats and len(stats.splitlines()) == 2


def test_non_comprise_reformulation_puis_prise_en_compte(bot):
    assert "reformuler" in _textes(_ecrire(bot, "Qui a gagné la coupe du monde de football ?"))
    assert "prise en compte" in _textes(_ecrire(bot, "Qui a gagné la coupe du monde de football ?"))


def test_annee_hors_plage(bot):
    assert "2035" in _textes(_ecrire(bot, "Comment sera la pluie à Kolda en 2040 ?"))


def test_effacement(bot):
    _ecrire(bot, "Comment sera la pluie à Kolda en 2024 ?")
    _ecrire(bot, "Bonjour", numero="221770000002")
    assert "effacées" in _textes(_ecrire(bot, "Supprime mes données"))
    lignes = (bot.journal / "statistiques.jsonl").read_text().splitlines()
    assert len(lignes) == 1  # seule reste la ligne de l'autre numéro


def test_doublon_et_limite_de_debit(bot, monkeypatch):
    message = {"id": "wamid.doublon", "type": "text", "text": {"body": "0"}}
    _poster(bot, message)
    n = len(bot.faux.envois)
    corps = json.dumps({"entry": [{"changes": [{"field": "messages", "value": {"messages": [{**message, "from": NUMERO}]}}]}]}).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), corps, hashlib.sha256).hexdigest()
    bot.post(URL, content=corps, headers={"X-Hub-Signature-256": sig})
    assert len(bot.faux.envois) == n  # message renvoyé par Meta : traité une seule fois
    from api.securite import LimiteDebit

    bot.app.state.limites["whatsapp"] = LimiteDebit(1)
    _ecrire(bot, "0")
    assert _ecrire(bot, "0") == []


def test_note_vocale_et_lieu_a_confirmer(bot, monkeypatch):
    from api.whatsapp import bot as module_bot

    monkeypatch.setattr(audio, "disponible", lambda: True)
    monkeypatch.setattr(audio, "vers_wav", lambda octets: b"RIFF")

    async def transcrire(app, espace, wav, suffixe):
        return "nawet bi ci koldaa atum 2024"  # « Kolda » mal entendu

    monkeypatch.setattr(module_bot, "transcrire", transcrire)
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "audio", "audio": {"id": "media-9", "voice": True}})
    envois = bot.faux.envois[avant:]
    assert envois[-1]["interactive"]["type"] == "button" and "Kolda" in envois[-1]["interactive"]["body"]["text"]
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "interactive", "interactive": {"type": "button_reply", "button_reply": {"id": "lieu:oui"}}})
    assert "taw" in _textes(bot.faux.envois[avant:]).lower()


def test_type_non_gere(bot):
    avant = len(bot.faux.envois)
    _poster(bot, {"type": "image", "image": {"id": "x"}})
    assert "notes vocales" in _textes(bot.faux.envois[avant:]) or "kàddu" in _textes(bot.faux.envois[avant:])


def test_anonymiser_et_langue():
    assert anonymiser("Je m'appelle Moussa Ndiaye, mon numéro +221 77 123 45 67") == "Je m'appelle [nom], mon numéro [numéro]"
    assert anonymiser("Quand semer le mil en 2026 sur 3 ha ?") == "Quand semer le mil en 2026 sur 3 ha ?"
    assert detecter_langue("kan laa wara ji gerte ci kaolack") == "wo"
    assert detecter_langue("quand semer l arachide a kaolack") == "fr"


@pytest.mark.skipif(not audio.disponible(), reason="ffmpeg absent")
def test_conversion_audio_reelle():
    from .test_voix import _wav

    ogg = audio.vers_ogg(_wav(1.0))
    assert ogg.startswith(b"OggS")
    wav = audio.vers_wav(ogg)
    assert wav.startswith(b"RIFF")


def test_signature_entete_non_ascii_refusee():
    from api.whatsapp.meta import signature_valide

    assert signature_valide(SECRET, b"{}", "sha256=é" * 3) is False  # pas de TypeError (erreur 500)


def test_media_hors_meta_refuse():
    from api.whatsapp.meta import ClientMeta, media_autorise

    assert media_autorise("https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1")
    assert not media_autorise("https://attaquant.example/x")
    assert not media_autorise("https://fbsbx.com.attaquant.example/x")
    assert not media_autorise("http://lookaside.fbsbx.com/x")
    assert not media_autorise("https://user@lookaside.fbsbx.com/x")
    assert not media_autorise("https://lookaside.fbsbx.com:8443/x")

    appels: list[str] = []

    class Client(ClientMeta):
        def _requete(self, url, data=None, type_contenu=None):
            appels.append(url)
            return json.dumps({"url": "https://attaquant.example/vol"}).encode()

    c = Client("https://graph.facebook.com/v21.0", "jeton", "1")
    assert c.telecharger("../me?x=1") is None and appels == []  # identifiant invalide : aucun appel
    assert c.telecharger("123") is None and appels == ["https://graph.facebook.com/v21.0/123"]  # jeton jamais envoyé ailleurs
