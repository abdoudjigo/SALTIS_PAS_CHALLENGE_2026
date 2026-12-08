# Plan : ajouter la campagne 2022 et le fonio (Enquête agricole annuelle, DAPSA)

08/12/2026. Étapes 1 à 4 écrites (scripts, SQL non exécuté, dbt derrière la variable `eaa_chargee: false`) ; rien n'est encore exécuté dans Snowflake.

## But

Combler en partie le premier trou de l'audit (`docs/audit-observatoire.md`, §2) : « 2022-2025 : aucune donnée départementale ».
L'Enquête agricole annuelle (EAA) de la DAPSA donne, **par département**, la production (t), la superficie (ha) et le rendement (kg/ha)
de 8 cultures, campagnes 2017 à **2022**. On ajoute :

1. **la campagne 2022** (2022/23) pour les 7 cultures déjà suivies : arachide, mil, sorgho, maïs, niébé, riz, manioc ;
2. **le fonio**, absent aujourd'hui, de 2017 à 2022 (5 à 8 départements par an).

On ne remplace rien pour 2017-2021 : les chiffres de l'EAA y sont ceux de notre série actuelle (riz 2021 : 287 134 t contre
287 135 t chez nous ; fonio 2019 : 5 151 t, chiffre du tableau 1 de la SSA). C'est probablement la même source, via FEWS NET.

## Source

- Fichier : `EAA_2017_2022_T3_Superficie_ Rendement et Production agricoles.xlsx` (Drive « Datasets/docs/dapsa/eaa_2022_2023 »),
  copie locale `data/raw/eaa_faostat/` (hors Git). 8 208 lignes : année, région, département, culture, indicateur, valeur.
- 42 départements (ni Dakar, ni Guédiawaye, ni Pikine, comme notre série). Lignes « TOTAL » par région et région « SENEGAL » = totaux, à écarter.
- Méthode (`data/text/dapsa/eaa_2022_2023/Methodologie_Enquete_agricole_annuelle.txt`) : superficie **emblavée** (semée), comme
  notre série depuis 2016 (`type_superficie = 'semee'`) ; rendement mesuré par **carrés de rendement** (60 par culture et par département).
- Contrôles faits : 13 rendements sur 1 606 s'écartent de plus de 5 kg/ha de production ÷ superficie ; les totaux nationaux 2022
  sont ceux du tableau officiel de l'EAA 2022/23 et de FAOSTAT (mil 1 097 033 t, riz 1 409 120 t, fonio 6 623 t).
- Convention d'année : « 2022 » = campagne 2022/23, comme `annee` dans notre série (mil 2021 = 1 039 860 t des deux côtés).
- Licence : statistiques publiques DAPSA / ANSD. **À confirmer** (audit GOV-06 : accord de partage avec la DAPSA).

## Couverture ajoutée (départements avec un rendement)

| Culture | 2022 | Remarque |
|---|---|---|
| Arachide | 42 | |
| Mil | 38 | |
| Sorgho | 41 | |
| Maïs | 40 | |
| Niébé | 40 | |
| Manioc | 40 | |
| Riz | 27 | **complet au niveau national** (1 409 120 t, saison irriguée comprise), contrairement à 2021 |
| Fonio (nouveau) | 8 (5 à 8 de 2017 à 2021) | trop peu observé pour le modèle 3 ; utile pour l'Observatoire (total des céréales) |

## Ce qui lit les rendements, et ce qui change

