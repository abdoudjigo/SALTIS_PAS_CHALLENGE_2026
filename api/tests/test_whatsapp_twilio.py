"""Bot WhatsApp par Twilio : signature, traduction des messages dans les deux sens, notes vocales (API Twilio simulée)."""

import base64
import hashlib
import hmac
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from api.whatsapp import audio
from api.whatsapp.twilio import (
    ClientTwilio,
    _couper,
    media_autorise,
    numero_depuis,
    signature_valide,
)

from .test_previsions import client_ml  # noqa: F401 (fixture : marts + prévisions synthétiques)

URL = "/api/v1/whatsapp/twilio"
URL_PUBLIQUE = "https://assaman.example/api/v1/whatsapp/twilio"
JETON = "jeton-twilio"
DE = "whatsapp:+221770000001"
_compteur = iter(range(10_000))


class FauxTwilio(ClientTwilio):
    def __init__(self, *a):
        super().__init__(*a)
        self.envois: list[dict] = []

    def _poster(self, numero, corps="", media=""):
        self.envois.append({"to": numero, "corps": corps, "media": media})
        return True

    def _requete(self, url, data=None):
        return b"OggS-faux"


@pytest.fixture
def bot(client_ml, monkeypatch, tmp_path):  # noqa: F811
    from api.whatsapp.bot import Bot, url_medias_twilio

    p = client_ml.app.state.parametres
    monkeypatch.setattr(p, "twilio_account_sid", "AC123")
    monkeypatch.setattr(p, "twilio_auth_token", SecretStr(JETON))
    monkeypatch.setattr(p, "twilio_whatsapp_from", "whatsapp:+14155238886")
    monkeypatch.setattr(p, "twilio_webhook_url", URL_PUBLIQUE)
    monkeypatch.setattr(p, "whatsapp_journal_dossier", str(tmp_path))
    faux = FauxTwilio(p.twilio_api_url, "AC123", JETON, p.twilio_whatsapp_from, url_medias_twilio(p))
    client_ml.app.state.whatsapp_bot = Bot(client_ml.app, client=faux)
    client_ml.faux = faux
    return client_ml


def _signer(params: dict, url: str = URL_PUBLIQUE) -> str:
    donnees = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(JETON.encode(), donnees.encode(), hashlib.sha1).digest()).decode()


def _poster(c, signer=True, **champs) -> list[dict]:
    params = {"MessageSid": f"SM{next(_compteur)}", "From": DE, "To": "whatsapp:+14155238886", "NumMedia": "0", **champs}
    avant = len(c.faux.envois)
    r = c.post(URL, content=urlencode(params), headers={"Content-Type": "application/x-www-form-urlencoded",
                                                        "X-Twilio-Signature": _signer(params) if signer else "faux"})
    assert r.status_code == (200 if signer else 401)
    if signer:
        assert r.headers["content-type"].startswith("text/xml") and "<Response>" in r.text
    return c.faux.envois[avant:]


def _texte(envois):
    return "\n".join(e["corps"] for e in envois)


def test_inactif_sans_configuration(client_ml):  # noqa: F811
    assert client_ml.post(URL, content="From=x").status_code == 404


def test_meta_inactif_quand_twilio_configure(bot):
    assert bot.get("/api/v1/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.challenge": "1"}).status_code == 404


def test_signature(bot):
    assert _poster(bot, signer=False, Body="bonjour") == []
    assert signature_valide(JETON, "https://a/b", {"x": "1"}, "é" * 10) is False


def test_question_directe(bot):
    envois = _poster(bot, Body="Comment sera la pluie à Kolda en 2024 ?")
    assert envois and all(e["to"] == "221770000001" for e in envois)
    texte = _texte(envois)
    assert "IA externe" in texte and "700 mm" in texte and "Source" not in texte and "tapez 0" not in texte


def test_boutons_numerotes_puis_choix_par_chiffre(bot):
    envois = _poster(bot, Body="start")
    assert "*1.* Wolof" in envois[-1]["corps"] and "*2.* Français" in envois[-1]["corps"]
    envois = _poster(bot, Body="2")  # « 2 » = Français, pas l'entrée 2 du menu
    assert "français" in _texte(envois) and "*9.*" in envois[-1]["corps"]  # puis le menu, numéroté
    envois = _poster(bot, Body="Kolda")
    envois = _poster(bot, Body="2")  # menu 2 : quelle culture ?
    assert "*1.*" in envois[-1]["corps"]
    envois = _poster(bot, Body="1")  # première culture de la liste
    assert "juillet" in _texte(envois)


