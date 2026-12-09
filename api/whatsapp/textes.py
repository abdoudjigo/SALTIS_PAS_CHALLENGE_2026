"""Phrases fixes du bot WhatsApp, en français et en wolof.

Toutes les phrases wolof sont À FAIRE RELIRE par un locuteur avant le pilote (cahier des charges, section 5).
Phrases courtes, une idée ; emojis repères (🌧️ pluie, 🌱 semis) ; aucun lien obligatoire.
"""

FR, WO = "fr", "wo"


def t(langue: str | None, fr: str, wo: str) -> str:
    return wo if langue == WO else fr


ACCUEIL = (
    "👋 Dalal ak jàmm ci Assaman & Suuf ! / Bienvenue sur Assaman & Suuf !\n\n"
    "Maa ngi tontu ci taw bi, ji gi, tool yi ak ndawal yi ci sa departemaa.\n"
    "Je réponds sur la pluie, les semis, les cultures et les engrais de votre département.\n\n"
    "Ban làkk nga bëgg ? / Quelle langue préférez-vous ?"
)
BOUTONS_LANGUE = [("langue:wo", "Wolof"), ("langue:fr", "Français")]

AVIS = {
    FR: ("ℹ️ Ce service est gratuit. Votre numéro sert seulement à vous répondre : il n'est ni affiché ni transmis. "
         "Certaines questions libres sont rédigées par un service d'IA externe (hors du Sénégal) qui reçoit le texte de la "
         "question seulement, jamais votre numéro. Écrivez « supprime mes données » pour tout effacer."),
    WO: ("ℹ️ Liggéey bii dafa ñàkk pay. Sa nimero, dañu koy jëfandikoo rekk ngir tontu la : kenn du ko gis. "
         "Yenn laaj yi, benn IA bu nekk ci biti Senegaal moo leen di bind : laaj bi rekk lañu ko yónnee, du sa nimero. "
         "Bindal « far sama xibaar » ngir far lépp."),
}

LANGUE_CHOISIE = {FR: "✅ Je vous réponds en français.", WO: "✅ Dinaa la tontu ci wolof."}

MENU_CORPS = {
    FR: "Que voulez-vous savoir ? Touchez « Menu » ou tapez un numéro (1 à 9).",
    WO: "Lan nga bëgg xam ? Bësal « Menu » walla bindal benn nimero (1 ba 9).",
}
MENU_BOUTON = {FR: "Menu", WO: "Menu"}
# (identifiant, titre ≤ 24 caractères, description ≤ 72)
MENU = {
    FR: [("m1", "🌧️ La saison qui vient", "Pluie attendue, saison sèche ou humide"),
         ("m2", "🌱 Quand semer", "Période conseillée par culture"),
         ("m3", "🌾 Quelle culture", "Cultures adaptées et récolte attendue"),
         ("m4", "🧮 Mes besoins", "Semences et engrais pour votre surface"),
         ("m5", "⚠️ Alerte récolte", "Départements où la récolte peut chuter"),
         ("m6", "📰 Bulletin ANACIM", "Le dernier bulletin agrométéo"),
         ("m7", "📍 Changer de lieu", "Votre département"),
         ("m8", "🗣️ Wolof / Français", "Langue des réponses"),
         ("m9", "🔊 Réponse vocale", "Réponse parlée en wolof (oui / non)")],
    WO: [("m1", "🌧️ Nawet bi", "Taw bi ñu xaar"),
         ("m2", "🌱 Kañ laa wara ji", "Jamono ji gën ci benn tool"),
         ("m3", "🌾 Ban tool", "Tool yi gën ak ngóob mi ñu xaar"),
         ("m4", "🧮 Li ma soxla", "Jiwu ak ndawal ngir sa tool"),
         ("m5", "⚠️ Ngóob mi", "Departemaa yu ngóob mi mën a wàññiku"),
         ("m6", "📰 Bulletin ANACIM", "Bulletin bu mujj bi"),
         ("m7", "📍 Soppi bérab bi", "Sa departemaa"),
         ("m8", "🗣️ Wolof / Farañse", "Làkk wi"),
         ("m9", "🔊 Tontu ak baat", "Tontu bu ñuy wax ci wolof")],
}
PIED = {FR: "0️⃣ Menu : tapez 0", WO: "0️⃣ Menu : bindal 0"}

