import asyncio

import pytest
from fastapi.testclient import TestClient

from api.cache import ServiceCache, StockageMemoire
from api.config import Parametres
from api.main import creer_app

from .donnees_test import marts_synthetiques

JETON = "jeton-de-test"


def parametres_test(**autres) -> Parametres:
    valeurs = dict(api_admin_token=JETON, prechargement_au_demarrage=False, redis_url="redis://127.0.0.1:1/0", cache_ttl_version_s=0,
                   voix_questions=True)  # les routes de questions (ouvertes par défaut, voir test_securite)
    valeurs.update(autres)
    return Parametres(_env_file=None, **valeurs)


def service_test(p: Parametres | None = None, lecteur=marts_synthetiques, stockage=None) -> ServiceCache:
    p = p or parametres_test()
    return ServiceCache(p, lecteur, stockage or StockageMemoire(p.cache_versions_conservees))


@pytest.fixture
def service() -> ServiceCache:
    s = service_test()
    asyncio.run(s.precharger("test"))
    return s


@pytest.fixture
def client(service):
    with TestClient(creer_app(service.p, service)) as c:
        yield c


@pytest.fixture
def client_vide():
    s = service_test()
    with TestClient(creer_app(s.p, s)) as c:
        yield c


@pytest.fixture(autouse=True)
def voix_simulee(monkeypatch):
    """Bot WhatsApp : la réponse vocale (par défaut) ne lance jamais la vraie synthèse pendant les tests."""
    import base64

    from api.whatsapp import bot as module_bot

    dites: list[tuple[str, str]] = []

    async def voix_wolof(app, texte):
        dites.append(("wo", texte))
        return base64.b64encode(b"wav-wo").decode()

    async def voix_francais(app, texte):
        dites.append(("fr", texte))
        return b"wav-fr"

    monkeypatch.setattr(module_bot, "voix_wolof", voix_wolof)
    monkeypatch.setattr(module_bot, "voix_francais", voix_francais)
    return dites
