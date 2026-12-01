package com.backpackoder.pocketgeist.pocketgeist

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.util.Base64
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Pocketgeist : assistant intégré. L'utilisateur écrit ce qu'il veut faire ; à chaque étape, l'assistant lit
 * l'écran (arbre d'accessibilité), demande la prochaine action à l'IA branchée (FournisseurIA), l'exécute,
 * puis recommence, jusqu'à « done », une erreur, l'arrêt demandé ou le nombre d'étapes réglé (30 par défaut, 1 à 100).
 * Ce qui est à l'écran part chez le fournisseur choisi : l'écran des réglages le dit clairement.
 */
object AgentIA {
    private const val CANAL = "pg_agent"
    private const val NOTIF = 4242
    const val ACTION_ARRETER = "com.backpackoder.pocketgeist.pocketgeist.ARRETER_AGENT"

    @Volatile var enCours = false
    @Volatile var fil: Thread? = null // le fil de l'assistant : lui seul agit sans accord
        private set
    @Volatile private var arretDemande = false
    private val executeur = Executors.newSingleThreadExecutor()
    private val principal = Handler(Looper.getMainLooper())

    /** Journal lisible par l'écran d'accueil (dernières lignes). */
    val journal = ArrayList<String>()
    var surJournal: (() -> Unit)? = null

    private fun noter(contexte: Context, ligne: String, terminee: Boolean = false, question: Boolean = false) {
        synchronized(journal) {
            journal.add(ligne)
            while (journal.size > 40) journal.removeAt(0)
        }
        principal.post { surJournal?.invoke() }
        notifier(contexte, ligne, terminee, question)
    }

    fun arreter() { arretDemande = true }

    /**
     * « Annuler ce qui a été fait » : toujours disponible. Si une tâche tourne, on l'arrête d'abord (et celle du
     * serveur), on attend qu'elle se termine, puis on demande à l'IA de réparer : remettre le téléphone comme avant.
     */
    fun annuler(contexte: Context) {
        val appli = contexte.applicationContext
        Thread {
            if (enCours) {
                arretDemande = true
                reglagesEnCours?.let { r -> if (r.type == FournisseurIA.Type.SERVEUR) FournisseurIA.arreterServeur(r) }
                val limite = System.currentTimeMillis() + 60_000
                while (enCours && System.currentTimeMillis() < limite) Thread.sleep(300)
            }
            if (!enCours) principal.post { lancer(appli, appli.getString(R.string.pg_annuler_consigne)) }
        }.start()
    }

    @Volatile private var reglagesEnCours: FournisseurIA.Reglages? = null
    /** La tâche en cours est faite par le relais (« Mon serveur ») : les gestes arrivent de l'extérieur, pas de ce fil. */
    val parServeur: Boolean get() = reglagesEnCours?.type == FournisseurIA.Type.SERVEUR

    // Consommation de la tâche en cours (notée dans Conso à la fin)
    private var tEntree = 0L; private var tSortie = 0L; private var tCache = 0L; private var tCout: Double? = null
    private var tModele = ""; private var tAbonnement = false; private var actionsFaites = ""

    private fun compter(contexte: Context, r: FournisseurIA.Reglages, rep: FournisseurIA.ReponseIA) {
        tEntree += rep.entree; tSortie += rep.sortie; tCache += rep.cache; tModele = rep.modele
        Conso.estimer(contexte, r.type, rep.modele, rep.entree, rep.sortie, rep.cache)?.let { tCout = (tCout ?: 0.0) + it }
    }

    init {
        // « Arrêter » (notification, appli ou reprise en main) : coupe aussi la tâche confiée au serveur.
        Pilotage.surArret = {
            val r = reglagesEnCours
            if (r != null && r.type == FournisseurIA.Type.SERVEUR) Thread { FournisseurIA.arreterServeur(r) }.start()
        }
    }




