# Bot WhatsApp de l'agriculteur

Mise en œuvre du cahier des charges de [docs/outils-ia/prompt-bot-whatsapp.md](../outils-ia/prompt-bot-whatsapp.md).
Le bot sert le **profil agriculteur seulement**, **à la demande** (il ne parle que quand l'agriculteur écrit, dans la
fenêtre gratuite de 24 heures), par l'**API WhatsApp Cloud de Meta en direct** ou par **Twilio** (même bot, seule la
passerelle change ; voir [Twilio](#twilio)).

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
| Note vocale | Transcription wolof ; lieu mal entendu (« koldaa ») → Oui / Non avant de répondre |
| Hors périmètre, cas sensible, demande d'un humain | Message fixe « demande prise en compte », question journalisée **sans numéro** |
| Question non comprise | Reformulation proposée + menu ; la deuxième fois, « demande prise en compte » |
| Année > 2035 ou < 1981 | Message clair, pas de chiffre |
| « supprime mes données » | Session et statistiques du numéro effacées |
| Menu 9 | Coupe ou remet la réponse vocale (active par défaut) |

**Réponse courte** (agriculteurs souvent peu lettrés) : l'information seule, en texte, puis la **même réponse en note
vocale** dans la langue de la conversation (wolof : Adia TTS ou SpeechT5 ; français : Piper). Pas de ligne « Source »,
pas de citation française, pas de pied « Menu : tapez 0 », pas de « J'ai entendu » ni de « J'écoute ». Seuls les besoins
en engrais gardent « doses indicatives, pas encore validées par l'ISRA ni l'ANCAR ». L'avis sur les données reste envoyé
une fois, au premier message. [À ARBITRER] : le cahier des charges demandait une ligne de source et de fiabilité par chiffre.

## Accès depuis le site

Lien `https://wa.me/<numéro>?text=<message>` (`app/src/lib/whatsapp.ts`) : carte « Agriculteur, sur WhatsApp » sous les
deux portes de l'accueil, et bouton vert en tête du dock de la scène agriculteur (« WhatsApp » sur téléphone). Réglé au
build par `VITE_WHATSAPP_NUMERO` (vide = rien d'affiché) et `VITE_WHATSAPP_MESSAGE` (`start` ; bac à sable : `join <code>`).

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

## Twilio

Passerelle de remplacement (problèmes de réception avec l'application Meta). Code : `api/whatsapp/twilio.py`, route
`POST /api/v1/whatsapp/twilio`. Le bot fabrique toujours ses messages au format de Meta ; le client Twilio les traduit.

| Bot | Par Twilio |
|---|---|
| Texte | `Body`, coupé en morceaux de 1 600 caractères |
| Boutons, liste (menu, langue, Oui/Non, cultures) | Texte numéroté `*1.* Wolof` ; la réponse « 1 » ou « wolof » redevient le choix (valable pour le message suivant seulement) |
| Demande de position | Texte + « 📎 ➜ 📍 » ; la position partagée arrive en `Latitude` / `Longitude` |
| Note vocale reçue | `MediaUrl0`, téléchargée avec le jeton **uniquement** depuis `api.twilio.com` (pas transmis à la redirection) |
| Note vocale envoyée | OGG gardé 15 min en mémoire, servi à Twilio par `GET /api/v1/whatsapp/media/<jeton aléatoire>.ogg` |
| Accusé de lecture | Aucun (Twilio ne l'expose pas) |

Signature : `X-Twilio-Signature` = base64(HMAC-SHA1(Auth Token, URL + paramètres triés)). L'URL doit être **exactement**
celle saisie dans la console : la renseigner dans `TWILIO_WEBHOOK_URL`.

Mise en service (bac à sable, gratuit avec le crédit d'essai) :

1. Console Twilio → Messaging → Try it out → **Send a WhatsApp message** : chaque téléphone de test envoie
   `join <code>` au +1 415 523 8886 (une fois ; à refaire après 72 h sans message).
2. Onglet **Sandbox settings** : « When a message comes in » = `https://<domaine>/api/v1/whatsapp/twilio`, méthode **POST**.
3. `.env` du serveur : `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM=whatsapp:+14155238886`,
   `TWILIO_WEBHOOK_URL` (même adresse qu'au point 2), `WHATSAPP_SEL` ; redéployer l'API.
4. Écrire « start » depuis un téléphone inscrit. En cas de silence : Console → Monitor → Logs → **Errors** (11200 =
   webhook injoignable, 401 dans nos journaux = URL ou jeton différents).

Hors bac à sable, il faut un expéditeur WhatsApp à soi (numéro Twilio + profil Meta Business validé) : les messages
sont facturés par Twilio, à décider avant le pilote. Une seule instance de l'API (`--workers 1`) : les choix numérotés et
les notes vocales à servir sont en mémoire.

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