| Où | Aujourd'hui | Changement |
|---|---|---|
| `RAW.C_RENDEMENTS_DEPARTEMENT` (chargé hors dépôt, DATA-02) | grille 1981-2024, mesures nulles après 2021 | **aucun** : on n'y touche pas |
| Nouvelle table `RAW.C_RENDEMENTS_EAA_DEPARTEMENT` | - | créée à la main (`snowflake/50_rendements_eaa_raw.sql`), remplie par un script |
| `stg_rendements_eaa` (nouveau) | - | noms de départements → codes GADM, cultures → libellés du projet, lignes TOTAL écartées |
| `stg_rendements` | lit RAW seul | union : RAW pour tout, sauf **2022 et le fonio** pris dans l'EAA ; `source_rendement = 'EAA_DAPSA'` |
| `fact_rendement_departement` | 1981-2024 | rien à changer (lit `stg_rendements`) ; 2022 passe à `est_observe = true` |
| `dim_culture` + seed `ref_cultures.csv` | 12 cultures | ajouter « Fonio » (nom FAOSTAT `Fonio` ; température de base, cycle et kc **à sourcer**, sinon laissés vides) |
| `ref_departements_attendus.csv` | départements attendus par culture | ajouter le fonio ; revoir le riz |
| `mart_observatoire_series` | `derniere_campagne = 2021`, riz 2021 marqué incomplet | passer à **2022** ; garder le riz 2021 incomplet ; le riz 2022 redevient complet |
| `mart_vulnerabilite_departement` | campagnes 1991-2015 | **aucun** (fenêtre fixe) |
| Modèle 3 (`ml/m3_rendement/entrainer.py`) | `PROJECTION = range(2022, 2026)` | 2022 devient observée : `PROJECTION = range(2023, 2026)`, et 2022 sert de **contrôle hors échantillon** (prévu contre observé) |
| API et écrans | rendements jusqu'en 2021 | textes « jusqu'en 2021 » à passer à 2022 (`dataset/README.md`, Observatoire, rapport PDF) |

Colonnes que l'EAA ne donne pas, laissées **nulles** pour 2022 (jamais 0, jamais estimées) : `tendance_rendement_kg_ha`,
`anomalie_rendement_pct`, `indice_satisfaction_eau_pct`, `deficit_hydrique_mm`. Elles sont calculées en amont, hors dépôt (DATA-02).
Le modèle 3 n'en a pas besoin (il recalcule sa tendance sur les 10 campagnes précédentes).

## Étapes

1. **Préparer** (`ingestion/collecte/rendements_eaa/preparer_eaa.py`) : lire le xlsx, écarter TOTAL et SENEGAL, convertir les
   nombres (virgule décimale), passer en une ligne par département × campagne × culture, rattacher au code GADM
   (alias : MALEM HODDAR → Malème Hodar, RANEROU → Ranérou Ferlo), libellés de cultures du projet
   (MIL → « Mil (souna) », MAIS → « Maïs », NIEBE → « Niébé », RIZ → « Riz (irrigué) », FONIO → « Fonio »).
   Sortie : `data/raw/rendements_eaa/rendements_eaa_departement.csv` (hors Git). Tests : 42 départements, aucune valeur
   inventée, totaux 2022 égaux au tableau officiel.
   **Fait (08/12/2026).** `venv/bin/python -m ingestion.collecte.rendements_eaa.preparer_eaa` : 1 668 lignes,
   42 départements, 2017-2022. Les valeurs du fichier sont déjà des nombres (la conversion de la virgule reste prévue
   pour une autre version du fichier). Alias en plus : « MALEM HODDAR » s'écrit avec deux « d ». Une ligne sans aucune
   des trois valeurs (culture absente du département) n'est pas écrite. Tests : `ingestion/tests/test_preparer_eaa.py`
   (11 tests ; les 3 qui lisent le vrai fichier sont sautés en CI, où il n'est pas).
2. **Créer la table** : `snowflake/50_rendements_eaa_raw.sql`, à exécuter à la main une fois (comme `40_cadre_harmonise_raw.sql`).
   **Écrit (08/12/2026), pas exécuté.** Colonnes identiques au CSV de l'étape 1, dans le même ordre ; clé primaire
   département × campagne × culture ; 4 instructions sans point-virgule dans les commentaires (le chargeur du Cadre
   harmonisé en dépend). À exécuter par la personne qui a les droits sur la base de production.
3. **Charger** (`ingestion/collecte/rendements_eaa/charger_snowflake.py --confirmer`), même modèle que le Cadre harmonisé.
   **Écrit (08/12/2026), pas lancé avec `--confirmer`.** Sans `--confirmer`, il vérifie sans se connecter : colonnes du DDL,
   codes GADM, grain unique, 42 départements, campagnes 2017-2022, cultures, superficie semée, valeurs positives, aucune
   ligne vide, rendement ≈ production ÷ superficie (13 écarts de plus de 5 kg/ha, repris tels quels ; arrêt au-delà de 20).
   Sur le fichier de l'étape 1 : aucune erreur. Tests : `ingestion/tests/test_charger_eaa.py` (12 tests, sans connexion).
4. **dbt** : source, `stg_rendements_eaa`, union dans `stg_rendements`, seeds (fonio), Observatoire 2022, tests
   (unicité département × campagne × culture, aucune ligne EAA avant 2022 sauf le fonio, rendement ≈ production ÷ superficie).
   **Écrit (08/12/2026), pas lancé sur Snowflake.** Tout passe par la variable `eaa_chargee` (`dbt_project.yml`, `false`) :
   tant que la table RAW n'est pas chargée, `stg_rendements` lit RAW seul et la CI ne change pas (vérifié : les tests
   de `stg_rendements_eaa` sont désactivés). Fichiers : source `c_rendements_eaa_departement`, `stg_rendements_eaa`,
   union dans `stg_rendements` (2022 : mesures de l'EAA, autres colonnes de RAW ; fonio : lignes ajoutées),
   `ref_departements_attendus` (11 départements pour le fonio), `mart_observatoire_series` (2022, fonio agrégé,
   riz : seul 2021 reste non publié), test `rendements_eaa_valeurs_valides` (doublons, aucune mesure RAW remplacée,
   aucune ligne EAA avant 2022 hors fonio, chaque ligne arrive une fois, rendements, zéros).
   Écarts au plan :
   - le fonio n'est **pas** ajouté à `ref_cultures.csv` (température de base, cycle et kc non sourcés ; le seed exige
     `cycle_jours` et compte 12 cultures) : `dim_culture` le porte avec des paramètres NULL ;
   - **zéros de remplissage** : sans superficie, une production ou un rendement à 0 est une case vide du tableau
     (61 lignes, dont fonio 2021 dans 35 départements) : NULL dans `stg_rendements_eaa`, RAW garde le fichier tel quel ;
   - `type_superficie` de l'EAA écrit « semée » (accent), comme RAW et l'Observatoire.
   Vérification faite hors Snowflake : SQL rendu et exécuté dans DuckDB sur la démo RAW (mesures vidées après 2021) et
   le CSV de l'étape 1 : grain unique, colonnes inchangées, totaux 2022 = tableau officiel, test sans anomalie,
   `eaa_chargee: false` identique à RAW. `mart_observatoire_series` n'a pas été exécuté (dimensions sur Snowflake).
   Reste pour l'étape 7 : l'API (`api/cache/observatoire.py`, `DERNIERE_ANNEE_DEPARTEMENTS = 2021`) n'affiche pas encore 2022.
