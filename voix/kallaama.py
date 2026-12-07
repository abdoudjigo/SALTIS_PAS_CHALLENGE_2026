"""Corpus wolof Kallaama : transcriptions d'émissions de radio agricoles, rendues anonymes.

Pourquoi : c'est le wolof que parlent vraiment les agriculteurs (appels à la radio, ANACIM, pluie, semis, engrais),
avec les mots français qu'ils y glissent. Il sert à deux choses :
  - les mots-clés de l'assistant (api/voix/comprendre.py) et les phrases wolof des réponses (mots familiers) ;
  - plus tard, un modèle de langue pour le micro wolof (api/voix/asr_local.py).

Entrée : data/text/kallaama/stm/**/*.stm (hors Git), copiés du Drive « Datasets/asr/kallaama_wol »
(jeu Kallaama de Jokalante, Orange et EPT ; 189 fichiers, 153 émissions, ~51 h). Pour une émission en double,
la copie de « checked_transcriptions » (relue, plus récente) l'emporte.

Sorties (hors Git) :
  - data/text/kallaama/kallaama_wolof.txt : une phrase par ligne, en minuscules, sans balises ;
  - data/text/kallaama/vocabulaire.tsv : mot, fréquence, nombre d'émissions, part dite comme mot français.

Données personnelles : les auditeurs donnent leur nom, leur village et leur numéro de téléphone.
Tout mot à majuscule (nom propre) est retiré, sauf les lieux du référentiel et les organismes de LIEUX_ET_ORGANISMES,
ainsi que ses formes en minuscules quand le mot s'écrit surtout avec une majuscule (« amady ») ;
tout mot qui contient un chiffre est retiré. Le vocabulaire ne garde que les mots dits dans au moins
MIN_EMISSIONS émissions, ce qui écarte les noms restés en minuscules. Ne jamais versionner ni afficher ces textes bruts.

    python3 voix/kallaama.py
"""

import collections
import csv
import re
import sys
import unicodedata
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOSSIER = RACINE / "data" / "text" / "kallaama"
REFERENTIEL = RACINE / "data" / "referentiels" / "departements_zones_agroecologiques.csv"
MIN_EMISSIONS = 3

# Noms propres qu'on garde : utiles au sujet, ils ne désignent personne.
LIEUX_ET_ORGANISMES = {"senegal", "anacim", "isra", "ancar", "drdr", "sddr", "dpv", "pam", "fao", "saalum", "saloum",
                       "kajoor", "cayor", "jolof", "djolof", "fuuta", "fouta", "kasamaas", "casamance", "niayes",
                       "naatange", "sodagri", "saed", "sodefitex", "fongs", "cncr", "senelec", "rts", "tabaski",
                       "korite", "tamxarit", "gamou", "magal", "ramadan", "koor"}

BALISE = re.compile(r"<[^>]*>|%\w+|\[[^\]]*\]|\*+")
LANGUE = re.compile(r"^:(\w+)$")  # « manqué :fra » : le mot qui précède est dit en français
PONCTUATION = re.compile(r"^[^\wñŋ]+|[^\wñŋ'-]+$")


def normaliser(mot: str) -> str:
    """Comme api/voix/comprendre.normaliser : minuscules, sans accents (ñ → n)."""
    return "".join(c for c in unicodedata.normalize("NFD", mot.lower()) if unicodedata.category(c) != "Mn")


def noms_gardes() -> set[str]:
    gardes = set(LIEUX_ET_ORGANISMES)
    with REFERENTIEL.open(encoding="utf-8") as f:
        for ligne in csv.DictReader(f):
            for nom in (ligne["nom"], ligne["region"]):
                gardes.update(normaliser(m) for m in re.split(r"[\s-]+", nom) if len(m) > 2)
    return gardes


def fichiers(dossier: Path) -> list[Path]:
    """Une transcription par émission ; la copie relue (« checked_transcriptions ») d'abord."""
    choisis: dict[str, Path] = {}
    for f in sorted(dossier.rglob("*.stm")):
        if f.name not in choisis or "checked_transcriptions" in f.parts:
            choisis[f.name] = f
    return [choisis[n] for n in sorted(choisis)]