CULTURES = [("ARACHIDE", "Arachide", "Gerte"), ("MIL (SOUNA)", "Mil", "Dugub"), ("SORGHO", "Sorgho", "Basi"),
            ("MAÏS", "Maïs", "Mboq"), ("NIÉBÉ", "Niébé", "Ñebbe"), ("RIZ (IRRIGUÉ)", "Riz", "Malo"),
            ("SÉSAME", "Sésame", "Beref"), ("COTON", "Coton", "Koton"), ("MANIOC", "Manioc", "Ñambi"),
            ("PASTÈQUE", "Pastèque", "Xaal")]
QUELLE_CULTURE = {FR: "🌱 Pour quelle culture ?", WO: "🌱 Ban tool ?"}
QUEL_BESOIN = {
    FR: "🧮 Quelle culture et combien d'hectares ? Exemple : « mil 2 ha ».",
    WO: "🧮 Ban tool te ñaata ektaar ? Misaal : « dugub 2 ektaar ».",
}

DEMANDER_LIEU = {
    FR: "📍 Pour quel département ? Écrivez son nom (exemple : Kaolack) ou partagez votre position.",
    WO: "📍 Ban departemaa ? Bindal turam (misaal : Kaolack) walla yónnee sa bérab.",
}
LIEU_INCONNU = {
    FR: "Je ne connais pas ce département. Écrivez par exemple « Kaolack », « Kolda » ou « Louga », ou partagez votre position.",
    WO: "Xamuma departemaa boobu. Bindal ni « Kaolack », « Kolda » walla « Louga », walla yónnee sa bérab.",
}
HORS_SENEGAL = {
    FR: "Cette position est hors du Sénégal. Écrivez le nom de votre département.",
    WO: "Bérab boobu nekkul ci Senegaal. Bindal turu sa departemaa.",
}


def lieu_enregistre(langue: str | None, nom: str) -> str:
    return t(langue, f"📍 Lieu enregistré : {nom}.", f"📍 Bérab bi : {nom}.")


def confirmer_lieu(langue: str | None, nom: str) -> str:
    return t(langue, f"🎙️ J'ai compris « {nom} ». C'est bien ce département ?", f"🎙️ Dégg naa « {nom} ». Moo di sa departemaa ?")


BOUTONS_OUI_NON = {FR: [("lieu:oui", "Oui"), ("lieu:non", "Non")], WO: [("lieu:oui", "Waaw"), ("lieu:non", "Déedéet")]}

# Décision 5 : pas de relais humain, une phrase fixe, la question est journalisée sans numéro
PRISE_EN_COMPTE = {
    FR: "Nous ne pouvons pas répondre à cette question pour le moment, mais votre demande est bien prise en compte.",
    WO: "Mënuñu tontu laaj bii léegi, waaye sa laaj bi agsi na, dañu koy sàmm.",
}
COUVERTURE = {
    FR: "Je réponds sur la saison des pluies, la date de semis, la culture à choisir, les semences et engrais, "
        "les alertes récolte et les bulletins de l'ANACIM.",
    WO: "Maa ngi tontu ci nawet bi, ji gi, tool yi, jiwu ak ndawal yi, ngóob mi ak bulletin yu ANACIM.",
}
REFORMULER = {
    FR: "Je n'ai pas compris. Pouvez-vous reformuler ? Par exemple : « Quand semer l'arachide à Kaolack ? » "
        "ou « Comment sera la saison à Kolda ? »",
    WO: "Dégguma. Mën nga ko waxaat ? Misaal : « Kañ laa wara ji gerte ci Kaolack ? » walla « Nawet bi, naka lay mel ci Kolda ? »",
}

