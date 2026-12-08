"""Charger l'Enquête agricole annuelle préparée (data/raw/rendements_eaa/rendements_eaa_departement.csv) dans SALTIS.RAW.

Plan : docs/technique/plan-ajout-eaa-2022.md (étape 3). Même modèle que le Cadre harmonisé.

Étapes :
    1. préparer :                     venv/bin/python -m ingestion.collecte.rendements_eaa.preparer_eaa
    2. vérifier sans rien écrire :    venv/bin/python -m ingestion.collecte.rendements_eaa.charger_snowflake
    3. charger :                      venv/bin/python -m ingestion.collecte.rendements_eaa.charger_snowflake --confirmer
       (recrée la table par snowflake/50_rendements_eaa_raw.sql, puis la remplit)

Contrôles avant écriture : colonnes identiques à la table, codes GADM connus, grain unique (département × campagne × culture),
42 départements, campagnes 2017 à 2022, cultures attendues, superficie semée, valeurs positives, au moins une valeur
par ligne, rendement proche de production ÷ superficie (un écart de plus de 5 kg/ha est seulement compté : la source
en a 13). Seule la table RAW.C_RENDEMENTS_EAA_DEPARTEMENT est écrite ; RAW.C_RENDEMENTS_DEPARTEMENT n'est pas touchée.
Connexion : variables SNOWFLAKE_* du fichier .env (les mêmes que dbt et l'API).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[3]
FICHIER = RACINE / "data" / "raw" / "rendements_eaa" / "rendements_eaa_departement.csv"
REFERENTIEL = RACINE / "dbt" / "seeds" / "ref_departements.csv"
DDL = RACINE / "snowflake" / "50_rendements_eaa_raw.sql"
TABLE = "C_RENDEMENTS_EAA_DEPARTEMENT"
GRAIN = ["code_departement", "annee", "culture"]
MESURES = ["superficie_ha", "production_t", "rendement_kg_ha"]
CULTURES = {"Arachide", "Mil (souna)", "Sorgho", "Maïs", "Niébé", "Riz (irrigué)", "Manioc", "Fonio"}
CAMPAGNES = set(range(2017, 2023))
NB_DEPARTEMENTS = 42
ECART_KG_HA = 5        # rendement contre production ÷ superficie
ECARTS_TOLERES = 20    # la source en a 13 sur 1 606 rendements : au-delà, le fichier a changé, on s'arrête


def colonnes_ddl() -> list[str]:
    corps = DDL.read_text(encoding="utf-8").split("(", 1)[1]
    noms = [m.group(1) for m in re.finditer(r"^\s{4}([a-z0-9_]+)\s", corps, re.MULTILINE)]
    return [n for n in noms if n not in ("date_chargement", "constraint")]


def instructions_sql() -> list[str]:
    """Le DDL sans les lignes de commentaire (un ; dans un commentaire ferait échouer Snowflake)."""
    texte = "\n".join(l for l in DDL.read_text(encoding="utf-8").splitlines() if not l.strip().startswith("--"))
    instructions = [i.strip() for i in texte.split(";") if i.strip()]
    if len(instructions) != 4:  # use x3 + create : un ; dans un commentaire de colonne couperait le create
        raise SystemExit(f"{DDL.name} : {len(instructions)} instructions au lieu de 4 (point-virgule dans un commentaire ?)")
    return instructions


def ecarts_rendement(df: pd.DataFrame) -> pd.Series:
    """Lignes où le rendement s'écarte de plus de ECART_KG_HA de production ÷ superficie (les deux renseignées)."""
    calcule = df.production_t * 1000 / df.superficie_ha.where(df.superficie_ha > 0)
    return (df.rendement_kg_ha - calcule).abs() > ECART_KG_HA