def segments(f: Path):
    for ligne in f.read_text(encoding="utf-8", errors="replace").splitlines():
        if ligne.startswith(";;"):
            continue
        champs = ligne.split(None, 6)
        if len(champs) == 7 and "ignore_time_segment_in_scoring" not in champs[6]:  # passage écarté par les transcripteurs
            yield champs[6]


def jetons(texte: str):
    """(mot tel qu'écrit, code de langue ou None) d'une phrase, sans balises ni ponctuation."""
    for jeton in BALISE.sub(" ", texte).split():
        langue = LANGUE.match(jeton)
        if langue:
            yield None, langue.group(1)[:2]
            continue
        mot = PONCTUATION.sub("", jeton)
        if mot:
            yield mot, None


def noms_propres(liste: list[Path], gardes: set[str]) -> set[str]:
    """Mots surtout écrits avec une majuscule (« Amady », « Diouf ») : des noms, même quand ils sont écrits en minuscules.
    Un mot courant qui commence parfois une phrase (« ba » : 4 000 fois en minuscules, « Ba » 85 fois) n'en fait pas partie."""
    majuscule: collections.Counter[str] = collections.Counter()
    minuscule: collections.Counter[str] = collections.Counter()
    for f in liste:
        for texte in segments(f):
            for mot, _ in jetons(texte):
                if mot and not any(c.isdigit() for c in mot):
                    (majuscule if mot[0].isupper() else minuscule)[normaliser(mot)] += 1
    return {m for m, n in majuscule.items() if m not in gardes and n >= minuscule[m]}


def mots(texte: str, gardes: set[str], noms: set[str] = frozenset()) -> list[tuple[str, str]]:
    """(mot en minuscules, langue) d'une phrase, sans balises ni données personnelles. Langue : « wo » ou le code dit."""
    sortie: list[tuple[str, str]] = []
    for mot, langue in jetons(texte):
        if langue:
            if sortie:
                sortie[-1] = (sortie[-1][0], langue)
            continue
        if any(c.isdigit() for c in mot):
            continue
        n = normaliser(mot)
        if (mot[0].isupper() and n not in gardes) or n in noms:
            continue
        sortie.append((mot.lower(), "wo"))
    return sortie


def main() -> int:
    stm = DOSSIER / "stm"
    liste = fichiers(stm)
    if not liste:
        print(f"Aucun .stm dans {stm}", file=sys.stderr)
        return 1
    gardes = noms_gardes()
    noms = noms_propres(liste, gardes)
    frequence: collections.Counter[str] = collections.Counter()
    en_francais: collections.Counter[str] = collections.Counter()
    emissions: dict[str, set[str]] = collections.defaultdict(set)
    lignes = 0
    with (DOSSIER / "kallaama_wolof.txt").open("w", encoding="utf-8") as corpus:
        for f in liste:
            for texte in segments(f):
                phrase = mots(texte, gardes, noms)
                for mot, langue in phrase:
                    frequence[mot] += 1
                    emissions[mot].add(f.stem)
                    if langue == "fr":
                        en_francais[mot] += 1
                if len(phrase) >= 2:
                    corpus.write(" ".join(m for m, _ in phrase) + "\n")
                    lignes += 1
    gardes_vocab = [m for m in frequence if len(emissions[m]) >= MIN_EMISSIONS]
    with (DOSSIER / "vocabulaire.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["mot", "frequence", "emissions", "part_francais"])
        for m in sorted(gardes_vocab, key=lambda m: -frequence[m]):
            w.writerow([m, frequence[m], len(emissions[m]), round(en_francais[m] / frequence[m], 2)])
    print(f"{len(liste)} émissions, {lignes} phrases, {sum(frequence.values())} mots, "
          f"{len(gardes_vocab)} mots dans le vocabulaire (≥ {MIN_EMISSIONS} émissions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
