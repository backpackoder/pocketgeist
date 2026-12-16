package com.backpackoder.pocketgeist.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.switchmaterial.SwitchMaterial
import com.backpackoder.pocketgeist.BuildConfig
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService

/** Pocketgeist : écran d'accueil, l'état en un coup d'œil ; avec la barre d'onglets, il porte aussi l'onglet Mon cloud
 *  (les Réglages sont un écran à part, ouvert par le même onglet : pocketgeist/Onglets.kt). */
class MainActivity : AppCompatActivity(), ConfigManager.ConfigChangeListener {

    private lateinit var config: ConfigManager
    private lateinit var e: Ecran
    private lateinit var etat: Ecran.EtatVue
    private lateinit var guide: android.widget.LinearLayout
    private lateinit var majAccessibilite: (Int, String) -> Unit
    private lateinit var majConnecteur: (Int, String) -> Unit
    private lateinit var boutonA11y: android.view.View
    private lateinit var majAppareils: (Int, String) -> Unit
    private var miseAJourEnCours = false
    private lateinit var etatAssistant: android.widget.TextView
    private lateinit var navigateur: android.widget.LinearLayout
    private lateinit var etatNavigateur: android.widget.TextView
    private lateinit var monCloud: AppareilsPage // l'onglet « Appareils » (Mon cloud en fait partie : 16/12/2026)
    private lateinit var barre: com.backpackoder.pocketgeist.pocketgeist.Onglets.Barre
    private var onglet = com.backpackoder.pocketgeist.pocketgeist.Onglets.ACCUEIL

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        config = ConfigManager.getInstance(this)
        e = Ecran(this)
        // les Réglages ont leur onglet : plus de roue dentée dans l'en-tête
        e.entete(getString(R.string.app_name), getString(R.string.pg_slogan))

        etat = e.EtatVue(e.carte())
        guide = e.carte(getString(R.string.pg_guide_titre), getString(R.string.pg_guide_detail))

