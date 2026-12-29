package com.backpackoder.pocketgeist.pocketgeist

/**
 * La politique des actions de Pocketgeist (lot 2 de la relecture de sécurité, 01/12/2026). Chaque nom d'action que le
 * dispatcher accepte a ici UNE catégorie, et une seule porte (ActionDispatcher.controler) applique les règles de cette
 * catégorie, pour toutes les liaisons (serveur local HTTP, WebSocket local, connecteur, assistant de l'appli).
 * Refus par défaut : un nom absent de la table est refusé avant tout le reste ; une action ajoutée au dispatcher sans
 * être classée ici, ou un autre nom d'une action existante, ne passe donc jamais à côté de l'accord ni des protections.
 * Sans Android : testé dans PolitiqueTest.
 */
object Politique {
    enum class Categorie {
        /** Ni accord ni écran : version, ping, journal, suivi de la séance (début, fin, annonce, état, réponses…). */
        TECHNIQUE,
        /** Accord de la séance, sans lire ni toucher l'écran (une question, l'heure, le presse-papiers lu, la bulle des éléments…). */
        ACCORD,
        /** Des informations de la personne hors de l'écran (ses applis, les sessions de son navigateur) : accord, et jamais en pause. */
        DONNEES,
        /** Lit l'écran (capture, arbre) : accord + Pilotage.refusLecture ; ensuite, les touchers de la personne comptent. */
        LECTURE,
        /** Lit l'état du téléphone (appli devant, champ actif) : accord + Pilotage.refusLecture. */
        LECTURE_ETAT,
        /** Geste qui dépend de ce qui est affiché : accord + toutes les protections ; après une pause, l'IA relit l'écran d'abord. */
        GESTE,
        /** Agit sans viser un endroit de l'écran (ouvrir ou arrêter une appli, une intention, écrire le presse-papiers) :
         *  accord + toutes les protections, sans la relecture après une pause. */
        ACTION,
        /** Installe des applis (télécharge un APK) : comme ACTION, jamais par le serveur local HTTP. */
        INSTALLATION,
        /** Les fichiers du téléphone (lister, copier, supprimer) : accord + le réglage de chacun (Fichiers.permis). */
        FICHIERS,
        /** Agit dans une page du navigateur intégré que personne ne voit : accord, pause et arrêt ; l'écran reste à la personne. */
        PAGE_CACHEE,
        /** Un réglage de Pocketgeist : seulement la liaison locale, depuis le serveur local HTTP, avec « réglages » accordé. */
        REGLAGE_POCKETGEIST,
        /** Toujours refusé : écrire ou envoyer des fichiers, les anciennes routes ; changer les liaisons de Pocketgeist (connecteur, distant). */
        REFUSE,
        /** Traité par le connecteur (Connecteur.executer) avant le dispatcher : refusé s'il arrive jusqu'au dispatcher. */
        CONNECTEUR_SEUL,
    }

    /** Par où l'action peut arriver. */
    enum class Liaisons { TOUTES, HTTP_SEUL, SANS_HTTP }

    /** La règle d'une action : sa catégorie, ses liaisons, et le droit (réglage de Protections) qu'elle demande en plus. */
    data class Regle(val categorie: Categorie, val liaisons: Liaisons = Liaisons.TOUTES, val droit: String? = null)

    /** Les autres noms d'une même action : ramenés au nom principal avant tout, pour que chaque règle ne connaisse qu'un nom. */
    val AUTRES_NOMS: Map<String, String> = mapOf(
        "input" to "keyboard/input",
        "key" to "keyboard/key",
        "clear" to "keyboard/clear",
        "overlay_offset" to "overlay/offset",
        "overlay/is-visible" to "overlay/visible",
    )

    const val DROIT_PRESSE_PAPIERS = "presse_papiers_ia"
    const val DROIT_ARRET_APPLIS = "arret_applis_ia"

    private val T = Regle(Categorie.TECHNIQUE)
    private val A = Regle(Categorie.ACCORD)
    private val D = Regle(Categorie.DONNEES)
    private val G = Regle(Categorie.GESTE)
    private val R = Regle(Categorie.REFUSE)
    private val F = Regle(Categorie.FICHIERS)
    private val C = Regle(Categorie.CONNECTEUR_SEUL)
    private val LECTURE_HTTP = Regle(Categorie.LECTURE, Liaisons.HTTP_SEUL)