ANNEE_TROP_LOIN = {
    FR: "Les prévisions s'arrêtent en 2035 : au-delà, aucune donnée ne permet de dire comment sera la pluie.",
    WO: "Xibaar yi yem nañu ci 2035 : ci ginnaaw, kenn mënul wax naka la taw bi di mel.",
}
ANNEE_TROP_TOT = {
    FR: "Les données de pluie commencent en 1981.",
    WO: "Xibaar yu taw yi, 1981 lañu tàmbalee.",
}

EFFACE = {
    FR: "🗑️ Vos données sont effacées : lieu, langue et statistiques liées à votre numéro. "
        "Les questions déjà enregistrées ne contiennent pas votre numéro.",
    WO: "🗑️ Far nanu sa xibaar yi : bérab bi, làkk wi ak li ñu denc ci sa nimero. Laaj yi ñu denc amuñu sa nimero.",
}

VOIX_OUI = {
    FR: "🔊 Réponse vocale activée : je joins une note vocale en wolof à mes réponses. Elle peut arriver une minute après "
        "le texte et consomme plus de données. Menu 9 pour l'arrêter.",
    WO: "🔊 Dinaa la yónnee tontu bu ñuy wax ci wolof. Mën na yàgg ba benn simili te dafay lekk xaalis bu internet bi. "
        "Menu 9 ngir taxawal ko.",
}
VOIX_NON = {FR: "🔇 Réponse vocale arrêtée : texte seulement.", WO: "🔇 Taxawal naa baat bi : bind rekk."}

# Notes vocales
ECOUTE = {FR: "🎙️ J'écoute votre message…", WO: "🎙️ Maa ngi déglu sa kàddu…"}
RIEN_ENTENDU = {
    FR: "🎙️ Je n'ai rien entendu. Parlez près du téléphone, ou écrivez votre question.",
    WO: "🎙️ Dégguma dara. Waxal ci wetu telefon bi, walla bindal sa laaj.",
}
AUDIO_ILLISIBLE = {
    FR: "🎙️ Je n'arrive pas à lire cette note vocale. Réessayez, ou écrivez votre question.",
    WO: "🎙️ Mënuma déglu kàddu gii. Jéemaatal, walla bindal sa laaj.",
}
VOIX_OCCUPEE = {
    FR: "🎙️ Beaucoup de notes vocales en ce moment. Réessayez dans une minute, ou écrivez votre question.",
    WO: "🎙️ Kàddu yi bare nañu léegi. Jéemaatal ci benn simili, walla bindal sa laaj.",
}
VOIX_INDISPONIBLE = {
    FR: "🎙️ Les notes vocales ne sont pas disponibles pour le moment. Écrivez votre question.",
    WO: "🎙️ Mënuma déglu kàddu yi léegi. Bindal sa laaj.",
}
ENTENDU = {FR: "🎙️ J'ai entendu : « {} »", WO: "🎙️ Dégg naa : « {} »"}

TYPE_NON_GERE = {
    FR: "Je comprends le texte, les notes vocales et la position partagée. Écrivez votre question, ou tapez 0 pour le menu.",
    WO: "Maa ngi dégg bind, kàddu ak bérab bu ñu yónnee. Bindal sa laaj, walla bindal 0 ngir menu bi.",
}
INDISPONIBLE = {
    FR: "Le service est momentanément indisponible. Réessayez dans quelques minutes.",
    WO: "Liggéey bi dafa taxaw ab diir. Jéemaatal ci ay simili.",
}

EMOJIS = {"saison": "🌧️", "semis": "🌱", "culture": "🌾", "besoins": "🧮", "alerte": "⚠️", "bulletin": "📰", "libre": "📰"}
