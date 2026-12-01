package com.backpackoder.pocketgeist.service

import com.backpackoder.pocketgeist.api.ApiHandler
import com.backpackoder.pocketgeist.api.ApiResponse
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
        // Pocketgeist : journal de diagnostic (nom de l'action, durée, réussite ou erreur ; jamais l'écran ni le texte)
        val nom = action.removePrefix("/action/").removePrefix("action.").removePrefix("/").substringBefore('?')
        if (nom == "journal") return ApiResponse.RawObject(com.backpackoder.pocketgeist.pocketgeist.Journal.lire(params.optLong("depuis", 0L)))
        val debut = android.os.SystemClock.elapsedRealtime()
        val r = dispatchInterne(action, params, origin, requestId)
        if (nom !in setOf("session/etat", "session/messages", "ping", "version", "session/annonce", "session/question_etat")) {
            val erreur = (r as? ApiResponse.Error)?.message
            com.backpackoder.pocketgeist.pocketgeist.Journal.note("action", "action" to nom, "origine" to origin.name,
                "seance" to params.optString("_seance").take(6).ifBlank { null },
                "ms" to (android.os.SystemClock.elapsedRealtime() - debut), "ok" to (erreur == null), "erreur" to erreur)
        }
        return r
    }

    private fun dispatchInterne(
        action: String,
        params: JSONObject,
        origin: Origin,
        requestId: Any?,
    ): ApiResponse {
        // Pocketgeist : les actions sont refusées pendant que l'utilisateur a la main (ou après « Arrêter »),
        // et chacune est notée pour le halo et pour reconnaître les gestes de l'utilisateur.
        val nomAction = action.removePrefix("/action/").removePrefix("action.").removePrefix("/")
        if (origin != Origin.HTTP && !com.backpackoder.pocketgeist.pocketgeist.Pilotage.demandeTechnique(nomAction)) {
            // sans annonce de l'IA, la bulle dit quand même ce qu'elle veut faire (comme sur le PC)
            (descriptionAuto(nomAction, params) ?: PocketgeistAccessibilityService.getInstance()?.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_regarde))?.let { com.backpackoder.pocketgeist.pocketgeist.Pilotage.raisonParDefaut(it) }
            PocketgeistAccessibilityService.getInstance()?.let { s -> com.backpackoder.pocketgeist.pocketgeist.Pilotage.accord(s, params.optString("_seance"))?.let { return ApiResponse.Error(it) } }
        }
        if (nomAction in ACTIONS_QUI_AGISSENT) {
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.refusVerrou()?.let { return ApiResponse.Error(it) } // téléphone verrouillé : rien à faire à l'écran
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.redemanderEcran()?.let { return ApiResponse.Error(it) } // je m'en sers : elle me redemande la main
            if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.relire && !com.backpackoder.pocketgeist.pocketgeist.Pilotage.enPause() &&
                nomAction in GESTES_A_L_ECRAN) // seulement les gestes sur l'écran (pas une installation ni un fichier)
                return ApiResponse.Error("RELIS: la séance reprend après une pause pendant laquelle la personne a pu tout changer. Relis l'écran (telephone_ecran) et repars de ce que tu vois, pas de ton étape d'avant.")
            if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.enPause()) {
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerDemande() // halo et bulle restent visibles pendant l'attente
                return ApiResponse.Error(
                    when (com.backpackoder.pocketgeist.pocketgeist.Pilotage.raisonPause) {
                        "utilisateur" -> "PAUSE: l'utilisateur a repris la main ; attends qu'il appuie sur Reprendre"
                        "manuelle" -> "PAUSE: l'utilisateur a mis le pilotage en pause ; attends qu'il reprenne"
                        "a_toi" -> "PAUSE: l'utilisateur fait le geste que tu lui as demandé ; attends qu'il appuie sur ▶"
                        "ecran" -> "PAUSE: la personne se sert de son écran ; la bulle lui redemande la main : attends son ▶"
                        else -> "PAUSE: le pilotage a été arrêté par l'utilisateur"
                    }
                )
            }
            val service = PocketgeistAccessibilityService.getInstance()
            val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
            // quitter l'écran reste possible : retour, accueil, récentes, fermer le volet (15), ouvrir une autre appli
            val navigation = nomAction == "intent" || nomAction == "app" ||
                (nomAction == "global" && params.optInt("action", 0) in setOf(1, 2, 3, 15))
            // les applis que l'action toucherait (fenêtre active, sous les doigts en écran partagé, élément ou champ visé)
            val vises = if (service != null && !navigation) pilote.paquetsVises(service, nomAction, params, pointsDuGeste(nomAction, params)) else emptySet()
            // les écrans de Pocketgeist ne se pilotent jamais par l'IA, même avec « réglages » accordé (relecture du 01/12/2026)
            if (service != null && !navigation && (pilote.ecranPocketgeistDevant(service) || service.packageName in vises))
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
            val cibleReelle = cible.ifBlank { if (service != null && nomAction in setOf("intent"))
                pilote.appliDeLIntention(service, params) ?: "" else "" }
            if (service != null && nomAction in setOf("app", "intent") && cibleReelle.isNotBlank() &&
                pilote.paquetInterdit(service, cibleReelle)) {
                return ApiResponse.Error("APPLI_PROTEGEE: l'utilisateur ne veut pas que tu ouvres cette appli ($cibleReelle). Si tu en as vraiment besoin, propose de l'autoriser (telephone_autoriser ou action autoriser, reglage=appli:$cibleReelle).")
            }
            // Protections : installer des applis (l'installateur d'Android, ou l'action install qui télécharge un APK)
            if (service != null && !pilote.installAutorise(service) && (nomAction == "install" ||
                    (!navigation && (pilote.ecranInstallation(service) || vises.any { pilote.paquetDInstallation(it) })))) {
                return ApiResponse.Error("PROTEGE: l'utilisateur n'a pas autorisé l'IA à installer ou désinstaller des applis. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=install_ia). " +
                    "Demande-lui de le faire lui-même (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist ; ex. « appuie sur Installer »).")
            }
            // le champ visé par set_text n'a pas forcément le focus : on regarde aussi celui-là (audit du 05/11/2026)
            val champVise = if (service != null && nomAction == "set_text" && (params.optString("text").isNotBlank() || params.optString("id").isNotBlank()))
                com.backpackoder.pocketgeist.pocketgeist.ActionsDirectes.trouver(service, params.optString("text").ifBlank { null }, params.optString("id").ifBlank { null })?.isPassword == true else false
            if (service != null && nomAction in setOf("keyboard/input", "input", "keyboard/key", "key", "set_text", "clipboard/set") &&
                !com.backpackoder.pocketgeist.pocketgeist.Pilotage.motsDePasseAutorises(service) &&
                (champVise || com.backpackoder.pocketgeist.pocketgeist.Pilotage.champMotDePasse(service))) {
                return ApiResponse.Error("PROTEGE: c'est un champ de mot de passe et l'utilisateur n'a pas autorisé l'IA à en taper. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=mdp_ia). " +
                    "Demande-lui de le taper lui-même (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist).")
            }
            if (service != null && nomAction in setOf("tap", "click", "keyboard/key", "key", "swipe", "gesture") &&
                !com.backpackoder.pocketgeist.pocketgeist.Pilotage.connexionAutorisee(service)) {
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
                actionVue?.let { com.backpackoder.pocketgeist.pocketgeist.Pilotage.gesteDeConnexion(service, it, paramsVus) }?.let { bouton ->
                    return ApiResponse.Error("PROTEGE: CONNEXION : c'est une page de connexion et l'utilisateur n'a pas autorisé l'IA à se connecter à ses comptes. Tu peux proposer de l'activer (telephone_autoriser ou action autoriser, reglage=connexion_ia). " +
                        "Demande-lui d'appuyer lui-même sur « $bouton » (outil « À toi » : telephone_a_toi, ou action a_toi de l'outil pocketgeist), avec element=« $bouton ».")
                }
            }
            if (service != null && nomAction in setOf("tap", "click", "swipe", "gesture", "keyboard/key", "key", "global", "keyboard/input", "input") &&
                !pilote.droitAccorde(service, "envoi_ia")) {
                val bouton = when (nomAction) {
                    "tap", "click" -> pilote.gesteSensible(service, nomAction, params)
                    // un glissement qui commence et finit sur le bouton (ou un appui long dessus) l'actionne aussi
                    "swipe", "gesture" -> pilote.traitsSensibles(service, traitsDuGeste(nomAction, params))
                    // Entrée, OK du pavé, Espace : sur un bouton, ou dans un champ qui enverrait le message ou le formulaire
                    "keyboard/key", "key" -> params.optInt("key_code", 0).takeIf { it in pilote.TOUCHES_VALIDER }?.let { pilote.toucheSensible(service, it) }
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
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerActionIA()
            descriptionAuto(nomAction, params)?.let { com.backpackoder.pocketgeist.pocketgeist.Pilotage.annoncerAuto(it) }
        } else {
            if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.demandeTechnique(nomAction)) com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerDemande()
            if (nomAction == "screenshot") com.backpackoder.pocketgeist.pocketgeist.Pilotage.masquerPourCapture()
            if (nomAction == "screenshot" || nomAction.startsWith("state") || nomAction.startsWith("a11y")) com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerEcranLu()
            // lire l'écran : la même règle que le serveur local (verrouillé, écran de Pocketgeist, volet du système, appli interdite)
            if (nomAction == "screenshot" || nomAction.startsWith("state") || nomAction.startsWith("a11y"))
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.refusLecture(PocketgeistAccessibilityService.getInstance())?.let { return ApiResponse.Error(it) }
        }

        // Normalize action name (handle both "action.tap" and "/action/tap" styles)
        return when (
            val method =
                action.removePrefix("/action/").removePrefix("action.").removePrefix("/")
        ) {
            // Pocketgeist : actions directes (sans geste ni coordonnées) et raccourcis Android
            // Pocketgeist : début et fin d'une séance de pilotage (halo continu, notification, animation de fin)
            "session/start" -> {
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.nommer(params.optString("ia"))?.let { com.backpackoder.pocketgeist.pocketgeist.Pilotage.nomIA = it }
                // le nom sert à la bulle (« Claude demande ton accord ») ; la séance s'ouvre seulement une fois l'accord donné
                val sv = PocketgeistAccessibilityService.getInstance()
                if (sv == null || com.backpackoder.pocketgeist.pocketgeist.Pilotage.accordAcquis(sv)) com.backpackoder.pocketgeist.pocketgeist.Pilotage.ouvrirSeance()
                ApiResponse.Success("Session started")
            }
            "session/end" -> { com.backpackoder.pocketgeist.pocketgeist.Pilotage.fermerSeanceDe(params.optString("_seance")); ApiResponse.Success("Session ended") }
            // Pocketgeist : code de connexion du connecteur pour l'appli Claude, affiché en notification
            "connecteur/code" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val code = params.optString("code").filter { it.isDigit() }.take(6)
                if (code.length != 6) return ApiResponse.Error("Code invalide")
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.notifierCodeConnecteur(c, code)
                ApiResponse.Success("Code shown")
            }
            // Pocketgeist : ses propres réglages (liaison locale, connecteur, appareil distant : adresse et jeton) ne se changent
            // jamais par l'IA, même avec « réglages » accordé : sinon elle pouvait relier le téléphone à son propre serveur (01/12/2026)
            "reglages/connecteur", "reglages/distant" -> ApiResponse.Error(REGLAGES_POCKETGEIST)
            // la liaison locale (installation d'applis) : seulement un appareil autorisé du réseau local (liaison HTTP, jeton
            // de l'appareil), jamais par le connecteur du cloud, et seulement avec « Laisser l'IA modifier les réglages »
            "reglages/websocket" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                if (origin != Origin.HTTP) return ApiResponse.Error(REGLAGES_POCKETGEIST)
                if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesAutorises(c)) {
                    return ApiResponse.Error("REGLAGES: l'utilisateur n'a pas autorisé l'IA à modifier les réglages du téléphone " +
                        "(Pocketgeist → Réglages → Protections) ; explique-lui comment l'activer s'il le souhaite.")
                }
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
                ApiResponse.Success(com.backpackoder.pocketgeist.pocketgeist.Pilotage.demanderDroit(c, params.optString("reglage"), params.optString("raison")))
            }
            "session/droit_etat" -> ApiResponse.RawObject(org.json.JSONObject().put("reponse", com.backpackoder.pocketgeist.pocketgeist.Pilotage.etatDroit() ?: org.json.JSONObject.NULL))
            "session/a_toi" -> {
                // passe même en pause : la personne a touché l'écran juste avant, c'est à elle, le bouton doit s'entourer quand même.
                // Il faut une séance acceptée, et jamais après ■
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                if (!pilote.accordAcquis(PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")))
                    return ApiResponse.Error("PAUSE: en attente de l'accord de l'utilisateur")
                if (pilote.enPause() && pilote.raisonPause == "arret") return ApiResponse.Error("STOPPED: l'utilisateur a arrêté le pilotage")
                pilote.aToi(params.optString("texte"), params.optString("element")); ApiResponse.Success("Asked")
            }
            "session/question" -> {
                // l'IA pose une question pendant la séance : la séance attend, la bulle le dit, la réponse arrive par question_etat
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                if (!pilote.accordAcquis(PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")))
                    return ApiResponse.Error("PAUSE: en attente de l'accord de l'utilisateur")
                if (pilote.enPause() && pilote.raisonPause == "arret") return ApiResponse.Error("STOPPED: l'utilisateur a arrêté le pilotage")
                val texte = params.optString("question").trim()
                if (texte.isEmpty()) return ApiResponse.Error("Question vide.")
                val choix = params.optString("choix").split('|').map { it.trim() }.filter { it.isNotEmpty() }
                pilote.presenceIA()
                ApiResponse.RawObject(org.json.JSONObject().put("numero", pilote.question(texte, choix)))
            }
            "session/question_etat" -> {
                val pilote = com.backpackoder.pocketgeist.pocketgeist.Pilotage
                pilote.presenceIA()
                ApiResponse.RawObject(org.json.JSONObject().put("numero", pilote.questionNum)
                    .put("etat", if (pilote.enPause() && pilote.raisonPause == "arret") "arret" else pilote.questionEtat)
                    .put("reponse", if (pilote.questionEtat == "repondue") pilote.questionReponse else ""))
            }
            "session/question_retirer" -> { com.backpackoder.pocketgeist.pocketgeist.Pilotage.retirerQuestion(); ApiResponse.Success("ok") }
            "session/etat" -> { com.backpackoder.pocketgeist.pocketgeist.Pilotage.presenceIA(); ApiResponse.RawObject(org.json.JSONObject()
                .put("pause", com.backpackoder.pocketgeist.pocketgeist.Pilotage.enPause())
                .put("raison", com.backpackoder.pocketgeist.pocketgeist.Pilotage.raisonPause ?: org.json.JSONObject.NULL)
                .put("gestes", org.json.JSONArray(com.backpackoder.pocketgeist.pocketgeist.Pilotage.derniersGestes()))
                .put("geste_ms", com.backpackoder.pocketgeist.pocketgeist.Pilotage.msDepuisGeste())) }
            // ce que la personne a écrit à l'IA : remis une seule fois, à l'outil qui le lit (26/11/2026)
            "session/messages" -> ApiResponse.RawObject(org.json.JSONObject()
                .put("messages", org.json.JSONArray(com.backpackoder.pocketgeist.pocketgeist.Pilotage.prendreMessages())))
            "session/annonce" -> {
                if (params.optString("web") == "true") com.backpackoder.pocketgeist.pocketgeist.Pilotage.webPossible = true // la tâche peut aussi se faire sur le web
                // une autre IA (qui attend son tour) n'écrit pas dans la bulle de celle qui pilote
                val sess = params.optString("_seance").ifBlank { com.backpackoder.pocketgeist.pocketgeist.Pilotage.sessionRequete.get() ?: "" }
                if (params.optString("texte").isNotBlank() && !com.backpackoder.pocketgeist.pocketgeist.Pilotage.annonceDeLaSessionQuiPilote(sess)) com.backpackoder.pocketgeist.pocketgeist.Pilotage.garderRaison(params.optString("texte"))
                if (params.optString("texte").isNotBlank() && com.backpackoder.pocketgeist.pocketgeist.Pilotage.annonceDeLaSessionQuiPilote(sess)) {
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

            "app/stop" -> {
                PocketgeistAccessibilityService.getInstance()?.let { c ->
                    if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.droitAccorde(c, "arret_applis_ia")) return ApiResponse.Error(
                        "PROTEGE: l'utilisateur n'a pas autorisé l'IA à forcer l'arrêt d'applis. Propose-le (telephone_autoriser ou action autoriser, reglage=arret_applis_ia), ou fais autrement (retour, accueil).")
                }
                val pkg = params.optString("package", "").ifEmpty {
                    params.optString("packageName", "")
                }
                if (pkg.isEmpty()) {
                    return ApiResponse.Error("Missing required param: 'package'")
                }
                apiHandler.stopApp(pkg)
            }

            "keyboard/input", "input" -> {
                val text = params.optString("base64_text", "")
                val clear = params.optBoolean("clear", true)
                apiHandler.keyboardInput(text, clear)
            }

            "keyboard/clear", "clear" -> {
                apiHandler.keyboardClear()
            }

            "keyboard/key", "key" -> {
                val keyCode = params.optInt("key_code", 0)
                apiHandler.keyboardKey(keyCode)
            }

            "clipboard/get" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.droitAccorde(c, "presse_papiers_ia")) return ApiResponse.Error(PRESSE_PAPIERS)
                apiHandler.getClipboard()
            }

            "clipboard/set" -> {
                PocketgeistAccessibilityService.getInstance()?.let { c ->
                    if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.droitAccorde(c, "presse_papiers_ia")) return ApiResponse.Error(PRESSE_PAPIERS)
                }
                val text = when {
                    params.has("text") -> params.optString("text")
                    params.has("text_base64") -> decodeUtf8Base64(params.optString("text_base64"))
                        ?: return ApiResponse.Error("Invalid text_base64")
                    else -> return ApiResponse.Error("Missing required param: 'text'")
                }
                apiHandler.setClipboard(text)
            }

            "overlay_offset", "overlay/offset" -> {
                val offset = params.optInt("offset", 0)
                apiHandler.setOverlayOffset(offset)
            }

            "overlay/set-visible" -> {
                val visible = params.optBoolean("visible", false)
                apiHandler.setOverlayVisible(visible)
            }

            "overlay/visible", "overlay/is-visible" -> {
                apiHandler.isOverlayVisible()
            }

            "socket_port" -> {
                val port = params.optInt("port", 0)
                apiHandler.setSocketPort(port)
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

            "version" -> {
                apiHandler.getVersion()
            }

            "time" -> {
                apiHandler.getTime()
            }

            "fichiers/lister", "fichiers/copier" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerSansEcran() // un outil sans écran : l'écran m'est rendu
                val F = com.backpackoder.pocketgeist.pocketgeist.Fichiers
                val cle = if (method == "fichiers/lister") F.LISTER else F.COPIER
                if (!F.permis(c, cle)) return ApiResponse.Error(
                    "FICHIERS_PROTEGES: l'utilisateur n'a pas autorisé l'IA à ${if (cle == F.LISTER) "lister les fichiers du téléphone" else "copier des fichiers du téléphone"} " +
                        "(Pocketgeist → Réglages → Protections). Propose de l'activer (telephone_autoriser ou action autoriser, reglage=$cle).")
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

            // ancienne action : soumis aux mêmes réglages ; écrire ou effacer reste fermé (la corbeille viendra, avec ▶)
            "files/list", "files/download" -> {
                val c = PocketgeistAccessibilityService.getInstance() ?: return ApiResponse.Error("Accessibility service not available")
                val cle = if (method == "files/list") com.backpackoder.pocketgeist.pocketgeist.Fichiers.LISTER else com.backpackoder.pocketgeist.pocketgeist.Fichiers.COPIER
                if (!com.backpackoder.pocketgeist.pocketgeist.Fichiers.permis(c, cle)) return ApiResponse.Error("FICHIERS_PROTEGES: réglage $cle désactivé.")
                val path = params.optString("path", "")
                if (method == "files/list") apiHandler.listFiles(path) else apiHandler.downloadFile(path)
            }

            // écrire, effacer, télécharger ou envoyer des fichiers : fermé, sous tous les noms (les anciennes routes
            // « -desactive » appelaient encore l'écriture et l'effacement : retirées, relecture du 01/12/2026)
            "files/upload", "files/delete", "files/fetch", "files/push",
            "files/upload-desactive", "files/delete-desactive", "files/fetch-desactive", "files/push-desactive" -> ApiResponse.Error(
                "FICHIERS_PROTEGES: écrire, effacer ou envoyer des fichiers n'est pas permis par Pocketgeist. " +
                    "Pour lire, utilise fichiers/lister ou fichiers/copier ; sinon demande à la personne de le faire (a_toi).")

            "install" -> {
                if (origin == Origin.HTTP)
                    return ApiResponse.Error("Install is only supported over WebSocket")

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

            // Streaming Commands (websocket required)
            else -> ApiResponse.Error("Unknown method: $method")
        }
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

private val PRESSE_PAPIERS = "PROTEGE: l'utilisateur n'a pas autorisé l'IA à utiliser le presse-papiers (il peut contenir un mot de passe). " +
    "Propose-le (telephone_autoriser ou action autoriser, reglage=presse_papiers_ia), ou fais autrement (écrire directement dans le champ)."

/** Les gestes qui dépendent de ce qui est affiché : après une pause, l'IA relit l'écran avant eux. */
private val GESTES_A_L_ECRAN = setOf("tap", "swipe", "gesture", "global", "keyboard/input", "keyboard/clear", "keyboard/key",
    "click", "set_text", "input", "clear", "key")

private val ACTIONS_QUI_AGISSENT = setOf(
    "tap", "swipe", "gesture", "global", "app", "app/stop", "keyboard/input", "keyboard/clear",
    "keyboard/key", "clipboard/set", "click", "set_text", "intent", "install", "files/upload", "files/delete",
    "input", "clear", "key", // autres noms des mêmes actions : sinon elles échappaient aux protections (audit)
    "files/fetch", "files/push",
)
}