    /** La table : chaque nom principal accepté, et sa règle. Tout nom absent est refusé (INCONNU). */
    val POLITIQUE: Map<String, Regle> = mapOf(
        // sans accord ni écran
        "version" to T, "ping" to T, "journal" to T,
        "session/start" to T, "session/end" to T, "session/etat" to T, "session/messages" to T, "session/annonce" to T,
        "session/a_toi" to T, "session/autoriser" to T, "session/droit_etat" to T, "session/question_etat" to T,
        "session/question_retirer" to T,
        // le navigateur du cloud, pour l'assistant de l'appli : c'est lui qui demande son propre accord
        "cloud/appel" to Regle(Categorie.TECHNIQUE, Liaisons.HTTP_SEUL),
        "connecteur/code" to T, "connecteur/resultat" to T,
        // accord de la séance, rien à l'écran (session/question peut être la première demande d'une séance)
        "session/question" to A, "session/reponse" to A, "connecteur/demander" to A, "time" to A,
        "overlay/offset" to A, "overlay/set-visible" to A, "overlay/visible" to A, "socket_port" to R, // change le port du serveur de Pocketgeist : un réglage, jamais par l'IA (01/12/2026)
        "clipboard/get" to Regle(Categorie.ACCORD, droit = DROIT_PRESSE_PAPIERS),
        // lire l'écran ; les formes GET du serveur local seulement par HTTP (state/liste = GET /state, éléments à plat)
        "screenshot" to Regle(Categorie.LECTURE), "state" to Regle(Categorie.LECTURE),
        "state_full" to LECTURE_HTTP, "state/liste" to LECTURE_HTTP, "a11y_tree" to LECTURE_HTTP, "a11y_tree_full" to LECTURE_HTTP,
        "phone_state" to Regle(Categorie.LECTURE_ETAT, Liaisons.HTTP_SEUL),
        // gestes à l'écran
        "tap" to G, "click" to G, "swipe" to G, "gesture" to G, "global" to G, "set_text" to G,
        "keyboard/input" to G, "keyboard/key" to G, "keyboard/clear" to G,
        // actions hors d'un endroit de l'écran
        "app" to Regle(Categorie.ACTION), "intent" to Regle(Categorie.ACTION),
        "app/stop" to Regle(Categorie.ACTION, droit = DROIT_ARRET_APPLIS),
        "clipboard/set" to Regle(Categorie.ACTION, droit = DROIT_PRESSE_PAPIERS),
        "install" to Regle(Categorie.INSTALLATION, Liaisons.SANS_HTTP),
        // fichiers : lister, copier, supprimer (chacun son réglage) ; l'espace de stockage avec l'accord seulement
        "fichiers/lister" to F, "fichiers/copier" to F, "fichiers/supprimer" to F, "files/list" to F, "files/download" to F,
        "fichiers/espace" to D, "packages" to D,
        // le navigateur intégré : lire la liste avec l'accord ; l'ouvrir comme on ouvre une appli (toutes les protections)
        "navigateur/liste" to D, "navigateur/ouvrir" to Regle(Categorie.ACTION),
        // y travailler sans prendre l'écran (29/12/2026) : ses protections sont dans NavigateurFond ; montrer la page prend l'écran
        "navigateur/fond" to Regle(Categorie.PAGE_CACHEE), "navigateur/montrer" to Regle(Categorie.ACTION),
        // réglages de Pocketgeist
        "reglages/websocket" to Regle(Categorie.REGLAGE_POCKETGEIST, Liaisons.HTTP_SEUL),
        "reglages/connecteur" to R, "reglages/distant" to R,
        // toujours fermés, sous tous leurs noms (les anciennes routes « -desactive » appelaient encore l'écriture)
        "files/upload" to R, "files/delete" to R, "files/fetch" to R, "files/push" to R,
        "files/upload-desactive" to R, "files/delete-desactive" to R, "files/fetch-desactive" to R, "files/push-desactive" to R,
        // traités par le connecteur avant le dispatcher
        "distant/etat" to C, "distant/appel" to C, "liaison/confirmer" to C,
    )

