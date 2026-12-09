# Bot WhatsApp de l'agriculteur

Mise en œuvre du cahier des charges de [docs/outils-ia/prompt-bot-whatsapp.md](../outils-ia/prompt-bot-whatsapp.md).
Le bot sert le **profil agriculteur seulement**, **à la demande** (il ne parle que quand l'agriculteur écrit, dans la
fenêtre gratuite de 24 heures), par l'**API WhatsApp Cloud de Meta en direct**.

## Schéma

```
WhatsApp ──► Meta (Cloud API) ──► POST /api/v1/whatsapp/webhook   (signature X-Hub-Signature-256 vérifiée, 200 immédiat)
                                         │  tâche de fond
                                         ▼
                              api/whatsapp/bot.py         doublons, débit par numéro haché, une file par conversation
                                │  note vocale : téléchargement → ffmpeg OGG/Opus → WAV 16 kHz → transcrire() (service « voix »)
                                ▼
                              api/whatsapp/conversation.py   accueil, langue, lieu, menu, confirmation, « prise en compte »
                                │
                                ▼
                              routes/voix.repondre_intention → voix/comprendre.py + voix/repondre.py (cache, Groq pour « libre »)
                                │
                                ▼
                              Graph API /messages  (texte, boutons, liste, demande de position, note vocale)
```

**Réutilisé** : compréhension par mots-clés, réponses chiffrées du cache, rédaction Groq des questions libres, transcription
et synthèse wolof (routes `voix/*`, appelées en interne, sans HTTP). **Nouveau** : `api/whatsapp/` (adaptateur Meta,
conversion audio, mémoire courte, position → département, journal) et `api/routes/whatsapp.py` (webhook).

## Ce que fait le bot

| Entrée | Comportement |
|---|---|
| « start » ou salutation seule | Accueil bilingue + boutons Wolof / Français |
| Question directe | Réponse immédiate (langue détectée, wolof par défaut) ; lieu demandé seulement s'il manque (semis, culture, besoins) |
| « 0 », « menu » | Liste de 9 choix (saison, semis, culture, besoins, alerte, bulletin, lieu, langue, voix) ; un chiffre tapé marche aussi |
| Nom de département ou position partagée | Lieu mémorisé pour la conversation (position → département le plus proche, puis oubliée) |
| Note vocale | Transcription wolof ; « J'écoute… » au-delà de 5 s ; lieu mal entendu (« koldaa ») → Oui / Non avant de répondre |
| Hors périmètre, cas sensible, demande d'un humain | Message fixe « demande prise en compte », question journalisée **sans numéro** |
| Question non comprise | Reformulation proposée + menu ; la deuxième fois, « demande prise en compte » |
| Année > 2035 ou < 1981 | Message clair, pas de chiffre |
| « supprime mes données » | Session et statistiques du numéro effacées |
| Menu 9 | Réponse vocale wolof en plus du texte (OGG/Opus), arrive après le texte |

Chaque réponse chiffrée porte une ligne « 📎 Source … Fiabilité … » ; les besoins portent « doses indicatives, pas
encore validées par l'ISRA ni l'ANCAR ». En wolof, les bulletins et questions libres donnent aussi le texte français cité.

## Données personnelles

- Le numéro ne sert qu'à répondre : jamais journalisé. Mémoire de conversation, débit et statistiques utilisent
  `HMAC-SHA256(sel, numéro)` ; la mémoire est en RAM et oubliée après 24 h.
- `questions.jsonl` : questions sans réponse, sans identifiant, nom et numéros tapés retirés (`redaction.anonymiser`).
- `statistiques.jsonl` : une ligne par message (date, numéro haché tronqué, type, sujet, compris, langue).
- Conservation : 90 jours (`WHATSAPP_CONSERVATION_JOURS`), purge automatique.
- Groq ne reçoit que le texte de la question anonymisé, seulement pour le sujet `libre` quand un passage ANACIM correspond ;
  sans passage, pas d'appel ; limite gratuite atteinte (`LIMITE_LLM_PAR_MINUTE`, par numéro haché) → passage cité tel quel.
- Avis d'information envoyé au premier message de chaque conversation (service d'IA externe, effacement).

## Mise en service

1. Meta for Developers : créer une application « Business », ajouter le produit WhatsApp, un **numéro dédié**, faire la
   **vérification Meta Business**. Créer un utilisateur système et son **jeton permanent** (droit `whatsapp_business_messaging`).
2. Remplir dans `.env` du serveur : `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`,
   `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_SEL` (voir `.env.example`), puis redéployer (`docker compose -f docker-compose.prod.yml up -d --build api`).
3. Console Meta → WhatsApp → Configuration : URL de rappel `https://<domaine>/api/v1/whatsapp/webhook`, jeton de
   vérification = `WHATSAPP_VERIFY_TOKEN`, s'abonner au champ **messages**.
4. Envoyer « start » au numéro depuis un téléphone de l'équipe.

## Charge (500 agriculteurs)

Hypothèse [À CONFIRMER] : 500 actifs, 5 questions par semaine, pic de semis ×4 → ~1 400 messages par jour au pic,
quelques dizaines par heure. Les réponses texte viennent du cache (millisecondes). La transcription wolof prend 6 à 8 s
sur un cœur, une à la fois : au-delà, l'agriculteur reçoit « beaucoup de notes vocales, réessayez » (pas d'attente infinie).
Si 30 % des questions sont vocales au pic, ~1 transcription toutes les 2 minutes : un cœur suffit.

## Reste à faire avant le pilote

- **Relecture de toutes les phrases wolof** (`api/whatsapp/textes.py`, lignes de source dans `conversation.py`) par un locuteur.
- Niveaux de fiabilité des lignes « Source » à confirmer avec l'évaluation des modèles.
- **Déclaration CDP** avant l'ouverture au public (traitement du numéro, transfert du texte vers Groq hors du Sénégal).
- Phase 2 (non développée) : alertes poussées, qui exigent des modèles de message payants hors de la fenêtre de 24 heures.
