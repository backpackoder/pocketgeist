package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.os.Handler
import android.os.Looper
import com.backpackoder.pocketgeist.service.ActionDispatcher
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import org.java_websocket.client.WebSocketClient
import org.java_websocket.handshake.ServerHandshake
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.concurrent.Executors

/**
 * Pocketgeist : le connecteur de l'appli Claude (désactivé par défaut, Réglages → Connecteur).
 * Le téléphone garde une connexion sortante vers le connecteur (par défaut l'instance commune sur Cloudflare) :
 * rien à ouvrir chez soi, pas de Tailscale. L'appli Claude se connecte au même connecteur avec le code à 6 chiffres
 * affiché ici ; ses demandes arrivent par cette connexion et passent par le même dispatcher que l'API locale, donc
 * avec toutes les protections (pause, réglages protégés, halo, bulle).
 * Identifiant et secret de l'appareil : réglages privés `pg_connecteur`, exclus des sauvegardes.
 */
object Connecteur {
    const val ADRESSE_COMMUNE = "https://pocketgeist-connector.backpackoder.workers.dev"
    private const val ANCIENNE_ADRESSE = "https://pocketgeist-connecteur.backpackoder.workers.dev" // avant le 03/11/2026
    private const val PREFS = "pg_connecteur"

    @Volatile var connecte = false
        private set
    var surEtat: (() -> Unit)? = null

    private var client: WebSocketClient? = null
    private var appli: Context? = null
    private val principal = Handler(Looper.getMainLooper())
    private val travail = Executors.newSingleThreadExecutor()
    private var attente = 5_000L

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    fun actif(c: Context) = prefs(c).getBoolean("actif", false)
    fun adresse(c: Context): String {
        val a = prefs(c).getString("adresse", ADRESSE_COMMUNE)!!.trimEnd('/')
        if (a == ANCIENNE_ADRESSE) { // l'instance commune a changé de nom : nouvelle adresse, nouvelle inscription
            prefs(c).edit().putString("adresse", ADRESSE_COMMUNE).remove("id").remove("secret").apply()
            return ADRESSE_COMMUNE
        }
        return a
    }

    /** Tout ce qui ne vaut que chez le connecteur actuel : la fiche de cet appareil, son compte et ce qu'on y a lu. */
    private fun oublier(e: android.content.SharedPreferences.Editor) =
        listOf("id", "secret", "nomme", "compte", "appareils", "ias").forEach { e.remove(it) }

    private val verrouFiche = Any() // l'adresse et la fiche qui va avec changent ensemble

    fun regler(c: Context, actif: Boolean, adresse: String) {
        val ancienne = adresse(c)
        val nouvelle = adresse.trim().trimEnd('/').ifBlank { ADRESSE_COMMUNE }
        synchronized(verrouFiche) {
            prefs(c).edit().putBoolean("actif", actif).putString("adresse", nouvelle).apply {
                if (nouvelle != ancienne) oublier(this) // autre connecteur : nouvelle inscription, et le compte de l'ancien n'y vaut rien
            }.apply()
        }
        if (nouvelle != ancienne) Partage.arreter() // le partage d'écran restait branché sur l'ancien (audit du 28/12/2026)
        arreter()
        if (actif) demarrer(c)
    }

    /** Lancé avec le service d'accessibilité ; ne fait rien si le connecteur est désactivé. */
    fun demarrer(c: Context) {
        appli = c.applicationContext
        if (!actif(c)) return
        travail.execute { connecter() }
    }

    fun arreter() {
        principal.removeCallbacksAndMessages(null)
        try { client?.close() } catch (_: Exception) { }
        client = null
        connecte = false
        principal.post { surEtat?.invoke() }
    }