    /** Envoie une demande (ou une réponse à une question de l'IA) dans la session en cours. */
    fun lancer(contexte: Context, but: String) {
        if (enCours || but.isBlank()) return
        val appli = contexte.applicationContext
        val reglages = FournisseurIA.lire(appli)
        val session = Sessions.ajouter(appli, Sessions.MOI, but.trim(), Sessions.ETAT_EN_COURS)
        // Nom de l'IA affiché (notification, fiche) : celle réglée dans l'assistant
        Pilotage.nomIA = when (reglages.type) {
            FournisseurIA.Type.CLAUDE, FournisseurIA.Type.SERVEUR -> "Claude"
            FournisseurIA.Type.OPENAI -> "ChatGPT"
            FournisseurIA.Type.COMPATIBLE -> Pilotage.nommer(reglages.modele + " " + reglages.adresse)
        }
        synchronized(journal) { journal.clear() }
        enCours = true
        arretDemande = false
        reglagesEnCours = reglages
        Pilotage.reprendre()
        Pilotage.tacheEnCours = true
        Pilotage.signalerDemande()
        executeur.execute {
            fil = Thread.currentThread()
            var fin = ""
            var etat = Sessions.ETAT_FINIE
            tEntree = 0; tSortie = 0; tCache = 0; tCout = null; tModele = ""; tAbonnement = false; actionsFaites = ""
            try {
                val (texte, e) = boucle(appli, reglages, session, but.trim())
                fin = texte; etat = e
            } catch (e: Exception) {
                fin = appli.getString(R.string.pg_agent_erreur, e.message ?: e.javaClass.simpleName)
            } finally {
                enCours = false
                Pilotage.tacheEnCours = false
                reglagesEnCours = null
                synchronized(journal) { journal.clear() }
                if (tEntree + tSortie + tCache > 0 || tCout != null) {
                    Conso.noter(appli, Conso.Ligne(System.currentTimeMillis(), reglages.type.name, tModele, tEntree, tSortie,
                        tCache, tCout, tAbonnement, but.trim().take(120)))
                }
                Sessions.ajouter(appli, Sessions.IA, fin, etat, dans = session, details = actionsFaites)
                noter(appli, fin, terminee = true, question = etat == Sessions.ETAT_QUESTION)
                principal.post { surJournal?.invoke() }
            }
        }
    }

