package com.backpackoder.pocketgeist.service

import com.backpackoder.pocketgeist.api.ApiHandler
import com.backpackoder.pocketgeist.api.ApiResponse
import com.backpackoder.pocketgeist.pocketgeist.Politique
import org.json.JSONArray
import org.json.JSONObject

/**
 * Dispatches actions (tap, swipe, etc.) to the appropriate handler.
 * Used by both HTTP (SocketServer) and WebSocket (PortalWebSocketServer) layers
 * to ensure consistent behavior and avoid code duplication.
 */
class ActionDispatcher(
    private val apiHandler: ApiHandler,
    private val maxBase64UploadBytes: Long = MAX_BASE64_UPLOAD_BYTES,
) {

    companion object {
        private const val DEFAULT_SWIPE_DURATION_MS = 300
        private const val MAX_BASE64_UPLOAD_BYTES = 16L * 1024L * 1024L
    }

    enum class Origin {
        HTTP,
        WEBSOCKET_LOCAL,
        WEBSOCKET_REVERSE,
    }


    private fun estimateDecodedBase64Size(base64: String): Long {
        val normalized = base64.filterNot(Char::isWhitespace)
        if (normalized.isEmpty()) return 0L
        val padding =
            when {
                normalized.endsWith("==") -> 2
                normalized.endsWith("=") -> 1
                else -> 0
            }
        return ((normalized.length.toLong() + 3L) / 4L) * 3L - padding
    }

    private fun decodeUtf8Base64(base64: String): String? {
        return try {
            val decoded = android.util.Base64.decode(base64, android.util.Base64.DEFAULT)
            String(decoded, Charsets.UTF_8)
        } catch (_: Exception) {
            null
        }
    }

    /**
     * Dispatch a command based on the action name and parameters.
     *
     * @param action The action/endpoint name (e.g. "tap", "swipe", "/action/tap")
     * @param params The JSON parameters for the action
     * @return ApiResponse result
     */
    fun dispatch(
        action: String,
        params: JSONObject,
        origin: Origin = Origin.WEBSOCKET_LOCAL,
        requestId: Any? = null,
    ): ApiResponse {
        // Pocketgeist : un seul nom par action (sans préfixe, sans paramètres, autres noms ramenés au principal), puis la
        // table Politique : un nom inconnu est refusé avant tout le reste (refus par défaut, lot 2 de la relecture du 01/12/2026)
        val nom = Politique.normaliser(action)
        val regle = Politique.POLITIQUE[nom]
        val debut = android.os.SystemClock.elapsedRealtime()
        val r = if (regle == null) ApiResponse.Error(Politique.refusInconnue(nom))
            else controler(nom, regle, params, origin) ?: executer(nom, params).let { lu ->
                // la pause est arrivée pendant la lecture (elle dure jusqu'à une seconde) : rien ne part (29/12/2026)
                if (Politique.rendDesDonnees(regle) || nom == "fichiers/lister") refusPause() ?: lu else lu
            }
        // journal de diagnostic : nom de l'action, durée, réussite ou erreur ; jamais l'écran ni le texte (le lire n'est pas noté)
        if (nom !in setOf("journal", "session/etat", "session/messages", "ping", "version", "session/annonce", "session/question_etat")) {
            val erreur = (r as? ApiResponse.Error)?.message
            val sessionJournal = com.backpackoder.pocketgeist.pocketgeist.Pilotage.sessionRequete.get() ?: params.optString("_seance")
            if (!com.backpackoder.pocketgeist.pocketgeist.Journal.memeAttente(nom, sessionJournal, erreur, android.os.SystemClock.elapsedRealtime()))
            com.backpackoder.pocketgeist.pocketgeist.Journal.note("action", "action" to nom.take(60), "origine" to origin.name,
                "seance" to params.optString("_seance").take(6).ifBlank { null },
                "ms" to (android.os.SystemClock.elapsedRealtime() - debut), "ok" to (erreur == null), "erreur" to erreur)
        }
        return r
    }

    /** L'identifiant de l'IA qui appelle : l'en-tête en HTTP (« ? » sans en-tête), le paramètre ajouté par les autres liaisons sinon. */
    private fun sessionDe(params: JSONObject): String =
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.sessionRequete.get()?.ifBlank { "?" } ?: params.optString("_seance")

    private val placesAttente = java.util.concurrent.Semaphore(3) // 8 requêtes à la fois au serveur local : il en reste pour les autres

    /**
     * L'accord, pour le serveur local : tant que la personne n'a pas répondu, la requête attend ici (20 s au plus) au lieu
     * d'être refusée et rappelée toutes les 2 s (565 rappels en 22 min sur un téléphone, le 22/12/2026).
     */
    private fun attendreAccord(s: PocketgeistAccessibilityService, seance: String): String? {
        val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
        var reponse = pilote.accord(s, seance) ?: return null
        if (!reponse.startsWith(pilote.ATTENTE_ACCORD) || !placesAttente.tryAcquire()) return reponse
        try {
            val fin = android.os.SystemClock.elapsedRealtime() + 20_000L
            while (reponse.startsWith(pilote.ATTENTE_ACCORD) && android.os.SystemClock.elapsedRealtime() < fin) {
                Thread.sleep(250)
                reponse = pilote.accord(s, seance) ?: run {
                    val limite = android.os.SystemClock.elapsedRealtime() + 3_000L // ✓ touché dans une notification : le volet se referme
                    while (pilote.voletSysteme(s) && android.os.SystemClock.elapsedRealtime() < limite) Thread.sleep(150)
                    return null
                }
            }
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt() // le serveur s'arrête
        } finally {
            placesAttente.release()
        }
        return reponse
    }

    /**
     * La porte unique : les règles de la catégorie de l'action (Politique), pour toutes les liaisons. null = l'action peut
     * s'exécuter ; sinon le refus à renvoyer à l'IA. Le serveur local HTTP passe aussi par ici (plus de contrôles à part).
     */
    private fun controler(nom: String, regle: Politique.Regle, params: JSONObject, origin: Origin): ApiResponse.Error? {
        val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
        val categorie = regle.categorie
        val http = origin == Origin.HTTP
        // par où l'action arrive : install jamais par HTTP, la liaison locale et les formes GET seulement par HTTP
        if (!Politique.liaisonPermise(regle, http)) return ApiResponse.Error(when (nom) {
            "install" -> "Install is only supported over WebSocket"
            "reglages/websocket" -> REGLAGES_POCKETGEIST
            else -> Politique.refusInconnue(nom)
        })
        // toujours fermées, sans même demander l'accord
        if (Politique.toujoursRefusee(categorie)) return ApiResponse.Error(when {
            nom.startsWith("files/") -> FICHIERS_FERMES
            nom.startsWith("reglages/") -> REGLAGES_POCKETGEIST
            else -> "PROTEGE: « $nom » passe seulement par le connecteur, pas par cette liaison."
        })
        val service = PocketgeistAccessibilityService.getInstance()
        // l'espace libre et total sans séance, si la personne l'a permis (réglage éteint par défaut) : ni accord, ni bulle,
        // ni halo ; une IA qui a déjà sa séance garde la réponse complète (taille par appli)
        if (nom == "fichiers/espace" && service != null && com.backpackoder.pocketgeist.pocketgeist.Fichiers.espaceSansSeance(service) &&
            !pilote.aUneSeance(if (http) pilote.sessionRequete.get().orEmpty() else params.optString("_seance"))) {
            params.put("_sans_seance", true)
            return null
        }
        // l'accord de la séance (réglage « Avant que l'IA commence ») ; une IA à la fois
        if (!Politique.sansAccord(categorie)) {
            val seance = if (http) pilote.sessionRequete.get().orEmpty() else params.optString("_seance")
            // sans annonce de l'IA, la bulle dit quand même ce qu'elle veut faire (comme sur le PC)
            if (http) {
                if (seance.isBlank()) com.backpackoder.pocketgeist.pocketgeist.Journal.note("appel_sans_session", "chemin" to nom.take(60))
                val fond = nom == "navigateur/fond" || nom == "navigateur/liste"
                service?.let { pilote.raisonParDefaut(it.getString(if (fond) com.backpackoder.pocketgeist.R.string.pg_annonce_nav_fond else com.backpackoder.pocketgeist.R.string.pg_annonce_regarde)) }
            } else {
                (descriptionAuto(nom, params) ?: service?.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_regarde))?.let { pilote.raisonParDefaut(it) }
            }
            // le navigateur en arrière-plan pendant qu'une autre IA tient l'écran : sa propre séance (29/12/2026)
            if (categorie == Politique.Categorie.PAGE_CACHEE && service != null && pilote.occupeParUneAutre(seance)) {
                pilote.porteFond(service, seance)?.let { return ApiResponse.Error(it) }
                return null
            }
            service?.let { s -> (if (http) attendreAccord(s, seance) else pilote.accord(s, seance))?.let { return ApiResponse.Error(it) } }
            if (http) pilote.signalerDemande()
        }
        // un droit de Protections propre à l'action (presse-papiers, forcer l'arrêt d'applis)
        val droit = regle.droit ?: if (nom == "app" && params.optBoolean("stopBeforeLaunch", false)) Politique.DROIT_ARRET_APPLIS else null
        if (droit != null && service != null && !pilote.droitAccorde(service, droit))
            return ApiResponse.Error(if (droit == Politique.DROIT_ARRET_APPLIS) ARRET_APPLIS else PRESSE_PAPIERS)
        return when {
            Politique.agit(categorie) -> controlerGeste(nom, categorie, params, service)
            Politique.lit(categorie) -> {
                refusPause()?.let { return it }
                // je me sers de mon téléphone et elle ne tenait plus l'écran : elle me redemande la main avant de regarder
                if (categorie == Politique.Categorie.LECTURE) pilote.redemanderEcran()?.let { return ApiResponse.Error(it) }
                pilote.signalerDemande()
                // l'IA lit l'écran : à partir de là, mes touchers comptent (pas pour l'état du téléphone seul)
                if (categorie == Politique.Categorie.LECTURE) pilote.signalerEcranLu()
                // verrouillé, écran de Pocketgeist, volet du système, appli interdite : une seule règle pour toutes les liaisons
                pilote.refusLecture(service)?.let { return ApiResponse.Error(it) }
                if (nom == "screenshot") pilote.masquerPourCapture()
                null
            }
            categorie == Politique.Categorie.FICHIERS -> {
                refusPause()?.let { return it }
                pilote.signalerDemande()
                val c = service ?: return ApiResponse.Error("Accessibility service not available")
                val F = com.backpackoder.pocketgeist.pocketgeist.Fichiers
                val ancienne = nom.startsWith("files/")
                if (!ancienne) pilote.signalerSansEcran() // un outil sans écran : l'écran m'est rendu
                val cle = when (nom) { "fichiers/lister", "files/list" -> F.LISTER; "fichiers/supprimer" -> F.SUPPRIMER; else -> F.COPIER }
                val quoi = when (cle) { F.LISTER -> "lister les fichiers du téléphone"; F.SUPPRIMER -> "supprimer des fichiers du téléphone"; else -> "copier des fichiers du téléphone" }
                if (!F.permis(c, cle)) return ApiResponse.Error(if (ancienne) "FICHIERS_PROTEGES: réglage $cle désactivé." else
                    "FICHIERS_PROTEGES: l'utilisateur n'a pas autorisé l'IA à $quoi " +
                        "(Pocketgeist → Réglages → Protections). Propose de l'activer (telephone_autoriser ou action autoriser, reglage=$cle).")
                null
            }
            // le navigateur intégré en arrière-plan : l'écran reste à la personne (ni halo, ni pause quand elle touche)
            categorie == Politique.Categorie.PAGE_CACHEE -> {
                refusPause()?.let { return it }
                pilote.signalerDemande(); pilote.signalerSansEcran()
                service?.let { pilote.annoncerAuto(it.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_nav_fond)) }
                null
            }
            // la liaison locale (installation d'applis) : seulement avec « Laisser l'IA modifier les réglages »
            categorie == Politique.Categorie.REGLAGE_POCKETGEIST -> {
                val c = service ?: return ApiResponse.Error("Accessibility service not available")
                if (!pilote.reglagesAutorises(c)) ApiResponse.Error("REGLAGES: l'utilisateur n'a pas autorisé l'IA à modifier les réglages du téléphone " +
                    "(Pocketgeist → Réglages → Protections) ; explique-lui comment l'activer s'il le souhaite.") else null
            }
            categorie == Politique.Categorie.ACCORD -> { if (regle.droit != null) refusPause()?.let { return it }; pilote.signalerDemande(); null }
            categorie == Politique.Categorie.DONNEES -> { refusPause()?.let { return it }; pilote.signalerDemande(); null }
            categorie == Politique.Categorie.TECHNIQUE -> null
            // une catégorie sans règle ici : refusée (refus par défaut)
            else -> ApiResponse.Error(Politique.refusInconnue(nom))
        }
    }

    /** ⏸, « À toi », une question : l'IA attend. Vaut pour les gestes, les fichiers, le presse-papiers et la lecture de l'écran
     *  (avant le 27/12/2026, elle pouvait continuer à supprimer des fichiers et à regarder l'écran pendant une pause). */
    private fun refusPause(): ApiResponse.Error? {
        val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
        if (!pilote.enPause() || com.backpackoder.pocketgeist.pocketgeist.Tutoriel.enCours) return null
        pilote.signalerDemande() // halo et bulle restent visibles pendant l'attente
        return ApiResponse.Error(when (pilote.raisonPause) {
            "utilisateur" -> "PAUSE: l'utilisateur a repris la main ; attends qu'il appuie sur Reprendre"
            "manuelle" -> "PAUSE: l'utilisateur a mis le pilotage en pause ; attends qu'il reprenne"
            "a_toi" -> "PAUSE: l'utilisateur fait le geste que tu lui as demandé ; attends qu'il appuie sur ▶"
            "ecran" -> "PAUSE: la personne se sert de son écran ; la bulle lui redemande la main : attends son ▶"
            "question" -> "PAUSE: ta question attend la réponse de la personne"
            "arret" -> "STOPPED: l'utilisateur a arrêté le pilotage"
            else -> "PAUSE: le pilotage a été arrêté par l'utilisateur"
        })
    }

    /** Les protections de tout ce qui agit sur le téléphone (gestes, applis, intentions, presse-papiers, installation). */
    private fun controlerGeste(nomAction: String, categorie: Politique.Categorie, params: JSONObject, service: PocketgeistAccessibilityService?): ApiResponse.Error? {
        val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
        pilote.refusVerrou()?.let { return ApiResponse.Error(it) } // téléphone verrouillé : rien à faire à l'écran
        pilote.redemanderEcran()?.let { return ApiResponse.Error(it) } // je m'en sers : elle me redemande la main
        if (pilote.relire && !pilote.enPause() &&
            Politique.relireApresPause(categorie)) // seulement les gestes sur l'écran (pas une installation ni un fichier)
            return ApiResponse.Error("RELIS: la séance reprend après une pause pendant laquelle la personne a pu tout changer. Relis l'écran (telephone_ecran) et repars de ce que tu vois, pas de ton étape d'avant.")
        refusPause()?.let { return it }
        // quitter l'écran reste possible : retour, accueil, récentes, fermer le volet (15), ouvrir une autre appli
        val navigation = nomAction == "intent" || nomAction == "app" ||
            (nomAction == "global" && params.optInt("action", 0) in setOf(1, 2, 3, 15))
        // les applis que l'action toucherait (fenêtre active, sous les doigts en écran partagé, élément ou champ visé)
        val vises = if (service != null && !navigation) pilote.paquetsVises(service, nomAction, params, pointsDuGeste(nomAction, params)) else emptySet()
        // une demande de l'IA est dans les notifications (accord, droit…) : l'IA n'agit pas dans le volet, même avec « réglages »
        // accordé (elle pourrait y toucher « Autoriser » à la place de la personne ; 01/12/2026)
        if (service != null && !navigation && pilote.demandeNotifiee() && (pilote.voletSysteme(service) || "com.android.systemui" in vises))
            return ApiResponse.Error("PAUSE: ta demande attend la réponse de la personne (bulle ou notification) : tu n'agis pas dans le volet des notifications tant qu'elle n'a pas répondu. Attends sa réponse.")
        // les écrans de Pocketgeist ne se pilotent jamais par l'IA, même avec « réglages » accordé (relecture du 01/12/2026)
        if (service != null && !navigation && (pilote.ecranPocketgeistDevant(service) ||
                (service.packageName in vises && !com.backpackoder.pocketgeist.ui.NavigateurActivity.auPremierPlan)))
            return ApiResponse.Error("APPLI_PROTEGEE: c'est un écran de Pocketgeist (réglages, code, accord, question) : l'IA n'y agit jamais, quels que soient les droits accordés. " +
                "Quitte-le (retour, accueil). Pour un droit, utilise telephone_autoriser ou l'action autoriser ; pour le reste, demande à la personne (telephone_a_toi ou action a_toi).")
        if (service != null && nomAction == "app" && params.optString("package").ifBlank { params.optString("packageName") } == service.packageName)
            return ApiResponse.Error("APPLI_PROTEGEE: l'IA n'ouvre pas Pocketgeist. Pour un droit, utilise telephone_autoriser ou l'action autoriser ; sinon demande à la personne (a_toi).")
        // l'IA n'ouvre jamais les écrans de Pocketgeist par une intention (pocketgeist://code montre le code d'appairage) :
        // on regarde l'adresse lue et l'activité qui s'ouvrirait, pas le texte de la demande (« \/ » dans le JSON)
        if (service != null && nomAction == "intent" && pilote.intentionVersPocketgeist(service, params))
            return ApiResponse.Error("APPLI_PROTEGEE: les écrans de Pocketgeist (code, réglages) ne s'ouvrent pas par l'IA. Demande à la personne si c'est nécessaire.")
        if (!navigation && service != null && !pilote.reglagesAutorises(service) &&
            (pilote.ecranDeReglagesProtege(service) || vises.any { pilote.paquetDeReglages(it) })) {
            return ApiResponse.Error(
                "REGLAGES: l'utilisateur n'a pas autorisé l'IA à modifier les réglages du téléphone (ni le volet des notifications, les réglages rapides, le menu marche/arrêt) " +
                    "(Pocketgeist → Réglages → Protections). Demande-lui de le faire (a_toi), ou propose de l'activer (telephone_autoriser ou action autoriser, reglage=reglages_ia)."
            )
        }
        // Protections : applis interdites à l'IA (on peut seulement en sortir, pas les ouvrir)
        val interdite = if (service != null && !navigation) (listOfNotNull(service.rootInActiveWindow?.packageName?.toString()) + vises)
            .firstOrNull { pilote.paquetInterdit(service, it) } else null
        if (service != null && interdite != null) {
            return ApiResponse.Error("APPLI_PROTEGEE: l'utilisateur ne veut pas que tu agisses dans cette appli ($interdite). Si tu en as vraiment besoin, propose de l'autoriser (telephone_autoriser ou action autoriser, reglage=appli:$interdite). " +
                "Tu peux seulement en sortir (retour, accueil) ; demande-lui de faire lui-même ce qu'il y a à y faire.")
        }
        val cible = params.optString("package").ifBlank { params.optString("packageName") }
        // une adresse ou une action sans nom d'appli ouvre quand même une appli : on regarde laquelle (audit)
        val cibleReelle = cible.ifBlank { if (service != null && nomAction == "intent")
            pilote.appliDeLIntention(service, params) ?: "" else "" }
        if (service != null && nomAction in setOf("app", "intent") && cibleReelle.isNotBlank() &&
            pilote.paquetInterdit(service, cibleReelle)) {
            return ApiResponse.Error("APPLI_PROTEGEE: l'utilisateur ne veut pas que tu ouvres cette appli ($cibleReelle). Si tu en as vraiment besoin, propose de l'autoriser (telephone_autoriser ou action autoriser, reglage=appli:$cibleReelle).")
        }
        // Protections : installer des applis (l'installateur d'Android, ou l'action install qui télécharge un APK)
        if (service != null && !pilote.installAutorise(service) && (categorie == Politique.Categorie.INSTALLATION ||
                (!navigation && (pilote.ecranInstallation(service) || vises.any { pilote.paquetDInstallation(it) })))) {
            return ApiResponse.Error("PROTEGE: l'utilisateur n'a pas autorisé l'IA à installer ou désinstaller des applis. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=install_ia). " +
                "Demande-lui de le faire lui-même (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist ; ex. « appuie sur Installer »).")
        }
        // le champ visé par set_text n'a pas forcément le focus : on regarde aussi celui-là (audit du 05/11/2026)
        val champVise = if (service != null && nomAction == "set_text" && (params.optString("text").isNotBlank() || params.optString("id").isNotBlank()))
            com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.trouver(service, params.optString("text").ifBlank { null }, params.optString("id").ifBlank { null })?.let { com.backpackoder.pocketgeist.core.ChampSecret.est(it) } == true else false
        if (service != null && nomAction in Politique.SAISIES && !pilote.motsDePasseAutorises(service) &&
            (champVise || pilote.champMotDePasse(service))) {
            return ApiResponse.Error("PROTEGE: c'est un champ de mot de passe et l'utilisateur n'a pas autorisé l'IA à en taper. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=mdp_ia). " +
                "Demande-lui de le taper lui-même (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist).")
        }
        // coller à l'écran revient à lire le presse-papiers (29/12/2026) : même droit, par la touche comme par le bouton ; dans un
        // champ de mot de passe (droit vérifié juste au-dessus), rien ne s'affiche en clair
        if (service != null && !pilote.droitAccorde(service, Politique.DROIT_PRESSE_PAPIERS) && !pilote.champMotDePasse(service) &&
            (nomAction == "keyboard/key" && params.optInt("key_code", 0) in com.backpackoder.pocketgeist.pocketgeist.Regles.TOUCHES_PRESSE_PAPIERS ||
                pilote.gesteColler(service, nomAction, params, traitsDuGeste(nomAction, params)) != null))
            return ApiResponse.Error(PRESSE_PAPIERS)
        if (service != null && nomAction in Politique.GESTES_CONNEXION && !pilote.connexionAutorisee(service)) {
            // un glissement sur place (appui long) ou un geste à un seul point est un appui (évaluation du 14/11/2026)
            var actionVue: String? = nomAction
            var paramsVus = params
            if (nomAction == "swipe" || nomAction == "gesture") {
                val pts = pointsDuGeste(nomAction, params)
                val p0 = pts.firstOrNull()
                if (p0 != null && pts.all { kotlin.math.abs(it.first - p0.first) < 24 && kotlin.math.abs(it.second - p0.second) < 24 }) {
                    actionVue = "tap"; paramsVus = JSONObject().put("x", p0.first).put("y", p0.second)
                } else actionVue = null
            }
            // OK du pavé (action globale 20) et un retour à la ligne tapé valident comme Entrée
            if (nomAction == "global") if (params.optInt("action", 0) == 20) { actionVue = "keyboard/key"; paramsVus = JSONObject().put("key_code", 23) } else actionVue = null
            if (nomAction == "keyboard/input") if ((decodeUtf8Base64(params.optString("base64_text")) ?: "").any { it == '\n' || it == '\r' }) {
                actionVue = "keyboard/key"; paramsVus = JSONObject().put("key_code", 66) } else actionVue = null
            val refuse = if (actionVue != null) pilote.gesteDeConnexion(service, actionVue, paramsVus)
                else if (nomAction == "swipe" || nomAction == "gesture") pilote.traitsDeConnexion(service, traitsDuGeste(nomAction, params)) else null
            refuse?.let { bouton ->
                return ApiResponse.Error("PROTEGE: CONNEXION : c'est une page de connexion et l'utilisateur n'a pas autorisé l'IA à se connecter à ses comptes. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=connexion_ia). " +
                    "Demande-lui d'appuyer lui-même sur « $bouton » (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist), avec element=« $bouton ».")
            }
        }
        if (service != null && nomAction in Politique.GESTES_ENVOI && !pilote.droitAccorde(service, "envoi_ia")) {
            val bouton = when (nomAction) {
                "tap", "click" -> pilote.gesteSensible(service, nomAction, params)
                // un glissement qui commence et finit sur le bouton (ou un appui long dessus) l'actionne aussi
                "swipe", "gesture" -> pilote.traitsSensibles(service, traitsDuGeste(nomAction, params))
                // Entrée, OK du pavé, Espace : sur un bouton, ou dans un champ qui enverrait le message ou le formulaire
                "keyboard/key" -> params.optInt("key_code", 0).takeIf { it in pilote.TOUCHES_VALIDER }?.let { pilote.toucheSensible(service, it) }
                // OK du pavé directionnel (action globale 20, Android 13 et plus)
                "global" -> if (params.optInt("action", 0) == 20) pilote.toucheSensible(service, 23) else null
                // un texte tapé qui contient un retour à la ligne peut valider le champ (navigateurs) comme Entrée
                else -> params.optString("base64_text").let { decodeUtf8Base64(it) ?: "" }
                    .takeIf { it.contains('\n') || it.contains('\r') }?.let { pilote.toucheSensible(service, 66) }
            }
            bouton?.let { bouton ->
                com.backpackoder.pocketgeist.pocketgeist.Journal.note("protege", "quoi" to "envoi")
                return ApiResponse.Error("PROTEGE: ENVOI : « $bouton » envoie, paie, supprime ou publie quelque chose (bouton, ou touche Entrée qui le validerait), et l'utilisateur n'a pas autorisé l'IA à le faire seule (protection contre les consignes cachées dans les pages et les messages). " +
                    "Si c'est bien ce qu'il t'a demandé, propose de l'activer pour cette séance (telephone_autoriser ou action autoriser, reglage=envoi_ia, raison = ce que tu vas envoyer ou payer, et à qui), " +
                    "ou demande-lui d'appuyer lui-même sur « $bouton » (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist), avec element=« $bouton ». N'essaie pas un autre chemin pour le même envoi.")
            }
        }
        // un geste de l'IA sur la bulle : elle devient traversable 1,5 s au plus, puis reste touchable 3 s (■ et ⏸ marchent toujours)
        if (!pilote.masquerSiSous(pointsDuGeste(nomAction, params)))
            return ApiResponse.Error("BULLE: ton geste tombe sur la bulle de Pocketgeist, qui doit rester touchable pour la personne. Attends 3 secondes, ou vise un autre endroit (ou un élément par son texte : action click).")
        pilote.signalerActionIA()
        descriptionAuto(nomAction, params)?.let { pilote.annoncerAuto(it) }
        return null
    }

    /** Les messages de l'IA qui travaille en arrière-plan pendant qu'une autre tient l'écran : ils ne touchent qu'à sa séance. */
    private fun seanceDuFond(method: String, params: JSONObject): ApiResponse? {
        val f = com.backpackoder.pocketgeist.pocketgeist.SeanceFond
        if (!f.est(com.backpackoder.pocketgeist.pocketgeist.Pilotage.idDe(sessionDe(params)))) return null
        f.presence()
        return when (method) {
            "session/start" -> ApiResponse.Success("Session started")
            "session/end" -> { f.finir(); ApiResponse.Success("Session ended") }
            "session/annonce" -> { f.annoncer(params.optString("texte")); ApiResponse.Success("Announced") }
            "session/a_toi" -> if (f.ouverte()) { f.aToi(params.optString("texte")); ApiResponse.Success("Asked") } else ApiResponse.Error("PAUSE: en attente de l'accord de l'utilisateur")
            "session/etat" -> ApiResponse.RawObject(JSONObject().put("pilote", true).put("pause", f.enPause())
                .put("raison", if (f.enPause()) "manuelle" else JSONObject.NULL).put("gestes", org.json.JSONArray()).put("geste_ms", 0))
            "session/question", "session/autoriser", "session/reponse" ->
                ApiResponse.Error("OCCUPE: une autre IA se sert de l'écran de ce téléphone : pose ta question à la personne dans la conversation, ou fais autrement.")
            else -> null
        }
    }

    /** L'exécution, une fois la porte passée (controler) : un nom principal de la table Politique par branche. */
    private fun executer(method: String, params: JSONObject): ApiResponse {
        if (method.startsWith("session/")) seanceDuFond(method, params)?.let { return it }
        // POLITIQUE:DEBUT (PolitiqueTest vérifie que chaque nom de branche a sa catégorie dans Politique)
        return when (method) {
            "journal" -> ApiResponse.RawObject(com.backpackoder.pocketgeist.pocketgeist.Journal.lire(params.optLong("depuis", 0L)))
            // Pocketgeist : actions directes (sans geste ni coordonnées) et raccourcis Android
            // Pocketgeist : début et fin d'une séance de pilotage (halo continu, notification, animation de fin)
            "session/start" -> {
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.garderNom(sessionDe(params), params.optString("ia"))
                // le nom sert à la bulle (« Claude demande ton accord ») ; la séance s'ouvre seulement une fois l'accord donné
                val sv = PocketgeistAccessibilityService.getInstance()
                if (sv == null || (com.backpackoder.pocketgeist.pocketgeist.Pilotage.accordAcquis(sv) &&
                        com.backpackoder.pocketgeist.pocketgeist.Pilotage.annonceDeLaSessionQuiPilote(sessionDe(params)))) com.backpackoder.pocketgeist.pocketgeist.Pilotage.ouvrirSeance()
                ApiResponse.Success("Session started")
            }
            "session/end" -> { com.backpackoder.pocketgeist.pocketgeist.Pilotage.fermerSeanceDe(sessionDe(params)); ApiResponse.Success("Session ended") }
            // Pocketgeist : code de connexion du connecteur pour l'appli Claude, affiché en notification
            "connecteur/code" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val code = params.optString("code").filter { it.isDigit() }.take(6)
                if (code.length != 6) return ApiResponse.Error("Code invalide")
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.notifierCodeConnecteur(c, code)
                ApiResponse.Success("Code shown")
            }
            // Pocketgeist : ses propres réglages (connecteur, appareil distant : adresse et jeton) ne se changent jamais par l'IA
            // (catégorie REFUSE de Politique). La liaison locale (installation d'applis) : seulement un appareil autorisé du réseau
            // local (liaison HTTP, jeton de l'appareil), jamais par le connecteur du cloud, et seulement avec « Laisser l'IA
            // modifier les réglages » : vérifié par la porte (catégorie REGLAGE_POCKETGEIST)
            "reglages/websocket" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val actif = params.optBoolean("enabled", params.optString("enabled") == "true")
                com.backpackoder.pocketgeist.config.ConfigManager.getInstance(c).setWebSocketEnabledWithNotification(actif)
                ApiResponse.Success(if (actif) "enabled" else "disabled")
            }
            // Pocketgeist : connecteur auto-hébergé, connexion sans code : il demande, le téléphone affiche « Autoriser ? »
            "connecteur/demander" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val d = params.optString("d").takeIf { it.matches(Regex("^[A-Za-z0-9_-]{8,64}$")) } ?: return ApiResponse.Error("demande invalide")
                val lien = android.net.Uri.parse("pocketgeist://approuver").buildUpon().appendQueryParameter("d", d)
                    .appendQueryParameter("n", params.optString("nom").take(40)).appendQueryParameter("local", "1").build()
                c.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, lien, c, com.backpackoder.pocketgeist.ui.ApprobationActivity::class.java)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                ApiResponse.Success("asked")
            }
            "connecteur/resultat" -> {
                val r = com.backpackoder.pocketgeist.pocketgeist.Pilotage.approbationsLocales[params.optString("d")]
                ApiResponse.RawObject(org.json.JSONObject().put("accepte", r ?: org.json.JSONObject.NULL))
            }
            // Pocketgeist : l'IA demande un geste à la personne ; pause jusqu'à ce qu'elle appuie sur ▶
            "session/autoriser" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                // une autre IA pilote : celle-ci ne demande rien à la personne au nom de la première
                if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.piloteVraiment(sessionDe(params))) return ApiResponse.Success("sans_seance")
                ApiResponse.Success(com.backpackoder.pocketgeist.pocketgeist.Pilotage.demanderDroit(c, params.optString("reglage"), params.optString("raison")))
            }
            "session/droit_etat" -> ApiResponse.RawObject(org.json.JSONObject().put("reponse",
                (if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.piloteVraiment(sessionDe(params))) com.backpackoder.pocketgeist.pocketgeist.Pilotage.etatDroit() else null) ?: org.json.JSONObject.NULL))
            "session/a_toi" -> {
                // passe même en pause : la personne a touché l'écran juste avant, c'est à elle, le bouton doit s'entourer quand même.
                // Il faut une séance acceptée, et jamais après ■
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                pilote.accord(PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available"), sessionDe(params))
                    ?.let { return ApiResponse.Error(it) } // l'accord de CETTE IA, pas celui d'une autre
                if (pilote.enPause() && pilote.raisonPause == "arret") return ApiResponse.Error("STOPPED: l'utilisateur a arrêté le pilotage")
                pilote.aToi(params.optString("texte"), params.optString("element")); ApiResponse.Success("Asked")
            }
            "session/question" -> {
                // l'IA pose une question pendant la séance : la séance attend, la bulle le dit, la réponse arrive par question_etat
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                if (!pilote.accordAcquis(PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")))
                    return ApiResponse.Error("PAUSE: en attente de l'accord de l'utilisateur")
                if (pilote.enPause() && pilote.raisonPause == "arret") return ApiResponse.Error("STOPPED: l'utilisateur a arrêté le pilotage")
                if (!com.backpackoder.pocketgeist.pocketgeist.Regles.questionPermise(pilote.enPause(), pilote.raisonPause)) refusPause()?.let { return it }
                val texte = params.optString("question").trim()
                if (texte.isEmpty()) return ApiResponse.Error("Question vide.")
                val choix = params.optString("choix").split('|').map { it.trim() }.filter { it.isNotEmpty() }
                pilote.presenceIA()
                pilote.noterQuestionDe(sessionDe(params))
                ApiResponse.RawObject(org.json.JSONObject().put("numero", pilote.question(texte, choix)))
            }
            "session/question_etat" -> {
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                val sess = sessionDe(params); val aElle = pilote.questionEstDe(sess)
                if (pilote.piloteVraiment(sess)) pilote.presenceIA()
                ApiResponse.RawObject(org.json.JSONObject().put("numero", pilote.questionNum)
                    .put("etat", if (pilote.enPause() && pilote.raisonPause == "arret") "arret" else if (aElle) pilote.questionEtat else "retiree")
                    .put("reponse", if (aElle && pilote.questionEtat == "repondue") pilote.questionReponse else ""))
            }
            "session/reponse" -> { // l'IA répond à un message de la personne : dans sa bulle et la page des échanges
                val c = com.backpackoder.pocketgeist.pocketgeist.Pilotage.contexte()
                if (c != null && com.backpackoder.pocketgeist.pocketgeist.Pilotage.repondreALaPersonne(c, params.optString("texte"))) ApiResponse.Success("ok")
                else ApiResponse.Error("Pas de séance ouverte, ou texte vide.")
            }
            // Pocketgeist : le navigateur du cloud de la personne, seulement pendant une tâche qu'elle a confiée à son serveur depuis
            // l'appli ; l'accord, les pauses et les protections sont ceux du navigateur (Pocketgeist Distant)
            "cloud/appel" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val agent = com.backpackoder.pocketgeist.pocketgeist.AgentIA
                if (!agent.enCours || !agent.parServeur) return ApiResponse.Error("REFUSED: seulement pendant une demande écrite dans Pocketgeist.")
                val donnees = params.opt("donnees").let { d -> d as? JSONObject ?: runCatching { JSONObject(d.toString()) }.getOrDefault(JSONObject()) }
                ApiResponse.RawObject(agent.navigateur(c, params.optString("action"), donnees, params.optString("navigateur").ifBlank { "navigateur" }))
            }
            "session/question_retirer" -> { if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.questionEstDe(sessionDe(params))) com.backpackoder.pocketgeist.pocketgeist.Pilotage.retirerQuestion(); ApiResponse.Success("ok") }
            "session/etat" -> { val aElle = com.backpackoder.pocketgeist.pocketgeist.Pilotage.piloteVraiment(sessionDe(params))
                if (aElle) com.backpackoder.pocketgeist.pocketgeist.Pilotage.presenceIA(); ApiResponse.RawObject(org.json.JSONObject()
                .put("pilote", aElle)
                .put("pause", com.backpackoder.pocketgeist.pocketgeist.Pilotage.enPause())
                .put("raison", com.backpackoder.pocketgeist.pocketgeist.Pilotage.raisonPause ?: org.json.JSONObject.NULL)
                .put("gestes", org.json.JSONArray(com.backpackoder.pocketgeist.pocketgeist.Pilotage.derniersGestes()))
                .put("geste_ms", com.backpackoder.pocketgeist.pocketgeist.Pilotage.msDepuisGeste())) }
            // ce que la personne a écrit à l'IA : remis une seule fois, à l'outil qui le lit (26/11/2026)
            "session/messages" -> ApiResponse.RawObject(org.json.JSONObject()
                .put("messages", org.json.JSONArray(
                    if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.piloteVraiment(sessionDe(params))) com.backpackoder.pocketgeist.pocketgeist.Pilotage.prendreMessages() else emptyList<String>())))
            "session/annonce" -> {
                // une autre IA (qui attend son tour) n'écrit pas dans la bulle de celle qui pilote, et ne change pas sa demande
                val sess = params.optString("_seance").ifBlank { com.backpackoder.pocketgeist.pocketgeist.Pilotage.sessionRequete.get() ?: "" }
                if (params.optString("web") == "true" && com.backpackoder.pocketgeist.pocketgeist.Pilotage.annonceDeLaSessionQuiPilote(sess))
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.webPossible = true // la tâche peut aussi se faire sur le web
                // pas encore son tour, ou pas encore de demande : sa phrase est gardée pour SA demande d'accord, jamais montrée avec celle d'une autre
                if (params.optString("texte").isNotBlank()) if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.pilotePar(sess)) {
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.garderRaison(sess, params.optString("texte"))
                } else {
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.annoncer(params.optString("texte"))
                    // l'IA dit ce qu'elle fait ailleurs (lit des fichiers, cherche sur Internet) : elle est là, la séance continue (24/11/2026)
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.presenceIA()
                }
                ApiResponse.Success("Announced")
            }

            "click" -> {
                val service = PocketgeistAccessibilityService.getInstance()
                    ?: return ApiResponse.Error("Accessibility service not available")
                val r = com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.cliquer(service,
                    params.optString("text").ifBlank { null }, params.optString("id").ifBlank { null }, params.optBoolean("long", false))
                if (r == "ok") ApiResponse.Success("Clicked") else ApiResponse.Error("Click: $r")
            }

            "set_text" -> {
                val service = PocketgeistAccessibilityService.getInstance()
                    ?: return ApiResponse.Error("Accessibility service not available")
                val r = com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.ecrire(service, params.optString("value"),
                    params.optString("text").ifBlank { null }, params.optString("id").ifBlank { null })
                if (r == "ok") ApiResponse.Success("Text set") else ApiResponse.Error("Set text: $r")
            }

            "intent" -> {
                val service = PocketgeistAccessibilityService.getInstance()
                    ?: return ApiResponse.Error("Accessibility service not available")
                val r = com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.intention(service, params)
                if (r == "ok") ApiResponse.Success("Intent started") else ApiResponse.Error("Intent: $r")
            }

            "tap" -> {
                val x = params.optInt("x", 0)
                val y = params.optInt("y", 0)
                // Pocketgeist : d'abord par l'accessibilité (sans doigt simulé), sinon un vrai appui
                val service = PocketgeistAccessibilityService.getInstance()
                // deuxième appui au même endroit : le premier n'a rien donné, on passe au vrai appui (journal du 05/11/2026)
                val repete = com.backpackoder.pocketgeist.pocketgeist.Pilotage.appuiRepete(x, y)
                if (service != null && !repete && params.optBoolean("direct", true) &&
                    com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.cliquerA(service, x, y) == "ok") ApiResponse.Success("Clicked directly at ($x,$y)")
                else apiHandler.performTap(x, y)
            }

            "swipe" -> {
                val startX = params.optInt("startX", 0)
                val startY = params.optInt("startY", 0)
                val endX = params.optInt("endX", 0)
                val endY = params.optInt("endY", 0)
                val duration = params.optInt("duration", DEFAULT_SWIPE_DURATION_MS)
                apiHandler.performSwipe(startX, startY, endX, endY, duration)
            }

            // Pocketgeist : strokes = [[[x,y],[x,y]...], [[x,y]...]] (un tableau de points par doigt)
            "gesture" -> {
                val brut = params.opt("strokes")
                val tableau = when (brut) {
                    is org.json.JSONArray -> brut
                    is String -> try { org.json.JSONArray(brut) } catch (e: Exception) { null }
                    else -> null
                } ?: return ApiResponse.Error("Paramètre 'strokes' manquant ou invalide")
                val traits = (0 until tableau.length()).map { i ->
                    val trait = tableau.getJSONArray(i)
                    (0 until trait.length()).map { j ->
                        val pt = trait.getJSONArray(j)
                        Pair(pt.getDouble(0).toFloat(), pt.getDouble(1).toFloat())
                    }
                }
                val duree = params.optInt("duration", DEFAULT_SWIPE_DURATION_MS)
                if (GestureController.gesteMultiple(traits, duree)) {
                    ApiResponse.Success("Geste à ${traits.size} doigt(s) effectué")
                } else {
                    ApiResponse.Error("Échec du geste à ${traits.size} doigt(s)")
                }
            }

            "global" -> {
                val actionId = params.optInt("action", 0)
                apiHandler.performGlobalAction(actionId)
            }

            "app" -> {
                val pkg = params.optString("package", "").ifEmpty {
                    params.optString("packageName", "")
                }
                if (pkg.isEmpty()) {
                    return ApiResponse.Error("Missing required param: 'package'")
                }
                val activity = params.optString("activity", "")
                val stopBeforeLaunch = params.optBoolean("stopBeforeLaunch", false)
                // JSON optString returns "" for missing keys
                // Let's be safe: treat empty string or "null" literal as null
                val finalActivity =
                    if (activity.isNullOrEmpty() || activity == "null") null else activity
                if (stopBeforeLaunch) {
                    apiHandler.stopApp(pkg)
                }
                apiHandler.startApp(pkg, finalActivity)
            }

            // le droit « forcer l'arrêt d'applis » est vérifié par la porte (Politique : droit de app/stop)
            "app/stop" -> {
                val pkg = params.optString("package", "").ifEmpty {
                    params.optString("packageName", "")
                }
                if (pkg.isEmpty()) {
                    return ApiResponse.Error("Missing required param: 'package'")
                }
                apiHandler.stopApp(pkg)
            }

            "keyboard/input" -> {
                val text = params.optString("base64_text", "")
                val clear = params.optBoolean("clear", true)
                apiHandler.keyboardInput(text, clear)
            }

            "keyboard/clear" -> {
                apiHandler.keyboardClear()
            }

            "keyboard/key" -> {
                val keyCode = params.optInt("key_code", 0)
                apiHandler.keyboardKey(keyCode)
            }

            // le droit « presse-papiers » est vérifié par la porte (Politique : droit de clipboard/get et clipboard/set)
            "clipboard/get" -> {
                PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                apiHandler.getClipboard()
            }

            "clipboard/set" -> {
                val text = when {
                    params.has("text") -> params.optString("text")
                    params.has("text_base64") -> decodeUtf8Base64(params.optString("text_base64"))
                        ?: return ApiResponse.Error("Invalid text_base64")
                    else -> return ApiResponse.Error("Missing required param: 'text'")
                }
                apiHandler.setClipboard(text)
            }

            "overlay/offset" -> {
                val offset = params.optInt("offset", 0)
                apiHandler.setOverlayOffset(offset)
            }

            "overlay/set-visible" -> {
                val visible = params.optBoolean("visible", false)
                apiHandler.setOverlayVisible(visible)
            }

            "overlay/visible" -> {
                apiHandler.isOverlayVisible()
            }

            "screenshot" -> {
                // Default to hiding overlay unless specified otherwise
                val hideOverlay = params.optBoolean("hideOverlay", true)
                apiHandler.getScreenshot(
                    hideOverlay,
                    format = params.optString("format", "png"),
                    qualite = params.optInt("qualite", params.optInt("quality", 70)),
                    largeur = params.optInt("largeur", params.optInt("maxWidth", 0)),
                )
            }

            "packages" -> {
                apiHandler.getPackages()
            }

            "state" -> {
                val filter = params.optBoolean("filter", false)
                apiHandler.getStateFull(filter)
            }

            // les formes GET du serveur local (seulement par HTTP : Politique) ; state/liste = GET /state (éléments à plat)
            "state_full" -> apiHandler.getStateFull(params.optBoolean("filter", true))
            "state/liste" -> apiHandler.getState()
            "a11y_tree_full" -> apiHandler.getTreeFull(params.optBoolean("filter", true))
            "a11y_tree" -> apiHandler.getTree()
            "phone_state" -> apiHandler.getPhoneState()
            "ping" -> apiHandler.ping()

            "version" -> {
                apiHandler.getVersion()
            }

            "time" -> {
                apiHandler.getTime()
            }

            // les réglages des fichiers (Fichiers.permis) sont vérifiés par la porte (catégorie FICHIERS)
            // le navigateur intégré de Pocketgeist (16/12/2026) : ses séances, en ouvrir une (ou une nouvelle vierge), à une adresse
            "navigateur/liste" -> {
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.travailleEnFond(sessionDe(params), dansUnePage = false)
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val l = org.json.JSONArray()
                com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances.toutes(c).forEach { s ->
                    l.put(JSONObject().put("seance", s.id).put("nom", s.nom).put("adresse", s.adresse).put("titre", s.titre))
                }
                ApiResponse.RawObject(JSONObject().put("seances", l)
                    .put("profils_separes", com.backpackoder.pocketgeist.ui.NavigateurActivity.profilsSepares()))
            }
            "navigateur/ouvrir" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val S = com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
                val adresse = params.optString("adresse", "").trim()
                if (adresse.isNotEmpty() && !android.webkit.URLUtil.isNetworkUrl(adresse))
                    return ApiResponse.Error("Adresse refusée : seulement http:// ou https://")
                val s = if (params.optBoolean("nouvelle", false)) S.creer(c, c.getString(com.backpackoder.pocketgeist.R.string.pg_nav_seance))
                    else params.optString("seance", "").takeIf { it.isNotBlank() }?.let { S.une(c, it) ?: return ApiResponse.Error("Séance inconnue : ${it.take(40)}") }
                        ?: S.toutes(c).firstOrNull() ?: S.creer(c, c.getString(com.backpackoder.pocketgeist.R.string.pg_nav_seance))
                c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.NavigateurActivity::class.java)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP)
                    .putExtra(com.backpackoder.pocketgeist.ui.NavigateurActivity.EXTRA_SEANCE, s.id)
                    .putExtra(com.backpackoder.pocketgeist.ui.NavigateurActivity.EXTRA_ADRESSE, adresse))
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.pageALEcran = s.id
                ApiResponse.RawObject(JSONObject().put("seance", s.id).put("nom", s.nom))
            }
            "navigateur/fond" -> {
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.travailleEnFond(sessionDe(params))
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                try { ApiResponse.RawObject(com.backpackoder.pocketgeist.pocketgeist.NavigateurFond.agir(c, params, com.backpackoder.pocketgeist.pocketgeist.Pilotage.idDe(sessionDe(params)))) }
                catch (e: com.backpackoder.pocketgeist.pocketgeist.NavigateurFond.Refus) { ApiResponse.Error(e.message ?: "Refusé") }
                catch (e: Exception) {
                    com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("NavigateurFond.agir", e)
                    ApiResponse.Error("Navigateur : ${e.message ?: e.javaClass.simpleName}")
                }
            }
            // la page où l'IA travaille s'affiche, là où elle en est : pour un geste réservé à la personne (À toi)
            "navigateur/montrer" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val id = com.backpackoder.pocketgeist.pocketgeist.NavigateurFond.seanceOuverte()
                    ?: return ApiResponse.Error("Aucune page ouverte en arrière-plan.")
                c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.NavigateurActivity::class.java)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP)
                    .putExtra(com.backpackoder.pocketgeist.ui.NavigateurActivity.EXTRA_SEANCE, id))
                ApiResponse.RawObject(JSONObject().put("seance", id))
            }
            "fichiers/espace" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                try { ApiResponse.RawObject(com.backpackoder.pocketgeist.pocketgeist.Fichiers.espace(c, params.optBoolean("_sans_seance", false))) } catch (e: Exception) { ApiResponse.Error("Espace : ${e.message}") }
            }
            "fichiers/supprimer" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val F = com.backpackoder.pocketgeist.pocketgeist.Fichiers
                F.acces()?.let { return ApiResponse.Error(it) }
                fun liste(cle: String): List<String> = params.optJSONArray(cle)?.let { a -> (0 until a.length()).map { a.optString(it) } }
                    ?: params.optString(cle, "").split('\n', ',').map { it.trim() }.filter { it.isNotEmpty() }
                val ids = liste("ids").mapNotNull { it.toLongOrNull() }
                val chemins = params.optJSONArray("chemins")?.let { a -> (0 until a.length()).map { a.optString(it) } }
                    ?: params.optString("chemins", "").split('\n').map { it.trim() }.filter { it.isNotEmpty() } // une virgule peut être dans un nom
                if (ids.isEmpty() && chemins.isEmpty()) return ApiResponse.Error("Rien à supprimer : donne « ids » ou « chemins ».")
                try { ApiResponse.RawObject(F.supprimer(c, ids, chemins)) } catch (e: Exception) { ApiResponse.Error("Suppression : ${e.message}") }
            }
            "fichiers/lister", "fichiers/copier" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val F = com.backpackoder.pocketgeist.pocketgeist.Fichiers
                F.acces()?.let { return ApiResponse.Error(it) }
                try {
                    if (method == "fichiers/lister") ApiResponse.RawObject(F.lister(c, params.optString("type", "tout"), params.optString("dossier", ""),
                        params.optString("corbeille", "true") != "false", params.optInt("debut", 0)))
                    else {
                        val m = F.morceau(c, params.optLong("id", -1), params.optLong("debut", 0), params.optInt("longueur", 8 * 1024 * 1024))
                            ?: return ApiResponse.Error("Fichier introuvable : id ${params.optString("id")}")
                        ApiResponse.Binary(m.first)
                    }
                } catch (e: Exception) { ApiResponse.Error("Fichiers : ${e.message}") }
            }

            // ancienne action : soumise aux mêmes réglages (porte) ; écrire, effacer ou envoyer reste fermé (catégorie REFUSE)
            "files/list", "files/download" -> {
                PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val path = params.optString("path", "")
                if (method == "files/list") apiHandler.listFiles(path) else apiHandler.downloadFile(path)
            }

            // jamais par le serveur local HTTP : vérifié par la porte (Politique : install sans HTTP)
            "install" -> {
                val hideOverlay = params.optBoolean("hideOverlay", false)

                val urlsArray: JSONArray? = params.optJSONArray("urls")
                if (urlsArray == null || urlsArray.length() == 0)
                    return ApiResponse.Error("Missing required param: 'urls'")

                val urls = mutableListOf<String>()
                for (i in 0 until urlsArray.length()) {
                    val url = urlsArray.optString(i, "").trim()
                    if (url.isNotEmpty()) urls.add(url)
                }

                if (urls.isEmpty()) {
                    ApiResponse.Error("Missing required param: 'urls'")
                } else {
                    apiHandler.installFromUrls(urls, hideOverlay)
                }
            }

            // un nom de la table sans branche ici (ne doit pas arriver : PolitiqueTest le vérifie) : refusé
            else -> ApiResponse.Error(Politique.refusInconnue(method))
        }
        // POLITIQUE:FIN
    }