    private fun appel(c: Context, chemin: String, avecAuth: Boolean, corps: JSONObject = JSONObject()): JSONObject {
        val cn = URL(adresse(c) + chemin).openConnection() as HttpURLConnection
        try {
            cn.requestMethod = "POST"; cn.connectTimeout = 15_000; cn.readTimeout = 20_000; cn.doOutput = true
            if (avecAuth) cn.setRequestProperty("Authorization", "Bearer ${prefs(c).getString("id", "")}:${prefs(c).getString("secret", "")}")
            cn.outputStream.use { it.write(corps.toString().toByteArray()) }
            val code = cn.responseCode
            val texte = (if (code in 200..299) cn.inputStream else cn.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw IllegalStateException("HTTP $code")
            return JSONObject(texte)
        } finally { cn.disconnect() }
    }

    // une seule inscription à la fois : à la première utilisation, la liaison et la demande de code s'inscrivaient en même
    // temps, avec deux identifiants différents ; l'appli Claude se reliait à celui qui n'était jamais en ligne (27/11/2026)
    @Synchronized
    private fun inscrire(c: Context) {
        if (prefs(c).getString("id", "").isNullOrBlank()) {
            val ici = adresse(c)
            val r = appel(c, "/appareil/inscription", false, JSONObject().put("genre", "telephone").put("nom", nomAppareil(c)))
            synchronized(verrouFiche) {
                check(adresse(c) == ici) { "adresse changée pendant l'inscription" } // cette fiche ne vaut rien chez l'autre connecteur
                prefs(c).edit().putString("id", r.getString("appareil_id")).putString("secret", r.getString("secret")).putBoolean("nomme", true).apply()
            }
        }
        // le nom de l'appareil, pour que l'IA le reconnaisse parmi plusieurs (inscriptions d'avant la 1.23)
        if (!prefs(c).getBoolean("nomme", false)) try {
            appel(c, "/appareil/nom", true, JSONObject().put("nom", nomAppareil(c))); prefs(c).edit().putBoolean("nomme", true).apply()
        } catch (e: Exception) { Journal.ignoree("Connecteur.inscrire", e) }
    }

    /** Le nom que la personne a donné à son téléphone (Paramètres → À propos), sinon la marque et le modèle. */
    private fun nomAppareil(c: Context): String {
        val choisi = try { android.provider.Settings.Global.getString(c.contentResolver, android.provider.Settings.Global.DEVICE_NAME) } catch (_: Exception) { null }
        if (!choisi.isNullOrBlank()) return choisi.trim().take(40)
        val marque = android.os.Build.MANUFACTURER.orEmpty().replaceFirstChar { it.uppercase() }
        val modele = android.os.Build.MODEL.orEmpty()
        return (if (modele.startsWith(marque, ignoreCase = true)) modele else "$marque $modele").trim().take(40)
    }

    @Synchronized
    private fun connecter() {
        val c = appli ?: return
        if (!actif(c) || client != null) return
        try {
            val ici = adresse(c)
            inscrire(c)
            val ws = URI(ici.replaceFirst("https://", "wss://").replaceFirst("http://", "ws://") + "/appareil/ws")
            val entetes = mapOf("Authorization" to "Bearer ${prefs(c).getString("id", "")}:${prefs(c).getString("secret", "")}")
            val cl = object : WebSocketClient(ws, entetes) {
                override fun onOpen(h: ServerHandshake?) {
                    if (client !== this) { close(); return } // désactivé ou adresse changée pendant la connexion : l'IA n'a plus accès
                    connecte = true; attente = 5_000L
                    principal.post { surEtat?.invoke() }
                    garderEnVie(this)
                    AutresAppareils.bonjour()
                }
                override fun onMessage(message: String?) {
                    if (message == null || message == "pong" || client !== this) return
                    travail.execute { executer(this, message) }
                }
                override fun onClose(code: Int, raison: String?, distant: Boolean) {
                    if (client !== this) return // pas un ancien (audit)
                    // fiche effacée sur le connecteur (410 à la connexion, 4401 en cours) : nouvelle inscription
                    if (code == 4401 || raison.orEmpty().contains(" 410")) prefs(c).edit().remove("id").remove("secret").remove("nomme").apply()
                    perdu()
                }
                override fun onError(ex: Exception?) { }
            }
            if (ws.scheme == "wss") cl.setSocketFactory(javax.net.ssl.SSLSocketFactory.getDefault())
            client = cl
            if (!actif(c) || adresse(c) != ici) { if (client === cl) client = null; if (actif(c)) perdu(); return }
            cl.connect()
        } catch (_: Exception) {
            client = null
            perdu()
        }
    }

    private fun perdu() {
        val c = appli
        client = null
        connecte = false
        AutresAppareils.coupee()
        principal.post { surEtat?.invoke() }
        if (c != null && actif(c)) {
            principal.postDelayed({ travail.execute { connecter() } }, attente)
            attente = (attente * 2).coerceAtMost(120_000L)
        }
    }

    /** Un message de ce téléphone au connecteur (sans réponse). */
    internal fun envoyer(m: JSONObject): Boolean {
        val cl = client ?: return false; if (!connecte || !cl.isOpen) return false
        return try { cl.send(m.toString()); true } catch (e: Exception) { Journal.ignoree("Connecteur.envoyer", e); false }
    }

    private fun garderEnVie(cl: WebSocketClient) {
        principal.postDelayed({
            if (client === cl && cl.isOpen) { try { cl.send("ping") } catch (e: Exception) { Journal.ignoree("Connecteur.garderEnVie", e) }; garderEnVie(cl) }
        }, 45_000L)
    }

    /** Un ordre du connecteur : {"id", "method", "params"} → même dispatcher que l'API locale → {"id", "result"}. */
    private fun executer(cl: WebSocketClient, message: String) {
        val d = try { JSONObject(message) } catch (_: Exception) { return }
        val id = d.opt("id")
        // le navigateur cloud de la personne : ce téléphone relaie (fil à part : une attente là-bas ne bloque pas le téléphone)
        when (d.optString("method")) {
            // les IA des autres appareils du compte (29/12/2026) : sans réponse attendue
            "autres/travaux" -> { d.optJSONObject("params")?.let { AutresAppareils.recevoir(it) }; return }
            "autres/ordre" -> { d.optJSONObject("params")?.let { Pilotage.ordreDAilleurs(it.optString("cle"), it.optString("quoi")) }; return }
            "distant/etat" -> {
                val c = appli
                val r = JSONObject().put("relie", c != null && Distant.relie(c)).put("nom", Distant.nom)
                    .put("copies", c != null && MonCloud.relie(c))   // il sait joindre les navigateurs en plus du cloud
                try { cl.send(JSONObject().put("id", id).put("result", r).toString()) } catch (e: Exception) { Journal.ignoree("Connecteur.executer", e) }
                return
            }
            "liaison/confirmer" -> {
                // un code de ce téléphone vient d'être tapé sur la page de connexion : la personne confirme ici (01/12/2026)
                val c = appli
                val dem = d.optJSONObject("params")?.optString("demande").orEmpty()
                if (c != null && dem.matches(Regex("^[A-Za-z0-9_-]{8,64}$"))) principal.post {
                    try {
                        c.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("pocketgeist://approuver?d=$dem"))
                            .setPackage(c.packageName).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                    } catch (e: Exception) { Journal.ignoree("Connecteur.executer", e) }
                }
                try { cl.send(JSONObject().put("id", id).put("result", JSONObject().put("ok", true)).toString()) } catch (e: Exception) { Journal.ignoree("Connecteur.executer", e) }
                return
            }
            "distant/appel" -> {
                val c = appli ?: return
                val p = d.optJSONObject("params") ?: JSONObject()
                Thread({
                    val r = Distant.appelIA(c, p.optString("action"), p.optJSONObject("donnees") ?: JSONObject(), p.optString("navigateur"))
                    try { cl.send(JSONObject().put("id", id).put("result", r).toString()) } catch (e: Exception) { Journal.ignoree("Connecteur.executer", e) }
                }, "pg-distant-relais").apply { isDaemon = true; start() }
                return
            }
        }
        val service = PocketgeistAccessibilityService.getInstance()
        val reponse = if (service == null) {
            JSONObject().put("id", id).put("result", JSONObject().put("status", "error").put("error", "Accessibilité de Pocketgeist désactivée"))
        } else {
            val r = try {
                service.getActionDispatcher().dispatch(d.optString("method"), d.optJSONObject("params") ?: JSONObject(),
                    ActionDispatcher.Origin.WEBSOCKET_REVERSE).toJson()
            } catch (e: Exception) { JSONObject().put("status", "error").put("error", e.message ?: "erreur").toString() }
            JSONObject().put("id", id).put("result", try { JSONObject(r) } catch (_: Exception) { r })
        }
        try { cl.send(reponse.toString()) } catch (e: Exception) { Journal.ignoree("Connecteur.executer", e) }
    }

