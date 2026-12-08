"""Tests de la préparation de l'EAA (DAPSA).  Lancer : venv/bin/python -m pytest ingestion/tests

Les premiers tests tournent sur un petit tableau écrit ici ; les derniers lisent le vrai fichier (hors Git)
et sont sautés s'il est absent (CI).
"""

import math

import pandas as pd
import pytest

from ingestion.collecte.rendements_eaa import preparer_eaa as eaa

REFERENTIEL = pd.read_csv(eaa.REFERENTIEL)
CULTURES_PROJET = set(pd.read_csv(eaa.CULTURES_PROJET).culture)


def lignes(*valeurs) -> pd.DataFrame:
    """(année, région, département, culture, superficie, production, rendement) → format long du fichier EAA."""
    sortie = []
    for annee, region, dept, culture, sup, prod, rdt in valeurs:
        for indicateur, v in zip(eaa.INDICATEURS, (sup, prod, rdt)):
            sortie.append({"Annee": annee, "REGION": region, "Département": dept, "Culture": culture,
                           "Indicateur": indicateur, "Valeur": v})
    return pd.DataFrame(sortie)


def preparer(brut: pd.DataFrame) -> pd.DataFrame:
    return eaa.preparer(brut, REFERENTIEL, CULTURES_PROJET)


def test_totaux_ecartes_et_valeurs_reprises():
    brut = lignes(
        (2022, "KAOLACK", "KAOLACK", "MIL", 1000.0, 800.0, 800.0),
        (2022, "KAOLACK", "TOTAL", "MIL", 9999.0, 9999.0, 9999.0),
        (2022, "SENEGAL", "KAOLACK", "MIL", 8888.0, 8888.0, 8888.0),
    )
    sortie = preparer(brut)
    assert len(sortie) == 1
    ligne = sortie.iloc[0]
    assert (ligne.departement, ligne.culture, ligne.annee) == ("Kaolack", "Mil (souna)", 2022)
    assert (ligne.superficie_ha, ligne.production_t, ligne.rendement_kg_ha) == (1000.0, 800.0, 800.0)
    assert ligne.type_superficie == "semee"


def test_valeur_absente_reste_vide_jamais_zero():
    brut = lignes(
        (2022, "KOLDA", "KOLDA", "RIZ", 500.0, None, None),
        (2022, "KOLDA", "KOLDA", "FONIO", None, None, None),  # culture non observée : pas de ligne
    )
    sortie = preparer(brut)
    assert list(sortie.culture) == ["Riz (irrigué)"]
    assert math.isnan(sortie.production_t.iloc[0]) and math.isnan(sortie.rendement_kg_ha.iloc[0])


def test_virgule_decimale():
    assert eaa.nombre("1 234,5") == 1234.5
    assert eaa.nombre("812,25") == 812.25
    assert math.isnan(eaa.nombre("")) and math.isnan(eaa.nombre(None))
    brut = lignes((2022, "THIES", "MBOUR", "MAIS", "1 200,5", "960,4", "800"))
    assert preparer(brut).superficie_ha.iloc[0] == 1200.5


def test_alias_des_noms():
    brut = lignes(
        (2022, "KAFFRINE", "MALEM HODDAR", "ARACHIDE", 10.0, 5.0, 500.0),
        (2022, "MATAM", "RANEROU", "ARACHIDE", 10.0, 5.0, 500.0),
        (2022, "KOLDA", "MEDINA YORO FOULA", "ARACHIDE", 10.0, 5.0, 500.0),
    )
    noms = set(preparer(brut).departement)
    attendus = {n for n in REFERENTIEL.departement if eaa.normaliser(n) in {"malemehodar", "ranerouferlo", "medinayorofoula"}}
    assert noms == attendus and len(noms) == 3


@pytest.mark.parametrize("champ, valeur, message", [
    ("Département", "INCONNU", "sans correspondance"),
    ("Culture", "SESAME", "Cultures inconnues"),
    ("Indicateur", "Rendement t/ha", "Indicateurs inconnus"),
])
def test_arret_sur_inconnu(champ, valeur, message):
    brut = lignes((2022, "KAOLACK", "KAOLACK", "MIL", 1.0, 1.0, 1.0))
    brut.loc[0, champ] = valeur
    with pytest.raises(SystemExit, match=message):
        preparer(brut)


def test_arret_sur_doublon():
    brut = lignes((2022, "KAOLACK", "KAOLACK", "MIL", 1.0, 1.0, 1.0), (2022, "KAOLACK", "KAOLACK", "MIL", 2.0, 2.0, 2.0))
    with pytest.raises(SystemExit, match="Doublons"):
        preparer(brut)


# Vrai fichier (hors Git)
vrai_fichier = pytest.mark.skipif(not eaa.FICHIER.exists(), reason="fichier EAA absent (hors Git)")


@pytest.fixture(scope="module")
def vraie_sortie():
    return preparer(pd.read_excel(eaa.FICHIER, sheet_name=0))


@vrai_fichier
def test_vrai_fichier_42_departements(vraie_sortie):
    assert vraie_sortie.code_departement.nunique() == 42
    assert not {"Dakar", "Guédiawaye", "Pikine"} & set(vraie_sortie.departement)
    assert sorted(vraie_sortie.annee.unique()) == [2017, 2018, 2019, 2020, 2021, 2022]


@vrai_fichier
def test_vrai_fichier_totaux_2022_du_tableau_officiel(vraie_sortie):
    """Totaux nationaux 2022 du tableau de l'EAA 2022/23 (et de FAOSTAT), en tonnes."""
    officiel = {"Mil (souna)": 1_097_033, "Riz (irrigué)": 1_409_120, "Fonio": 6_623, "Maïs": 787_750,
                "Sorgho": 363_164, "Arachide": 1_501_498, "Niébé": 152_211, "Manioc": 1_322_803}
    totaux = vraie_sortie[vraie_sortie.annee == 2022].groupby("culture").production_t.sum()
    for culture, tonnes in officiel.items():
        assert round(totaux[culture]) == tonnes, culture


@vrai_fichier
def test_vrai_fichier_aucune_valeur_inventee(vraie_sortie):
    brut = pd.read_excel(eaa.FICHIER, sheet_name=0)
    brut = brut[(brut["Département"] != "TOTAL") & (brut.REGION != "SENEGAL")]
    # autant de valeurs renseignées en sortie que dans le fichier, et aucun zéro ajouté
    assert vraie_sortie[list(eaa.INDICATEURS.values())].notna().sum().sum() == brut.Valeur.notna().sum()
    assert (vraie_sortie[list(eaa.INDICATEURS.values())] == 0).sum().sum() == (brut.Valeur == 0).sum()