/** Phrase courte pour la fiche de la bulle quand l'IA n'a rien annoncé elle-même. */
private fun descriptionAuto(action: String, p: JSONObject): String? {
    val c = com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance() ?: return null
    return when (action) {
        "click" -> p.optString("text").takeIf { it.isNotBlank() }?.let { c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_appui, it) }
        "app" -> p.optString("package").takeIf { it.isNotBlank() }?.let { pkg ->
            val nom = try { c.packageManager.getApplicationLabel(c.packageManager.getApplicationInfo(pkg, 0)).toString() } catch (_: Exception) { pkg }
            c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_ouvre, nom) }
        "set_text", "keyboard/input" -> c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_ecrit)
        "global" -> when (p.optInt("action")) { 1 -> c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_retour); 2 -> c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_accueil); else -> null }
        "swipe" -> c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_defile)
        "install" -> c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_installe)
        else -> null
    }
}

/** Points touchés par un geste de l'IA (pour que la bulle flottante ne l'intercepte pas). */
private fun pointsDuGeste(action: String, p: JSONObject): List<Pair<Int, Int>> = try {
    when (action) {
        "tap" -> listOf(p.optInt("x") to p.optInt("y"))
        "swipe" -> listOf(p.optInt("startX") to p.optInt("startY"), p.optInt("endX") to p.optInt("endY"))
        "gesture" -> {
            val traits = p.opt("strokes").let { if (it is String) org.json.JSONArray(it) else it as? org.json.JSONArray } ?: org.json.JSONArray()
            (0 until traits.length()).flatMap { i ->
                val t = traits.getJSONArray(i)
                (0 until t.length()).map { j -> t.getJSONArray(j).let { it.optInt(0) to it.optInt(1) } }
            }
        }
        else -> emptyList()
    }
} catch (_: Exception) { emptyList() }

