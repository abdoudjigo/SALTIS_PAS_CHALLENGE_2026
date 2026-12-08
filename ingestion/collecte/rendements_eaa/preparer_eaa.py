"""Enquête agricole annuelle (EAA, DAPSA) : une ligne par département × campagne × culture, campagnes 2017 à 2022.

Source : tableau 3 de l'EAA, « EAA_2017_2022_T3_Superficie_ Rendement et Production agricoles.xlsx »
(Drive « Datasets/docs/dapsa/eaa_2022_2023 »), copié dans data/raw/eaa_faostat/ (hors Git).
Plan : docs/technique/plan-ajout-eaa-2022.md (étape 1).

Sortie (hors Git) : data/raw/rendements_eaa/rendements_eaa_departement.csv
    code_departement, departement, nom_departement_source, region_source, annee, culture, culture_source,
    superficie_ha, production_t, rendement_kg_ha, type_superficie, source

Usage, depuis la racine du dépôt :
    venv/bin/python -m ingestion.collecte.rendements_eaa.preparer_eaa

Règles :
  - les lignes « TOTAL » (total régional) et la région « SENEGAL » (total national) sont écartées ;
  - les valeurs sont reprises telles quelles : une valeur absente reste vide, jamais 0, jamais recalculée ;
  - une ligne sans aucune des trois valeurs (culture non observée dans le département) n'est pas écrite ;
  - correspondance des noms avec dbt/seeds/ref_departements.csv (codes GADM) : le script s'arrête sur un nom inconnu,
    une culture inconnue, un indicateur inconnu ou un doublon.
  - superficie « emblavée » (semée) : type_superficie = 'semee', comme notre série depuis 2016.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[3]
FICHIER = RACINE / "data" / "raw" / "eaa_faostat" / "EAA_2017_2022_T3_Superficie_ Rendement et Production agricoles.xlsx"
SORTIE = RACINE / "data" / "raw" / "rendements_eaa" / "rendements_eaa_departement.csv"
REFERENTIEL = RACINE / "dbt" / "seeds" / "ref_departements.csv"
CULTURES_PROJET = RACINE / "dbt" / "seeds" / "ref_cultures.csv"
SOURCE = "DAPSA, Enquête agricole annuelle (EAA), tableau 3, campagnes 2017-2022"

# Nom de l'EAA (normalisé) → nom du référentiel (normalisé), quand l'orthographe diffère.
EXCEPTIONS = {
    "malemhoddar": "malemehodar",
    "ranerou": "ranerouferlo",
}
# Culture de l'EAA → libellé du projet (dbt/seeds/ref_cultures.csv). « Riz (irrigué) » : libellé existant du projet,
# bien que l'EAA mêle riz pluvial et irrigué (voir le plan, « Décisions à prendre »). Le fonio n'est pas encore
# dans ref_cultures.csv : il y sera ajouté à l'étape 4.
CULTURES = {
    "ARACHIDE": "Arachide", "MIL": "Mil (souna)", "SORGHO": "Sorgho", "MAIS": "Maïs", "NIEBE": "Niébé",
    "RIZ": "Riz (irrigué)", "MANIOC": "Manioc", "FONIO": "Fonio",
}
CULTURES_NOUVELLES = {"Fonio"}
INDICATEURS = {"Superficie en ha": "superficie_ha", "Production en tonne": "production_t", "Rendement kg/ha": "rendement_kg_ha"}
COLONNES_SOURCE = ["Annee", "REGION", "Département", "Culture", "Indicateur", "Valeur"]
GRAIN = ["code_departement", "annee", "culture"]
ORDRE = ["code_departement", "departement", "nom_departement_source", "region_source", "annee", "culture",
         "culture_source", "superficie_ha", "production_t", "rendement_kg_ha", "type_superficie", "source"]


def normaliser(nom: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", str(nom)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sans_accents.lower())


def nombre(valeur) -> float:
    """Valeur du fichier → nombre ; « 1 234,5 » (texte, virgule décimale) compris. Vide → NaN, jamais 0."""
    if isinstance(valeur, str):
        texte = valeur.replace(" ", "").replace(" ", "").replace(",", ".")
        return float(texte) if texte else float("nan")
    return float(valeur) if pd.notna(valeur) else float("nan")


def preparer(brut: pd.DataFrame, referentiel: pd.DataFrame, cultures_projet: set[str]) -> pd.DataFrame:
    manquantes = [c for c in COLONNES_SOURCE if c not in brut.columns]
    if manquantes:
        raise SystemExit(f"Colonnes absentes du fichier : {manquantes}")
    eaa = brut[COLONNES_SOURCE].copy()
    eaa["REGION"] = eaa.REGION.str.strip()
    eaa["Département"] = eaa["Département"].str.strip()
    eaa = eaa[(eaa["Département"].str.upper() != "TOTAL") & (eaa.REGION.str.upper() != "SENEGAL")]

    inconnus = sorted(set(eaa.Indicateur) - set(INDICATEURS))
    if inconnus:
        raise SystemExit(f"Indicateurs inconnus : {inconnus}")
    inconnues = sorted(set(eaa.Culture) - set(CULTURES))
    if inconnues:
        raise SystemExit(f"Cultures inconnues : {inconnues}")
    absentes = sorted(set(CULTURES.values()) - cultures_projet - CULTURES_NOUVELLES)
    if absentes:
        raise SystemExit(f"Libellés absents de ref_cultures.csv : {absentes}")

    ref = referentiel.assign(cle=referentiel.departement.map(normaliser))
    par_cle = dict(zip(ref.cle, zip(ref.code_departement, ref.departement)))
    eaa["cle"] = eaa["Département"].map(normaliser).replace(EXCEPTIONS)
    sans = sorted(set(eaa["Département"][~eaa.cle.isin(par_cle)]))
    if sans:
        raise SystemExit(f"Départements de l'EAA sans correspondance : {sans}")

    eaa["Valeur"] = eaa.Valeur.map(nombre)
    eaa["indicateur"] = eaa.Indicateur.map(INDICATEURS)
    cles = ["cle", "Département", "REGION", "Annee", "Culture"]
    if eaa.duplicated(cles + ["indicateur"]).any():
        doublons = eaa[eaa.duplicated(cles + ["indicateur"], keep=False)]
        raise SystemExit(f"Doublons dans le fichier : {doublons[cles + ['indicateur']].values.tolist()[:10]}")

    large = (eaa.pivot_table(index=cles, columns="indicateur", values="Valeur", aggfunc="first", dropna=False)
             .reindex(columns=list(INDICATEURS.values())).reset_index())
    large = large.dropna(subset=list(INDICATEURS.values()), how="all")
    large["code_departement"] = large.cle.map(lambda c: par_cle[c][0])
    large["departement"] = large.cle.map(lambda c: par_cle[c][1])
    large = large.rename(columns={"Département": "nom_departement_source", "REGION": "region_source",
                                  "Annee": "annee", "Culture": "culture_source"})
    large["annee"] = large.annee.astype(int)
    large["culture"] = large.culture_source.map(CULTURES)
    large["type_superficie"] = "semee"
    large["source"] = SOURCE
    if large.duplicated(GRAIN).any():
        raise SystemExit(f"Doublons sur le grain : {large[large.duplicated(GRAIN, keep=False)][GRAIN].values.tolist()}")
    return large[ORDRE].sort_values(GRAIN).reset_index(drop=True)


def main() -> int:
    if not FICHIER.exists():
        raise SystemExit(f"{FICHIER.relative_to(RACINE)} absent : le récupérer du Drive (Datasets/docs/dapsa/eaa_2022_2023)")
    cultures_projet = set(pd.read_csv(CULTURES_PROJET).culture)
    sortie = preparer(pd.read_excel(FICHIER, sheet_name=0), pd.read_csv(REFERENTIEL), cultures_projet)
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    sortie.to_csv(SORTIE, index=False)
    print(f"{SORTIE.relative_to(RACINE)} : {len(sortie)} lignes, {sortie.code_departement.nunique()} départements, "
          f"campagnes {sortie.annee.min()}-{sortie.annee.max()}")
    resume = sortie.dropna(subset=["rendement_kg_ha"]).groupby(["culture", "annee"]).code_departement.nunique()
    print("Départements avec un rendement :")
    print(resume.unstack().fillna(0).astype(int).to_string())
    print("Production nationale (t, somme des départements) :")
    print(sortie.groupby(["culture", "annee"]).production_t.sum(min_count=1).round().unstack().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
