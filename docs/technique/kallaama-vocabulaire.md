# Le wolof des agriculteurs : ce que dit le corpus Kallaama (07/12/2026)

But : écrire les réponses wolof de l'assistant et de la voix avec les mots que les agriculteurs emploient vraiment,
et mieux reconnaître leurs questions. À lire avec le locuteur wolof qui relit `wolof.ts`, `repondre.py` et `comprendre.py`.

## Source

- Kallaama (Jokalante, Orange, EPT) : émissions de radio agricoles avec appels d'auditeurs, transcrites à la main.
  Copie dans le Drive « Datasets/asr/kallaama_wol ». Les 189 fichiers `.stm` ont été récupérés par Google Colab
  (rclone était bloqué par la limite de son identifiant partagé) dans `data/text/kallaama/stm/` (hors Git).
- `voix/kallaama.py` produit, hors Git : `kallaama_wolof.txt` (phrases anonymes) et `vocabulaire.tsv` (fréquences).
  153 émissions, environ 51 h, 25 669 phrases, 526 522 mots, 4 728 mots dits dans au moins 3 émissions.
- **Données personnelles** : noms, villages et numéros des auditeurs sont retirés. On ne versionne et on ne cite
  aucune phrase de ces textes, seulement des comptes.

Les chiffres ci-dessous sont des nombres d'occurrences dans tout le corpus. Mots français repérés grâce à la balise `:fra` des transcripteurs.

## Ce que l'on écrit aujourd'hui et ce que disent les agriculteurs

| Idée | Chez nous | Dans Kallaama | Piste |
|---|---|---|---|
| Pourcentage | « ci téeméer » (`pctWo`) | « pour cent » 103, « ci téeméer » 2 | dire « pour cent » |
| Engrais | « ndawal » (`comprendre.py`, réponses) | « engrais » 565, « ndawal » 4 | dire « engrais » |
| Hectare | « ektaar » | « hectare(s) » 197, « ektaar » 0 | dire « hectare » |
| Niébé | « ñebbe » | « ñebe » 295, « ñebbe » 0 | écrire « ñebe » |
| Riz | « malo » (`cultureWo`) | « ceeb » 236, « riz » 18, « malo » 0 | « ceeb » (à confirmer) |
| Beaucoup / peu de pluie | « taw bu bare », « taw bu néew », « taw bu yem » | « bari » 205 contre « bare » 20 ; « taw bu néew » 3, les autres 0 | écrire « bari » ; tournure à faire choisir par le relecteur |
| Kilo, tonne | « kilo », « tonn » | « kilos » 83, « kilo » 43, « tonnes » 48 | « tonnes » plutôt que « tonn » |
| Grands nombres | tout en wolof (« téeméer », « junni ») | « cent » 419, « mille » 249, « vingt » 258 ; « téeméer » 88, « junni » 38 | les deux se disent ; le relecteur tranche |
| Conseiller agricole | « Laajal sa conseiller agricole » | « ANCAR » 200, « agent » 41, « conseiller » 9, « laaj » 392, « laajal » 1 | « laaj » et citer l'ANCAR ? |

Bien choisis, à garder : « nawet » 867, « taw » 1 315, « béykat » 926, « tool » 858, « gerte » 791, « dugub » 596,
« mboq » 310, « jiwu » 242, « góob » 124, « xayma » 85, « ñaata » 144, « kañ » 134, « xamuñu ko » 20.

Trop rares dans le corpus pour conclure (les cultures dont la radio parle peu) : « beref » (sésame), « ñambi » (manioc),
« tamaate » (tomate), « soble » 7 (oignon), « basi » 31 (sorgho), « xaal » 69 (pastèque).

## Mots fréquents ajoutés aux mots-clés de `comprendre.py` (07/12/2026)

| Écran | Mots ajoutés (occurrences dans Kallaama) |
|---|---|
| Saison | « ndox » 721, « jaww » 249, « climat » 152, « milimètres » 138 (et « millimètre(s) ») |
| Semis | « jiw » 552, « jiwee » 54, « semences » 34 |
| Culture | « mbay » 335, « góobee » 43, « récolter » 108, « récoltes », « rendements » |
| Besoins | « hectares » 79 |
| Cultures | « ñebe » 295 (niébé), « suuna » 51 (mil) |

Test : `api/tests/test_assistant.py::test_comprendre_mots_des_agriculteurs`. Avant l'ajout, 11 des 12 questions du test
partaient au mauvais écran (question « libre » le plus souvent).

Laissés de côté :
- « prévision(s) » 279 : ces questions vont déjà aux bulletins de l'ANACIM (thème « perspectives »), qui y répondent mieux ;
- « variété » 152, « certifiée » 111 : on ne sait pas si l'agriculteur veut « que semer » ou « quand semer » ;
- « produit(s) » 482, « traité » 128 : trop vagues (engrais, pesticides, récolte vendue…) ;
- « météo » : déjà dans les mots-clés.

Les agriculteurs mêlent beaucoup de français à leur wolof (« engrais », « semence », « variété », « météo », « prévision »,
« rendement », « hectare »). Une question wolof qui contient ces mots doit être comprise comme une question wolof.

## Suite possible

1. ~~Mots-clés de `comprendre.py`~~ : fait (tableau ci-dessus).
2. Réponses wolof (`wolof.ts`, `repondre.py`, `voiceMessages.ts`) : appliquer les pistes du premier tableau après l'avis du relecteur.
3. Micro wolof : `kallaama_wolof.txt` et `wolof.txt` (Kallaama, textes web) pour un modèle de langue (KenLM et pyctcdecode)
   dans `api/voix/asr_local.py`, qui aujourd'hui garde à chaque instant le son le plus probable, sans connaître les mots wolof.
