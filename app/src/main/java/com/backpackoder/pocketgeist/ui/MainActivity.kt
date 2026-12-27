package com.backpackoder.pocketgeist.ui

import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.FrameLayout
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.Onglets
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService

/** Pocketgeist : les onglets Accueil (parler à son IA, AccueilPage) et Appareils (AppareilsPage) ; les Réglages sont un écran
 *  à part, ouvert par la même barre (pocketgeist/Onglets.kt). */
class MainActivity : AppCompatActivity() {
    private lateinit var accueil: AccueilPage
    private lateinit var appareils: AppareilsPage
    private lateinit var barre: Onglets.Barre
    private var onglet = Onglets.ACCUEIL

    private val demandeNotifs = registerForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) { accueil.rafraichir() }
    private val dictee = registerForActivityResult(androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult()) { r ->
        r.data?.getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { accueil.ajouterDictee(it) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        accueil = AccueilPage(this, { if (android.os.Build.VERSION.SDK_INT >= 33) demandeNotifs.launch(android.Manifest.permission.POST_NOTIFICATIONS) },
            { i -> try { dictee.launch(i) } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("MainActivity.onCreate", e) } })
        appareils = AppareilsPage(this)
        val contenu = FrameLayout(this)
        contenu.addView(accueil.vue)
        contenu.addView(appareils.vue.apply { visibility = View.GONE })
        barre = Onglets.barre(this, Onglets.ACCUEIL) { o ->
            when {
                o == Onglets.REGLAGES -> Onglets.ouvrirReglages(this)
                o == onglet && o == Onglets.ACCUEIL -> accueil.enHaut()
                o == onglet -> appareils.enHaut()
                else -> choisir(o)
            }
        }
        val racine = Onglets.habiller(this, contenu, barre)
        setContentView(racine)
        // le clavier cache la barre d'onglets : le champ de l'Accueil reste juste au-dessus
        racine.viewTreeObserver.addOnGlobalLayoutListener {
            val v = if (ViewCompat.getRootWindowInsets(racine)?.isVisible(WindowInsetsCompat.Type.ime()) == true) View.GONE else View.VISIBLE
            if (barre.vue.visibility != v) barre.vue.visibility = v
        }
        choisir(savedInstanceState?.getInt(Onglets.EXTRA) ?: intent.getIntExtra(Onglets.EXTRA, Onglets.ACCUEIL), anime = false)
        // retour : dans la page d'abord, puis vers Accueil ; sur Accueil, l'appli passe derrière (sans se fermer)
        onBackPressedDispatcher.addCallback(this, object : androidx.activity.OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    onglet == Onglets.APPAREILS -> choisir(Onglets.ACCUEIL)
                    accueil.retour() -> Unit
                    else -> moveTaskToBack(true)
                }
            }
        })
    }

    /** Affiche l'onglet [o] (Accueil ou Appareils), en fondu. */
    private fun choisir(o: Int, anime: Boolean = true) {
        if (o != Onglets.ACCUEIL && o != Onglets.APPAREILS) return
        val avant = onglet
        onglet = o
        barre.choisir(o, anime)
        val entre = if (o == Onglets.APPAREILS) appareils.vue else accueil.vue
        val sort = if (o == Onglets.APPAREILS) accueil.vue else appareils.vue
        if (o == Onglets.APPAREILS) { accueil.cacher(); appareils.montrer() } else { appareils.cacher(); accueil.montrer() }
        entre.animate().cancel(); sort.animate().cancel()
        if (!anime || avant == o) { sort.visibility = View.GONE; entre.alpha = 1f; entre.visibility = View.VISIBLE; return }
        entre.alpha = 0f; entre.visibility = View.VISIBLE; entre.bringToFront()
        entre.animate().alpha(1f).setDuration(180).start()
        sort.animate().alpha(0f).setDuration(180).withEndAction { sort.visibility = View.GONE; sort.alpha = 1f }.start()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.hasExtra(Onglets.EXTRA)) choisir(intent.getIntExtra(Onglets.EXTRA, Onglets.ACCUEIL), anime = false)
    }

    override fun onSaveInstanceState(outState: Bundle) { super.onSaveInstanceState(outState); outState.putInt(Onglets.EXTRA, onglet) }
    override fun onDestroy() { appareils.detruire(); super.onDestroy() }

    override fun onResume() {
        super.onResume()
        // le tutoriel : proposé une fois, dès que Pocketgeist peut agir ; ensuite dans Réglages → Aide
        val prefs = getSharedPreferences("pg_pilotage", MODE_PRIVATE)
        if (!prefs.getBoolean("tuto_propose", false) && PocketgeistAccessibilityService.getInstance() != null) {
            prefs.edit().putBoolean("tuto_propose", true).apply()
            Feuille.ouvrir(this, getString(R.string.pg_tuto_titre), getString(R.string.pg_tuto_proposer),
                actions = listOf(Feuille.Action("▶", getString(R.string.pg_tuto_lancer)) { lancerTutoriel(this) }),
                annuler = getString(R.string.pg_tuto_plus_tard), iconeAnnuler = "🕓")
        }
        Pilotage.oublierRefus()
        if (onglet == Onglets.APPAREILS) appareils.montrer() else accueil.montrer()
    }

    override fun onPause() { appareils.cacher(); accueil.cacher(); super.onPause() }

    companion object {
        fun lancerTutoriel(a: AppCompatActivity) {
            if (PocketgeistAccessibilityService.getInstance() == null) { Toast.makeText(a, R.string.pg_tuto_a11y, Toast.LENGTH_LONG).show(); return }
            com.backpackoder.pocketgeist.pocketgeist.Tutoriel.demarrer(a)
        }
    }
}
