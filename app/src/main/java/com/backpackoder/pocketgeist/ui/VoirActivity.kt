package com.backpackoder.pocketgeist.ui

import android.annotation.SuppressLint
import android.app.Activity
import android.os.Bundle
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import java.lang.ref.WeakReference

/**
 * L'écran de l'appareil où l'IA travaille, en direct, dans l'appli. D'habitude je regarde seulement : mes touchers
 * s'arrêtent ici et ne partent jamais vers l'appareil. Quand c'est à moi (« À toi »), ils passent.
 * Retour ou bouton de la bulle : on revient là où on était.
 */
class VoirActivity : Activity() {
    companion object {
        const val ADRESSE = "adresse"
        @Volatile var mains = true // plus de lecture seule : je peux toujours cliquer (décidé le 08/11/2026)
        private var courante: WeakReference<VoirActivity>? = null
        /** Une page de l'appli Pocketgeist (17/11/2026) : elle reste ouverte quand je pars, je la retrouve dans l'appli ;
         *  « ouverte » = affichée en ce moment (l'œil de la bulle devient barré). */
        @Volatile var visible = false
        val ouverte get() = visible
        /** L'œil barré : je retourne là où j'étais (la page reste dans l'appli). */
        fun fermer() { courante?.get()?.moveTaskToBack(true) }
    }

    /** La page demande mon clavier : sans ça, il ne s'ouvre pas tout seul. */
    private inner class Pont {
        @android.webkit.JavascriptInterface
        fun clavier() {
            runOnUiThread {
                page.requestFocus()
                (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).showSoftInput(page, 0)
            }
        }
    }

    private lateinit var page: WebView
    private var verrou = false // cadenas fermé : mes touchers ne partent pas vers le navigateur de l'IA
    private var signalerVerrou: () -> Unit = {} // j'essaie d'agir cadenas fermé : un bandeau le dit, avec « Déverrouiller »
    private var montrerBandeau: (String, Boolean, Long) -> Unit = { _, _, _ -> }
    private var echelle = 1f
    private var minimum = 1f

    /** Toute la page tient à l'écran au départ ; pincer zoome, un doigt déplace, double appui revient à l'ensemble. */
    private var boutonToutVoir: View? = null
    private fun placer(s: Float, x: Float, y: Float) {
        echelle = s.coerceIn(minimum, minimum * 5f)
        boutonToutVoir?.visibility = if (echelle > minimum * 1.02f) View.VISIBLE else View.GONE // ⤢ seulement quand j'ai zoomé
        page.scaleX = echelle; page.scaleY = echelle
        val parent = page.parent as android.view.View
        page.translationX = x.coerceIn(minOf(0f, parent.width - page.width * echelle), 0f)
        page.translationY = y.coerceIn(minOf(0f, parent.height - page.height * echelle), 0f)
    }

    // ---- quand c'est à moi : un toucher est un clic, un appui long un clic droit, glisser fait défiler la page
    // (le glissé brut sélectionnait du texte), deux doigts zooment ma vue
    private var x0 = 0f; private var y0 = 0f; private var dernierY = 0f; private var dernierX = 0f
    private var etat = 0 // 0 rien, 1 toucher en cours, 2 défilement, 3 appui long transmis, 4 deux doigts
    private var debut: MotionEvent? = null
    private val appuiLong = Runnable { debut?.let { if (etat == 1) { etat = 3; transmettre(it, MotionEvent.ACTION_DOWN) } } }

    private fun transmettre(ev: MotionEvent, action: Int) {
        val m = MotionEvent.obtain(ev.downTime, ev.eventTime, action, (ev.x - page.translationX) / echelle, (ev.y - page.translationY) / echelle, 0)
        page.dispatchTouchEvent(m); m.recycle()
    }

    private fun defiler(ev: MotionEvent, dx: Float, dy: Float) {
        // le serveur du NAS fait défiler la page lui-même (le glissé à travers l'image n'arrivait pas : 15/11/2026)
        // l'écran fixe est montré en entier, centré : on retrouve le point sous le doigt, moins la barre de Brave (~80)
        val (l, h, k) = com.backpackoder.pocketgeist.pocketgeist.Distant.ecran
        val sf = minOf(page.width / l, page.height / h)
        val px = (ev.x - page.translationX) / echelle; val py = (ev.y - page.translationY) / echelle
        val x = ((px - (page.width - l * sf) / 2) / sf / k).coerceIn(10f, l / k - 10f)
        val y = ((py - (page.height - h * sf) / 2) / sf / k - 80f).coerceIn(10f, h / k - 100f)
        com.backpackoder.pocketgeist.pocketgeist.Distant.defiler(this, dy / echelle / sf / k * 1.2f, x, y)
    }


