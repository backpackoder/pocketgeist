package com.backpackoder.pocketgeist.ui.settings

import android.app.Activity
import android.widget.LinearLayout
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran

/**
 * Réglages → Compte Pocketgeist : le seul endroit où il se gère (27/12/2026). Sans compte : « Se connecter ». Avec :
 * l'adresse masquée et « Se déconnecter ». Ses appareils (ouvrir, renommer, retirer) : l'onglet Appareils.
 */
class CarteCompte(private val a: Activity, private val e: Ecran) {
    private val feuilles = CompteFeuilles(a)
    /** À poser dans la page Compte. */
    val contenu = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }

    init { dessiner() }

    /** L'écran revient devant : la dernière liste connue tout de suite, puis la fraîche. */
    fun afficher() {
        dessiner()
        if (Connecteur.compte(a).isNotBlank()) feuilles.enFond({ Connecteur.compteAppareils(a) }) { dessiner() }
    }

    fun detruire() = feuilles.fermer()

    private fun dessiner() {
        contenu.removeAllViews()
        val compte = Connecteur.compte(a)
        if (compte.isBlank()) {
            e.bouton(contenu, "✉️  " + a.getString(R.string.pg_compte_connexion), plein = true) { feuilles.connexion { afficher() } }
            return
        }
        e.ligneMenu(e.menu(contenu), R.drawable.ic_t_compte, compte, sous = a.getString(R.string.pg_compte_connecte), action = null)
        e.bouton(contenu, "🚪  " + a.getString(R.string.pg_compte_deconnexion)) { feuilles.deconnexion { afficher() } }
    }
}
