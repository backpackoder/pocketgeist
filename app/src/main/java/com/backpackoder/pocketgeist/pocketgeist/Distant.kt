package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/**
 * L'IA travaille sur un appareil ailleurs (NAS, VPS) : la bulle suit sa séance. C'est le téléphone qui appelle l'appareil
 * (attente longue), parce qu'il est souvent derrière une box ou en 4G. Réglages : adresse et jeton de Pocketgeist Distant.
 */
object Distant {
    private const val PREFS = "pg_distant"
    private val envois = Executors.newSingleThreadExecutor()
    @Volatile private var fil: Thread? = null
    private var version = 0
    private var annoncesVues = emptyList<String>()
    private var aToiVu = ""
    private var enSeance = false

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private fun adresse(c: Context) = prefs(c).getString("adresse", "").orEmpty().trimEnd('/')
    private fun jeton(c: Context) = prefs(c).getString("jeton", "").orEmpty()
    @Volatile var aMoi = false
        private set
    private var bureau = ""
    /** Le vrai écran de l'appareil, en vidéo (bureau.) : en lecture seule (#shared) d'habitude, avec la main quand c'est à moi. */
    /** D'habitude je regarde seulement (#shared : l'écran garde sa taille de bureau, mes touchers ne passent pas) ; quand
     *  c'est à moi, la vue passe « avec la main » (l'écran prend la taille du téléphone). */
    /** Le navigateur distant, toujours « avec la main » : je peux y aller et cliquer quand je veux (décidé le 08/11/2026). */
    fun voir(c: Context) = bureau.split("#")[0].trimEnd('/') + "/?v=main"
    /** Le nom que la personne donne à son appareil distant (« NAS », « VPS »…), donné par l'appareil lui-même. */
    @Volatile var nom = ""
    /** L'IA s'en sert en ce moment (séance acceptée, ici ou ailleurs). */
    @Volatile var occupe = false
    /** La séance est en pause (« À toi » ou pause manuelle) : le halo du navigateur passe à l'orange. */
    @Volatile var enPause = false
    /** J'ai choisi « Via l'appli » sur ce téléphone : la demande du navigateur qui suit est acceptée d'office (jusqu'à cette heure). */
    @Volatile var preAccord = 0L
    @Volatile private var questionVue = 0
    fun pret() = bureau.isNotBlank()

    /** Un appareil de travail est relié : la demande propose de l'y envoyer. */
    fun relie(c: Context) = adresse(c).isNotBlank()

    fun regler(c: Context, adresse: String, jeton: String) {
        prefs(c).edit().putString("adresse", adresse.trim().trimEnd('/')).putString("jeton", jeton.trim()).apply()
        bureau = ""; nom = ""
        demarrer(c)
    }

    /** L'adresse réglée (affichée dans les Réglages ; le jeton, jamais). */
    fun adresseReglee(c: Context) = adresse(c)

    /** Le jeton du cloud : le même ouvre la page Mon cloud (MonCloud.kt) ; jamais affiché. */
    internal fun jetonRegle(c: Context) = jeton(c)

    /** L'adresse de l'écran annoncée par l'appareil (« voir »), telle quelle : sous Mon cloud, c'est <Mon cloud>/ecran. */
    fun adresseVoir() = bureau.split("#")[0].trimEnd('/')

    /** Plus de navigateur cloud : adresse et jeton oubliés. */
    fun oublier(c: Context) {
        prefs(c).edit().remove("adresse").remove("jeton").apply()
        bureau = ""; nom = ""; occupe = false
    }

