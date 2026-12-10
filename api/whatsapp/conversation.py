"""Parcours conversationnel du bot WhatsApp (profil agriculteur) : un message reçu → les messages à renvoyer.

Aucune nouvelle logique de réponse : la compréhension (voix/comprendre.py) et les réponses chiffrées (voix/repondre.py,
via routes/voix.repondre_intention) sont celles de POST /voix/texte. Ce module ajoute seulement ce que WhatsApp demande :
accueil, langue et lieu mémorisés, menu à numéros, partage de position, confirmation du lieu entendu, message
« demande prise en compte » (décision 5) et ligne « source et fiabilité » sous chaque chiffre.
"""

import math
import re
import time
from dataclasses import dataclass, field

from ..cache import cles
from ..routes.voix import repondre_intention
from ..voix.comprendre import (
    Intention,
    _contient,
    comprendre,
    normaliser,
    trouver_departement,
)
from ..voix.repondre import Lecteur
from . import textes as tx
from .journal import Journal
from .meta import Boutons, DemandePosition, Liste, Sortie, Texte
from .textes import FR, WO, t

DUREE_SESSION_S = 24 * 3600  # fenêtre gratuite de WhatsApp : au-delà, la conversation est oubliée
BESOIN_DU_LIEU = ("semis", "culture", "besoins")
# Cadre du Sénégal (avec une marge) : une position hors de ce cadre n'est rattachée à aucun département
SENEGAL = (12.0, 16.9, -17.7, -11.2)
DISTANCE_MAX_KM = 80  # position plus loin que ça du centre de tout département : refusée

COMMANDES_MENU = {"0", "menu", "menu principal", "retour", "accueil"}
COMMANDES_START = {"start", "demarrer", "commencer", "debut", "tambali", "tambalee"}
# « supprime mes données » et variantes (wolof À FAIRE RELIRE)
EFFACEMENT = re.compile(r"\b(supprim\w*|eff?ac\w*|far|dindi\w*)\b.*\b(donnees|donnee|infos?|informations?|xibaar|numero)\b")
# Cas sensibles (décision 5) : aucun conseil inventé, message fixe et question journalisée. Wolof À FAIRE RELIRE.
SENSIBLES = ("inondation", "inonde", "inondee", "inondes", "inondees", "noye", "perdu ma recolte", "perdu toute", "tout perdu",
             "perte de recolte", "recolte detruite", "recoltes detruites", "sinistre", "sinistres", "incendie", "brule",
             "conflit", "litige", "vol d engrais", "vole", "arnaque", "escroc", "mort", "deces", "suicide", "dette",
             "parler a quelqu un", "parler a un humain", "parler a une personne", "un humain", "un conseiller", "un agent",
             "appelez moi", "rappelez moi", "appeler quelqu un", "urgence", "au secours",
             "ndox mi yobbu", "ndox yobbu", "mbend", "sama tool yaqu", "nakk naa lepp", "waxal ak nit", "woo ma", "wooal ma")
# Mots qui disent la langue d'un message (sans les mots communs aux deux langues)
_WO = ("ci laa nga ngay bi gi yi ak lan naka kan dina am nawet taw ji dugub gerte mboq ndawal soxla ngoob atum "
                    "waaw jerejef nanga def mu dafa ndax fan ban naata leegi yow bey tool salaam aleekum maalekum wara lay "
                    "mel dama dinaa nu nekk sama")
MOTS_WO = frozenset(_WO.split())
_FR = ("le la les de des du quand comment quel quelle quels pour est je mon semer pluie saison engrais bonjour "
                    "merci combien il y au en et sera va pleuvoir recolte culture hectare hectares ou quoi faut dois puis "
                    "bonsoir cette annee mes une un")
MOTS_FR = frozenset(_FR.split())


@dataclass
class Session:
    """Mémoire courte d'une conversation, rangée sous le numéro haché : ni numéro, ni nom, ni position."""
    langue: str | None = None
    langue_choisie: bool = False
    code_departement: str | None = None
    attente: str | None = None  # langue, lieu, confirmer_lieu, semis_culture, besoins
    en_suspens: Intention | None = None  # question qui attend un lieu
    lieu_propose: str | None = None
    non_compris: int = 0
    avis_donne: bool = False
    voix: bool | None = None  # None : réponse vocale par défaut (public peu lettré) ; menu 9 la coupe ou la remet
    vu: float = field(default_factory=time.monotonic)


