package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.net.Uri
import android.widget.LinearLayout
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances

/**
 * Les sessions du navigateur de Pocketgeist (27/12/2026), ouvertes depuis le navigateur : passer de l'une à l'autre, en
 * créer une, la renommer, la supprimer, et choisir le moteur de recherche. [actuelle] : celle qui est à l'écran.
 */
class SessionsNavigateur(private val a: Activity, private val actuelle: String, private val ouvrir: (String) -> Unit, private val moteurChange: () -> Unit) {
    private val e = Ecran(a)
    private fun s(id: Int, vararg x: Any) = a.getString(id, *x)

    fun montrer() {
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var f: Feuille.Ouverte
        val m = e.menu(boite)
        for (x in NavigateurSeances.toutes(a)) {
            val ici = x.id == actuelle
            e.ligneMenu(m, if (ici) R.drawable.ic_t_valider else R.drawable.ic_t_globe, x.nom,
                sous = if (NavigateurSeances.accueilDUnMoteur(x.adresse)) null else x.titre.ifBlank { Uri.parse(x.adresse).host ?: x.adresse },
                fin = Triple(R.drawable.ic_t_points, s(R.string.pg_app_nav_options, x.nom)) { f.fermer(); options(x) }) { f.fermer(); if (!ici) ouvrir(x.id) }
        }
        e.ligneMenu(m, R.drawable.ic_t_plus, s(R.string.pg_app_nav_nouvelle), sous = s(R.string.pg_app_nav_nouvelle_detail), fleche = false) {
            f.fermer(); ouvrir(NavigateurSeances.creer(a, s(R.string.pg_nav_seance)).id) }
        e.ligneMenu(e.menu(boite), R.drawable.ic_t_loupe, s(R.string.pg_nav_moteur), NavigateurSeances.moteur(a).nom) { f.fermer(); choisirMoteur(a) { moteurChange() } }
        f = Feuille.ouvrir(a, s(R.string.pg_nav_sessions), if (NavigateurActivity.profilsSepares()) null else s(R.string.pg_app_nav_detail_commun),
            vue = Feuille.defilant(a, boite, 0.6), annuler = s(R.string.pg_feuille_fermer))
    }

    private fun options(x: NavigateurSeances.Seance) = Feuille.menu(a, x.nom, listOf(
        Feuille.Ligne(R.drawable.ic_t_crayon, s(R.string.pg_app_nav_renommer)) { renommer(x) },
        Feuille.Ligne(R.drawable.ic_t_corbeille, s(R.string.pg_app_nav_supprimer)) { supprimer(x) }))

    private fun renommer(x: NavigateurSeances.Seance) {
        val champ = Feuille.champ(a, s(R.string.pg_app_nav_nom), x.nom)
        Feuille.ouvrir(a, s(R.string.pg_app_nav_renommer), null, vue = champ, actions = listOf(Feuille.Action("💾", s(R.string.pg_app_nav_enregistrer)) {
            champ.text.toString().trim().takeIf { it.isNotEmpty() }?.let { NavigateurSeances.renommer(a, x.id, it) }; montrer() }))
        champ.requestFocus()
    }

    private fun supprimer(x: NavigateurSeances.Seance) = Feuille.ouvrir(a, s(R.string.pg_app_nav_supprimer_titre, x.nom), s(R.string.pg_app_nav_supprimer_detail),
        actions = listOf(Feuille.Action("🗑", s(R.string.pg_app_nav_supprimer), Feuille.Genre.DANGER) {
            NavigateurSeances.supprimer(a, x.id)
            // celle qui était à l'écran : on passe à la dernière utilisée, ou à une neuve
            if (x.id == actuelle) ouvrir((NavigateurSeances.toutes(a).firstOrNull() ?: NavigateurSeances.creer(a, s(R.string.pg_nav_seance))).id) else montrer()
        }))

    companion object {
        /** Le moteur de recherche : depuis le navigateur, ou depuis les Réglages. */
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