    /**
     * Une action de l'IA pour le navigateur cloud, reçue par le connecteur de l'appli Claude (27/11/2026) : ce téléphone
     * sert de relais vers le navigateur de la personne (son VPS, son NAS), qu'il joint déjà pour la bulle. L'accord, les
     * pauses et les réglages s'appliquent là-bas, comme pour toute IA. Renvoie la réponse du navigateur telle quelle.
     */
    fun appelIA(c: Context, action: String, donnees: JSONObject): JSONObject {
        if (adresse(c).isBlank()) return JSONObject().put("erreur", "Aucun navigateur cloud réglé sur ce téléphone.")
        if (!action.matches(Regex("[a-z_/]{1,40}")) || action in setOf("suivre", "repondre", "vue/defiler"))
            return JSONObject().put("erreur", "Action refusée : $action")
        val x = URL(adresse(c) + "/" + action).openConnection() as HttpURLConnection
        try {
            x.requestMethod = "POST"; x.doOutput = true; x.connectTimeout = 15_000; x.readTimeout = 260_000
            x.setRequestProperty("Authorization", "Bearer " + jeton(c))
            x.setRequestProperty("Content-Type", "application/json")
            x.outputStream.use { it.write(donnees.toString().toByteArray()) }
            val code = x.responseCode
            val texte = (if (code in 200..299) x.inputStream else x.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            return try { JSONObject(texte) } catch (_: Exception) { JSONObject().put("erreur", "Réponse illisible du navigateur (HTTP $code)") }
        } catch (e: Exception) {
            return JSONObject().put("erreur", "Navigateur cloud injoignable : " + (e.message ?: e.javaClass.simpleName))
        } finally { x.disconnect() }
    }

    private fun appel(c: Context, chemin: String, corps: JSONObject, delai: Int): JSONObject {
        val x = URL(adresse(c) + chemin).openConnection() as HttpURLConnection
        try {
            x.requestMethod = "POST"; x.doOutput = true; x.connectTimeout = 10_000; x.readTimeout = delai
            x.setRequestProperty("Authorization", "Bearer " + jeton(c))
            x.setRequestProperty("Content-Type", "application/json")
            x.outputStream.use { it.write(corps.toString().toByteArray()) }
            return JSONObject(x.inputStream.bufferedReader().readText())
        } finally { x.disconnect() }
    }

    /** Ma vue fait défiler la page du navigateur distant (le serveur le fait lui-même ; regroupé toutes les 80 ms). */
    @Volatile private var aDefiler = 0f
    @Volatile private var defilementPrevu = false
    fun defiler(c: Context, dy: Float, x: Float, y: Float) {
        synchronized(this) { aDefiler += dy; if (defilementPrevu) return; defilementPrevu = true }
        envois.execute {
            try { Thread.sleep(80) } catch (_: InterruptedException) { }
            val d = synchronized(this) { val v = aDefiler; aDefiler = 0f; defilementPrevu = false; v }
            if (d != 0f) try { appel(c, "/vue/defiler", JSONObject().put("dy", d.toDouble()).put("x", x.toDouble()).put("y", y.toDouble()), 8_000) }
            catch (e: Exception) { Journal.note("distant_erreur", "erreur" to "defiler: " + e.message) }
        }
    }

    fun repondre(c: Context, quoi: String, texte: String? = null) {
        envois.execute { try { appel(c, "/repondre", JSONObject().put("quoi", quoi).put("par", "telephone").apply { texte?.let { put("texte", it) } }, 10_000) } catch (e: Exception) { Journal.note("distant_erreur", "erreur" to e.message) } }
    }

    fun demarrer(c0: Context) {
        val c = c0.applicationContext
        if (fil?.isAlive == true || adresse(c).isBlank()) return
        fil = Thread({
            // délai croissant quand la liaison tombe (15 s, 30 s, 1 min… jusqu'à 5 min) et une seule ligne au journal par
            // panne (1 074 lignes d'erreur en 10 jours sur un téléphone : lot 5 de l'évaluation, 15/11/2026)
            var attente = 15_000L; var derniereErreur = ""
            while (true) {
                try {
                    val r = appel(c, "/suivre", JSONObject().put("depuis", version), 35_000)
                    version = r.optInt("version"); appliquer(c, r)
                    if (derniereErreur.isNotEmpty()) Journal.note("distant_retabli")
                    attente = 15_000L; derniereErreur = ""
                } catch (e: Exception) {
                    val m = e.message ?: e.javaClass.simpleName
                    if (m != derniereErreur) { Journal.note("distant_erreur", "erreur" to m); derniereErreur = m }
                    try { Thread.sleep(attente) } catch (_: InterruptedException) { }
                    attente = Regles.prochaineAttente(attente)
                }
            }
        }, "pg-distant").apply { isDaemon = true; start() }
    }

    private fun appliquer(c: Context, r: JSONObject) {
        val etat = r.optString("etat"); bureau = r.optString("voir"); aMoi = r.optString("pause") == "a_toi"
        nom = r.optString("nom").trim().take(40); occupe = etat == "accepte"; enPause = !r.isNull("pause") && r.optString("pause").isNotBlank()
        val a = r.optJSONArray("annonces")
        val annonces = (0 until (a?.length() ?: 0)).map { a!!.getString(it) }
        when (etat) {
            "demande" -> {
                enSeance = true; annoncesVues = emptyList(); Pilotage.demandeDistante(c, r.optString("raison"), r.optString("ia"))
                // « Avant que l'IA commence : commencer tout de suite » vaut aussi pour le cloud (26/11/2026) : rien n'est fait ici
                if (Pilotage.modeAccord(c) == "rien") { Pilotage.accepterAccord(); return }
                // j'ai déjà choisi « Via l'appli » ici : accepté d'office, et le navigateur s'ouvre
                if (android.os.SystemClock.elapsedRealtime() < preAccord) { preAccord = 0L; Pilotage.accepterAccord(); Pilotage.ouvrirVue() }
            }
            // acceptée sur un autre appareil (le PC) : la séance est à lui ; ici, la demande disparaît et rien ne s'ouvre
            "accepte" -> if (r.optString("par").let { it.isNotBlank() && it != "telephone" }) {
                if (enSeance) { enSeance = false; annoncesVues = emptyList(); aToiVu = ""; Pilotage.finDistante() }
            } else {
                enSeance = true; Pilotage.seanceDistante()
                annonces.filter { it !in annoncesVues }.forEach { Pilotage.annoncer(it) }
                annoncesVues = annonces
                val t = r.optString("a_toi")
                if (r.optString("pause") == "a_toi" && t != aToiVu) { aToiVu = t; Pilotage.aToiOuvert = false; Pilotage.aToi(t) } // mon tour : le ▶ de la bulle m'emmène dans l'écran
                if (r.isNull("pause") || r.optString("pause") != "a_toi") aToiVu = ""
                Pilotage.pauseDistante(r.optString("pause") == "manuelle") // pause faite sur le PC : la bulle d'ici la montre
                // la question de l'IA (16/11/2026) : la même discussion que sur ce téléphone ; répondue ailleurs ou retirée, elle disparaît
                val q = r.optJSONObject("question")
                if (r.optString("pause") == "question" && q != null) {
                    val num = q.optInt("num")
                    if (num != questionVue) { questionVue = num; Pilotage.question(q.optString("texte"), (0 until (q.optJSONArray("choix")?.length() ?: 0)).map { q.getJSONArray("choix").getString(it) }) }
                } else if (questionVue != 0) { questionVue = 0; Pilotage.retirerQuestion() }
            }
            else -> if (enSeance) { enSeance = false; annoncesVues = emptyList(); aToiVu = ""; Pilotage.finDistante() }
        }
    }
}