    /** Code à 6 chiffres (2 minutes) à taper dans la page de connexion de l'appli Claude. */
    fun demanderCode(c: Context): String {
        inscrire(c)
        // confirmer : après ce code, le connecteur me demande encore « Autoriser ? » (01/12/2026) : deviner le code ne suffit pas
        return appel(c, "/appareil/code", true, JSONObject().put("confirmer", true)).getString("code")
    }

    /** Valide la demande de connexion ouverte dans la page du connecteur (bouton « Ouvrir Pocketgeist pour autoriser »). */
    /** Le nom de l'IA qui demande, tel que le connecteur le connaît. */
    fun nomDemande(c: Context, demande: String): String? {
        inscrire(c)
        return appel(c, "/appareil/demande", true, JSONObject().put("demande", demande)).optString("nom").ifBlank { null }
    }

    fun approuver(c: Context, demande: String) {
        inscrire(c)
        val cn = URL(adresse(c) + "/appareil/approuver").openConnection() as HttpURLConnection
        try {
            cn.requestMethod = "POST"; cn.connectTimeout = 15_000; cn.readTimeout = 20_000; cn.doOutput = true
            cn.setRequestProperty("Content-Type", "application/json")
            cn.setRequestProperty("Authorization", "Bearer ${prefs(c).getString("id", "")}:${prefs(c).getString("secret", "")}")
            cn.outputStream.use { it.write(JSONObject().put("demande", demande).toString().toByteArray()) }
            val code = cn.responseCode
            if (code == 410) throw IllegalStateException(c.getString(com.backpackoder.pocketgeist.R.string.pg_connecteur_demande_expiree))
            if (code !in 200..299) throw IllegalStateException("HTTP $code")
        } finally { cn.disconnect() }
    }