        // le navigateur où l'IA travaille ailleurs (NAS, VPS…) : j'y vais quand je veux, pendant une séance ou entre deux
        navigateur = e.carte(getString(R.string.pg_navigateur_titre))
        etatNavigateur = e.note(navigateur, "")
        e.bouton(navigateur, "🖥  " + getString(R.string.pg_navigateur_ouvrir), plein = true) {
            // un cloud du kit : sa page Mon cloud (onglet) ; un autre appareil distant : la vue de son écran, comme avant
            if (com.backpackoder.pocketgeist.pocketgeist.MonCloud.relie(this)) { monCloud.ouvrirNuage(); choisir(com.backpackoder.pocketgeist.pocketgeist.Onglets.MONCLOUD); return@bouton }
            startActivity(Intent(this, VoirActivity::class.java).putExtra(VoirActivity.ADRESSE, com.backpackoder.pocketgeist.pocketgeist.Distant.voir(this)).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        }

        val connexion = e.carte(getString(R.string.pg_section_connexion))
        majAccessibilite = e.ligneEtat(connexion, getString(R.string.pg_accessibilite))
        majConnecteur = e.ligneEtat(connexion, getString(R.string.pg_conn_titre))
        majAppareils = e.ligneEtat(connexion, getString(R.string.pg_appareils))
        boutonA11y = e.bouton(connexion, "♿  " + getString(R.string.pg_ouvrir_accessibilite)) {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }

        // Tutoriel : proposé au premier lancement, rejouable ici
        val decouvrir = e.carte(getString(R.string.pg_tuto_titre), getString(R.string.pg_tuto_detail))
        e.bouton(decouvrir, "▶  " + getString(R.string.pg_tuto_lancer), plein = true) { lancerTutoriel() }

        // L'assistant a sa page ; ici, une carte qui dit s'il est prêt et y mène
        val assistant = e.carte(getString(R.string.pg_section_assistant))
        etatAssistant = e.note(assistant, "")
        e.bouton(assistant, "💬  " + getString(R.string.pg_assistant_ouvrir), plein = true) {
            startActivity(Intent(this, AssistantActivity::class.java))
        }

        e.piedDePage(getString(R.string.pg_version, BuildConfig.VERSION_NAME))

        // les onglets : Accueil et Mon cloud ici (fondu de l'un à l'autre), Réglages à part
        val O = com.backpackoder.pocketgeist.pocketgeist.Onglets
        monCloud = AppareilsPage(this)
        val contenu = android.widget.FrameLayout(this)
        contenu.addView(e.racine)
        contenu.addView(monCloud.vue.apply { visibility = android.view.View.GONE })
        barre = O.barre(this, O.ACCUEIL) { o ->
            when {
                o == O.REGLAGES -> O.ouvrirReglages(this)
                o == onglet && o == O.ACCUEIL -> e.racine.smoothScrollTo(0, 0) // l'onglet déjà ouvert : retour en haut
                else -> choisir(o)
            }
        }
        setContentView(O.habiller(this, contenu, barre))
        choisir(savedInstanceState?.getInt(O.EXTRA) ?: intent.getIntExtra(O.EXTRA, O.ACCUEIL), anime = false)
        // retour : dans la page Mon cloud d'abord, puis vers Accueil ; sur Accueil, l'appli passe derrière (sans se fermer)
        onBackPressedDispatcher.addCallback(this, object : androidx.activity.OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    onglet == O.MONCLOUD && monCloud.retour() -> Unit
                    onglet != O.ACCUEIL -> choisir(O.ACCUEIL)
                    else -> moveTaskToBack(true)
                }
            }
        })
    }

    /** Affiche l'onglet [o] (Accueil ou Mon cloud), en fondu. */
    private fun choisir(o: Int, anime: Boolean = true) {
        val O = com.backpackoder.pocketgeist.pocketgeist.Onglets
        if (o != O.ACCUEIL && o != O.MONCLOUD) return
        val avant = onglet
        onglet = o
        barre.choisir(o, anime)
        val entre = if (o == O.MONCLOUD) monCloud.vue else e.racine
        val sort = if (o == O.MONCLOUD) e.racine else monCloud.vue
        if (o == O.MONCLOUD) monCloud.montrer() else monCloud.cacher()
        if (!anime || avant == o) {
            sort.animate().cancel(); entre.animate().cancel()
            sort.visibility = android.view.View.GONE; entre.alpha = 1f; entre.visibility = android.view.View.VISIBLE; return
        }
        entre.animate().cancel(); sort.animate().cancel()
        entre.alpha = 0f; entre.visibility = android.view.View.VISIBLE; entre.bringToFront()
        entre.animate().alpha(1f).setDuration(180).start()
        sort.animate().alpha(0f).setDuration(180).withEndAction { sort.visibility = android.view.View.GONE; sort.alpha = 1f }.start()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val O = com.backpackoder.pocketgeist.pocketgeist.Onglets
        if (intent.hasExtra(O.EXTRA)) choisir(intent.getIntExtra(O.EXTRA, O.ACCUEIL), anime = false)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(com.backpackoder.pocketgeist.pocketgeist.Onglets.EXTRA, onglet)
    }

    override fun onDestroy() {
        monCloud.detruire()
        super.onDestroy()
    }

    override fun onResume() {
        super.onResume()
        val prefsTuto = getSharedPreferences("pg_pilotage", MODE_PRIVATE)
        if (!prefsTuto.getBoolean("tuto_propose", false) && PocketgeistAccessibilityService.getInstance() != null) {
            prefsTuto.edit().putBoolean("tuto_propose", true).apply()
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_tuto_titre), getString(R.string.pg_tuto_proposer),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("▶", getString(R.string.pg_tuto_lancer)) { lancerTutoriel() }),
                annuler = getString(R.string.pg_tuto_plus_tard), iconeAnnuler = "🕓")
        }
        config.addListener(this)
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.oublierRefus()
        rafraichir()
        etatAssistant.text = AssistantActivity.resumeMoteur(this)
        majNavigateur()
        if (onglet == com.backpackoder.pocketgeist.pocketgeist.Onglets.MONCLOUD) monCloud.montrer()
    }

    private fun majNavigateur() {
        val d = com.backpackoder.pocketgeist.pocketgeist.Distant
        var cadre: android.view.View = navigateur // la carte entière (le cadre arrondi autour)
        while (cadre.parent is android.view.View && cadre !is com.google.android.material.card.MaterialCardView) cadre = cadre.parent as android.view.View
        cadre.visibility = if (d.pret()) android.view.View.VISIBLE else android.view.View.GONE
        val titre = (navigateur.getChildAt(0) as? android.widget.LinearLayout)?.getChildAt(0) as? android.widget.TextView
        titre?.text = (getString(R.string.pg_navigateur_titre) + if (d.nom.isNotBlank()) " · ${d.nom}" else "").uppercase()
        etatNavigateur.text = getString(if (d.occupe) R.string.pg_navigateur_occupe else R.string.pg_navigateur_libre)
    }

    override fun onPause() {
        monCloud.cacher()
        config.removeListener(this)
        super.onPause()
    }

    /** Guide « Pour commencer » : seulement les étapes qui manquent, chacune avec son bouton ; disparaît une fois tout fait. */
    private fun lancerTutoriel() {
        if (PocketgeistAccessibilityService.getInstance() == null) {
            Toast.makeText(this, R.string.pg_tuto_a11y, Toast.LENGTH_LONG).show(); return
        }
        com.backpackoder.pocketgeist.pocketgeist.Tutoriel.demarrer(this)
    }

    /** Android 13+ : les paramètres restreints de l'appli sont encore bloqués (appli installée depuis un navigateur). */
    private fun parametresRestreints(): Boolean {
        if (android.os.Build.VERSION.SDK_INT < 33) return false
        return try {
            getSystemService(android.app.AppOpsManager::class.java)?.unsafeCheckOpNoThrow("android:access_restricted_settings",
                applicationInfo.uid, packageName).let { it != null && it != android.app.AppOpsManager.MODE_ALLOWED }
        } catch (_: Exception) {
            // l'opération n'est pas lisible : on montre l'étape pour une appli qui ne vient pas du Play Store
            val source = runCatching { packageManager.getInstallSourceInfo(packageName).installingPackageName }.getOrNull()
            source != "com.android.vending"
        }
    }

    private fun majGuide(a11y: Boolean) {
        // la carte = son titre et son détail, puis nos étapes
        while (guide.childCount > 2) guide.removeViewAt(guide.childCount - 1)
        val etapes = ArrayList<Triple<String, String, () -> Unit>>()
        if (!a11y) etapes.add(Triple(getString(R.string.pg_guide_a11y), getString(R.string.pg_guide_a11y_bouton)) {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) })
        // appli téléchargée depuis un navigateur : Android grise l'accessibilité (« Paramètre restreint »). Le menu
        // « Autoriser les paramètres restreints » n'apparaît dans la fiche de l'appli qu'APRÈS ce premier refus : l'étape
        // vient donc juste après celle de l'accessibilité, jamais avant (vérifié le 27/11/2026)
        if (!a11y && parametresRestreints()) etapes.add(Triple(getString(R.string.pg_guide_restreint_etape), getString(R.string.pg_guide_restreint_bouton)) {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:$packageName"))) })
        val pm = getSystemService(android.os.PowerManager::class.java)
        if (pm != null && !pm.isIgnoringBatteryOptimizations(packageName)) etapes.add(Triple(getString(R.string.pg_guide_batterie),
            getString(R.string.pg_guide_autoriser)) {
            try { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, android.net.Uri.parse("package:$packageName"))) }
            catch (_: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) } })
        if (!androidx.core.app.NotificationManagerCompat.from(this).areNotificationsEnabled()) etapes.add(Triple(getString(R.string.pg_guide_notifs),
            getString(R.string.pg_guide_autoriser)) {
            if (android.os.Build.VERSION.SDK_INT >= 33) demandeNotifs.launch(android.Manifest.permission.POST_NOTIFICATIONS)
            else startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)) })
        if (!com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.lire(this).configure && com.backpackoder.pocketgeist.pocketgeist.AccesClient.liste().isEmpty()
            && !com.backpackoder.pocketgeist.pocketgeist.Connecteur.actif(this))
            etapes.add(Triple(getString(R.string.pg_guide_ia), getString(R.string.pg_guide_ia_bouton)) {
                com.backpackoder.pocketgeist.pocketgeist.Onglets.ouvrirReglages(this) }) // le connecteur (ou l'assistant) se règle là
        guide.visibility = if (etapes.isEmpty()) android.view.View.GONE else android.view.View.VISIBLE
        etapes.forEachIndexed { i, (texte, bouton, action) ->
            guide.addView(android.widget.TextView(this).apply {
                text = "${i + 1}. $texte"; textSize = 15f; setPadding(0, e.dp(14), 0, 0)
                setTextColor(androidx.core.content.ContextCompat.getColor(this@MainActivity, R.color.pg_texte))
            })
            e.bouton(guide, "👉  " + bouton, plein = i == 0) { action() }
        }
        if (!a11y && !parametresRestreints()) e.note(guide, getString(R.string.pg_guide_restreint))
        if (!a11y) e.bouton(guide, "📄  " + getString(R.string.pg_guide_fiche_bouton)) {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:$packageName"))) }
    }

    private val demandeNotifs = registerForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) { rafraichir() }

    private fun accessibiliteActive(): Boolean {
        val actives = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
        val nom = "$packageName/${PocketgeistAccessibilityService::class.java.name}"
        return actives.split(':').any { it.equals(nom, true) } || PocketgeistAccessibilityService.getInstance() != null
    }

    private fun rafraichir() {
        miseAJourEnCours = true
        val a11y = accessibiliteActive()
        val http = config.socketServerEnabled
        val ws = config.websocketEnabled
        val appareils = com.backpackoder.pocketgeist.pocketgeist.AccesClient.liste().size
        majAccessibilite(if (a11y) Ecran.ETAT_OK else Ecran.ETAT_ETEINT, getString(if (a11y) R.string.pg_active else R.string.pg_inactive))
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        majConnecteur(if (C.actif(this) && C.connecte) Ecran.ETAT_OK else Ecran.ETAT_ETEINT,
            getString(when { !C.actif(this) -> R.string.pg_inactive; C.connecte -> R.string.pg_active; else -> R.string.pg_conn_attente_court }))
        boutonA11y.visibility = if (a11y) android.view.View.GONE else android.view.View.VISIBLE
        majAppareils(if (appareils > 0) Ecran.ETAT_OK else Ecran.ETAT_ALERTE,
            resources.getQuantityString(R.plurals.pg_nb_appareils, appareils, appareils))
        majGuide(a11y)
        val parConnecteur = C.actif(this) && C.connecte // le connecteur suffit : pas besoin du serveur HTTP ni d'appareil
        if (a11y && (http || parConnecteur)) {
            etat.montrer(true, getString(R.string.pg_etat_actif), getString(R.string.pg_etat_actif_detail))
        } else {
            val manque = listOfNotNull(
                if (!a11y) getString(R.string.pg_manque_accessibilite) else null,
                if (!http) getString(R.string.pg_manque_http) else null,
                if (appareils == 0) getString(R.string.pg_manque_appareil) else null,
            ).joinToString("\n")
            etat.montrer(false, getString(R.string.pg_etat_a_configurer), manque)
        }
        miseAJourEnCours = false
    }

    override fun onOverlayVisibilityChanged(visible: Boolean) { runOnUiThread { rafraichir() } }
    override fun onOverlayOffsetChanged(offset: Int) {}
    override fun onSocketServerEnabledChanged(enabled: Boolean) { runOnUiThread { rafraichir() } }
    override fun onSocketServerPortChanged(port: Int) { runOnUiThread { rafraichir() } }
    override fun onWebSocketEnabledChanged(enabled: Boolean) { runOnUiThread { rafraichir() } }
    override fun onWebSocketPortChanged(port: Int) { runOnUiThread { rafraichir() } }
}
