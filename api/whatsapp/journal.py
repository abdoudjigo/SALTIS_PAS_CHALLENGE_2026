"""Journal du bot WhatsApp, relu chaque semaine par l'équipe pour enrichir le bot (décision 5).

Deux fichiers JSON Lines dans WHATSAPP_JOURNAL_DOSSIER :
- questions.jsonl     : questions restées sans réponse (hors périmètre, cas sensibles, non comprises). AUCUN numéro,
                        aucun identifiant : seulement la date, la langue, la raison et le texte, nom et numéros retirés.
- statistiques.jsonl  : une ligne par message traité, avec le numéro HACHÉ (HMAC salé, tronqué) pour compter les
                        agriculteurs actifs et les retours, sans pouvoir retrouver le numéro.
Les lignes plus anciennes que la durée de conservation sont supprimées (une fois par jour au plus) ;
« supprime mes données » retire les statistiques d'un numéro.
"""

import json
import logging
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..voix.redaction import anonymiser

log = logging.getLogger(__name__)
QUESTIONS, STATISTIQUES = "questions.jsonl", "statistiques.jsonl"


class Journal:
    def __init__(self, dossier: str | Path, conservation_jours: int = 90):
        self.dossier, self.conservation = Path(dossier), timedelta(days=conservation_jours)
        self._verrou = threading.Lock()
        self._purge: datetime | None = None

    def _ajouter(self, fichier: str, ligne: dict) -> None:
        try:
            with self._verrou:
                self.dossier.mkdir(parents=True, exist_ok=True)
                with (self.dossier / fichier).open("a", encoding="utf-8") as f:
                    f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            self._purger_si_besoin()
        except OSError as exc:  # le journal ne doit jamais empêcher de répondre
            log.warning("Journal WhatsApp impossible à écrire : %s", type(exc).__name__)

    @staticmethod
    def _maintenant() -> datetime:
        return datetime.now(UTC)

    def question(self, texte: str, raison: str, langue: str | None) -> None:
        self._ajouter(QUESTIONS, {"date": self._maintenant().isoformat(timespec="seconds"), "raison": raison,
                                  "langue": langue, "question": anonymiser(texte)[:500]})

    def statistique(self, cle: str, entree: str, fonctionnalite: str | None, compris: bool, langue: str | None) -> None:
        self._ajouter(STATISTIQUES, {"date": self._maintenant().date().isoformat(), "id": cle[:16], "entree": entree,
                                     "fonctionnalite": fonctionnalite, "compris": compris, "langue": langue})

    def _reecrire(self, fichier: str, garder) -> None:
        chemin = self.dossier / fichier
        if not chemin.exists():
            return
        with self._verrou:
            lignes = chemin.read_text(encoding="utf-8").splitlines()
            gardees = []
            for x in lignes:
                try:
                    if garder(json.loads(x)):
                        gardees.append(x)
                except ValueError:
                    continue
            temporaire = chemin.with_suffix(".tmp")
            temporaire.write_text("".join(x + "\n" for x in gardees), encoding="utf-8")
            temporaire.replace(chemin)

    def effacer(self, cle: str) -> None:
        """Droit à l'effacement : les statistiques liées au numéro haché disparaissent."""
        try:
            self._reecrire(STATISTIQUES, lambda d: d.get("id") != cle[:16])
        except OSError as exc:
            log.warning("Effacement WhatsApp impossible : %s", type(exc).__name__)

    def _purger_si_besoin(self) -> None:
        maintenant = self._maintenant()
        if self._purge and maintenant - self._purge < timedelta(days=1):
            return
        self._purge = maintenant
        limite = (maintenant - self.conservation).date().isoformat()
        for fichier in (QUESTIONS, STATISTIQUES):
            self._reecrire(fichier, lambda d: str(d.get("date", ""))[:10] >= limite)