    /** La personne a refusé la liaison : la page de connexion l'affiche et rien n'est relié. */
    fun refuser(c: Context, demande: String) {
        try { appel(c, "/appareil/refuser", true, JSONObject().put("demande", demande)) } catch (e: Exception) { Journal.ignoree("Connecteur.refuser", e) }
    }

    // ---- Compte Pocketgeist (16/12/2026) : e-mail + code reçu par mail ; relie les appareils d'une même personne ----
    /** L'adresse masquée du compte (« t•••@gmail.com »), ou "" sans compte. */
    fun compte(c: Context): String = prefs(c).getString("compte", "").orEmpty()

    /** L'identité de cet appareil auprès du connecteur (pour le tunnel du partage d'écran), ou null s'il n'est pas inscrit. */
    internal fun identite(c: Context): Pair<String, String>? {
        val id = prefs(c).getString("id", "").orEmpty(); val secret = prefs(c).getString("secret", "").orEmpty()
        return if (id.isBlank() || secret.isBlank()) null else id to secret
    }

    /** Le nom de cet appareil dans le compte (la personne peut l'avoir changé), sinon son nom de téléphone. */
    internal fun nomDeCetAppareil(c: Context): String {
        val l = derniersAppareils(c)
        if (l != null) for (i in 0 until l.length()) l.getJSONObject(i).let { if (it.optBoolean("moi") && it.optString("nom").isNotBlank()) return it.optString("nom") }
        return nomAppareil(c)
    }

    /** Comme [appel], mais l'erreur du connecteur revient dans la réponse (« erreur » : adresse, code, trop, envoi…). */
    private fun appelCompte(c: Context, chemin: String, corps: JSONObject): JSONObject {
        inscrire(c)
        val r = envoyerCompte(c, chemin, corps)
        if (r.optString("erreur") != "inconnu") return r
        // fiche effacée du connecteur (jamais reliée pendant 30 jours) : inscription à neuf, puis une seule nouvelle demande
        prefs(c).edit().remove("id").remove("secret").apply()
        inscrire(c)
        return envoyerCompte(c, chemin, corps)
    }