5. **Vérifier** avant de publier : comparer l'EAA 2017-2021 à `RAW.C_RENDEMENTS_DEPARTEMENT`, ligne à ligne
   (lecture seule). Si les chiffres diffèrent, s'arrêter et décider quelle source garder.
6. **Modèle 3** : décaler la projection, réentraîner, noter l'erreur sur 2022 dans `ml/m3_rendement/README.md`.
7. **Textes** : « jusqu'en 2021 » → « jusqu'en 2022 », source « DAPSA, Enquête agricole annuelle 2022/23 » dans les écrans et le PDF.

## Décisions à prendre

- Ajouter le fonio malgré sa faible couverture (5 à 8 départements) ? Proposition : oui, pour l'Observatoire seulement, pas pour le modèle 3.
  Fait ainsi à l'étape 4 ; ses totaux sont toujours « partiels » (au plus 8 départements sur 11 attendus) bien que la somme
  soit le total national officiel. Même chose pour le riz 2022 (27 sur 38). À revoir : définir les attendus par campagne ?
- Le libellé « Riz (irrigué) » ne correspond pas aux données (riz pluvial et irrigué mêlés). Le renommer « Riz » touche les clés
  (`cle_culture`) et les écrans : à faire à part.
- Qui exécute les étapes 2, 3 et 5 dans Snowflake ? Elles touchent la base de production ; la CI doit rester sur la cible `ci`
  (vérifier que DATA-01 est bien corrigé avant de fusionner).

## Ce que ce plan ne règle pas

- 2023, 2024 et 2025 par département : le dossier « eaa_2024_2025 » du Drive est vide.
- Riz 2021 par département : reste incomplet (la saison irriguée manque aussi dans l'EAA).
- Oignon, sésame, coton, pastèque, tomate par département : absents de l'EAA. Au niveau national, FAOSTAT les donne jusqu'en 2024.