def voix_active(s: Session) -> bool:
    return True if s.voix is None else s.voix


@dataclass
class Entrant:
    type: str  # texte, choix (bouton ou liste), position
    texte: str = ""
    choix: str = ""
    latitude: float | None = None
    longitude: float | None = None
    transcrit: bool = False  # texte issu d'une note vocale


@dataclass
class Resultat:
    sorties: list[Sortie]
    fonctionnalite: str | None = None
    compris: bool = True
    texte_wo: str | None = None  # à dire en note vocale (wolof)
    texte_fr: str | None = None  # à dire en note vocale (français)
    effacer: bool = False


def detecter_langue(n: str) -> str | None:
    mots = n.split()
    wo, fr = sum(m in MOTS_WO for m in mots), sum(m in MOTS_FR for m in mots)
    return WO if wo > fr else FR if fr > wo else None


def _distance_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def ligne_source(r: dict, langue: str | None) -> str | None:
    """« Chaque chiffre dit d'où il vient et sa fiabilité en une ligne. » Niveaux de fiabilité : [À CONFIRMER] avec
    l'évaluation des modèles (GET /previsions/fiabilite). Wolof À FAIRE RELIRE."""
    f, nature = r["fonctionnalite"], r.get("nature") or ""
    if f in ("bulletin", "libre") and r.get("sources"):
        titre = r["sources"][0]["titre"]
        if r.get("redige_par_ia"):
            return t(langue, f"📎 Source : {titre}. ✍️ Résumé rédigé par un service d'IA à partir de ce bulletin.",
                     f"📎 Fi mu jóge : {titre}. ✍️ Benn IA moo bind tontu bi ci bulletin boobu.")
        return t(langue, f"📎 Source : {titre}, texte cité tel quel.", f"📎 Fi mu jóge : {titre}.")
    if f == "saison":
        if nature == "prévision océan":
            return t(langue, "📎 Source : prévision par les océans (pluies CHIRPS 1981-2025). Fiabilité : une tendance, pas une certitude.",
                     "📎 Fi mu jóge : xibaar yu géej gi ak taw yu 1981 ba 2025. Lu ñuy xaar la, du lu wóor.")
        if nature == "prévision de tendance":
            return t(langue, "📎 Source : moyenne des 15 dernières saisons (CHIRPS). Fiabilité : simple repère, pas une prévision de l'année.",
                     "📎 Fi mu jóge : diggu 15 nawet yu mujj yi. Misaal rekk la, du xibaar bu atum bii.")
        return t(langue, "📎 Source : pluies observées CHIRPS, comparées à la prévision de cette année passée.",
                 "📎 Fi mu jóge : taw yi ñu natt (CHIRPS) ci at mu weesu.")
    if f == "semis":
        return t(langue, "📎 Source : pluies CHIRPS 1981-2025 et saison prévue. Fiabilité : conseil indicatif, à adapter aux premières pluies.",
                 "📎 Fi mu jóge : taw yi 1981 ba 2025 ak nawet bi ñu xaar. Xool itam taw yu njëkk yi.")
    if f == "culture":
        return t(langue, "📎 Source : rendements DAPSA (EAA 2017-2022) et saison prévue. Fiabilité : ordre de grandeur.",
                 "📎 Fi mu jóge : ngóob yu DAPSA (2017 ba 2022) ak nawet bi ñu xaar. Lu jege la.")
    if f == "besoins":
        return t(langue, "⚠️ Doses indicatives, pas encore validées par l'ISRA ni l'ANCAR. Source : doses de référence de la zone.",
                 "⚠️ Dose yii, misaal lañu : ISRA ak ANCAR seetaguñu leen ba leegi.")
    if f == "alerte":
        return t(langue, f"📎 Source : modèle d'alerte récolte (DAPSA, CHIRPS) — {nature}.",
                 "📎 Fi mu jóge : xibaar yu ngóob mi (DAPSA, CHIRPS).")
    return None