    private fun envoyerCompte(c: Context, chemin: String, corps: JSONObject): JSONObject {
        val cn = URL(adresse(c) + chemin).openConnection() as HttpURLConnection
        try {
            cn.requestMethod = "POST"; cn.connectTimeout = 15_000; cn.readTimeout = 30_000; cn.doOutput = true
            cn.setRequestProperty("Content-Type", "application/json")
            cn.setRequestProperty("Authorization", "Bearer ${prefs(c).getString("id", "")}:${prefs(c).getString("secret", "")}")
            cn.outputStream.use { it.write(corps.toString().toByteArray()) }
            val code = cn.responseCode
            val texte = (if (code in 200..299) cn.inputStream else cn.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            return try { JSONObject(texte) } catch (_: Exception) { JSONObject().put("erreur", "http $code") }
        } finally { cn.disconnect() }
    }

    /** Envoie un code à l'adresse. Réponse : ok + compte (masqué), ou erreur. */
    fun compteCode(c: Context, email: String): JSONObject =
        appelCompte(c, "/compte/code", JSONObject().put("email", email.trim()).put("langue", java.util.Locale.getDefault().language))

    /** Rejoint le compte avec le code reçu. */
    fun compteConnexion(c: Context, email: String, code: String): JSONObject {
        val r = appelCompte(c, "/compte/connexion", JSONObject().put("email", email.trim()).put("code", code.trim()))
        if (r.optBoolean("ok")) prefs(c).edit().putString("compte", r.optString("compte")).apply()
        return r
    }

    /** Les appareils du compte : id, nom, genre (telephone, pc…), moi, en_ligne. */
    fun compteAppareils(c: Context): JSONObject {
        val r = appelCompte(c, "/compte/appareils", JSONObject())
        if (!r.has("erreur")) prefs(c).edit().putString("compte", r.optString("compte")) // retiré ailleurs : plus de compte ici
            .putString("appareils", r.optJSONArray("appareils")?.toString()).apply()
        if (!r.has("erreur") && r.optString("compte").isBlank()) Partage.arreter()
        return r
    }

    /** La dernière liste reçue, pour l'afficher sans attendre ; null si elle n'est pas encore connue. */
    fun derniersAppareils(c: Context): org.json.JSONArray? =
        try { prefs(c).getString("appareils", null)?.let { org.json.JSONArray(it) } } catch (_: Exception) { null }

    /** Le nom d'un appareil du compte (celui-ci ou un autre) ; il remplace l'ancien sur tous les appareils. */
    fun compteRenommer(c: Context, appareil: String, nom: String): JSONObject =
        appelCompte(c, "/compte/renommer", JSONObject().put("appareil", appareil).put("nom", nom))

    /** L'adresse de la page d'un cloud du compte, par le tunnel du connecteur (billet valable 60 s, une fois). */
    fun compteOuvrir(c: Context, appareil: String): JSONObject = appelCompte(c, "/compte/ouvrir", JSONObject().put("appareil", appareil))

    /** Quitte le compte (appareil = null) ou en retire un autre appareil. */
    fun compteRetirer(c: Context, appareil: String?): JSONObject {
        val r = appelCompte(c, "/compte/retirer", JSONObject().apply { if (appareil != null) put("appareil", appareil) })
        if (appareil == null && r.optBoolean("ok")) prefs(c).edit().remove("compte").remove("appareils").apply()
        return r
    }

    /** Relit quelles applis d'IA (Claude, ChatGPT, Gemini…) sont reliées à ce téléphone ; appel au réseau. */
    fun relireIas(c: Context): List<String> {
        inscrire(c)
        val r = appel(c, "/appareil/comptes", true)
        val l = r.optJSONArray("ias")?.let { t -> (0 until t.length()).map { t.getString(it) } } ?: emptyList()
        prefs(c).edit().putString("ias", l.joinToString(",")).apply()
        return l
    }

    /** Les applis d'IA reliées, telles que lues la dernière fois (pour l'afficher sans attendre) ; vide, connecteur éteint. */
    fun ias(c: Context): List<String> = if (!actif(c)) emptyList() else prefs(c).getString("ias", "").orEmpty().split(',').filter { it.isNotBlank() }

    /** Déconnecte tous les comptes Claude reliés à ce téléphone et efface sa fiche sur le connecteur ; le téléphone
     *  oublie son identifiant (nouvelle inscription, sans aucune connexion, si le connecteur reste allumé). */
    fun revoquer(c: Context) {
        appel(c, "/appareil/revoquer", true)
        prefs(c).edit().also { oublier(it) }.apply() // la fiche effacée quitte aussi le compte
        Partage.arreter()
        arreter()
        if (actif(c)) demarrer(c)
    }
}