    /** Exécute la demande ; renvoie la réponse de l'IA (compte rendu ou question) et l'état de la session. */
    private fun boucle(contexte: Context, r: FournisseurIA.Reglages, session: Sessions.Session, but: String): Pair<String, String> {
        val finie = Sessions.ETAT_FINIE
        if (!r.configure) return contexte.getString(R.string.pg_agent_non_configure) to finie
        Conso.limiteAtteinte(contexte)?.let { return contexte.getString(R.string.pg_conso_limite_atteinte, it) to finie }
        val (resteTokens, resteUsd) = Conso.resteTache(contexte)
        val escaladePermise = FournisseurIA.escaladeActive(contexte)
        val limiteMin = FournisseurIA.limiteMinutes(contexte)
        val conversation = Sessions.conversation(session) // l'IA garde le contexte des ordres de la session
        val precedentes = Sessions.precedentes(contexte, session)
        if (r.type == FournisseurIA.Type.SERVEUR) {
            noter(contexte, contexte.getString(R.string.pg_agent_envoye, but))
            // Le serveur garde la conversation de son côté (session) ; sinon on lui donne le contexte.
            val contexteTexte = if (session.serveurId.isNotBlank()) "" else buildString {
                if (conversation.isNotBlank()) append("Conversation de cette session :\n").append(conversation).append("\n\n")
                if (precedentes.isNotBlank()) append("Sessions précédentes (les plus récentes d'abord) :\n").append(precedentes)
            }
            val rep = FournisseurIA.confierAuServeur(r, but, limiteMin, session.serveurId, contexteTexte, escaladePermise, resteUsd)
            if (rep.session.isNotBlank()) Sessions.setServeurId(contexte, session, rep.session)
            tEntree = rep.entree; tSortie = rep.sortie; tCache = rep.cache; tModele = rep.modele
            tCout = rep.coutUsd.takeIf { it > 0 }; tAbonnement = true
            val texte = rep.texte + if (rep.modele.isNotBlank()) " (${rep.modele})" else ""
            return texte to (if (rep.statut == "QUESTION") Sessions.ETAT_QUESTION else finie)
        }
        val service = PocketgeistAccessibilityService.getInstance()
            ?: return contexte.getString(R.string.pg_manque_accessibilite) to finie
        val dispatcher = service.getActionDispatcher()
        val applis = listeApplis(dispatcher.dispatch("packages", JSONObject()).toJson())
        val historique = ArrayList<String>()
        val etapesMax = FournisseurIA.etapesMax(contexte)
        val finAuPlusTard = if (limiteMin > 0) System.currentTimeMillis() + limiteMin * 60_000L else Long.MAX_VALUE
        var escalade = false            // mode AUTO : passe au modèle le plus intelligent si l'équilibré bloque
        val dernieresActions = ArrayList<String>()
        noter(contexte, contexte.getString(R.string.pg_agent_demarre, but))
        Pilotage.annoncer(contexte.getString(R.string.pg_annonce_demande, but))

        var etape = 0
        while (etapesMax == 0 || etape < etapesMax) {
            etape++
            // Pause (l'utilisateur touche l'écran ou appuie sur Pause) : on attend ; Arrêter : on s'arrête.
            while (Pilotage.enPause() && Pilotage.raisonPause != "arret" && !arretDemande &&
                System.currentTimeMillis() < finAuPlusTard) Thread.sleep(1_000)
            if (arretDemande || Pilotage.raisonPause == "arret" && Pilotage.enPause()) return contexte.getString(R.string.pg_agent_arrete) to finie
            if (System.currentTimeMillis() > finAuPlusTard) return contexte.getString(R.string.pg_agent_temps, limiteMin) to finie
            if (resteTokens > 0 && tEntree + tSortie + tCache >= resteTokens || resteUsd > 0 && (tCout ?: 0.0) >= resteUsd)
                return contexte.getString(R.string.pg_conso_limite_tache) to finie
            val (appliActive, elements) = lireEcran(dispatcher.dispatch("state", JSONObject().put("filter", true)).toJson())
            val message = buildString {
                if (precedentes.isNotBlank()) append("SESSIONS PRÉCÉDENTES (contexte) :\n").append(precedentes).append("\n\n")
                if (conversation.isNotBlank()) append("CONVERSATION DE CETTE SESSION :\n").append(conversation).append("\n\n")
                append("DEMANDE ACTUELLE : ").append(but).append("\n\n")
                append("ACTIONS DÉJÀ FAITES :\n")
                if (historique.isEmpty()) append("(aucune)\n") else historique.takeLast(12).forEach { append("- ").append(it).append('\n') }
                append("\nÉTAPE ").append(etape).append(if (etapesMax == 0) "" else " sur $etapesMax").append('\n')
                append("APPLI AU PREMIER PLAN : ").append(appliActive).append('\n')
                append("ÉLÉMENTS À L'ÉCRAN (numéro | texte | centre x,y | détails) :\n").append(elements.joinToString("\n") { it.ligne })
                append("\n\nAPPLIS INSTALLÉES (nom = paquet) :\n").append(applis)
            }
            val rep = FournisseurIA.demander(r, SYSTEME, message, escalade)
            compter(contexte, r, rep)
            val action = extraireJson(rep.texte)
            if (action == null) {
                historique.add("réponse illisible de l'IA (réponds en JSON seul)")
                noter(contexte, "$etape. ?")
                continue
            }
            val nom = action.optString("action")
            action.optString("raison").takeIf { it.isNotBlank() }?.let { Pilotage.annoncer(it) }
            if (nom == "done") return action.optString("resume", "") to finie
            if (nom == "ask") return action.optString("question", "") to Sessions.ETAT_QUESTION
            val resultat = executer(dispatcher, action, elements)
            val resume = "$nom ${action.optString("raison").take(80)}".trim()
            historique.add("$resume → $resultat")
            actionsFaites = historique.takeLast(30).joinToString(" ; ")
            noter(contexte, "$etape. $resume")
            // Blocage : la même action sur le même écran trois fois de suite.
            val empreinte = "$appliActive|${elements.size}|$nom|${action.optInt("element")}|${action.optString("texte")}"
            dernieresActions.add(empreinte)
            if (dernieresActions.size >= 3 && dernieresActions.takeLast(3).toSet().size == 1) {
                if (r.automatique && r.type == FournisseurIA.Type.CLAUDE && !escalade && escaladePermise) {
                    escalade = true
                    dernieresActions.clear()
                    historique.add("bloqué : je change de stratégie")
                    noter(contexte, contexte.getString(R.string.pg_agent_escalade))
                } else {
                    return contexte.getString(R.string.pg_agent_bloque) to finie
                }
            }
            Thread.sleep(if (nom == "wait") (action.optDouble("secondes", 2.0) * 1000).toLong().coerceIn(500, 10_000) else 700)
        }
        return contexte.getString(R.string.pg_agent_limite, etapesMax) to finie
    }

    private data class Element(val numero: Int, val x: Int, val y: Int, val ligne: String)