def verifier(df: pd.DataFrame, codes_connus: set[str]) -> list[str]:
    """Erreurs bloquantes ; liste vide si le fichier peut être chargé."""
    erreurs = []
    colonnes = colonnes_ddl()
    if list(df.columns) != colonnes:
        return [f"colonnes différentes du DDL.\n  DDL : {colonnes}\n  fichier : {list(df.columns)}"]
    inconnus = set(df.code_departement) - codes_connus
    if inconnus:
        erreurs.append(f"codes inconnus {sorted(inconnus)}")
    if df.duplicated(GRAIN).any():
        erreurs.append(f"doublons sur le grain : {df[df.duplicated(GRAIN, keep=False)][GRAIN].values.tolist()[:5]}")
    if df.code_departement.nunique() != NB_DEPARTEMENTS:
        erreurs.append(f"{df.code_departement.nunique()} départements sur {NB_DEPARTEMENTS}")
    if set(df.annee) != CAMPAGNES:
        erreurs.append(f"campagnes {sorted(set(df.annee))} au lieu de 2017-2022")
    if not set(df.culture) <= CULTURES:
        erreurs.append(f"cultures inattendues {sorted(set(df.culture) - CULTURES)}")
    if set(df.type_superficie) != {"semee"}:
        erreurs.append(f"type_superficie inattendu {sorted(set(df.type_superficie))}")
    for c in MESURES:
        if (df[c] < 0).any():
            erreurs.append(f"{c} négatif sur {(df[c] < 0).sum()} lignes")
    if df[MESURES].isna().all(axis=1).any():
        erreurs.append(f"{df[MESURES].isna().all(axis=1).sum()} lignes sans aucune valeur")
    nb_ecarts = int(ecarts_rendement(df).sum())
    if nb_ecarts > ECARTS_TOLERES:
        erreurs.append(f"rendement ≠ production ÷ superficie (> {ECART_KG_HA} kg/ha) sur {nb_ecarts} lignes")
    return erreurs


def lire() -> pd.DataFrame:
    if not FICHIER.exists():
        raise SystemExit(f"{FICHIER.relative_to(RACINE)} absent : lancer d'abord preparer_eaa")
    df = pd.read_csv(FICHIER, dtype={"code_departement": str})
    erreurs = verifier(df, set(pd.read_csv(REFERENTIEL).code_departement))
    if erreurs:
        raise SystemExit("Vérification en échec : " + " ; ".join(erreurs))
    return df


def verifier_table(cur, df: pd.DataFrame) -> None:
    cur.execute(
        "select lower(column_name) from SALTIS.INFORMATION_SCHEMA.COLUMNS "
        "where table_schema = 'RAW' and table_name = %s and column_name <> 'DATE_CHARGEMENT' order by ordinal_position",
        (TABLE,),
    )
    attendues = [r[0] for r in cur.fetchall()]
    if attendues != list(df.columns):
        raise SystemExit(f"SALTIS.RAW.{TABLE} : colonnes différentes du fichier.\n  table : {attendues}\n  fichier : {list(df.columns)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirmer", action="store_true", help="écrire dans SALTIS.RAW (sinon : vérification seulement)")
    args = parser.parse_args()

    df = lire()
    print(f"{TABLE} : {len(df)} lignes, {len(df.columns)} colonnes, {df.code_departement.nunique()} départements, "
          f"campagnes {df.annee.min()}-{df.annee.max()}, {df.culture.nunique()} cultures. Aucune erreur.")
    print(f"Rendements à plus de {ECART_KG_HA} kg/ha de production ÷ superficie (repris tels quels) : {int(ecarts_rendement(df).sum())}")
    print(f"DDL : {len(instructions_sql())} instructions après retrait des commentaires.")
    if not args.confirmer:
        print("\nVérification seulement : rien n'est écrit. Ajouter --confirmer pour charger dans SALTIS.RAW.")
        return 0

    from snowflake.connector.pandas_tools import write_pandas

    from ingestion.collecte.eau.charger_snowflake import (
        connexion,  # même connexion que les autres chargeurs
    )

    conn = connexion()
    try:
        with conn.cursor() as cur:
            for instruction in instructions_sql():
                cur.execute(instruction)
            verifier_table(cur, df)
            df_sf = df.copy()
            df_sf.columns = [c.upper() for c in df_sf.columns]
            ok, _, nb, _ = write_pandas(conn, df_sf, TABLE, database="SALTIS", schema="RAW",
                                        quote_identifiers=False, use_logical_type=True)
            if not ok or nb != len(df):
                raise SystemExit(f"{TABLE} : chargement incomplet ({nb} lignes sur {len(df)})")
            print(f"SALTIS.RAW.{TABLE} : {nb} lignes chargées")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
