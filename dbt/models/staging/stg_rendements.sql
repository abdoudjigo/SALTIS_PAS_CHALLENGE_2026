-- Rendements par département, campagne et culture : RAW.C_RENDEMENTS_DEPARTEMENT (DAPSA via HarvestStat et
-- FEWS NET, grille 1981-2024, mesures nulles après 2021).
--
-- Si la variable eaa_chargee vaut true, l'Enquête agricole annuelle (stg_rendements_eaa) complète cette série
-- (docs/technique/plan-ajout-eaa-2022.md) :
--   - campagne 2022 : superficie, production, rendement, type_superficie et source_rendement viennent de l'EAA
--     (source_rendement = 'EAA_DAPSA') ; les autres colonnes de RAW (pluie, FAOSTAT…) sont gardées ;
--   - fonio (absent de RAW) : lignes de l'EAA, 2017-2022, les colonnes que l'EAA ne donne pas restent NULL ;
--   - 2017-2021 des 7 autres cultures : RAW seul (l'EAA y donne les mêmes chiffres).
-- Le test rendements_eaa_valeurs_valides vérifie que l'EAA ne remplace aucune mesure déjà publiée dans RAW.

{% set colonnes_raw = [
    'superficie_recoltee_ha', 'type_superficie', 'production_t', 'rendement_kg_ha', 'source_rendement',
    'tendance_rendement_kg_ha', 'anomalie_rendement_pct', 'rendement_national_kg_ha', 'pluie_saison_mm',
    'spi_saison', 'retard_debut_saison_j', 'plus_longue_sequence_seche_j', 'indice_satisfaction_eau_pct',
    'deficit_hydrique_mm', 'nb_jours_tmax_sup_40', 'ndvi_max_saison_zc', 'engrais_total_kg_ha'
] %}
{% set mesures_eaa = {
    'superficie_recoltee_ha': 'superficie_ha', 'type_superficie': 'type_superficie', 'production_t': 'production_t',
    'rendement_kg_ha': 'rendement_kg_ha', 'source_rendement': 'source_rendement'
} %}

with raw as (

    select
        code_departement,
        departement,
        region,
        zone_agroecologique,
        annee,
        culture,
        {{ colonnes_raw | join(',\n        ') }}
    from {{ source('raw', 'c_rendements_departement') }}

)

{% if var('eaa_chargee', false) %}

, eaa as (

    select *
    from {{ ref('stg_rendements_eaa') }}
    where annee = 2022 or upper(trim(culture)) = 'FONIO'

)

, departements as (

    select code_departement, max(departement) as departement, max(region) as region,
           max(zone_agroecologique) as zone_agroecologique
    from raw
    group by code_departement

)

select
    r.code_departement,
    r.departement,
    r.region,
    r.zone_agroecologique,
    r.annee,
    r.culture,
    {% for c in colonnes_raw -%}
    {% if c in mesures_eaa -%}
    case when e.code_departement is not null then e.{{ mesures_eaa[c] }} else r.{{ c }} end as {{ c }}
    {%- else -%}
    r.{{ c }}
    {%- endif %}{% if not loop.last %},{% endif %}
    {% endfor %}
from raw r
left join eaa e
    on e.code_departement = trim(r.code_departement)
   and e.annee = r.annee
   and upper(trim(e.culture)) = upper(trim(r.culture))

union all

-- Lignes de l'EAA sans ligne dans RAW (le fonio), seulement si au moins une mesure est connue
select
    e.code_departement,
    coalesce(d.departement, e.departement) as departement,
    d.region,
    d.zone_agroecologique,
    e.annee,
    e.culture,
    {% for c in colonnes_raw -%}
    {% if c in mesures_eaa -%}
    e.{{ mesures_eaa[c] }} as {{ c }}
    {%- else -%}
    null as {{ c }}
    {%- endif %}{% if not loop.last %},{% endif %}
    {% endfor %}
from eaa e
left join departements d
    on trim(d.code_departement) = e.code_departement
where (e.superficie_ha is not null or e.production_t is not null or e.rendement_kg_ha is not null)
  and not exists (
    select 1
    from raw r
    where trim(r.code_departement) = e.code_departement
      and r.annee = e.annee
      and upper(trim(r.culture)) = upper(trim(e.culture))
)

{% else %}

select * from raw

{% endif %}