    private fun lireEcran(json: String): Pair<String, List<Element>> {
        val racine = JSONObject(json)
        val res = racine.opt("result")
        val etat = when (res) { is JSONObject -> res; is String -> JSONObject(res); else -> racine }
        val ps = etat.optJSONObject("phone_state")
        val appli = "${ps?.optString("currentApp")} (${ps?.optString("packageName")})"
        val liste = ArrayList<Element>()
        fun parcourir(n: Any?) {
            when (n) {
                is JSONArray -> for (i in 0 until n.length()) parcourir(n.get(i))
                is JSONObject -> {
                    val texte = n.optString("text").ifBlank { n.optString("contentDescription") }.trim()
                    val b = n.optJSONObject("boundsInScreen")
                    val bornes = n.optString("bounds")
                    var x = -1; var y = -1
                    if (b != null) { x = (b.optInt("left") + b.optInt("right")) / 2; y = (b.optInt("top") + b.optInt("bottom")) / 2 }
                    else if (bornes.count { it == ',' } == 3) {
                        val v = bornes.split(',').map { it.trim().toIntOrNull() ?: 0 }
                        x = (v[0] + v[2]) / 2; y = (v[1] + v[3]) / 2
                    }
                    val classe = n.optString("className").substringAfterLast('.')
                    if (texte.isNotEmpty() && x >= 0 && texte != classe) {
                        val num = liste.size + 1
                        val details = listOfNotNull(
                            classe.takeIf { it.isNotBlank() },
                            "coché".takeIf { n.optBoolean("isChecked") || n.optBoolean("checked") },
                            "champ".takeIf { n.optBoolean("isEditable") },
                        ).joinToString(" ")
                        liste.add(Element(num, x, y, "$num | ${texte.take(80)} | $x,$y | $details"))
                    }
                    val enfants = n.optJSONArray("children")
                    if (enfants != null) parcourir(enfants)
                }
            }
        }
        parcourir(etat.opt("a11y_tree"))
        return appli to liste.take(150)
    }

    private fun listeApplis(json: String): String = try {
        val racine = JSONObject(json)
        val res = racine.opt("result")
        val paquets = when (res) {
            is JSONArray -> res
            is JSONObject -> res.optJSONArray("packages") ?: JSONArray()
            is String -> JSONObject(res).optJSONArray("packages") ?: JSONArray(res)
            else -> JSONArray()
        }
        (0 until paquets.length()).joinToString(", ") {
            val p = paquets.getJSONObject(it); "${p.optString("label")} = ${p.optString("packageName")}"
        }
    } catch (_: Exception) { "" }

    private fun extraireJson(texte: String): JSONObject? {
        val debut = texte.indexOf('{'); val fin = texte.lastIndexOf('}')
        if (debut < 0 || fin <= debut) return null
        return try { JSONObject(texte.substring(debut, fin + 1)) } catch (_: Exception) { null }
    }

    private fun executer(d: com.backpackoder.pocketgeist.service.ActionDispatcher, a: JSONObject, elements: List<Element>): String {
        fun cible(): Pair<Int, Int>? {
            val n = a.optInt("element", -1)
            if (n > 0) elements.firstOrNull { it.numero == n }?.let { return it.x to it.y }
            return if (a.has("x") && a.has("y")) a.optInt("x") to a.optInt("y") else null
        }
        val reponse = when (a.optString("action")) {
            "tap" -> {
                // D'abord un clic « de l'intérieur » sur l'élément (plus rapide et fiable), sinon un doigt simulé.
                val n = a.optInt("element", -1)
                val libelle = elements.firstOrNull { it.numero == n }?.ligne?.split(" | ")?.getOrNull(1)
                // le clic direct cherche par texte : il n'est sûr que si ce texte est unique à l'écran (dans une liste où
                // chaque ligne a « Supprimer », il actionnait la première ligne ; évaluation du 14/11/2026)
                val unique = libelle != null && elements.count { it.ligne.split(" | ").getOrNull(1) == libelle } == 1
                val direct = if (unique) d.dispatch("click", JSONObject().put("text", libelle)) else null
                if (direct != null && !direct.toJson().contains("\"error\"", ignoreCase = true)) direct
                else cible()?.let { (x, y) -> d.dispatch("tap", JSONObject().put("x", x).put("y", y)) }
            }
            "long_press" -> cible()?.let { (x, y) ->
                d.dispatch("swipe", JSONObject().put("startX", x).put("startY", y).put("endX", x).put("endY", y).put("duration", 800)) }
            "type" -> d.dispatch("set_text", JSONObject().put("value", a.optString("texte"))).takeUnless {
                it.toJson().contains("\"error\"", ignoreCase = true) } ?: d.dispatch("keyboard/input", JSONObject()
                .put("base64_text", Base64.encodeToString(a.optString("texte").toByteArray(), Base64.NO_WRAP))
                .put("clear", a.optBoolean("effacer", true)))
            "swipe" -> d.dispatch("swipe", JSONObject().put("startX", a.optInt("x1")).put("startY", a.optInt("y1"))
                .put("endX", a.optInt("x2")).put("endY", a.optInt("y2")).put("duration", 400))
            "back" -> d.dispatch("global", JSONObject().put("action", 1))
            "home" -> d.dispatch("global", JSONObject().put("action", 2))
            "recents" -> d.dispatch("global", JSONObject().put("action", 3))
            "open_app" -> d.dispatch("app", JSONObject().put("package", a.optString("paquet")))
            "wait", "done" -> return "ok"
            else -> return "action inconnue"
        } ?: return "cible introuvable"
        val texte = reponse.toJson()
        if (!texte.contains("\"error\"", ignoreCase = true)) return "ok"
        val erreur = try { JSONObject(texte).optString("error") } catch (_: Exception) { "" }
        return "échec" + if (erreur.isNotBlank()) " : ${erreur.take(200)}" else ""
    }

