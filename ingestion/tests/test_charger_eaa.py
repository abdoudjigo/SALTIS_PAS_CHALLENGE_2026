"""Contrôles du chargeur de l'EAA, sans connexion à Snowflake.  Lancer : venv/bin/python -m pytest ingestion/tests"""

import pandas as pd
import pytest

from ingestion.collecte.rendements_eaa import charger_snowflake as charger

REFERENTIEL = pd.read_csv(charger.REFERENTIEL)
CODES = set(REFERENTIEL.code_departement)
DAKAR = {"Dakar", "Guédiawaye", "Pikine"}  # absents de l'EAA


def fichier_valide() -> pd.DataFrame:
    """42 départements × 2017-2022 × mil, rendement = production ÷ superficie, colonnes dans l'ordre du DDL."""
    depts = REFERENTIEL[~REFERENTIEL.departement.isin(DAKAR)]
    lignes = [{"code_departement": d.code_departement, "departement": d.departement,
               "nom_departement_source": d.departement.upper(), "region_source": "R", "annee": annee,
               "culture": "Mil (souna)", "culture_source": "MIL", "superficie_ha": 1000.0, "production_t": 800.0,
               "rendement_kg_ha": 800.0, "type_superficie": "semee", "source": "test"}
              for d in depts.itertuples() for annee in range(2017, 2023)]
    return pd.DataFrame(lignes)[charger.colonnes_ddl()]


def test_fichier_valide_sans_erreur():
    assert len(fichier_valide().code_departement.unique()) == 42
    assert charger.verifier(fichier_valide(), CODES) == []


def test_ddl_quatre_instructions_et_colonnes():
    assert len(charger.instructions_sql()) == 4
    assert charger.colonnes_ddl()[:3] == ["code_departement", "departement", "nom_departement_source"]


@pytest.mark.parametrize("abimer, message", [
    (lambda df: df.assign(production_t=df.production_t.where(df.index != 0, -1.0)), "production_t négatif"),
    (lambda df: pd.concat([df, df.head(1)], ignore_index=True), "doublons"),
    (lambda df: df.assign(code_departement=df.code_departement.where(df.index != 0, "XXX")), "codes inconnus"),
    (lambda df: df[df.annee != 2022], "campagnes"),
    (lambda df: df.assign(culture=df.culture.where(df.index != 0, "Sésame")), "cultures inattendues"),
    (lambda df: df.assign(type_superficie="recoltee"), "type_superficie"),
    (lambda df: df.assign(**{c: df[c].where(df.index != 0) for c in charger.MESURES}), "sans aucune valeur"),
    (lambda df: df.assign(rendement_kg_ha=900.0), "rendement"),
    (lambda df: df.drop(columns="source"), "colonnes différentes"),
])
def test_erreurs_bloquantes(abimer, message):
    erreurs = charger.verifier(abimer(fichier_valide()), CODES)
    assert any(message in e for e in erreurs), erreurs


def test_valeur_absente_acceptee_et_ecart_isole_tolere():
    df = fichier_valide()
    df.loc[0, ["production_t", "rendement_kg_ha"]] = None  # superficie seule : on la garde
    df.loc[1, "rendement_kg_ha"] = 900.0                    # un écart isolé, comme dans la source
    assert charger.verifier(df, CODES) == []
    assert charger.ecarts_rendement(df).sum() == 1
