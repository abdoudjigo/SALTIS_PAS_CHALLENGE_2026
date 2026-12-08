-- Enquête agricole annuelle (DAPSA) dans les rendements. Actif si eaa_chargee vaut true.
-- Chaque ligne rendue est une anomalie. Plan : docs/technique/plan-ajout-eaa-2022.md (étape 4).
{{ config(enabled=var('eaa_chargee', false)) }}

with eaa as (
    select * from {{ ref('stg_rendements_eaa') }}
)

-- 1. un seul chiffre par département × campagne × culture
select 'doublon_eaa' as probleme, code_departement, annee, culture
from eaa
group by code_departement, annee, culture
having count(*) > 1

union all

-- 2. l'EAA ne remplace aucune mesure déjà publiée dans RAW (2022 doit y être vide)
select 'mesure_raw_remplacee', e.code_departement, e.annee, e.culture
from eaa e
join {{ source('raw', 'c_rendements_departement') }} r
    on trim(r.code_departement) = e.code_departement
   and r.annee = e.annee
   and upper(trim(r.culture)) = upper(trim(e.culture))
where (e.annee = 2022 or upper(e.culture) = 'FONIO')
  and (r.superficie_recoltee_ha is not null or r.production_t is not null or r.rendement_kg_ha is not null)

union all

-- 3. dans stg_rendements, aucune ligne EAA avant 2022 sauf le fonio
select 'eaa_hors_2022', code_departement, annee, culture
from {{ ref('stg_rendements') }}
where source_rendement = 'EAA_DAPSA' and annee <> 2022 and upper(trim(culture)) <> 'FONIO'

union all

-- 4. toutes les lignes retenues de l'EAA qui ont une mesure arrivent dans stg_rendements, une seule fois
select 'eaa_absente_ou_doublee', e.code_departement, e.annee, e.culture
from eaa e
left join {{ ref('stg_rendements') }} s
    on trim(s.code_departement) = e.code_departement
   and s.annee = e.annee
   and upper(trim(s.culture)) = upper(trim(e.culture))
   and s.source_rendement = 'EAA_DAPSA'
where (e.annee = 2022 or upper(e.culture) = 'FONIO')
  and (e.superficie_ha is not null or e.production_t is not null or e.rendement_kg_ha is not null)
group by e.code_departement, e.annee, e.culture
having count(s.code_departement) <> 1

union all

-- 5. rendement ≈ production ÷ superficie : la source a 13 écarts de plus de 5 kg/ha ; au-delà de 20, elle a changé
select 'rendement_incoherent', null, null, cast(count(*) as varchar)
from eaa
where superficie_ha > 0
  and abs(rendement_kg_ha - production_t * 1000 / superficie_ha) > 5
having count(*) > 20

union all

-- 6. jamais de valeur négative, jamais une production à 0 sans superficie (case de remplissage)
select 'valeur_negative_ou_zero_de_remplissage', code_departement, annee, culture
from eaa
where superficie_ha < 0 or production_t < 0 or rendement_kg_ha < 0
   or ((production_t = 0 or rendement_kg_ha = 0) and superficie_ha is null)
