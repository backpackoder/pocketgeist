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
    /** Ce que la personne doit toucher dans le navigateur du cloud, en pixels de son écran (1280 × 800) ; null : inconnu. */
    @Volatile var zoneAToi: android.graphics.Rect? = null
    /** L'écran suivi : largeur, hauteur (en points), échelle ; 824 × 1648 à 1,6 pour une session au format téléphone. */
    @Volatile var ecran = floatArrayOf(1280f, 800f, 1f)
    private var enSeance = false

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private fun adresse(c: Context) = prefs(c).getString("adresse", "").orEmpty().trimEnd('/')
    private fun jeton(c: Context) = prefs(c).getString("jeton", "").orEmpty()
    /** Le Distant que la bulle suit : celui du navigateur principal, ou celui d'un navigateur en plus du cloud tant que l'IA
     *  s'en sert (16/12/2026) ; ses demandes d'accord, annonces et questions passent alors par lui. */
    @Volatile private var cible = ""
    @Volatile private var cibleVue = 0L
    @Volatile private var suiviEnCours: HttpURLConnection? = null
    @Volatile private var suiviCoupe = false
    private fun base(c: Context) = cible.ifBlank { adresse(c) }
    /** Une clé ne part jamais avec l'adresse d'un autre cloud : adresse et clé se lisent et changent ensemble. */
    private val verrou = Object()
    private fun baseEtJeton(c: Context) = synchronized(verrou) { base(c) to jeton(c) }
    @Volatile private var fiche = 0   // change à chaque cloud relié ou oublié : la réponse en route de l'ancien ne compte plus

    /** Rien de l'ancien cloud ne reste : la clé du nouveau partait chez lui, et la bulle continuait de le suivre
     *  (audit du 28/12/2026). */
    private fun changerDeCloud(ecrire: () -> Unit) {
        synchronized(verrou) {
            ecrire()
            fiche++; cible = ""; version = 0; reponseVue = -1; suiviCoupe = true
            bureau = ""; nom = ""; occupe = false; enPause = false; aMoi = false
            autres.clear(); dernier = null; aCote = false
            verrou.notifyAll()   // la boucle n'attend pas la fin de sa pause (jusqu'à 5 min)
        }
        try { suiviEnCours?.disconnect() } catch (_: Exception) { }
        if (enSeance) { enSeance = false; annoncesVues = emptyList(); aToiVu = ""; Pilotage.finDistante() }
    }

    // ---- Plusieurs IA en même temps (29/12/2026) ----
    /** Le dernier état reçu du navigateur suivi, et s'il est affiché à côté (une IA se sert déjà de ce téléphone). */
    @Volatile private var dernier: JSONObject? = null
    @Volatile private var aCote = false
    private fun enCours(r: JSONObject?) = r != null && r.optString("etat") in setOf("demande", "accepte")
    /** D'autres navigateurs du cloud où une IA travaille en même temps : leur adresse et leur dernier état. */
    private val autres = java.util.concurrent.ConcurrentHashMap<String, Voisin>()
    private class Voisin(val base: String, val fiche: Int) { @Volatile var etat: JSONObject? = null; @Volatile var vu = android.os.SystemClock.elapsedRealtime() }

    /** Une IA vient demander ce téléphone pendant qu'une autre travaille dans le cloud : celle du cloud continue, à côté. */
    fun mettreACote() { enSeance = false; annoncesVues = emptyList(); aToiVu = ""; questionVue = 0; aCote = enCours(dernier); Pilotage.travauxChanges() }
    /** Le téléphone est libre : la séance du cloud reprend la bulle. */
    fun reprendreLaBulle(c: Context) { if (aCote) envois.execute { val r = dernier; if (r != null) appliquer(c, r) } }

    /** Les séances du cloud qui ne tiennent pas la bulle. */
    fun travaux(c: Context): List<Travaux.Travail> {
        val defaut = c.getString(com.backpackoder.pocketgeist.R.string.pg_travail_cloud)
        return listOfNotNull(if (aCote) Travaux.duCloud("cloud", dernier, defaut) else null) +
            autres.values.sortedBy { it.base }.mapNotNull { Travaux.duCloud("cloud:" + it.base, it.etat, defaut) }
    }
    /** La question posée par une IA du cloud affichée à côté : son texte et ses choix. */
    fun question(cle: String): Pair<String, List<String>>? = etatDe(cle)?.optJSONObject("question")?.let { q ->
        q.optString("texte") to (0 until (q.optJSONArray("choix")?.length() ?: 0)).map { q.getJSONArray("choix").getString(it) } }
    private fun etatDe(cle: String) = if (cle == "cloud") dernier else autres[cle.removePrefix("cloud:")]?.etat
    fun repondreA(c: Context, cle: String, quoi: String, texte: String? = null) = repondre(c, quoi, texte, if (cle == "cloud") null else cle.removePrefix("cloud:"))

    /** « Voir » un navigateur suivi à côté : il devient celui que la vue montre ; l'ancien reste suivi s'il travaille. */
    fun montrer(cle: String) {
        if (cle == "cloud") return
        val base = cle.removePrefix("cloud:"); val v = autres[base] ?: return
        suivreCible(if (base == adresseConnue) "" else base, force = true)
        dernier = v.etat; aCote = true; v.etat?.let { r -> bureau = r.optString("voir"); occupe = r.optString("etat") == "accepte" }
        Pilotage.travauxChanges()
    }
    @Volatile private var adresseConnue = ""

    private fun suivreACote(c: Context, base: String) {
        val f = fiche; val cle = jeton(c)
        autres[base]?.let { it.vu = android.os.SystemClock.elapsedRealtime(); return }
        val v = Voisin(base, f); if (autres.putIfAbsent(base, v) != null) return
        Thread({
            var version = 0; var pannes = 0
            while (autres[base] === v && f == fiche) {
                try {
                    val r = appelA(base, cle, "/suivre", JSONObject().put("depuis", version), 35_000)
                    version = r.optInt("version"); pannes = 0
                    val change = v.etat?.toString() != r.toString(); v.etat = r
                    if (autres[base] !== v) break
                    if (change) Pilotage.travauxChanges()
                    if (!enCours(r) && android.os.SystemClock.elapsedRealtime() - v.vu > 60_000) break
                } catch (e: Exception) { if (++pannes > 5) break; Thread.sleep(5_000) }
            }
            autres.remove(base, v); Pilotage.travauxChanges()
        }, "pg-distant-a-cote").apply { isDaemon = true; start() }
    }

    /** L'IA vise un navigateur : la bulle le suit, sauf si une IA travaille déjà dans celui qu'elle suit (l'autre s'ajoute à côté). */
    private fun viser(c: Context, nouvelle: String) {
        adresseConnue = adresse(c)
        if (nouvelle != cible && enCours(dernier)) { suivreACote(c, nouvelle.ifBlank { adresse(c) }); return }
        suivreCible(nouvelle)
        autres.remove(nouvelle.ifBlank { adresse(c) })
    }

    /** L'IA vise un autre navigateur : la bulle le suit tout de suite (la longue attente en cours est coupée). */
    private fun suivreCible(nouvelle: String, force: Boolean = false) {
        if (nouvelle.isNotBlank()) cibleVue = android.os.SystemClock.elapsedRealtime()
        if (nouvelle == cible) return
        if (force) { // l'ancien continue d'être suivi à côté
            val c = Pilotage.contexte(); val ancien = cible.ifBlank { adresseConnue }
            autres.remove(nouvelle.ifBlank { adresseConnue })
            if (c != null && enCours(dernier) && ancien.isNotBlank()) { val e = dernier; suivreACote(c, ancien); autres[ancien]?.etat = e }
        }
        dernier = null
        cible = nouvelle; version = 0; suiviCoupe = true; reponseVue = -1
        try { suiviEnCours?.disconnect() } catch (_: Exception) { }
    }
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
    @Volatile private var reponseVue = -1   // -1 : pas encore lu (la réponse déjà là en arrivant n'est pas rejouée)
    fun pret() = bureau.isNotBlank()

    /** Un appareil de travail est relié : la demande propose de l'y envoyer. */
    fun relie(c: Context) = adresse(c).isNotBlank()

    fun regler(c: Context, adresse: String, jeton: String) {
        changerDeCloud { prefs(c).edit().putString("adresse", adresse.trim().trimEnd('/')).putString("jeton", jeton.trim()).apply() }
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
        changerDeCloud { prefs(c).edit().remove("adresse").remove("jeton").apply() }
    }

    /**
     * Une action de l'IA pour le navigateur cloud, reçue par le connecteur de l'appli Claude (27/11/2026) : ce téléphone
     * sert de relais vers le navigateur de la personne (son VPS, son NAS), qu'il joint déjà pour la bulle. L'accord, les
     * pauses et les réglages s'appliquent là-bas, comme pour toute IA. Renvoie la réponse du navigateur telle quelle.
     */
    fun appelIA(c: Context, demandee: String, donnees: JSONObject, navigateur: String = ""): JSONObject {
        val action = if (demandee == "repondre") "dire" else demandee // ancien nom : « repondre » est celui des boutons de la bulle
        if (action == "navigateurs") return navigateursCloud(c)
        // un navigateur en plus du cloud (navigateur-2…) : son Pocketgeist Distant, par la page Mon cloud (16/12/2026)
        val copie = navigateur.isNotBlank() && navigateur != "navigateur"
        if (copie && !navigateur.matches(Regex("navigateur-[0-9]{1,2}")))
            return JSONObject().put("erreur", "Navigateur inconnu : $navigateur (action « navigateurs » pour la liste)")
        if (copie && !MonCloud.relie(c)) return JSONObject().put("erreur", "Ce téléphone n'est pas relié à Mon cloud : seul le navigateur principal est joignable.")
        if (!copie && adresse(c).isBlank()) return JSONObject().put("erreur", "Aucun navigateur cloud réglé sur ce téléphone.")
        if (!action.matches(Regex("[a-z_/]{1,40}")) || action in RESERVEES)
            return JSONObject().put("erreur", "Action refusée : $action")
        if (copie) allumerCopie(c, navigateur)?.let { return it }
        val base = if (copie) MonCloud.adresse(c).trimEnd('/') + "/distant-" + navigateur else adresse(c)
        viser(c, if (copie) base else "")
        val x = URL("$base/$action").openConnection() as HttpURLConnection
        try {
            x.requestMethod = "POST"; x.doOutput = true; x.connectTimeout = 15_000; x.readTimeout = 260_000
            x.setRequestProperty("Authorization", "Bearer " + jeton(c))
            x.setRequestProperty("Content-Type", "application/json")
            x.outputStream.use { it.write(donnees.toString().toByteArray()) }
            val code = x.responseCode
            val texte = (if (code in 200..299) x.inputStream else x.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            return try { JSONObject(texte) } catch (_: Exception) { JSONObject().put("erreur", "Réponse illisible du navigateur (HTTP $code)") }
        } catch (e: java.net.ConnectException) {
            // le navigateur principal est éteint : Mon cloud l'allume, puis l'IA recommence (27/12/2026)
            if (!copie && MonCloud.relie(c)) allumerCopie(c, "navigateur")?.let { return it }
            return JSONObject().put("erreur", "PAUSE: le navigateur était éteint, il vient d'être allumé : recommence.")
        } catch (e: Exception) {
            return JSONObject().put("erreur", "Navigateur cloud injoignable : " + (e.message ?: e.javaClass.simpleName))
        } finally { x.disconnect() }
    }

    /** Les gestes de la personne et de sa bulle : jamais une IA (« main » rendait la main à sa place et levait la pause, 29/12/2026). */
    internal val RESERVEES = setOf("suivre", "repondre", "main", "vue/defiler")

    /** Une requête à la page Mon cloud, avec le jeton du cloud ; sans corps : GET. */
    private fun monCloud(c: Context, chemin: String, corps: JSONObject?, delai: Int = 20_000): JSONObject {
        val x = URL(MonCloud.adresse(c).trimEnd('/') + chemin).openConnection() as HttpURLConnection
        try {
            x.connectTimeout = 10_000; x.readTimeout = delai
            x.setRequestProperty("Authorization", "Bearer " + jeton(c))
            if (corps != null) {
                x.requestMethod = "POST"; x.doOutput = true
                x.setRequestProperty("Content-Type", "application/json")
                x.outputStream.use { it.write(corps.toString().toByteArray()) }
            }
            val code = x.responseCode
            val texte = (if (code in 200..299) x.inputStream else x.errorStream)?.bufferedReader()?.use { it.readText() } ?: "{}"
            return try { JSONObject(texte) } catch (_: Exception) { JSONObject().put("erreur", "HTTP $code") }
        } finally { x.disconnect() }
    }

    /** Les navigateurs du cloud que l'IA peut viser (le principal, puis ceux en plus), avec leur nom et leur état. */
    internal fun navigateursCloud(c: Context): JSONObject {
        val liste = org.json.JSONArray()
        if (!MonCloud.relie(c)) {
            if (adresse(c).isNotBlank()) liste.put(JSONObject().put("navigateur", "navigateur").put("nom", nom))
            return JSONObject().put("navigateurs", liste)
        }
        val e = try { monCloud(c, "/api/etat", null) } catch (ex: Exception) {
            return JSONObject().put("erreur", "Mon cloud injoignable : " + (ex.message ?: ex.javaClass.simpleName))
        }
        if (e.has("erreur")) return JSONObject().put("erreur", "Mon cloud : " + e.optString("erreur"))
        fun ajouter(v: JSONObject?) { if (v != null) liste.put(JSONObject().put("navigateur", v.optString("id")).put("nom", v.optString("nom")).put("etat", v.optString("etat"))) }
        ajouter(e.optJSONObject("navigateur"))
        val extras = e.optJSONArray("extras") ?: org.json.JSONArray()
        for (i in 0 until extras.length()) extras.optJSONObject(i)?.takeIf { it.optString("genre") == "navigateur" }?.let { ajouter(it) }
        return JSONObject().put("navigateurs", liste)
    }

    /** Un navigateur en plus éteint : Mon cloud l'allume (sans garder la main), puis on attend qu'il réponde (1 min 30 au plus). */
    private fun allumerCopie(c: Context, id: String): JSONObject? {
        return try {
            fun etat(): String? {
                val e = monCloud(c, "/api/etat", null)
                if (id == "navigateur") return e.optJSONObject("navigateur")?.optString("etat")
                val extras = e.optJSONArray("extras") ?: return null
                for (i in 0 until extras.length()) extras.optJSONObject(i)?.let { if (it.optString("id") == id) return it.optString("etat") }
                return null
            }
            when (etat()) {
                null -> return JSONObject().put("erreur", "Navigateur inconnu dans Mon cloud : $id (action « navigateurs » pour la liste)")
                "allume" -> return null
                "eteint" -> {
                    val r = monCloud(c, "/api/allumer", JSONObject().put("appareil", id).put("qui", "IA"), 120_000)
                    try { monCloud(c, "/api/main/lacher", JSONObject().put("appareil", id).put("qui", "IA")) } catch (e: Exception) { Journal.ignoree("Distant.etat", e) }
                    if (r.has("erreur") && r.optString("erreur") != "") return JSONObject().put("erreur", "Mon cloud n'a pas pu allumer $id : " + r.optString("erreur"))
                }
            }
            val fin = System.currentTimeMillis() + 90_000
            while (System.currentTimeMillis() < fin) {
                if (etat() == "allume") { Thread.sleep(3_000); return null }   // le temps que son Distant reparte
                Thread.sleep(2_000)
            }
            JSONObject().put("erreur", "$id ne démarre pas (1 min 30) : réessaie dans un moment.")
        } catch (ex: Exception) {
            JSONObject().put("erreur", "Mon cloud injoignable : " + (ex.message ?: ex.javaClass.simpleName))
        }
    }

    private fun appel(c: Context, chemin: String, corps: JSONObject, delai: Int, suivi: Boolean = false): JSONObject {
        val (base, jeton) = baseEtJeton(c)
        return appelA(base, jeton, chemin, corps, delai, suivi)
    }
    private fun appelA(base: String, jeton: String, chemin: String, corps: JSONObject, delai: Int, suivi: Boolean = false): JSONObject {
        val x = URL(base + chemin).openConnection() as HttpURLConnection
        if (suivi) suiviEnCours = x
        try {
            x.requestMethod = "POST"; x.doOutput = true; x.connectTimeout = 10_000; x.readTimeout = delai
            x.setRequestProperty("Authorization", "Bearer $jeton")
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

    fun repondre(c: Context, quoi: String, texte: String? = null, base: String? = null) {
        val (suivie, cle) = baseEtJeton(c)   // celui qu'on voit au moment du geste, même si la bulle en suit un autre juste après
        envois.execute { try { appelA(base ?: suivie, cle, "/repondre", JSONObject().put("quoi", quoi).put("par", "telephone").apply { texte?.let { put("texte", it) } }, 10_000) } catch (e: Exception) { Journal.note("distant_erreur", "erreur" to e.message) } }
    }

    fun demarrer(c0: Context) {
        val c = c0.applicationContext
        if (fil?.isAlive == true || adresse(c).isBlank()) return
        fil = Thread({
            // délai croissant quand la liaison tombe (15 s, 30 s, 1 min… jusqu'à 5 min) et une seule ligne au journal par
            // panne (1 074 lignes d'erreur en 10 jours sur un téléphone : lot 5 de l'évaluation, 15/11/2026)
            var attente = 15_000L; var derniereErreur = ""
            while (true) {
                if (adresse(c).isBlank()) { attendre(30_000L) { adresse(c).isBlank() }; continue }   // plus de cloud relié
                val f = fiche
                try {
                    val suivie = cible; suiviCoupe = false
                    val r = appel(c, "/suivre", JSONObject().put("depuis", version), 35_000, suivi = true)
                    if (suivie != cible || f != fiche) continue   // un autre navigateur, ou un autre cloud, pendant l'attente
                    version = r.optInt("version"); appliquer(c, r)
                    // un navigateur en plus, plus utilisé depuis 2 min et sans séance : la bulle revient au principal
                    if (!enCours(r)) autres.values.firstOrNull { enCours(it.etat) }?.let { v -> // le suivi a fini, un autre travaille : à lui la bulle
                        autres.remove(v.base, v); suivreCible(if (v.base == adresse(c)) "" else v.base) }
                    if (cible.isNotBlank() && r.optString("etat") == "libre" && android.os.SystemClock.elapsedRealtime() - cibleVue > 120_000) suivreCible("")
                    if (derniereErreur.isNotEmpty()) Journal.note("distant_retabli")
                    attente = 15_000L; derniereErreur = ""
                } catch (e: Exception) {
                    if (suiviCoupe) { suiviCoupe = false; continue }   // coupée exprès (changement de navigateur)
                    val m = e.message ?: e.javaClass.simpleName
                    if (m != derniereErreur) { Journal.note("distant_erreur", "erreur" to m); derniereErreur = m }
                    attendre(attente) { f == fiche }
                    attente = if (f == fiche) Regles.prochaineAttente(attente) else 15_000L
                }
            }
        }, "pg-distant").apply { isDaemon = true; start() }
    }

    private fun attendre(ms: Long, encore: () -> Boolean) {
        synchronized(verrou) { if (encore()) try { verrou.wait(ms) } catch (_: InterruptedException) { } }
    }

    @Synchronized
    private fun appliquer(c: Context, r: JSONObject) {
        dernier = r
        val etat = r.optString("etat"); bureau = r.optString("voir"); aMoi = r.optString("pause") == "a_toi"
        nom = r.optString("nom").trim().take(40); occupe = etat == "accepte"; enPause = !r.isNull("pause") && r.optString("pause").isNotBlank()
        // une IA se sert déjà de ce téléphone : la séance du cloud se suit à côté, dans la liste de la bulle (29/12/2026)
        if (Pilotage.seanceLocale()) {
            enSeance = false; annoncesVues = emptyList(); aToiVu = ""; questionVue = 0
            zoneAToi = null; aCote = enCours(r); Pilotage.travauxChanges(); return
        }
        if (aCote) { aCote = false; Pilotage.travauxChanges() }
        // la réponse de l'IA à ce que j'ai écrit dans la bulle (18/12/2026)
        val rep = r.optJSONObject("reponse_ia"); val numRep = rep?.optInt("num") ?: 0
        if (reponseVue == -1) reponseVue = numRep
        else if (rep != null && numRep != reponseVue) { reponseVue = numRep; Pilotage.repondreALaPersonne(c, rep.optString("texte"), distante = true) }
        val a = r.optJSONArray("annonces")
        val annonces = (0 until (a?.length() ?: 0)).map { a!!.getString(it) }
        when (etat) {
            "demande" -> {
                enSeance = true; annoncesVues = emptyList(); Pilotage.demandeDistante(c, r.optString("raison"), r.optString("ia"))
                // « Avant que l'IA commence : commencer tout de suite » vaut aussi pour le cloud (26/11/2026) : rien n'est fait ici
                if (Pilotage.modeAccord(c) == "rien" && !Pilotage.apresArret && !r.optBoolean("redemander")) { Pilotage.accepterAccord(); return }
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
                val t = r.optString("a_toi"); val cleAToi = "${r.optInt("a_toi_num")}|$t" // redemandé avec le même texte : un nouveau « À toi »
                if (r.optString("pause") == "a_toi" && cleAToi != aToiVu) { aToiVu = cleAToi; Pilotage.aToiOuvert = false; Pilotage.aToi(t) } // mon tour : le ▶ de la bulle m'emmène dans l'écran
                if (r.isNull("pause") || r.optString("pause") != "a_toi") { if (aToiVu.isNotEmpty()) Pilotage.aToiFiniAilleurs(); aToiVu = "" }
                r.optJSONArray("ecran")?.takeIf { it.length() == 3 && it.optDouble(0) > 0 && it.optDouble(1) > 0 && it.optDouble(2) > 0 }
                    ?.let { e -> ecran = FloatArray(3) { i -> e.optDouble(i).toFloat() } }
                zoneAToi = r.optJSONArray("a_toi_zone")?.takeIf { it.length() == 4 && r.optString("pause") == "a_toi" }
                    ?.let { z -> android.graphics.Rect(z.optInt(0), z.optInt(1), z.optInt(2), z.optInt(3)) }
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