class Conversation:
    def __init__(self, app, journal: Journal):
        self.app, self.journal = app, journal

    # ---- Sorties types --------------------------------------------------------------------------------------
    @staticmethod
    def menu(langue: str | None) -> Liste:
        lg = langue or WO
        return Liste(tx.MENU_CORPS[lg], tx.MENU_BOUTON[lg], tx.MENU[lg])

    @staticmethod
    def accueil() -> list[Sortie]:
        return [Boutons(tx.ACCUEIL, tx.BOUTONS_LANGUE)]

    def _avis(self, s: Session) -> list[Sortie]:
        if s.avis_donne:
            return []
        s.avis_donne = True
        return [Texte(tx.AVIS[s.langue or WO])]

    def _prise_en_compte(self, s: Session, texte: str, raison: str, rappel: bool = False) -> Resultat:
        self.journal.question(texte, raison, s.langue)
        corps = tx.PRISE_EN_COMPTE[s.langue or WO]
        if rappel:
            corps += "\n\n" + tx.COUVERTURE[s.langue or WO]
        return Resultat([Texte(corps + "\n\n" + tx.PIED[s.langue or WO])], raison, compris=False)

    # ---- Entrée --------------------------------------------------------------------------------------------
    async def traiter(self, cle: str, s: Session, e: Entrant) -> Resultat:
        r = await self._traiter(cle, s, e)
        if r.sorties and not s.avis_donne and not r.effacer:
            # Information au premier message (données, service d'IA externe), avant la réponse
            r.sorties = self._avis(s) + r.sorties
        return r

    async def _traiter(self, cle: str, s: Session, e: Entrant) -> Resultat:
        _, index = await self.app.state.cache.etat_actif()
        n = normaliser(e.texte) if e.type == "texte" else ""
        if n and not s.langue_choisie:
            s.langue = detecter_langue(n) or s.langue
        lg = s.langue

        # Commandes : effacement, menu, démarrage, langue
        if n and EFFACEMENT.search(n):
            return Resultat([Texte(tx.EFFACE[lg or WO])], "effacement", effacer=True)
        if n in COMMANDES_MENU or e.choix == "menu":
            s.attente, s.en_suspens = None, None
            return Resultat([self.menu(lg)], "menu")
        if n in COMMANDES_START:
            s.attente = "langue"
            return Resultat(self.accueil(), "accueil")
        langue = self._langue_demandee(s, e, n)
        if langue:
            s.langue, s.langue_choisie, s.attente = langue, True, None
            return Resultat([Texte(tx.LANGUE_CHOISIE[langue]), self.menu(langue)], "langue")
        if e.choix.startswith("m") or (n.isdigit() and len(n) == 1 and s.attente not in ("lieu", "besoins")):
            return await self._menu(cle, s, index, e.choix or f"m{n}")
        if e.choix.startswith("c:"):
            return await self._repondre(cle, s, index, Intention("semis", s.code_departement, e.choix[2:], None, None, texte="semis"))
        if e.type == "position":
            return await self._position(cle, s, index, e)
        if e.choix.startswith("lieu:") and s.attente == "confirmer_lieu":
            return await self._confirmation(cle, s, index, e.choix == "lieu:oui")
        if s.attente == "confirmer_lieu" and n in ("oui", "waaw", "wawaw", "non", "deedeet", "deet"):
            return await self._confirmation(cle, s, index, n in ("oui", "waaw", "wawaw"))
        if not n:
            return Resultat([Texte(tx.TYPE_NON_GERE[lg or WO])], None, compris=False)

        if any(_contient(n, m) for m in SENSIBLES):
            return self._prise_en_compte(s, e.texte, "cas_sensible")

        # Réponse à « Pour quel département ? »
        if s.attente == "lieu":
            code = trouver_departement(n, index.departements)
            i = comprendre(e.texte, index.departements)
            if code and (i.fonctionnalite in ("saison", "libre", "aide") or i.code_departement == code) and len(n.split()) <= 4:
                s.code_departement, s.attente = code, None
                if s.en_suspens:
                    suspens, s.en_suspens = s.en_suspens, None
                    suspens.code_departement = code
                    return await self._repondre(cle, s, index, suspens)
                return Resultat([Texte(tx.lieu_enregistre(lg, index.departements[code]) + "\n\n" + tx.PIED[lg or WO])], "lieu")
            if not code and i.fonctionnalite in ("libre", "aide", "saison"):
                return Resultat([DemandePosition(tx.LIEU_INCONNU[lg or WO])], "lieu", compris=False)

        i = comprendre(e.texte, index.departements)
        attente, s.attente = s.attente, None
        if attente == "besoins" and i.fonctionnalite not in ("hors_champ", "aide"):
            i.fonctionnalite = "besoins"
        elif attente == "semis_culture" and i.culture and i.fonctionnalite not in ("hors_champ",):
            i.fonctionnalite = "semis"

        # Accueil : « start » ou une salutation seule (décision 4)
        if i.fonctionnalite == "aide" and i.politesse == "salut" and not s.langue_choisie and not s.avis_donne:
            s.attente = "langue"
            return Resultat(self.accueil(), "accueil")
        if i.fonctionnalite == "hors_champ":
            return self._prise_en_compte(s, e.texte, "hors_champ", rappel=True)

        # Années : 1981-2035 seulement (cahier des charges V1)
        annees = [int(x) for x in re.findall(r"\b(1[89]\d\d|2\d\d\d)\b", n)]
        if any(a > 2035 for a in annees):
            return Resultat([Texte(tx.ANNEE_TROP_LOIN[lg or WO] + "\n\n" + tx.PIED[lg or WO])], i.fonctionnalite, compris=False)
        if any(a < 1981 for a in annees):
            return Resultat([Texte(tx.ANNEE_TROP_TOT[lg or WO] + "\n\n" + tx.PIED[lg or WO])], i.fonctionnalite, compris=False)

        if i.code_departement:
            nom = index.departements[i.code_departement]
            if e.transcrit and not _contient(n, normaliser(nom)):
                # Lieu mal entendu (« kaolaat ») : on le fait confirmer avant de répondre
                s.attente, s.en_suspens, s.lieu_propose = "confirmer_lieu", i, i.code_departement
                return Resultat([Boutons(tx.confirmer_lieu(lg, nom), tx.BOUTONS_OUI_NON[lg or WO])], i.fonctionnalite)
            s.code_departement = i.code_departement
        else:
            i.code_departement = s.code_departement
        return await self._repondre(cle, s, index, i)

    def _langue_demandee(self, s: Session, e: Entrant, n: str) -> str | None:
        if e.choix in ("langue:wo", "langue:fr"):
            return e.choix[-2:]
        if n in ("wolof", "olof", "wolof rekk"):
            return WO
        if n in ("francais", "french", "farañse", "faranse", "en francais"):
            return FR
        if s.attente == "langue" and n in ("1", "2"):
            return WO if n == "1" else FR
        return None

    async def _menu(self, cle: str, s: Session, index, choix: str) -> Resultat:
        lg = s.langue
        s.attente, s.en_suspens = None, None
        dep = s.code_departement
        if choix == "m1":
            return await self._repondre(cle, s, index, Intention("saison", dep, None, None, None, texte="saison"))
        if choix == "m2":
            s.attente = "semis_culture"
            lignes = [(f"c:{code}", wo if lg == WO else fr, "") for code, fr, wo in tx.CULTURES]
            return Resultat([Liste(tx.QUELLE_CULTURE[lg or WO], tx.MENU_BOUTON[lg or WO], lignes)], "semis")
        if choix == "m3":
            return await self._repondre(cle, s, index, Intention("culture", dep, None, None, None, texte="culture"))
        if choix == "m4":
            s.attente = "besoins"
            return Resultat([Texte(tx.QUEL_BESOIN[lg or WO])], "besoins")
        if choix == "m5":
            return await self._repondre(cle, s, index, Intention("alerte", dep, None, None, None, texte="alerte"))
        if choix == "m6":
            return await self._repondre(cle, s, index, Intention("bulletin", dep, None, None, None, texte="dernier bulletin"))
        if choix == "m7":
            s.attente = "lieu"
            return Resultat([DemandePosition(tx.DEMANDER_LIEU[lg or WO])], "lieu")
        if choix == "m8":
            s.attente = "langue"
            return Resultat([Boutons("Ban làkk nga bëgg ? / Quelle langue préférez-vous ?", tx.BOUTONS_LANGUE)], "langue")
        if choix == "m9":
            s.voix = not voix_active(s)
            return Resultat([Texte((tx.VOIX_OUI if s.voix else tx.VOIX_NON)[lg or WO])], "voix")
        return Resultat([self.menu(lg)], "menu")

    async def _position(self, cle: str, s: Session, index, e: Entrant) -> Resultat:
        """Position partagée → département le plus proche. La position elle-même n'est gardée nulle part."""
        lg = s.langue or WO
        lat, lon = e.latitude, e.longitude
        if lat is None or lon is None or not (SENEGAL[0] <= lat <= SENEGAL[1] and SENEGAL[2] <= lon <= SENEGAL[3]):
            return Resultat([Texte(tx.HORS_SENEGAL[lg])], "lieu", compris=False)
        version, _ = await self.app.state.cache.etat_actif()
        refs = await Lecteur(self.app.state.cache, version).donnees(cles.ref("departements"))
        proches = sorted((_distance_km(lat, lon, float(x["latitude"]), float(x["longitude"])), x["code_departement"])
                         for x in refs if x.get("latitude") is not None and x.get("longitude") is not None
                         and x["code_departement"] in index.departements)
        if not proches or proches[0][0] > DISTANCE_MAX_KM:
            return Resultat([Texte(tx.HORS_SENEGAL[lg])], "lieu", compris=False)
        code = proches[0][1]
        s.code_departement, s.attente = code, None
        if s.en_suspens:
            suspens, s.en_suspens = s.en_suspens, None
            suspens.code_departement = code
            r = await self._repondre(cle, s, index, suspens)
            r.sorties.insert(0, Texte(tx.lieu_enregistre(s.langue, index.departements[code])))
            return r
        return Resultat([Texte(tx.lieu_enregistre(s.langue, index.departements[code]) + "\n\n" + tx.PIED[lg])], "lieu")

    async def _confirmation(self, cle: str, s: Session, index, oui: bool) -> Resultat:
        suspens, code = s.en_suspens, s.lieu_propose
        s.lieu_propose = None
        if oui and suspens and code:
            s.code_departement, s.attente, s.en_suspens = code, None, None
            suspens.code_departement = code
            return await self._repondre(cle, s, index, suspens)
        if suspens:
            suspens.code_departement = None
        s.attente = "lieu"
        return Resultat([DemandePosition(tx.DEMANDER_LIEU[s.langue or WO])], "lieu")

    async def _repondre(self, cle: str, s: Session, index, i: Intention) -> Resultat:
        lg = s.langue or WO
        if i.fonctionnalite in BESOIN_DU_LIEU and not i.code_departement:
            s.attente, s.en_suspens = "lieu", i
            return Resultat([DemandePosition(tx.DEMANDER_LIEU[lg])], i.fonctionnalite)
        r = await repondre_intention(self.app, cle, i)
        if r["fonctionnalite"] == "libre" and not r["sources"]:
            # Question non comprise : une reformulation proposée, puis « demande prise en compte » (décisions 5 et 7)
            s.non_compris += 1
            if s.non_compris >= 2:
                s.non_compris = 0
                return self._prise_en_compte(s, i.texte, "non_comprise")
            return Resultat([Texte(tx.REFORMULER[lg]), self.menu(s.langue)], "libre", compris=False)
        s.non_compris = 0
        if r["fonctionnalite"] == "aide":
            return Resultat([Texte(r["texte_wo"] if lg == WO else r["texte_fr"])], "aide",
                            texte_wo=r["texte_wo"], texte_fr=r["texte_fr"])
        # Réponse courte (public peu lettré) : l'information seule, puis la note vocale. Ni ligne « Source », ni citation
        # française, ni pied de menu ; seule la mise en garde des doses d'engrais reste (pas encore validées).
        emoji = tx.EMOJIS.get(r["fonctionnalite"], "")
        corps = f"{emoji} {r['texte_wo'] if lg == WO else r['texte_fr']}".strip()
        if r["fonctionnalite"] == "besoins":
            corps += f"\n\n{ligne_source(r, lg)}"
        return Resultat([Texte(corps)], r["fonctionnalite"], texte_wo=r["texte_wo"], texte_fr=r["texte_fr"])