    private fun mesDoigts(ev: MotionEvent) {
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                etat = 1; x0 = ev.x; y0 = ev.y; dernierX = ev.x; dernierY = ev.y
                debut?.recycle(); debut = MotionEvent.obtain(ev)
                page.postDelayed(appuiLong, 450)
            }
            MotionEvent.ACTION_POINTER_DOWN -> { if (etat == 3) transmettre(ev, MotionEvent.ACTION_CANCEL); etat = 4; page.removeCallbacks(appuiLong) }
            MotionEvent.ACTION_MOVE -> when (etat) {
                1 -> if (Math.hypot((ev.x - x0).toDouble(), (ev.y - y0).toDouble()) > 12 * resources.displayMetrics.density) {
                    etat = 2; page.removeCallbacks(appuiLong)
                }
                2 -> { defiler(ev, dernierX - ev.x, dernierY - ev.y); dernierX = ev.x; dernierY = ev.y }
                3 -> transmettre(ev, MotionEvent.ACTION_MOVE)
            }
            MotionEvent.ACTION_UP -> {
                page.removeCallbacks(appuiLong)
                when (etat) {
                    1 -> { debut?.let { transmettre(it, MotionEvent.ACTION_DOWN) }; transmettre(ev, MotionEvent.ACTION_UP) }
                    3 -> transmettre(ev, MotionEvent.ACTION_UP)
                }
                etat = 0
            }
            MotionEvent.ACTION_CANCEL -> { page.removeCallbacks(appuiLong); if (etat == 3) transmettre(ev, MotionEvent.ACTION_CANCEL); etat = 0 }
        }
    }

    private var aRefaire = false
    private var devant = false
    override fun onResume() { super.onResume(); devant = true; if (aRefaire) { aRefaire = false; recreate() } }
    override fun onPause() { devant = false; super.onPause() }

    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        courante = WeakReference(this)
        val ecran = resources.displayMetrics
        // l'écran du navigateur suivi est fixe (Distant.ecran) : la vue le montre en entier ;
        // pincer ou toucher deux fois zoome ma vue (jamais Brave)
        val agrandi = 1f
        page = WebView(this)
        page.settings.javaScriptEnabled = true
        page.settings.domStorageEnabled = true
        page.settings.mediaPlaybackRequiresUserGesture = false
        page.webViewClient = object : WebViewClient() {
            // le téléphone a repris la mémoire de la page : l'écran se refait ; sans cela, tout Pocketgeist s'arrêtait
            override fun onRenderProcessGone(v: WebView, d: android.webkit.RenderProcessGoneDetail): Boolean {
                com.backpackoder.pocketgeist.pocketgeist.Journal.note("ecran_page_perdue", "plante" to d.didCrash())
                if (com.backpackoder.pocketgeist.pocketgeist.PageNavigateur.rechute(v)) finish() else if (devant) recreate() else aRefaire = true
                return true
            }
            override fun onPageStarted(v: WebView, url: String?, i: android.graphics.Bitmap?) = com.backpackoder.pocketgeist.pocketgeist.PageNavigateur.suivreMoteur(v)
            override fun onPageFinished(v: WebView, url: String?) {
                com.backpackoder.pocketgeist.pocketgeist.PageNavigateur.suivreMoteur(v)
                // (la densité ×2 de la 1.45.0 est effacée : l'écran fixe du NAS décide)
                v.evaluateJavascript("(()=>{const k=(location.origin+location.pathname).replace(/[^a-zA-Z0-9._-]/g,'_')+'_scaling_dpi';" +
                    "if(localStorage.getItem(k)!==null){localStorage.removeItem(k);postMessage({type:'settings',settings:{scaling_dpi:96}},'*')}" +
                    // le bouton clavier du bureau à distance fait doublon avec le nôtre (qui le déclenche) : on le cache
                    "const st=document.createElement('style');st.textContent='.virtual-keyboard-button{opacity:0!important;pointer-events:none!important}';document.head.appendChild(st)})()", null)
            }
        }
        page.addJavascriptInterface(Pont(), "Pont")
        page.pivotX = 0f; page.pivotY = 0f
        page.isFocusable = true; page.isFocusableInTouchMode = true // sans ça, le clavier du téléphone ne s'ouvre pas
        minimum = 1f / agrandi
        val cadre = FrameLayout(this)
        cadre.addView(page, FrameLayout.LayoutParams((ecran.widthPixels * agrandi).toInt(), (ecran.heightPixels * agrandi).toInt()))
        // la vitre : mes doigts zooment et déplacent ici, rien ne part vers l'appareil. Quand c'est à moi, elle laisse passer
        val zoom = ScaleGestureDetector(this, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
            override fun onScale(d: ScaleGestureDetector): Boolean {
                val n = (echelle * d.scaleFactor).coerceIn(minimum, minimum * 5f); val k = n / echelle
                placer(n, d.focusX - (d.focusX - page.translationX) * k, d.focusY - (d.focusY - page.translationY) * k)
                return true
            }
        })
        val gestes = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onScroll(a: MotionEvent?, b: MotionEvent, dx: Float, dy: Float): Boolean {
                // vue entière : glisser fait défiler la page ; cadenas fermé, rien ne part vers le navigateur (défiler gênait l'IA,
                // 17/11/2026) ; zoomée : glisser déplace ma vue
                if (mains && !verrou && echelle <= minimum * 1.02f) defiler(b, dx, dy)
                else if (mains && verrou && echelle <= minimum * 1.02f) signalerVerrou()
                else placer(echelle, page.translationX - dx, page.translationY - dy)
                return true
            }
            override fun onSingleTapConfirmed(e: MotionEvent): Boolean { if (verrou) signalerVerrou(); return true }
            // toucher deux fois : zoome là où j'ai touché ; encore deux fois : revient à l'écran entier
            override fun onDoubleTap(e: MotionEvent): Boolean {
                if (echelle > minimum * 1.05f) placer(minimum, 0f, 0f)
                else { val n = minimum * 2.5f; placer(n, e.x - (e.x - page.translationX) * n / echelle, e.y - (e.y - page.translationY) * n / echelle) }
                return true
            }
        })
        val vitre = View(this)
        vitre.setOnTouchListener { _, ev ->
            zoom.onTouchEvent(ev)
            if (ev.actionMasked == MotionEvent.ACTION_DOWN) com.backpackoder.pocketgeist.pocketgeist.Journal.note("vue_toucher", "main" to mains)
            // cadenas fermé : mes doigts ne font que zoomer et déplacer ma vue, rien ne part vers le navigateur
            if (!mains || verrou) { if (!zoom.isInProgress) gestes.onTouchEvent(ev); return@setOnTouchListener true }
            mesDoigts(ev); true
        }
        cadre.addView(vitre, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        // le halo, comme sur mes appareils : violet qui tourne quand l'IA se sert du navigateur, orange quand c'est à moi (ou en pause)
        val halo = Halo(this)
        cadre.addView(halo, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        // mon clavier, en grand : il passe par le bouton clavier de la page, puis s'ouvre ici
        val d = resources.displayMetrics.density
        val clavier = android.widget.TextView(this).apply {
            text = "⌨"; textSize = 26f; gravity = android.view.Gravity.CENTER; setTextColor(0xFFFFFFFF.toInt())
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xEE7C5CFA.toInt()) }
            elevation = 8 * d; visibility = View.GONE
            setOnClickListener {
                page.evaluateJavascript("document.querySelector('.virtual-keyboard-button')&&document.querySelector('.virtual-keyboard-button').click()", null)
                page.requestFocus()
                page.postDelayed({ (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).showSoftInput(page, 0) }, 150)
            }
        }
        cadre.addView(clavier, FrameLayout.LayoutParams((60 * d).toInt(), (60 * d).toInt(), android.view.Gravity.BOTTOM or android.view.Gravity.START)
            .apply { leftMargin = (16 * d).toInt(); bottomMargin = (24 * d).toInt() })
        // le cadenas (fermé par défaut quand l'IA s'en sert) et « tout voir », en haut à droite
        fun rondHaut(txt: String, desc: String) = android.widget.TextView(this).apply {
            text = txt; textSize = 20f; gravity = android.view.Gravity.CENTER; setTextColor(0xFFFFFFFF.toInt()); contentDescription = desc
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xDD2A2340.toInt()); setStroke((1.5f * d).toInt(), 0x66FFFFFF) }
            elevation = 8 * d
        }
        val cadenas = rondHaut(if (verrou) "🔒" else "🔓", getString(if (verrou) com.backpackoder.pocketgeist.R.string.pg_vue_verrou else com.backpackoder.pocketgeist.R.string.pg_vue_libre))
        val toutVoir = rondHaut("⤢", getString(com.backpackoder.pocketgeist.R.string.pg_vue_tout))
        // j'ouvre le cadenas pendant que l'IA travaille : elle passe en pause, elle ne voit pas ce que je tape (29/12/2026)
        fun prendreLaMain() { if (com.backpackoder.pocketgeist.pocketgeist.Distant.occupe && !com.backpackoder.pocketgeist.pocketgeist.Distant.enPause) com.backpackoder.pocketgeist.pocketgeist.Pilotage.pauserLeCloud(this) }
        fun montrerCadenas() {
            if (verrou) { // le clavier du téléphone se ferme et la page perd la main
                page.clearFocus()
                (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).hideSoftInputFromWindow(page.windowToken, 0)
            }
            cadenas.text = if (verrou) "🔒" else "🔓"
            cadenas.contentDescription = getString(if (verrou) com.backpackoder.pocketgeist.R.string.pg_vue_verrou else com.backpackoder.pocketgeist.R.string.pg_vue_libre)
        }
        cadenas.setOnClickListener {
            verrou = !verrou
            if (!verrou) prendreLaMain()
            montrerCadenas()
            montrerBandeau(getString(if (verrou) com.backpackoder.pocketgeist.R.string.pg_vue_ferme else com.backpackoder.pocketgeist.R.string.pg_vue_ouvert), false, 2_000)
            com.backpackoder.pocketgeist.pocketgeist.Journal.note("vue_cadenas", "ferme" to verrou)
        }
        // le bandeau du cadenas : j'ai voulu toucher ou faire défiler la page alors que c'est fermé
        val bandeau = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL; visibility = View.GONE
            setPadding((14 * d).toInt(), (8 * d).toInt(), (8 * d).toInt(), (8 * d).toInt()); elevation = 10 * d
            background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = 18 * d; setColor(0xF02A2340.toInt()); setStroke((1.5f * d).toInt(), 0xFF7C5CFA.toInt()) }
        }
        val texteBandeau = android.widget.TextView(this).apply { textSize = 14f; setTextColor(0xFFF2EEFF.toInt()) }
        bandeau.addView(texteBandeau, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val boutonBandeau = android.widget.TextView(this)
        bandeau.addView(boutonBandeau.apply {
            text = "🔓 " + getString(com.backpackoder.pocketgeist.R.string.pg_vue_deverrouiller); textSize = 14f; setTextColor(0xFFFFFFFF.toInt())
            gravity = android.view.Gravity.CENTER; setPadding((12 * d).toInt(), (8 * d).toInt(), (12 * d).toInt(), (8 * d).toInt())
            background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = 14 * d; setColor(0xFF7C5CFA.toInt()) }
            setOnClickListener {
                verrou = false; prendreLaMain(); montrerCadenas(); montrerBandeau(getString(com.backpackoder.pocketgeist.R.string.pg_vue_ouvert), false, 2_000)
                com.backpackoder.pocketgeist.pocketgeist.Journal.note("vue_cadenas", "ferme" to false, "bandeau" to true)
            }
        })
        cadre.addView(bandeau, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, android.view.Gravity.TOP)
            .apply { topMargin = (96 * d).toInt(); leftMargin = (16 * d).toInt(); rightMargin = (16 * d).toInt() })
        val cacherBandeau = Runnable { bandeau.animate().alpha(0f).setDuration(250).withEndAction { bandeau.visibility = View.GONE }.start() }
        montrerBandeau = { txt, bouton, ms ->
            texteBandeau.text = txt; boutonBandeau.visibility = if (bouton) View.VISIBLE else View.GONE
            bandeau.removeCallbacks(cacherBandeau); bandeau.animate().cancel()
            if (bandeau.visibility != View.VISIBLE || bandeau.alpha < 1f) { bandeau.alpha = 0f; bandeau.visibility = View.VISIBLE; bandeau.animate().alpha(1f).setDuration(180).start() }
            bandeau.postDelayed(cacherBandeau, ms)
        }
        signalerVerrou = {
            val d2 = com.backpackoder.pocketgeist.pocketgeist.Distant
            montrerBandeau(getString(if (d2.occupe && !d2.enPause) com.backpackoder.pocketgeist.R.string.pg_vue_verrou_bandeau else com.backpackoder.pocketgeist.R.string.pg_vue_verrou_moi), true, 4_000)
        }
        toutVoir.setOnClickListener { page.animate().cancel(); placer(minimum, 0f, 0f) }
        toutVoir.visibility = View.GONE; boutonToutVoir = toutVoir
        cadre.addView(cadenas, FrameLayout.LayoutParams((48 * d).toInt(), (48 * d).toInt(), android.view.Gravity.TOP or android.view.Gravity.END)
            .apply { topMargin = (40 * d).toInt(); rightMargin = (12 * d).toInt() })
        cadre.addView(toutVoir, FrameLayout.LayoutParams((48 * d).toInt(), (48 * d).toInt(), android.view.Gravity.TOP or android.view.Gravity.END)
            .apply { topMargin = (96 * d).toInt(); rightMargin = (12 * d).toInt() })
        var mainsVues = mains; var tourVue = 0
        // le cadenas suit la séance : il se ferme quand l'IA se met à travailler, s'ouvre quand c'est à moi (pause, « À toi ») ou
        // quand elle a fini ; entre deux, mon choix reste (17/11/2026 : le cadenas ne se fermait qu'à l'ouverture de la vue)
        var travailleVu = com.backpackoder.pocketgeist.pocketgeist.Distant.occupe && !com.backpackoder.pocketgeist.pocketgeist.Distant.enPause
        verrou = travailleVu; montrerCadenas()
        val suivi = object : Runnable { override fun run() {
            val d1 = com.backpackoder.pocketgeist.pocketgeist.Distant
            val travaille = d1.occupe && !d1.enPause
            if (travaille != travailleVu) {
                travailleVu = travaille; verrou = travaille; montrerCadenas()
                montrerBandeau(getString(if (verrou) com.backpackoder.pocketgeist.R.string.pg_vue_ferme else com.backpackoder.pocketgeist.R.string.pg_vue_ouvert), false, 2_000)
                com.backpackoder.pocketgeist.pocketgeist.Journal.note("vue_cadenas", "ferme" to verrou, "auto" to true)
            }
            clavier.visibility = if (mains && !verrou) View.VISIBLE else View.GONE
            val d0 = com.backpackoder.pocketgeist.pocketgeist.Distant
            halo.regler(if (!d0.occupe) 0 else if (d0.enPause) 2 else 1)
            // c'est à moi, ou plus à moi : l'écran passe de la lecture seule à la main (et inversement)
            // c'est à moi, ou plus à moi : l'écran passe de la lecture seule à la main (et inversement)
            if (mains != mainsVues) { mainsVues = mains; com.backpackoder.pocketgeist.pocketgeist.Journal.note("vue_main", "main" to mains) }
            // (la vue donne sa taille au NAS, qui suit : plus besoin de mesurer l'image)
            if (visible) {
                if (tourVue++ % 5 == 0) chercherCode()
                val z = zoneAToucher()
                if (z != null) com.backpackoder.pocketgeist.pocketgeist.Pilotage.ecarterDe(z, "vue") else com.backpackoder.pocketgeist.pocketgeist.Pilotage.finEcart("vue")
            }
            clavier.postDelayed(this, 400)
        } }
        clavier.post(suivi)
        setContentView(cadre)
        cadre.post { placer(minimum, 0f, 0f) }
        page.requestFocus()
        // toujours l'adresse de l'appareil distant relié, jamais une adresse donnée par une autre appli (la vue est ouvrable
        // par le lien pocketgeist://navigateur, depuis la page d'accueil du NAS)
        val distant = com.backpackoder.pocketgeist.pocketgeist.Distant
        if (distant.pret()) { chargerVoir(); return }
        // Pas encore relié (Pocketgeist vient de démarrer, ou le lien au NAS est coupé) : on attend le lien au lieu de se fermer
        // (avant, la vue se refermait aussitôt et on retombait sur l'appli d'avant : 24/11/2026)
        attendreLien(cadre, page)
    }

    /** L'écran sous Mon cloud (<Mon cloud>/ecran) veut la session de la page : l'appli l'ouvre avec le jeton avant de
     *  charger, la page de connexion ne s'affiche plus (étape 3, 01/12/2026). Un autre appareil distant : chargé tel quel. */
    private fun chargerVoir() {
        val M = com.backpackoder.pocketgeist.pocketgeist.MonCloud
        val adresse = com.backpackoder.pocketgeist.pocketgeist.Distant.voir(this)
        val base = M.depuisVoir(com.backpackoder.pocketgeist.pocketgeist.Distant.adresseVoir())
        if (base.isBlank()) { page.loadUrl(adresse); return }
        Thread {
            M.ouvrirSession(this, base) // refusée ou injoignable : la page le dira elle-même
            runOnUiThread { if (!isDestroyed) page.loadUrl(adresse) }
        }.start()
    }

    private fun attendreLien(cadre: FrameLayout, page: android.webkit.WebView) {
        val distant = com.backpackoder.pocketgeist.pocketgeist.Distant
        if (!distant.relie(this)) {
            android.widget.Toast.makeText(this, com.backpackoder.pocketgeist.R.string.pg_navigateur_titre, android.widget.Toast.LENGTH_SHORT).show(); finish(); return
        }
        val d = resources.displayMetrics.density
        val boite = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL; gravity = android.view.Gravity.CENTER
            setBackgroundColor(0xFF111111.toInt()); setPadding((32 * d).toInt(), 0, (32 * d).toInt(), 0)
        }
        val texte = android.widget.TextView(this).apply {
            setTextColor(0xFFE8E4DC.toInt()); textSize = 17f; gravity = android.view.Gravity.CENTER
            text = getString(com.backpackoder.pocketgeist.R.string.pg_vue_connexion)
        }
        val reessayer = android.widget.Button(this).apply {
            text = getString(com.backpackoder.pocketgeist.R.string.pg_vue_reessayer); visibility = View.GONE; isAllCaps = false
        }
        boite.addView(texte)
        boite.addView(reessayer, android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.WRAP_CONTENT,
            android.widget.LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = (20 * d).toInt() })
        cadre.addView(boite, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        var debut = System.currentTimeMillis()
        val essai = object : Runnable { override fun run() {
            if (isFinishing) return
            if (distant.pret()) { cadre.removeView(boite); chargerVoir(); return }
            if (System.currentTimeMillis() - debut > 20_000) {
                texte.text = getString(com.backpackoder.pocketgeist.R.string.pg_vue_sans_lien); reessayer.visibility = View.VISIBLE; return
            }
            boite.postDelayed(this, 400)
        } }
        reessayer.setOnClickListener {
            reessayer.visibility = View.GONE; texte.text = getString(com.backpackoder.pocketgeist.R.string.pg_vue_connexion)
            debut = System.currentTimeMillis(); distant.demarrer(this); boite.post(essai)
        }
        distant.demarrer(this)
        boite.post(essai)
    }

    // cadenas fermé : un clavier branché au téléphone ne passe pas non plus (retour, volume et marche restent à moi)
    override fun dispatchKeyEvent(event: android.view.KeyEvent): Boolean {
        val miennes = setOf(android.view.KeyEvent.KEYCODE_BACK, android.view.KeyEvent.KEYCODE_VOLUME_UP, android.view.KeyEvent.KEYCODE_VOLUME_DOWN,
            android.view.KeyEvent.KEYCODE_POWER, android.view.KeyEvent.KEYCODE_HOME)
        if (verrou && event.keyCode !in miennes) {
            if (event.action == android.view.KeyEvent.ACTION_DOWN && event.repeatCount == 0) signalerVerrou()
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    // l'œil suit ce qui est affiché (avant, la page se fermait en partant pour que l'œil ne reste pas barré : 15/11/2026)
    private var dejaVue = false

    // ---- ce que la personne doit toucher dans la vue : la bulle ne reste pas devant (27/12/2026) ----
    private var carteCode: FloatArray? = null // la page du code : sa carte (gauche, haut, droite, bas), en parts de la page
    private fun chercherCode(suite: (Boolean) -> Unit = {}) = page.evaluateJavascript("(()=>{const c=document.getElementById('connexion');" +
        "if(!c||getComputedStyle(c).display==='none')return '';const r=(c.querySelector('.carte')||c).getBoundingClientRect();" +
        "return [r.left/innerWidth,r.top/innerHeight,r.right/innerWidth,r.bottom/innerHeight].join(' ')})()") { v ->
        carteCode = v?.trim('"')?.split(' ')?.mapNotNull { it.toFloatOrNull() }?.takeIf { it.size == 4 }?.toFloatArray()
        suite(carteCode != null)
    }
    private fun zoneAToucher(): android.graphics.Rect? {
        if (page.width == 0 || page.height == 0) return null
        val coin = IntArray(2); page.getLocationOnScreen(coin)
        fun ecran(x: Float, y: Float) = (coin[0] + x * echelle).toInt() to (coin[1] + y * echelle).toInt()
        val (a, b) = carteCode?.let { ecran(it[0] * page.width, it[1] * page.height) to ecran(it[2] * page.width, it[3] * page.height) }
            ?: com.backpackoder.pocketgeist.pocketgeist.Distant.zoneAToi?.let { z ->
                val (l, h) = com.backpackoder.pocketgeist.pocketgeist.Distant.ecran; val sf = minOf(page.width / l, page.height / h)
                val dx = (page.width - l * sf) / 2; val dy = (page.height - h * sf) / 2
                ecran(dx + z.left * sf, dy + z.top * sf) to ecran(dx + z.right * sf, dy + z.bottom * sf)
            } ?: return null
        return android.graphics.Rect(a.first, a.second, b.first, b.second)
    }
    override fun onStart() {
        super.onStart()
        visible = true
        // la vue reste ouverte en arrière-plan : si elle s'était arrêtée sur la page du code, on retente la session
        // (sinon elle montre encore le code alors que l'appli peut maintenant entrer seule : 27/12/2026)
        if (dejaVue) chercherCode { if (it && !isDestroyed) chargerVoir() }
        dejaVue = true
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.vueChangee()
    }

    override fun onStop() {
        super.onStop()
        visible = false
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.finEcart("vue")
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.vueChangee()
    }

    override fun onDestroy() {
        if (courante?.get() === this) courante = null
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.vueChangee()
        (page.parent as? android.view.ViewGroup)?.removeView(page); page.destroy() // sinon l'écran distant continue d'arriver
        super.onDestroy()
    }
}

/** Le liseré autour du navigateur de l'IA : 0 rien, 1 l'IA s'en sert (violet qui tourne), 2 à moi ou en pause (orange). */
private class Halo(c: android.content.Context) : View(c) {
    private val d = resources.displayMetrics.density
    private val pinceau = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { style = android.graphics.Paint.Style.STROKE; strokeWidth = 5 * d }
    private val rect = android.graphics.RectF()
    private var mode = 0
    private var phase = 0f
    private val anim = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
        duration = 2_400; repeatCount = android.animation.ValueAnimator.INFINITE
        addUpdateListener { phase = it.animatedValue as Float; invalidate() }
    }
    init { isClickable = false; isFocusable = false }
    fun regler(m: Int) {
        if (m == mode) return
        mode = m
        if (m == 1) { if (!anim.isStarted) anim.start() else anim.resume() } else if (anim.isRunning) anim.pause()
        invalidate()
    }
    override fun onTouchEvent(event: MotionEvent?) = false
    override fun onDetachedFromWindow() { anim.cancel(); super.onDetachedFromWindow() }
    override fun onDraw(canvas: android.graphics.Canvas) {
        if (mode == 0) return
        val e = pinceau.strokeWidth / 2
        rect.set(e, e, width - e, height - e)
        val couleurs = if (mode == 2) intArrayOf(0xFFFFB45E.toInt(), 0x66FFB45E, 0xFFFFB45E.toInt())
                       else intArrayOf(0xFFB39DFF.toInt(), 0xFF7C5CFA.toInt(), 0x55B39DFF, 0xFFB39DFF.toInt())
        val dec = phase * (width + height)
        pinceau.shader = android.graphics.LinearGradient(-dec, 0f, width + height - dec, height.toFloat(), couleurs, null, android.graphics.Shader.TileMode.MIRROR)
        canvas.drawRoundRect(rect, 18 * d, 18 * d, pinceau)
    }
}
