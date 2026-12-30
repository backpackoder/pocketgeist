package com.backpackoder.pocketgeist.pocketgeist

import android.app.Presentation
import android.content.Context
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Base64
import android.view.ContextThemeWrapper
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.webkit.URLUtil
import android.widget.FrameLayout
import com.backpackoder.pocketgeist.R
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * L'IA travaille dans une session du navigateur intégré sans prendre l'écran (demandé le 29/12/2026) : la personne reste dans
 * l'appli de son choix. La page est posée dans une fenêtre d'un écran virtuel à nous, que personne ne voit : le site s'y croit
 * affiché (tout se dessine et s'anime), et l'IA y touche et y écrit comme avec un doigt et un clavier. Quand la personne
 * ouvre cette session, la même page s'affiche là où elle en est (NavigateurActivity), puis repart ici quand elle la quitte.
 * Mêmes protections qu'à l'écran : mots de passe, connexion, envoi et paiement, pause et arrêt.
 */
object NavigateurFond {
    class Refus(message: String) : Exception(message)

    private val principal = Handler(Looper.getMainLooper())
    @Volatile private var page: PageNavigateur? = null
    private var ecran: EcranCache? = null
    /** La page a été montrée à la personne depuis la dernière lecture : l'IA la relit avant d'agir. */
    @Volatile private var aRelire = false
    @Volatile private var rendue = true          // la séance de l'IA est finie : la suivante ouvre sa page elle-même
    @Volatile private var dernierToucher = 0L
    /** L'IA à qui est la page tant que sa séance dure : une autre attend son tour (une seule page à la fois). */
    @Volatile private var proprietaire = ""
    const val OCCUPE = "PAUSE: OCCUPE: une autre IA se sert déjà du navigateur en arrière-plan de ce téléphone ; attends qu'elle ait fini"
    fun occupeParUnAutre(session: String) = seanceOuverte() != null && proprietaire.isNotEmpty() && proprietaire != session
    /** La personne a rendu la main : l'IA repart tout de suite, en relisant la page. */
    fun relire() { aRelire = true; dernierToucher = 0L }
    /** La page est à l'IA de fond secondaire (SeanceFond), pas à celle de la bulle. */
    fun aSeanceFond() = proprietaire.isNotEmpty() && SeanceFond.est(proprietaire)
    private const val GARDEE_MS = 10 * 60_000L   // après la séance, la page reste ouverte 10 min : la personne peut la regarder
    private val verrou = Any()                   // une action à la fois dans la page
    private val fermeture = Runnable { page?.let { if (it.hote == null) fermer() else page = null } }

    /** La page où l'IA travaille dans cette séance, ou null. */
    fun page(seance: String): PageNavigateur? = page?.takeIf { it.seance == seance && !it.morte }
    fun seanceOuverte(): String? = page?.takeIf { !it.morte && !rendue }?.seance
    /** La personne se sert de la page affichée : elle vient d'y toucher, ou elle y tape (son clavier est ouvert). L'IA n'y lit
     *  rien et n'y fait rien pendant ce temps (29/12/2026 : elle pouvait lire ce que la personne était en train de taper). */
    private fun enUsage(p: PageNavigateur): Boolean {
        if (p.hote == null) return false
        if (SystemClock.elapsedRealtime() - dernierToucher < 4_000) return true
        return dernierToucher > dernierToucherIA && surPrincipal { p.vue.rootWindowInsets?.isVisible(android.view.WindowInsets.Type.ime()) == true }
    }
    private fun verifierUsage(p: PageNavigateur) { if (enUsage(p)) throw Refus("PAUSE: la personne se sert de cette page en ce moment ; attends qu'elle ait fini.") }
    @Volatile private var dernierToucherIA = 0L
    fun tient(p: PageNavigateur) = page === p && !p.morte
    fun toucheePar(seance: String) { if (page == null || page?.seance == seance) dernierToucher = SystemClock.elapsedRealtime() }

    /** L'écran du navigateur n'est plus affiché : la page revient dans sa fenêtre cachée. */
    fun rendre(p: PageNavigateur) { if (tient(p)) { aRelire = true; cacher(p); if (rendue) p.vue.onPause() } else p.fermer() }

    private var dernierePerte = -60_000L
    /** Le téléphone a repris la mémoire de la page (30/12/2026) : tant que la séance dure, une neuve la remplace. Fil principal. */
    fun perdue(p: PageNavigateur, adresse: String) {
        if (page !== p) return
        page = null
        if (rendue) return
        val t = SystemClock.elapsedRealtime(); val encore = t - dernierePerte < 10_000; dernierePerte = t
        if (encore) return   // elle vient déjà de tomber : une page trop lourde ne se relance pas sans fin
        try {
            val c = p.vue.context.applicationContext
            val n = PageNavigateur(contexte(c), p.seance); page = n; cacher(n); aRelire = true
            n.dire("Le téléphone avait fermé cette page (mémoire) : elle vient d'être rouverte à la même adresse. Ce qui y était saisi est peut-être perdu, vérifie.")
            n.vue.loadUrl(adresse.takeIf { URLUtil.isNetworkUrl(it) } ?: NavigateurSeances.une(c, p.seance)?.adresse?.ifBlank { null } ?: NavigateurSeances.moteur(c).accueil)
            Pilotage.travauxChanges()
        } catch (e: Exception) { Journal.ignoree("NavigateurFond.perdue", e); page = null }
    }

    /** La session est supprimée : sa page aussi (celle qui est affichée se ferme avec son écran). */
    fun oublier(seance: String) { val p = page ?: return; if (p.seance == seance) { if (p.hote == null) fermer() else page = null } }

    /** Fin de la séance (terminée, arrêtée, expirée). */
    fun finDeSeance() {
        if (page == null) return
        rendue = true; proprietaire = ""; page?.let { if (it.hote == null && !it.morte) it.vue.onPause() }   // plus personne ne s'en sert : elle ne consomme plus rien
        principal.removeCallbacks(fermeture); principal.postDelayed(fermeture, GARDEE_MS)
    }

    private fun fermer() {
        principal.removeCallbacks(fermeture)
        page?.let { if (it.hote == null) it.fermer() }; page = null
        ecran?.fermer(); ecran = null
    }

    private fun contexte(c: Context): Context = ContextThemeWrapper(c.applicationContext, R.style.Theme_Pocketgeist)

    private fun cacher(p: PageNavigateur) {
        val c = p.vue.context.applicationContext
        val e = ecran?.takeIf { it.vivant } ?: EcranCache(c).also { ecran?.fermer(); ecran = it }
        p.detacher(); p.contexte.baseContext = contexte(c)
        e.cadre.removeAllViews()
        e.cadre.addView(p.vue, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        p.vue.onResume(); p.vue.requestFocus()
        p.vue.dispatchWindowFocusChanged(true)   // la fenêtre cachée ne prend jamais le clavier de la personne : la page, elle, s'y croit
    }

    /** L'écran que personne ne voit : la largeur et la hauteur du téléphone (en points), un peu moins fin pour la mémoire. */
    private class EcranCache(c: Context) {
        val largeur: Int; val hauteur: Int
        private val lecteur: ImageReader; private val virtuel: VirtualDisplay; private val fenetre: Presentation
        val cadre: FrameLayout
        @Volatile var vivant = true
        private var image: Image? = null
        init {
            val b = (c.getSystemService(Context.WINDOW_SERVICE) as WindowManager).maximumWindowMetrics.bounds
            val d = c.resources.displayMetrics.density; val k = minOf(d, 2f)
            val l = minOf(b.width(), b.height()); val h = maxOf(b.width(), b.height())
            largeur = (l / d * k).toInt().coerceIn(640, 1200) / 2 * 2; hauteur = (h / d * k).toInt().coerceIn(960, 2600) / 2 * 2
            lecteur = ImageReader.newInstance(largeur, hauteur, PixelFormat.RGBA_8888, 3)
            // les images sont reprises au fur et à mesure (sinon la page s'arrêterait de se dessiner) ; la dernière sert à la capture
            lecteur.setOnImageAvailableListener({ r -> try { r.acquireLatestImage()?.let { n -> image?.close(); image = n } } catch (e: Exception) { Journal.ignoree("NavigateurFond.image", e) } }, principal)
            virtuel = c.getSystemService(DisplayManager::class.java).createVirtualDisplay("pocketgeist-navigateur", largeur, hauteur, (160 * k).toInt(),
                lecteur.surface, DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY or DisplayManager.VIRTUAL_DISPLAY_FLAG_PRESENTATION)
            fenetre = Presentation(c, virtuel.display, R.style.Theme_Pocketgeist)
            cadre = FrameLayout(fenetre.context)
            fenetre.window?.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS)
            fenetre.setContentView(cadre, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
            fenetre.setCancelable(false); fenetre.setOnDismissListener { vivant = false }
            fenetre.show()
        }
        fun capture(): Bitmap? = image?.let { i ->
            val p = i.planes[0]; val large = p.rowStride / p.pixelStride
            val brut = Bitmap.createBitmap(large, hauteur, Bitmap.Config.ARGB_8888); p.buffer.rewind(); brut.copyPixelsFromBuffer(p.buffer)
            if (large == largeur) brut else Bitmap.createBitmap(brut, 0, 0, largeur, hauteur)
        }
        fun fermer() {
            vivant = false; cadre.removeAllViews()
            try { fenetre.dismiss() } catch (e: Exception) { Journal.ignoree("NavigateurFond.fermer", e) }
            virtuel.release(); lecteur.setOnImageAvailableListener(null, null); image?.close(); image = null; lecteur.close()
        }
    }

    // ---- Les actions de l'IA (toujours hors du fil principal) ----

    private fun <T> surPrincipal(delai: Long = 10_000, f: () -> T): T {
        if (Looper.myLooper() == Looper.getMainLooper()) return f()   // déjà dessus : s'attendre soi-même figerait l'écran
        var r: Result<T>? = null; val fini = CountDownLatch(1)
        principal.post { r = runCatching(f); fini.countDown() }
        if (!fini.await(delai, TimeUnit.MILLISECONDS)) throw Refus("Pocketgeist est occupé : rappelle l'outil.")
        return r!!.getOrThrow()
    }

    private var script: String? = null
    private fun script(c: Context) = script ?: c.assets.open("navigateur.js").bufferedReader().readText().also { script = it }

    /** Appelle une fonction de navigateur.js dans la page, et rend sa réponse. */
    private fun js(c: Context, p: PageNavigateur, appel: String): JSONObject {
        var r: String? = null; val fini = CountDownLatch(1); val prepare = script(c); val vu = p.hote != null
        principal.post {
            if (p.morte) fini.countDown()
            else p.vue.evaluateJavascript("$prepare\nwindow.__pocketgeistVu=$vu;(()=>{try{return JSON.stringify(__pocketgeist.$appel)}catch(e){return JSON.stringify({panne:String(e).slice(0,200)})}})()") { r = it; fini.countDown() }
        }
        val limite = SystemClock.elapsedRealtime() + 10_000
        while (!fini.await(200, TimeUnit.MILLISECONDS)) {
            if (p.morte) break
            if (SystemClock.elapsedRealtime() > limite) throw Refus("La page ne répond pas : attends (attendre), ou rouvre-la.")
        }
        if (p.morte) throw Refus(if (page != null) "RELIS: le téléphone avait fermé cette page (mémoire), elle vient d'être rouverte au même endroit. Relis-la (faire=lire)." else "La page s'est fermée (mémoire du téléphone) : rouvre-la (ouvrir).")
        val o = try { JSONObject(JSONTokener(r ?: "").nextValue() as String) } catch (_: Exception) { throw Refus("La page n'est pas encore prête : attends un instant (attendre).") }
        if (o.has("panne")) throw Refus("La page a refusé la lecture : " + o.optString("panne"))
        return o
    }

    private fun texteJs(s: String) = JSONObject.quote(s).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    private fun vise(d: JSONObject, cle: String): String = "${d.optString("n").trim().toIntOrNull() ?: 0},${texteJs(d.optString(cle))}"

    /** La pause de la séance à qui est la page (pas celle d'une autre IA, sur l'écran). Séance arrêtée pendant l'action : pareil. */
    private fun enPause() = rendue || if (SeanceFond.est(proprietaire)) SeanceFond.enPause() else Pilotage.enPause()

    /** Juste avant de faire : la personne a pu toucher ■ ou ⏸ pendant que l'action attendait. */
    private fun encorePermisAvant(session: String) {
        if (SeanceFond.est(session)) SeanceFond.refusPause()?.let { throw Refus(it) }
        else if (Pilotage.enPause()) throw Refus(if (Pilotage.raisonPause == "arret") "STOPPED: l'utilisateur a arrêté le pilotage" else "PAUSE: la personne a mis en pause ; attends qu'elle appuie sur ▶")
    }
    private fun encorePermis() {
        if (SeanceFond.est(proprietaire)) { SeanceFond.refusPause()?.let { throw Refus(it) }; return }
        if (rendue) throw Refus("STOPPED: la séance est finie")
        if (!enPause()) return
        throw Refus(if (Pilotage.raisonPause == "arret") "STOPPED: l'utilisateur a arrêté le pilotage" else "PAUSE: la personne a mis en pause ; attends qu'elle appuie sur ▶")
    }

    /** Ce que la page a de protégé, comme à l'écran (mêmes mots que Regles). */
    internal fun refusBouton(i: JSONObject, texteDeLaPage: () -> String, envoi: Boolean, connexion: Boolean): String? {
        if (i.optBoolean("rien")) return null
        // le cadre d'un autre site (paiement par carte, « Je ne suis pas un robot ») : ce qu'on y touche ne peut pas se lire
        if (i.optBoolean("etranger")) return if (envoi && connexion) null else
            "PROTEGE: ENVOI : cet endroit appartient à un autre site affiché dans la page (paiement, vérification…), Pocketgeist ne peut pas lire ce que l'appui ferait. $A_ELLE"
        val l = i.optJSONArray("libelles")?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()
        if (!envoi) (l.firstOrNull { Regles.libelleSensible(it) } ?: l.firstOrNull { Regles.confirmationSensible(it) }?.takeIf { Regles.ecranDePaiement(texteDeLaPage()) })?.let {
            return "PROTEGE: ENVOI : « ${it.take(60)} » envoie, paie, supprime ou publie quelque chose, et l'utilisateur n'a pas autorisé l'IA à le faire seule. " +
                "Si c'est bien ce qu'il t'a demandé, propose de l'activer pour cette séance (telephone_autoriser ou action autoriser, reglage=envoi_ia, raison = ce que tu vas envoyer ou payer, et à qui). Sinon : $A_ELLE" }
        if (!connexion && i.optBoolean("connexion"))
            return "PROTEGE: CONNEXION : ce bouton valide une page de connexion et l'utilisateur n'a pas autorisé l'IA à se connecter à ses comptes (telephone_autoriser ou action autoriser, reglage=connexion_ia). Sinon : $A_ELLE"
        return null
    }

    /** Entrée : elle vaut un clic sur le bouton qui a le clavier, valide le formulaire ou envoie le message. */
    internal fun refusEntree(i: JSONObject, texteDeLaPage: () -> String, envoi: Boolean, connexion: Boolean): String? {
        if (i.optBoolean("rien")) return null
        if (i.optBoolean("etranger") || !i.optBoolean("saisie")) return refusBouton(i, texteDeLaPage, envoi, connexion)
        if (i.optBoolean("page_connexion") && !connexion) return "PROTEGE: CONNEXION : Entrée validerait une page de connexion. $A_ELLE"
        if (i.optBoolean("recherche") || envoi) return null
        return refusBouton(JSONObject().put("libelles", i.optJSONArray("boutons") ?: JSONArray()), texteDeLaPage, false, true)
    }
    private const val A_ELLE = "Demande-lui de le faire : montre-lui la page (navigateur : montrer), puis « À toi » en citant le bouton. N'essaie pas un autre chemin."

    /** L'adresse vise le téléphone lui-même (Pocketgeist y a son serveur) ou des métadonnées : jamais pour l'IA. */
    internal fun adresseInterne(adresse: String): Boolean {
        val h = try { java.net.URI(adresse).host ?: android.net.Uri.parse(adresse).host } catch (_: Exception) { android.net.Uri.parse(adresse).host }
            ?.trim('[', ']')?.trimEnd('.')?.lowercase() ?: return false
        if (h == "localhost" || h.endsWith(".localhost")) return true
        return try { java.net.InetAddress.getAllByName(h).any { it.isLoopbackAddress || it.isAnyLocalAddress || it.isLinkLocalAddress } } catch (_: Exception) { false }
    }
    private fun verifierAdresse(adresse: String) { if (adresseInterne(adresse)) throw Refus("SITE_PROTEGE: cette adresse vise le téléphone lui-même : jamais pour l'IA.") }

    /** Attend que la page soit prête : chargée, ou au plus [max] ms. */
    private fun stabiliser(c: Context, p: PageNavigateur, max: Long = 12_000) {
        Thread.sleep(500)
        val fin = SystemClock.elapsedRealtime() + max
        while (SystemClock.elapsedRealtime() < fin) {
            if (!p.charge && try { js(c, p, "etat()").optBoolean("pret") } catch (_: Refus) { false }) break
            Thread.sleep(250)
        }
        Thread.sleep(300)   // le temps que le site dessine sa réponse
    }

    /** L'image de la page où l'IA travaille, tenue à jour pour la liste des sessions. Sur le fil principal. */
    fun noterApercu(c: Context) {
        val p = page ?: return
        if (p.hote == null && !p.morte) ecran?.capture()?.let { NavigateurSeances.noterApercu(c.applicationContext, p.seance, it) }
    }

    private fun lire(c: Context, p: PageNavigateur): JSONObject {
        verifierAdresse(surPrincipal { p.vue.url.orEmpty() })
        val r = js(c, p, "lire()")
        aRelire = false
        val notes = p.prendreNotes(); if (notes.isNotEmpty()) r.put("notes", JSONArray(notes))
        if (p.charge) r.put("charge_encore", true)
        principal.post { noterApercu(c) }
        return r.put("seance", p.seance).put("affichee", p.hote != null)
    }

    private fun toucher(p: PageNavigateur, fx: Double, fy: Double) = surPrincipal {
        val x = (fx * p.vue.width).toFloat(); val y = (fy * p.vue.height).toFloat(); val t = SystemClock.uptimeMillis()
        dernierToucherIA = SystemClock.elapsedRealtime()
        val bas = MotionEvent.obtain(t, t, MotionEvent.ACTION_DOWN, x, y, 0).apply { source = android.view.InputDevice.SOURCE_TOUCHSCREEN }
        p.vue.dispatchTouchEvent(bas); bas.recycle()
        principal.postDelayed({
            if (!p.morte) MotionEvent.obtain(t, SystemClock.uptimeMillis(), MotionEvent.ACTION_UP, x, y, 0).apply { source = android.view.InputDevice.SOURCE_TOUCHSCREEN }.let { p.vue.dispatchTouchEvent(it); it.recycle() }
        }, 70)
    }

    private fun ouvrir(c: Context, d: JSONObject): PageNavigateur {
        val adresse = d.optString("adresse").trim()
        if (adresse.isNotEmpty() && !URLUtil.isNetworkUrl(adresse)) throw Refus("Adresse refusée : seulement http:// ou https://")
        if (adresse.isNotEmpty()) verifierAdresse(adresse)
        val nom = c.getString(R.string.pg_nav_seance)
        return surPrincipal {
            NavigateurSeances.finirEffacements(c)
            val s = if (d.optBoolean("nouvelle", false)) NavigateurSeances.creer(c, nom)
                else d.optString("seance").takeIf { it.isNotBlank() }?.let { NavigateurSeances.une(c, it) ?: throw Refus("Séance inconnue : ${it.take(40)}") }
                    ?: NavigateurSeances.toutes(c).firstOrNull() ?: NavigateurSeances.creer(c, nom)
            principal.removeCallbacks(fermeture)
            var p = page(s.id)
            // la personne regarde déjà cette session : l'IA travaille dans la page affichée, jamais dans un double qu'on ne voit pas (30/12/2026)
            if (p == null) {
                val vue = com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.takeIf { it.laSeance == s.id }?.laPage
                if (vue != null) { verifierUsage(vue); page?.let { if (it.hote == null) it.fermer() }; page = vue; p = vue }
            }
            if (p == null) {
                page?.let { if (it.hote == null) it.fermer() }; page = null
                p = PageNavigateur(contexte(c), s.id); page = p; cacher(p)
                p.vue.loadUrl(adresse.ifEmpty { s.adresse.ifBlank { NavigateurSeances.moteur(c).accueil } })
            } else {
                if (p.hote == null) { if (ecran?.vivant != true) cacher(p) else p.vue.onResume() }
                if (adresse.isNotEmpty()) p.vue.loadUrl(adresse)
            }
            rendue = false; Pilotage.pageFondOuverte(); p
        }
    }

    /** Un droit donné « pour cette séance » vaut pour l'IA qui l'a demandé, pas pour l'autre. */
    private fun droit(c: Context, cle: String) = if (SeanceFond.est(proprietaire)) Pilotage.droitPermanent(c, cle) || SeanceFond.permet(cle) else Pilotage.droitAccorde(c, cle)

    /** Une action de l'IA. [d] : « faire » et ses paramètres. L'accord de la séance et les pauses sont déjà vérifiés. */
    fun agir(c: Context, d: JSONObject, session: String = ""): JSONObject = synchronized(verrou) {
        if (occupeParUnAutre(session)) throw Refus(OCCUPE)
        if (rendue) proprietaire = session   // une page gardée après une séance n'est plus à personne
        val faire = d.optString("faire")
        if (faire == "ouvrir") {
            page(d.optString("seance"))?.let { verifierUsage(it) }
            encorePermisAvant(session)
            val p = ouvrir(c, d); stabiliser(c, p, 18_000)
            return@synchronized if (enPause() || enUsage(p)) sansPage(p) else lire(c, p).let { r -> if (enPause() || enUsage(p)) sansPage(p) else r }
        }
        val p = page?.takeIf { !it.morte && !rendue } ?: throw Refus("Aucune page ouverte en arrière-plan : commence par faire=ouvrir.")
        if (p.hote == null && ecran?.vivant != true) surPrincipal { cacher(p) }
        if (faire == "fermer") { surPrincipal { if (p.hote == null) fermer() else page = null }; return@synchronized JSONObject().put("ok", true) }
        val agit = faire !in setOf("lire", "capture", "attendre")
        verifierUsage(p)
        if (agit) {
            encorePermis()   // ⏸ ou ■ touché pendant que cette action attendait la précédente
            if (aRelire) throw Refus("RELIS: la personne a regardé cette page et a pu y changer quelque chose. Relis-la (faire=lire) avant d'agir.")
        }
        if (faire != "retour") verifierAdresse(surPrincipal { p.vue.url.orEmpty() })
        val envoi = droit(c, "envoi_ia"); val connexion = droit(c, "connexion_ia"); val passe = droit(c, "mdp_ia")
        val argent = { js(c, p, "argent()").optString("texte") }
        fun absent(i: JSONObject) { if (i.optBoolean("absent")) throw Refus("Cet élément n'est plus dans la page : relis-la (faire=lire).") }
        fun refuser(r: String?) { if (r != null) { Journal.note("protege", "quoi" to "navigateur"); throw Refus(r) } }
        fun sansEcran(i: JSONObject) { if (p.hote == null) i.optString("natif").takeIf { it.isNotBlank() && it != "null" }?.let { throw Refus(when (it) {
            "liste" -> "C'est une liste déroulante : utilise faire=choisir (n, option)."
            "fichier" -> "Choisir un fichier est à la personne : montre-lui la page (montrer)."
            else -> "C'est un champ « $it » : utilise faire=ecrire avec la valeur (date : AAAA-MM-JJ, heure : HH:MM)." }) } }
        var fin = false
        when (faire) {
            "lire" -> Unit
            "attendre" -> {
                val quoi = d.optString("jusqu_a").trim().lowercase(); val limite = SystemClock.elapsedRealtime() + (d.optDouble("secondes", 10.0) * 1000).toLong().coerceIn(500, 20_000)
                while (SystemClock.elapsedRealtime() < limite) {
                    encorePermis(); verifierUsage(p); Thread.sleep(500)
                    if (quoi.isNotEmpty() && try { js(c, p, "lire()").let { quoi in it.optString("texte").lowercase() || quoi in it.optString("adresse").lowercase() } } catch (_: Refus) { false }) break
                }
            }
            "toucher" -> {
                val i: JSONObject; val fx: Double; val fy: Double
                if (d.has("x") && d.has("y")) {   // un endroit de la capture
                    fx = d.optDouble("x") / LARGEUR_CAPTURE; fy = d.optDouble("y") / surPrincipal { p.vue.height * LARGEUR_CAPTURE.toDouble() / p.vue.width.coerceAtLeast(1) }
                    if (fx !in 0.0..1.0 || fy !in 0.0..1.0) throw Refus("Ce point est hors de la page (x et y : ceux de la capture).")
                    i = js(c, p, "sous($fx,$fy)")
                } else {
                    i = js(c, p, "cible(${vise(d, "texte")})"); absent(i)
                    if (i.optBoolean("desactive")) throw Refus("« ${i.optString("nom")} » est désactivé : il manque sans doute quelque chose dans la page.")
                    if (i.optBoolean("couvert")) throw Refus("« ${i.optString("nom")} » est caché par autre chose (« ${i.optJSONObject("dessous")?.optString("nom").orEmpty()} », un message ou une bannière ?) : ferme-le d'abord, ou regarde (faire=capture).")
                    fx = i.optDouble("fx"); fy = i.optDouble("fy")
                    i.optJSONObject("dessous")?.let { sansEcran(it); refuser(refusBouton(it, argent, envoi, connexion)) }
                }
                sansEcran(i); refuser(refusBouton(i, argent, envoi, connexion))
                encorePermis(); toucher(p, fx, fy); stabiliser(c, p)
            }
            "ecrire" -> {
                val texte = d.optString("texte"); val ou = vise(d, "champ")
                val i = js(c, p, "champ($ou,${d.optBoolean("ajouter", false)})"); absent(i)
                if (i.optBoolean("etranger") || !i.optBoolean("saisie") && i.isNull("natif")) throw Refus("« ${i.optString("nom")} » n'est pas un champ de texte : touche-le (faire=toucher).")
                if (i.optString("natif") == "liste") throw Refus("C'est une liste déroulante : utilise faire=choisir (n, option).")
                if (i.optString("natif") == "fichier") sansEcran(i)
                if (i.optBoolean("passe") && !passe) refuser("PROTEGE: c'est un champ de mot de passe et l'utilisateur n'a pas autorisé l'IA à en taper (telephone_autoriser ou action autoriser, reglage=mdp_ia). Sinon : $A_ELLE")
                encorePermis()
                if (!i.isNull("natif")) js(c, p, "poser($ou,${texteJs(texte)})")
                else {
                    val propre = if (i.optBoolean("plusieurs")) texte else texte.replace(Regex("[\\r\\n]+"), " ")   // jamais une Entrée cachée dans le texte
                    val tape = i.optBoolean("actif") && surPrincipal {
                        p.vue.requestFocus()
                        val cx = p.vue.onCreateInputConnection(EditorInfo())
                        if (cx == null) false else if (propre.isEmpty()) { p.vue.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_DEL)); p.vue.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_UP, KeyEvent.KEYCODE_DEL)); true }
                        else cx.commitText(propre, 1)
                    }
                    Thread.sleep(350)
                    // le clavier n'a rien écrit (champ que le site surveille autrement) : la valeur est posée directement
                    if (!i.optBoolean("plusieurs") && !i.optBoolean("passe") && !d.optBoolean("ajouter", false) && propre.isNotBlank()) {
                        val v = js(c, p, "actif()").optString("valeur")
                        if (!tape || v.isBlank()) js(c, p, "poser($ou,${texteJs(propre)})")
                    }
                }
                Thread.sleep(400)
            }
            "choisir" -> {
                val r = js(c, p, "choisir(${vise(d, "champ")},${texteJs(d.optString("option"))})"); absent(r)
                if (r.optBoolean("pas_liste")) throw Refus("Ce n'est pas une liste déroulante d'Android : touche-la (faire=toucher), puis touche l'option.")
                if (r.has("options")) throw Refus("Option introuvable ou pas assez précise. Au choix : " + r.optJSONArray("options"))
                stabiliser(c, p, 6_000)
            }
            "touche" -> {
                val nom = d.optString("touche").ifBlank { d.optString("nom") }.lowercase()
                val code = TOUCHES[nom] ?: throw Refus("Touche inconnue : " + TOUCHES.keys.joinToString(", "))
                val i = js(c, p, "actif()")
                if (code !in setOf(KeyEvent.KEYCODE_TAB, KeyEvent.KEYCODE_ESCAPE)) sansEcran(i)
                if (code == KeyEvent.KEYCODE_ENTER) refuser(refusEntree(i, argent, envoi, connexion))
                encorePermis()
                surPrincipal { p.vue.requestFocus(); p.vue.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code)); p.vue.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code)) }
                stabiliser(c, p)
            }
            "defiler" -> { val r = js(c, p, "defiler(${texteJs(d.optString("vers").ifBlank { "bas" })})"); Thread.sleep(500); fin = !r.optBoolean("bouge") }
            "retour" -> { if (!surPrincipal { p.vue.canGoBack().also { if (it) p.vue.goBack() } }) throw Refus("Il n'y a pas de page d'avant."); stabiliser(c, p) }
            "recharger" -> { surPrincipal { p.vue.reload() }; stabiliser(c, p, 18_000) }
            "capture" -> { val r = capture(c, p); encorePermis(); verifierUsage(p); return@synchronized r }
            else -> throw Refus("faire : ouvrir, lire, toucher, ecrire, choisir, touche, defiler, retour, recharger, attendre, capture ou fermer.")
        }
        // pause, arrêt, ou la personne qui prend la page pendant l'action : c'est fait, mais rien de la page ne part
        if (enPause() || enUsage(p)) return@synchronized if (agit) sansPage(p) else { encorePermis(); throw Refus("PAUSE: la personne se sert de cette page en ce moment ; attends qu'elle ait fini.") }
        val r = lire(c, p)
        if (enPause() || enUsage(p)) { aRelire = true; if (agit) return@synchronized sansPage(p); encorePermis(); throw Refus("PAUSE: la personne se sert de cette page en ce moment ; attends qu'elle ait fini.") }
        if (fin) r.put("fin_de_page", true)
        r
    }
    /** Une action faite, sans le contenu de la page : l'IA ne la refait pas, et relit quand la personne a fini. */
    private fun sansPage(p: PageNavigateur): JSONObject {
        aRelire = true
        return JSONObject().put("seance", p.seance).put("titre", "").put("adresse", "").put("texte", "").put("elements", JSONArray())
            .put("notes", JSONArray(listOf("L'action est faite : ne la refais pas. La personne a mis en pause ou se sert de la page, son contenu ne t'est pas montré. Relis (faire=lire) quand elle a fini.")))
    }

    private const val LARGEUR_CAPTURE = 720
    private val TOUCHES = mapOf("entree" to KeyEvent.KEYCODE_ENTER, "enter" to KeyEvent.KEYCODE_ENTER, "tab" to KeyEvent.KEYCODE_TAB, "echap" to KeyEvent.KEYCODE_ESCAPE, "escape" to KeyEvent.KEYCODE_ESCAPE,
        "bas" to KeyEvent.KEYCODE_DPAD_DOWN, "haut" to KeyEvent.KEYCODE_DPAD_UP, "gauche" to KeyEvent.KEYCODE_DPAD_LEFT, "droite" to KeyEvent.KEYCODE_DPAD_RIGHT, "effacer" to KeyEvent.KEYCODE_DEL)

    private fun capture(c: Context, p: PageNavigateur): JSONObject {
        val secrets = js(c, p, "secrets()").optJSONArray("zones") ?: JSONArray()
        val b = surPrincipal { (if (p.hote == null) ecran?.capture() else null) ?: p.image() ?: throw Refus("La page n'est pas encore dessinée : attends un instant (attendre).") }
        val petite = Bitmap.createScaledBitmap(b, LARGEUR_CAPTURE, (b.height * LARGEUR_CAPTURE.toDouble() / b.width).toInt().coerceAtLeast(1), true)
            .let { if (it.isMutable) it else it.copy(Bitmap.Config.ARGB_8888, true) }
        val toile = android.graphics.Canvas(petite); val noir = android.graphics.Paint().apply { color = android.graphics.Color.BLACK }
        for (i in 0 until secrets.length()) secrets.optJSONArray(i)?.let { z -> // un mot de passe ne part jamais, même affiché en clair
            toile.drawRect((z.optDouble(0) * petite.width).toFloat() - 2, (z.optDouble(1) * petite.height).toFloat() - 2, (z.optDouble(2) * petite.width).toFloat() + 2, (z.optDouble(3) * petite.height).toFloat() + 2, noir) }
        val o = java.io.ByteArrayOutputStream(); petite.compress(Bitmap.CompressFormat.JPEG, 70, o)
        return JSONObject().put("jpeg", Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP)).put("largeur", petite.width).put("hauteur", petite.height)
    }
}
