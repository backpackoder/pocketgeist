package com.backpackoder.pocketgeist.ui.settings

import android.app.Activity
import android.widget.LinearLayout
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran

/**
 * Réglages → Compte Pocketgeist : le seul endroit où il se gère (27/12/2026). Sans compte : « Se connecter ». Avec :
 * l'adresse masquée, le nom de chaque appareil (« ⋯ » : renommer, retirer), « Se déconnecter ». S'en servir (ouvrir un
 * navigateur, piloter un écran) se fait dans l'onglet Appareils.
 */
class CarteCompte(private val a: Activity, private val e: Ecran) {
    private val feuilles = CompteFeuilles(a)
    val carte: LinearLayout = e.carte(a.getString(R.string.pg_compte_titre), a.getString(R.string.pg_compte_detail))
    private val contenu = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }

    init { carte.addView(contenu); dessiner() }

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
        e.ligneEtat(contenu, a.getString(R.string.pg_compte_connecte))(Ecran.ETAT_OK, compte)
        val l = Connecteur.derniersAppareils(a)
        if (l == null) e.explication(contenu, a.getString(R.string.pg_compte_chargement))
        else for (x in (0 until l.length()).map { l.getJSONObject(it) }.sortedByDescending { it.optBoolean("moi") }) { // celui-ci d'abord
            val nom = x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) }
            e.ligneAction(contenu, when (x.optString("genre")) { "pc" -> "💻"; "cloud" -> "☁️"; else -> "📱" }, nom,
                if (x.optBoolean("moi")) a.getString(R.string.pg_app_ce_telephone) else null, null,
                options = a.getString(R.string.pg_compte_options, nom) to { feuilles.options(x) { afficher() } })
        }
        e.bouton(contenu, "🚪  " + a.getString(R.string.pg_compte_deconnexion)) { feuilles.deconnexion { afficher() } }
    }
}