    private val SYSTEME = """
Tu pilotes un téléphone Android pour son propriétaire, qui t'a fait une DEMANDE (avec la conversation et les sessions
précédentes pour contexte). À chaque étape tu reçois ce qui est à l'écran
et tu réponds par UNE SEULE action, en JSON seul, sans texte autour :
{"action":"tap","element":12,"raison":"…"}            appuyer sur l'élément numéro 12 (ou "x":…,"y":… à la place)
{"action":"long_press","element":12,"raison":"…"}      appui long
{"action":"type","texte":"…","effacer":true,"raison":"…"}  écrire dans le champ actif (appuie d'abord dessus)
{"action":"swipe","x1":540,"y1":1800,"x2":540,"y2":600,"raison":"…"}  glisser (faire défiler, changer de page)
{"action":"back"} {"action":"home"} {"action":"recents"}
{"action":"open_app","paquet":"com.exemple","raison":"…"}  ouvrir une appli (paquet pris dans la liste)
{"action":"wait","secondes":2,"raison":"…"}            attendre un chargement
{"action":"done","resume":"…"}                         demande faite, ou impossible (explique pourquoi)
{"action":"ask","question":"…"}                        tu as besoin d'une décision ou d'une information du propriétaire :
                                                       pose ta question ; il te répondra dans la même session
Ne devine pas une décision importante : demande ("ask"). Règles : vérifie à chaque étape que l'action précédente a eu l'effet voulu avant de continuer. N'achète rien, n'envoie aucun
message ni paiement, ne supprime rien et ne change aucun réglage de sécurité, sauf si le BUT le demande explicitement.
Ne tape jamais de mot de passe ni de code : si on t'en demande un, réponds "done" en l'expliquant.
Si une action répond REGLAGES, le propriétaire n'a pas autorisé l'IA à modifier les réglages du téléphone : ne cherche pas
de détour, réponds "done" en expliquant ce qu'il doit faire lui-même. Si elle répond PAUSE, il utilise le téléphone : attends.
""".trimIndent()

    private fun notifier(contexte: Context, texte: String, terminee: Boolean, question: Boolean = false) {
        val nm = contexte.getSystemService(NotificationManager::class.java) ?: return
        nm.createNotificationChannel(NotificationChannel(CANAL, contexte.getString(R.string.pg_agent_titre), NotificationManager.IMPORTANCE_DEFAULT))
        val arret = PendingIntent.getBroadcast(contexte, 0,
            Intent(contexte, ArretAgentReceiver::class.java).setAction(ACTION_ARRETER),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val ouvrir = contexte.packageManager.getLaunchIntentForPackage(contexte.packageName)?.let {
            PendingIntent.getActivity(contexte, 1, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
        val n = NotificationCompat.Builder(contexte, CANAL)
            .setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(when { question -> contexte.getString(R.string.pg_agent_titre_question); terminee -> contexte.getString(R.string.pg_agent_titre_fini)
                else -> contexte.getString(R.string.pg_agent_titre_en_cours, Pilotage.sujetIA(contexte)) })
            .setContentText(texte)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texte))
            .setOnlyAlertOnce(!terminee)
            .setOngoing(!terminee)
            .setAutoCancel(terminee)
            .setContentIntent(ouvrir)
            .apply { if (!terminee) addAction(0, "■ " + contexte.getString(R.string.pg_agent_arreter), arret) }
            // sans bulle (réglage « Notifications seulement »), ⏸ est ici
            .apply { if (!terminee && !question && Pilotage.notificationsSeulement(contexte)) addAction(NotifDemandes.actionPause(contexte)) }
            .build()
        try { nm.notify(NOTIF, n) } catch (_: SecurityException) { }
    }
}

/** Bouton « Arrêter » de la notification de l'assistant. */
class ArretAgentReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == AgentIA.ACTION_ARRETER) Pilotage.arreterTout("arret")
    }
}
