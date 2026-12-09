# Documentation

| Dossier | Contenu | Pour qui |
|---|---|---|
| [`technique/`](technique/) | Contrat de données des marts, dictionnaire des données, guide de l'API, état de la modélisation (décisions, règles, questions pour l'ISRA), carte des opportunités, comparaison des modèles, architecture décisionnelle cible | Développeurs, data, partenaires techniques |
| [`projet/`](projet/) | Cahier des charges de la V1, équipe, pitch (script et diapositives), business model, plan de départ | Équipe, jury, partenaires |
| [`audit/`](audit/) | Audit technique du 21/11/2026 : synthèse, rapports par module, kit utilisé | Équipe, relecteurs |
| [`visuels/`](visuels/) | Logo (version d'origine et notes de dessin), logos d'origine des sources de données | Équipe |
| [`outils-ia/`](outils-ia/) | Consignes et briefs donnés aux assistants IA pendant le développement, journal d'une mission | Équipe (usage interne) |

Points d'entrée les plus utiles :
- **Document technique du challenge** (données, méthode, résultats ; PDF de 10 pages + 1 page d’annexes, mis à jour le 09/12/2026) : [`technique/AssamanSuuf_Technique.pdf`](technique/AssamanSuuf_Technique.pdf). Source : [`technique/document-technique/`](technique/document-technique/) (`index.html`, graphiques produits par `graphiques.py`). Régénérer le PDF : `google-chrome --headless=new --no-pdf-header-footer --print-to-pdf=docs/technique/AssamanSuuf_Technique.pdf docs/technique/document-technique/index.html`
- Comprendre les données servies : [`technique/contrat-donnees.md`](technique/contrat-donnees.md)
- Appeler l'API : [`technique/guide-api.md`](technique/guide-api.md) (et `http://localhost:8080/docs` en local)
- Savoir ce qui est décidé, fait et ouvert : [`technique/etat-modelisation.md`](technique/etat-modelisation.md)
- Fiabilité des modèles : [`../ml/MODELES.md`](../ml/MODELES.md) et [`technique/rapport-comparaison-modeles.md`](technique/rapport-comparaison-modeles.md)
- Ce que la V1 doit faire : [`projet/v1-cahier-des-charges.md`](projet/v1-cahier-des-charges.md)
- Ce que mesure la plateforme (audience, sans donnée personnelle) : [`technique/plan-de-marquage.md`](technique/plan-de-marquage.md)

Chaque dossier du code a aussi son propre `README.md` : `api/`, `app/`, `dbt/`, `ml/`, `ingestion/collecte/`, `voix/`, `deploy/`.
