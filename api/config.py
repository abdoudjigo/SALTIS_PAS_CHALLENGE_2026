"""Paramètres de l'API, lus dans les variables d'environnement ou dans `.env`."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Parametres(BaseSettings):
    # env_ignore_empty : une variable laissée vide (« SMTP_PORT= », copiée de .env.example) prend la valeur par défaut
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    # Snowflake : mêmes variables que dbt. Les marts sont lus dans <database>.<schema_marts>.
    snowflake_account: str = ""
    snowflake_user: str = ""
    snowflake_password: SecretStr = SecretStr("")
    snowflake_role: str = "SYSADMIN"
    snowflake_warehouse: str = "SALTIS_WH"
    snowflake_database: str = "SALTIS"
    snowflake_schema_marts: str = "MARTS"
    # Résultats des modèles d'IA (ml/), chargés par ml/charger_snowflake.py. Facultatifs : absents, l'API sert les marts seuls.
    snowflake_schema_ml: str = "ML"

    # IA vocale (wolof) : Space Hugging Face voix/space/ (ex. « akai/assaman-suuf-voix ») ; vide = voix wolof désactivée
    voix_space: str = ""
    hf_token: SecretStr = SecretStr("")
    # Service « voix » séparé (deploy/Dockerfile.voix), ex. http://voix:8090 ; vide = synthèse dans l'API si torch est
    # installé (développement). En production, la voix ne tourne plus dans l'API (audit, constat ARC-02).
    voix_service_url: str = ""
    # Délai d'attente d'une synthèse par le service (s) : au-delà, 503 et le texte wolof reste affiché
    voix_service_delai_s: float = Field(90, gt=0, le=170)
    # Questions posées à la voix (POST /voix/texte, /voix/question). Ouvertes par défaut depuis que l'assistant de la
    # scène s'en sert (audit BE-02 : « rouvrir quand un client existe ») ; false coupe l'assistant.
    voix_questions: bool = True

    # Explications des exports PDF : API compatible OpenAI. Par défaut Groq, offre gratuite (clé sur console.groq.com),
    # modèle « production » ; vide = génération IA désactivée (repères de lecture sans IA).
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-120b"

    # Serveur (python -m api)
    api_host: str = "127.0.0.1"
    api_port: int = 8080

    # Redis, optionnel : vide = cache en mémoire, rechargé depuis Snowflake à chaque démarrage.
    redis_url: str = ""
    redis_prefixe: str = "saltis"
    cache_versions_conservees: int = Field(2, ge=1, description="Version active + versions précédentes gardées pour le retour arrière")
    cache_ttl_version_s: float = Field(2.0, ge=0, description="Durée pendant laquelle un worker garde en mémoire le nom de la version active")
    cache_duree_verrou_s: int = Field(900, ge=30)
    prechargement_au_demarrage: bool = True

    # HTTP
    api_admin_token: SecretStr = SecretStr("")
    # CORS : « * » pour le développement ; en production le site et l'API ont la même origine (docker-compose.prod.yml : []).
    cors_origines: list[str] = ["*"]
    http_max_age_s: int = 60
    # Documentation interactive (/docs, /redoc, /openapi.json) : coupée en production (API_DOCS=false)
    api_docs: bool = True

    # Sécurité : débit par adresse IP et par minute (0 = sans limite), taille des corps JSON
    limite_requetes_par_minute: int = Field(1200, ge=0)
    limite_voix_texte_par_minute: int = Field(60, ge=0)
    limite_voix_synthese_par_minute: int = Field(20, ge=0, description="Reconnaissance et synthèse vocales (coûteuses)")
    # Voix française des guides (Piper) : une requête par phrase, les phrases déjà dites sont servies depuis le cache
    limite_voix_francais_par_minute: int = Field(120, ge=0)
    limite_llm_par_minute: int = Field(5, ge=0, description="Rédaction d'explications IA pour les exports PDF")
    limite_admin_par_minute: int = Field(10, ge=0)
    taille_max_json_octets: int = Field(64 * 1024, ge=1024)

    # Avis ONG envoyés par e-mail (POST /avis). Une variable vide = envoi indisponible (503), l'API continue.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    avis_destinataire: str = ""
    # Bot WhatsApp (API WhatsApp Cloud de Meta, en direct : docs/technique/bot-whatsapp.md). Il est actif seulement si les
    # quatre premières valeurs sont remplies ; sinon la route du webhook répond 404.
    whatsapp_verify_token: SecretStr = SecretStr("")    # choisi par l'équipe, recopié dans la console Meta (vérification)
    whatsapp_app_secret: SecretStr = SecretStr("")      # « App secret » de l'application Meta : signature des messages reçus
    whatsapp_access_token: SecretStr = SecretStr("")    # jeton d'accès permanent (utilisateur système Meta Business)
    whatsapp_phone_number_id: str = ""                  # identifiant du numéro dédié (pas le numéro lui-même)
    whatsapp_graph_url: str = "https://graph.facebook.com/v21.0"
    # Ou bien par Twilio (docs/technique/bot-whatsapp.md, « Twilio ») : actif si les trois premières valeurs sont remplies.
    # Twilio est prioritaire quand les deux passerelles sont configurées.
    twilio_account_sid: str = ""                        # « Account SID » (AC…), console Twilio
    twilio_auth_token: SecretStr = SecretStr("")        # « Auth Token » : envoi, téléchargement des médias, signature reçue
    twilio_whatsapp_from: str = ""                      # numéro expéditeur, ex. whatsapp:+14155238886 (bac à sable)
    # Adresse publique exacte du webhook, telle que saisie dans la console Twilio (la signature porte sur elle).
    # Vide = reconstruite depuis la requête (X-Forwarded-Proto). Sert aussi à l'adresse des notes vocales envoyées.
    twilio_webhook_url: str = ""
    twilio_api_url: str = "https://api.twilio.com/2010-04-01"
    # Sel du hachage des numéros (statistiques, mémoire de conversation) : sans lui, un numéro haché se retrouve en
    # essayant tous les numéros. Vide = le secret de l'application Meta (ou le jeton Twilio) sert de sel.
    whatsapp_sel: SecretStr = SecretStr("")
    # Journal des questions sans réponse (sans numéro) et statistiques (numéro haché), relus chaque semaine par l'équipe
    whatsapp_journal_dossier: str = "whatsapp"
    whatsapp_conservation_jours: int = Field(90, ge=1, description="Durée de conservation du journal et des statistiques")
    limite_whatsapp_par_minute: int = Field(12, ge=0, description="Messages traités par numéro et par minute")
    voix_cache_max_fichiers: int = Field(400, ge=0, description="Voix gardées sur disque (au-delà, la voix n'est plus enregistrée)")


@lru_cache
def parametres() -> Parametres:
    return Parametres()
