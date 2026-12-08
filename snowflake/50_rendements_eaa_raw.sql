-- Enquête agricole annuelle (EAA, DAPSA) dans SALTIS.RAW, une ligne par département × campagne × culture, 2017-2022.
-- Plan : docs/technique/plan-ajout-eaa-2022.md (étape 2).
-- À exécuter à la main dans Snowflake, une seule fois, AVANT le chargement :
--     venv/bin/python -m ingestion.collecte.rendements_eaa.charger_snowflake --confirmer
--
-- Fichier préparé par ingestion/collecte/rendements_eaa/preparer_eaa.py depuis le tableau 3 de l'EAA
-- (EAA_2017_2022_T3_Superficie_ Rendement et Production agricoles.xlsx). Lignes TOTAL et région SENEGAL écartées.
-- Valeurs reprises telles quelles : une valeur absente reste nulle, jamais 0, jamais recalculée.
-- Table à part : RAW.C_RENDEMENTS_DEPARTEMENT (chargée hors dépôt) n'est pas modifiée. dbt (stg_rendements) ne prend
-- dans cette table que la campagne 2022 et le fonio. La table est recréée à chaque chargement (create or replace),
-- puis remplie : elle contient toujours la dernière préparation.

use warehouse SALTIS_WH;
use database SALTIS;
use schema RAW;

create or replace table SALTIS.RAW.C_RENDEMENTS_EAA_DEPARTEMENT (
    code_departement       varchar not null comment 'Code GADM du département (dbt/seeds/ref_departements.csv)',
    departement            varchar not null comment 'Nom du département GADM du projet',
    nom_departement_source varchar not null comment 'Nom du département dans l''EAA (ex. MALEM HODDAR, RANEROU)',
    region_source          varchar comment 'Nom de la région dans l''EAA',
    annee                  number  not null comment 'Campagne : 2022 = campagne 2022/23, comme annee de C_RENDEMENTS_DEPARTEMENT',
    culture                varchar not null comment 'Libellé du projet (dbt/seeds/ref_cultures.csv), Fonio ajouté à l''étape dbt',
    culture_source         varchar not null comment 'Culture dans l''EAA (ARACHIDE, MIL, SORGHO, MAIS, NIEBE, RIZ, MANIOC, FONIO)',
    superficie_ha          float   comment 'Superficie emblavée (semée), en hectares',
    production_t           float   comment 'Production, en tonnes',
    rendement_kg_ha        float   comment 'Rendement mesuré par carrés de rendement, en kg/ha (pas recalculé)',
    type_superficie        varchar not null comment 'semee : superficie emblavée, comme la série du projet depuis 2016',
    source                 varchar comment 'Source (DAPSA, EAA, tableau 3)',
    date_chargement        timestamp_ntz default current_timestamp() comment 'Date du chargement',
    constraint pk_c_rendements_eaa primary key (code_departement, annee, culture)
)
comment = 'Enquête agricole annuelle (DAPSA), superficie, production et rendement par département GADM et culture, campagnes 2017-2022. Licence à confirmer (GOV-06).';
