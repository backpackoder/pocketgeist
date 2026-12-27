package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances

/**
 * Les sessions du navigateur de ce téléphone (27/12/2026) : la page qui s'ouvre d'abord, avant le navigateur, avec la même
 * allure que celle d'un cloud (moncloud/page.html, « page-sessions »). Toucher une session l'ouvre ; « ⋯ » : la renommer,
 * la supprimer. Le bouton « Sessions » du navigateur, en bas à gauche, y ramène.
 */
class SessionsActivity : AppCompatActivity() {
    private lateinit var e: Ecran

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NavigateurSeances.finirEffacements(this)
        e = Ecran(this)
        setContentView(e.racine)
        title = getString(R.string.pg_app_navigateur)
        e.entete(getString(R.string.pg_app_navigateur), Connecteur.nomDeCetAppareil(this)) { finish() }
    }

    override fun onResume() { super.onResume(); dessiner() }

    private fun dessiner() {
        while (e.colonne.childCount > 1) e.colonne.removeViewAt(e.colonne.childCount - 1)
        val toutes = NavigateurSeances.toutes(this)
        if (toutes.isNotEmpty()) {
            val m = e.menu()
            for (x in toutes) e.ligneMenu(m, R.drawable.ic_t_globe, x.nom,
                sous = if (NavigateurSeances.accueilDUnMoteur(x.adresse)) null else x.titre.ifBlank { Uri.parse(x.adresse).host ?: x.adresse },
                fin = Triple(R.drawable.ic_t_points, getString(R.string.pg_app_nav_options, x.nom)) { options(this, x) { dessiner() } }) { ouvrir(x.id) }
        }
        e.ligneMenu(e.menu(), R.drawable.ic_t_plus, getString(R.string.pg_app_nav_nouvelle),
            sous = if (NavigateurActivity.profilsSepares()) getString(R.string.pg_app_nav_nouvelle_detail) else null, fleche = false) {
            ouvrir(NavigateurSeances.creer(this, getString(R.string.pg_nav_seance)).id) }
        e.ligneMenu(e.menu(), R.drawable.ic_t_loupe, getString(R.string.pg_nav_moteur), NavigateurSeances.moteur(this).nom) { choisirMoteur(this) { dessiner() } }
        if (!NavigateurActivity.profilsSepares()) e.explication(e.colonne, getString(R.string.pg_app_nav_detail_commun))
    }

    private fun ouvrir(id: String) = startActivity(Intent(this, NavigateurActivity::class.java).putExtra(NavigateurActivity.EXTRA_SEANCE, id))

    companion object {
        /** Les options d'une session, les mêmes depuis la liste et depuis le navigateur ([enPlus] : celles de la page ouverte). */
        fun options(a: Activity, x: NavigateurSeances.Seance, enPlus: List<Feuille.Ligne> = emptyList(), supprimee: (() -> Unit)? = null, apres: () -> Unit) =
            Feuille.menu(a, x.nom, enPlus + listOf(
                Feuille.Ligne(R.drawable.ic_t_crayon, a.getString(R.string.pg_app_nav_renommer)) { renommer(a, x, apres) },
                Feuille.Ligne(R.drawable.ic_t_corbeille, a.getString(R.string.pg_app_nav_supprimer)) { supprimer(a, x, supprimee ?: apres) }))

        private fun renommer(a: Activity, x: NavigateurSeances.Seance, apres: () -> Unit) {
            val champ = Feuille.champ(a, a.getString(R.string.pg_app_nav_nom), x.nom)
            Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_renommer), null, vue = champ, actions = listOf(Feuille.Action("💾", a.getString(R.string.pg_app_nav_enregistrer)) {
                champ.text.toString().trim().takeIf { it.isNotEmpty() }?.let { NavigateurSeances.renommer(a, x.id, it) }; apres() }))
            champ.requestFocus()
        }

        private fun supprimer(a: Activity, x: NavigateurSeances.Seance, apres: () -> Unit) =
            Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_supprimer_titre, x.nom), a.getString(R.string.pg_app_nav_supprimer_detail),
                actions = listOf(Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.DANGER) { NavigateurSeances.supprimer(a, x.id); apres() }))

        /** Le moteur de recherche : depuis les sessions, le navigateur ou les Réglages. */
        fun choisirMoteur(a: Activity, apres: () -> Unit) {
            val e = Ecran(a); val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
            lateinit var f: Feuille.Ouverte
            val m = e.menu(boite); val actuel = NavigateurSeances.moteur(a).id
            for (x in NavigateurSeances.MOTEURS) e.ligneMenu(m, if (x.id == actuel) R.drawable.ic_t_valider else R.drawable.ic_t_loupe, x.nom, fleche = false) {
                f.fermer(); if (x.id != actuel) { NavigateurSeances.choisirMoteur(a, x); apres() } }
            f = Feuille.ouvrir(a, a.getString(R.string.pg_nav_moteur), null, vue = Feuille.defilant(a, boite, 0.6), annuler = a.getString(R.string.pg_feuille_fermer))
        }
    }
}
