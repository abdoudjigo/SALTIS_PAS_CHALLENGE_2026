-- Enquête agricole annuelle (EAA, DAPSA), tableau 3 : superficie, production et rendement par département,
-- campagne et culture, 2017-2022. Préparée par ingestion/collecte/rendements_eaa/ (noms → codes GADM, libellés
-- de cultures du projet, lignes TOTAL et SENEGAL écartées), chargée dans RAW.C_RENDEMENTS_EAA_DEPARTEMENT.
-- Désactivé tant que cette table n'est pas chargée : variable eaa_chargee (dbt_project.yml).
-- Plan : docs/technique/plan-ajout-eaa-2022.md. Valeurs de RAW inchangées (une valeur absente reste NULL), sauf
-- une : sans superficie, une production ou un rendement à 0 est une case de remplissage du tableau, pas une
-- récolte nulle (61 lignes, dont fonio 2021 dans 35 départements où il n'est pas cultivé) -> NULL. Un 0 AVEC une
-- superficie (récolte perdue, Matam 2017 et 2019) est gardé.
{{
    config(
        materialized='view',
        enabled=var('eaa_chargee', false)
    )
}}

select
    trim(code_departement) as code_departement,
    departement,
    nom_departement_source,
    region_source,
    annee::integer as annee,
    culture,
    culture_source,
    superficie_ha,
    case when production_t = 0 and superficie_ha is null then null else production_t end as production_t,
    case when rendement_kg_ha = 0 and superficie_ha is null then null else rendement_kg_ha end as rendement_kg_ha,
    -- même écriture que RAW.C_RENDEMENTS_DEPARTEMENT : « semée » (superficie emblavée)
    case type_superficie when 'semee' then 'semée' else type_superficie end as type_superficie,
    'EAA_DAPSA' as source_rendement,
    source
from {{ source('raw', 'c_rendements_eaa_departement') }}