    /** Les demandes GET du serveur local : chemin (sans « / » ni paramètres) → nom de l'action. Les autres chemins GET sont refusés. */
    val ROUTES_GET: Map<String, String> = mapOf(
        "screenshot" to "screenshot", "clipboard/get" to "clipboard/get", "ping" to "ping",
        "a11y_tree_full" to "a11y_tree_full", "a11y_tree" to "a11y_tree", "state_full" to "state_full",
        "state" to "state/liste", "phone_state" to "phone_state", "version" to "version", "packages" to "packages",
    )

    /** Les actions qui écrivent dans un champ : refusées dans un champ de mot de passe sans « mots de passe » accordé. */
    val SAISIES: Set<String> = setOf("keyboard/input", "keyboard/key", "set_text", "clipboard/set")
    /** Les gestes qui peuvent appuyer sur le bouton d'une page de connexion. */
    val GESTES_CONNEXION: Set<String> = setOf("tap", "click", "keyboard/key", "swipe", "gesture", "global", "keyboard/input")
    /** Les gestes qui peuvent actionner un bouton d'envoi, de paiement, de suppression ou de publication (ou Entrée). */
    val GESTES_ENVOI: Set<String> = setOf("tap", "click", "swipe", "gesture", "keyboard/key", "global", "keyboard/input")

    /** Le nom principal d'une action : sans « /action/ », « action. », « / » ni paramètres, autres noms ramenés au principal. */
    fun normaliser(action: String): String {
        val nom = action.substringBefore('?').removePrefix("/action/").removePrefix("action.").removePrefix("/")
        return AUTRES_NOMS[nom] ?: nom
    }

    /** La règle de l'action, ou null : action inconnue, refusée. */
    fun regle(action: String): Regle? = POLITIQUE[normaliser(action)]

    /** La catégorie de l'action, ou null : action inconnue, refusée. */
    fun categorie(action: String): Categorie? = regle(action)?.categorie

    /** Pas d'accord de la séance à demander (et la demande n'ouvre pas de séance). */
    fun sansAccord(c: Categorie): Boolean =
        c == Categorie.TECHNIQUE || c == Categorie.REGLAGE_POCKETGEIST || c == Categorie.REFUSE || c == Categorie.CONNECTEUR_SEUL

    /** Toujours refusée, quels que soient l'accord et les droits. */
    fun toujoursRefusee(c: Categorie): Boolean = c == Categorie.REFUSE || c == Categorie.CONNECTEUR_SEUL

    /** L'action agit sur le téléphone : toutes les protections des gestes s'appliquent (pause, écrans protégés, applis interdites…). */
    fun agit(c: Categorie): Boolean = c == Categorie.GESTE || c == Categorie.ACTION || c == Categorie.INSTALLATION

    /** Après une pause, l'IA doit relire l'écran avant cette action (elle dépend de ce qui est affiché). */
    fun relireApresPause(c: Categorie): Boolean = c == Categorie.GESTE

    /** L'action lit l'écran ou l'état du téléphone : Pilotage.refusLecture s'applique. */
    fun lit(c: Categorie): Boolean = c == Categorie.LECTURE || c == Categorie.LECTURE_ETAT

    /** Rend à l'IA quelque chose de la personne : en pause, la réponse déjà prête ne part pas non plus (29/12/2026). */
    fun rendDesDonnees(r: Regle): Boolean = lit(r.categorie) || r.categorie == Categorie.DONNEES || r.droit == DROIT_PRESSE_PAPIERS && r.categorie == Categorie.ACCORD

    /** L'action peut-elle arriver par cette liaison ? */
    fun liaisonPermise(r: Regle, http: Boolean): Boolean = when (r.liaisons) {
        Liaisons.TOUTES -> true
        Liaisons.HTTP_SEUL -> http
        Liaisons.SANS_HTTP -> !http
    }

    /** Le refus d'une action inconnue. */
    fun refusInconnue(action: String): String =
        "INCONNU: action inconnue de Pocketgeist (${action.take(60)}) ; elle est refusée. Utilise une action de la liste de l'outil."
}