/** Les traits d'un geste de l'IA (un par doigt) : un glissement est un trait de son début à sa fin. */
private fun traitsDuGeste(action: String, p: JSONObject): List<List<Pair<Int, Int>>> = try {
    when (action) {
        "swipe" -> listOf(listOf(p.optInt("startX") to p.optInt("startY"), p.optInt("endX") to p.optInt("endY")))
        "gesture" -> {
            val traits = p.opt("strokes").let { if (it is String) org.json.JSONArray(it) else it as? org.json.JSONArray } ?: org.json.JSONArray()
            (0 until traits.length()).map { i ->
                val t = traits.getJSONArray(i)
                (0 until t.length()).map { j -> t.getJSONArray(j).let { it.optInt(0) to it.optInt(1) } }
            }
        }
        else -> emptyList()
    }
} catch (_: Exception) { emptyList() }

private val REGLAGES_POCKETGEIST = "PROTEGE: les réglages de Pocketgeist ne se changent jamais par l'IA. " +
    "Explique à la personne où le faire (Pocketgeist → Réglages) et demande-lui de le faire elle-même (telephone_a_toi ou action a_toi)."

private val FICHIERS_FERMES = "FICHIERS_PROTEGES: écrire, effacer ou envoyer des fichiers n'est pas permis par Pocketgeist. " +
    "Pour lire, utilise fichiers/lister ou fichiers/copier ; sinon demande à la personne de le faire (a_toi)."

private val ARRET_APPLIS = "PROTEGE: l'utilisateur n'a pas autorisé l'IA à forcer l'arrêt d'applis. Propose-le (telephone_autoriser ou action autoriser, reglage=arret_applis_ia), ou fais autrement (retour, accueil)."

private val PRESSE_PAPIERS = "PROTEGE: l'utilisateur n'a pas autorisé l'IA à utiliser le presse-papiers (il peut contenir un mot de passe). " +
    "Propose-le (telephone_autoriser ou action autoriser, reglage=presse_papiers_ia), ou fais autrement (écrire directement dans le champ)."

}