def test_choix_par_titre(bot):
    _poster(bot, Body="start")
    assert "wolof" in _texte(_poster(bot, Body="wolof"))


def test_position_partagee(bot):
    envois = _poster(bot, Body="Quand semer l'arachide en 2024 ?")
    assert "📍" in envois[-1]["corps"]
    texte = _texte(_poster(bot, Latitude="12.9", Longitude="-14.95"))
    assert "Kolda" in texte and "11 au 20 juillet" in texte


def test_note_vocale_recue_et_reponse_vocale(bot, monkeypatch):
    from api.whatsapp import bot as module_bot

    monkeypatch.setattr(audio, "disponible", lambda: True)
    monkeypatch.setattr(audio, "vers_wav", lambda octets: b"RIFF")
    monkeypatch.setattr(audio, "vers_ogg", lambda octets: b"OggS-reponse")

    async def transcrire(app, espace, wav, suffixe):
        return "nawet bi ci kolda atum 2024"

    async def voix_wolof(app, texte):
        return base64.b64encode(b"wav").decode()

    monkeypatch.setattr(module_bot, "transcrire", transcrire)
    monkeypatch.setattr(module_bot, "voix_wolof", voix_wolof)
    bot.app.state.whatsapp_bot._session(bot.app.state.whatsapp_bot.hacher("221770000001")).voix = True
    envois = _poster(bot, NumMedia="1", MediaContentType0="audio/ogg",
                     MediaUrl0="https://api.twilio.com/2010-04-01/Accounts/AC123/Messages/MM1/Media/ME1")
    assert "kolda" in _texte(envois).lower()
    media = [e["media"] for e in envois if e["media"]]
    assert len(media) == 1 and media[0].startswith("https://assaman.example/api/v1/whatsapp/media/")
    chemin = media[0].removeprefix("https://assaman.example")
    r = bot.get(chemin)
    assert r.status_code == 200 and r.content == b"OggS-reponse" and r.headers["content-type"] == "audio/ogg"
    assert bot.get("/api/v1/whatsapp/media/" + "0" * 32 + ".ogg").status_code == 404


def test_doublon(bot):
    params = {"MessageSid": "SMdoublon", "From": DE, "NumMedia": "0", "Body": "0"}
    comptes = []
    for _ in range(2):
        bot.post(URL, content=urlencode(params), headers={"Content-Type": "application/x-www-form-urlencoded",
                                                          "X-Twilio-Signature": _signer(params)})
        comptes.append(len(bot.faux.envois))
    assert comptes[0] > 0 and comptes[1] == comptes[0]  # message renvoyé par Twilio : traité une seule fois


def test_outils():
    assert numero_depuis("whatsapp:+221770000001") == "221770000001"
    assert numero_depuis("whatsapp:+22177abc") == ""
    assert media_autorise("https://api.twilio.com/2010-04-01/Accounts/AC1/Messages/MM1/Media/ME1")
    assert not media_autorise("https://api.twilio.com.attaquant.example/x")
    assert not media_autorise("http://api.twilio.com/x")
    morceaux = _couper("a" * 1000 + "\n" + "b" * 1000 + "\n" + "c" * 4000)
    assert all(len(m) <= 1600 for m in morceaux) and "".join(morceaux).replace("\n", "") == "a" * 1000 + "b" * 1000 + "c" * 4000


def test_reponse_vocale_par_defaut_dans_la_langue(bot, monkeypatch, voix_simulee):
    monkeypatch.setattr(audio, "disponible", lambda: True)
    monkeypatch.setattr(audio, "vers_ogg", lambda octets: b"OggS-" + octets)
    question = "Comment sera la pluie à Kolda en 2024 ?"
    envois = _poster(bot, Body=question)  # question en français : réponse et voix en français
    assert envois[-1]["media"].endswith(".ogg") and voix_simulee[-1][0] == "fr" and "700 mm" in voix_simulee[-1][1]
    _poster(bot, Body="start")
    _poster(bot, Body="1")  # Wolof
    envois = _poster(bot, Body=question)
    assert envois[-1]["media"] and voix_simulee[-1][0] == "wo"
    _poster(bot, Body="9")  # menu 9 : voix coupée
    n = len(voix_simulee)
    envois = _poster(bot, Body=question)
    assert not any(e["media"] for e in envois) and len(voix_simulee) == n
