package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.text.InputType
import android.view.View
import android.widget.LinearLayout
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type
import com.backpackoder.pocketgeist.ui.settings.SettingsActivity

/**
 * Connecter son IA (27/12/2026) : on ne demande jamais laquelle, la connexion le dit.
 *  - Avec mon abonnement : l'IA tourne sur l'ordinateur ou le serveur de la personne (relais Pocketgeist), qui dit son nom.
 *  - Avec une clé d'API : le début de la clé dit de quel service elle vient ; une clé inconnue demande l'adresse du service.
 *  - Dans l'appli de mon IA : le connecteur (Claude aujourd'hui) ; on lui parle là-bas.
 * Les mêmes lignes sur l'Accueil (tant que rien n'est connecté) et dans Réglages → IA.
 */
class ConnexionIA(private val a: Activity, private val apres: () -> Unit) {
    private fun s(id: Int, vararg x: Any) = a.getString(id, *x)

    fun lignes(e: Ecran, dans: LinearLayout) {
        val m = e.menu(dans)
        e.ligneMenu(m, R.drawable.ic_t_compte, s(R.string.pg_cia_abonnement), sous = s(R.string.pg_cia_abonnement_sous)) { abonnement() }
        e.ligneMenu(m, R.drawable.ic_t_cle, s(R.string.pg_cia_cle), sous = s(R.string.pg_cia_cle_sous)) { cle() }
        e.ligneMenu(m, R.drawable.ic_t_bulle, s(R.string.pg_cia_appli), sous = s(if (Connecteur.actif(a) && Connecteur.connecte) R.string.pg_cia_appli_reliee else R.string.pg_cia_appli_sous)) {
            SettingsActivity.ouvrir(a, SettingsActivity.APPLIS) }
    }

    private fun occuper(f: Feuille.Ouverte, oui: Boolean) { f.boutons.firstOrNull()?.let { it.isEnabled = !oui; it.alpha = if (oui) 0.6f else 1f } }
    private fun dire(f: Feuille.Ouverte, texte: String) {
        f.texte.text = texte; f.texte.visibility = View.VISIBLE
        f.texte.setTextColor(androidx.core.content.ContextCompat.getColor(a, R.color.pg_erreur))
    }

    /** Un appel au réseau, puis la suite sur l'écran (rien si l'écran n'est plus là). */
    private fun <T> enFond(agir: () -> T, ensuite: (Result<T>) -> Unit) = Thread {
        val r = runCatching(agir)
        a.runOnUiThread { if (!a.isDestroyed && !a.isFinishing) ensuite(r) }
    }.start()

    // ---- avec mon abonnement ----

    fun abonnement() {
        val avant = FournisseurIA.lire(a)
        val champ = Feuille.champ(a, "100.64.0.1:8790", if (avant.type == Type.SERVEUR) avant.adresse else "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, s(R.string.pg_cia_abonnement), s(R.string.pg_cia_abonnement_detail), vue = champ, actions = listOf(
            Feuille.Action("🔗", s(R.string.pg_cia_connecter), fermer = false) {
                val r = FournisseurIA.Reglages(Type.SERVEUR, champ.text.toString().trim(), "", "")
                if (!r.configure) return@Action
                occuper(f, true)
                enFond({ FournisseurIA.nomDuServeur(r) }) { res ->
                    occuper(f, false)
                    res.onSuccess { nom -> FournisseurIA.enregistrer(a, r); FournisseurIA.setNomServeur(a, nom); f.fermer(); connectee() }
                        .onFailure { dire(f, s(R.string.pg_cia_serveur_injoignable)) }
                }
            },
            Feuille.Action("📖", s(R.string.pg_ia_comment_installer), Feuille.Genre.SECONDAIRE) {
                Feuille.expliquer(a, s(R.string.pg_ia_comment_installer), s(R.string.pg_ia_aide_relais_etapes)) },
        ))
    }

    // ---- avec une clé d'API ----

    fun cle() {
        val champ = Feuille.champ(a, s(R.string.pg_ia_cle), "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
        val adresse = Feuille.champ(a, "https://…/v1", "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI).apply { visibility = View.GONE }
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, s(R.string.pg_cia_cle), s(R.string.pg_cia_cle_detail), vue = Feuille.champs(a, champ, adresse), actions = listOf(
            Feuille.Action("🔗", s(R.string.pg_cia_connecter), fermer = false) {
                val c = champ.text.toString().trim(); val adr = adresse.text.toString().trim().trimEnd('/')
                if (c.isEmpty()) return@Action
                val service = FournisseurIA.reconnaitre(c)
                if (service == null && adr.isEmpty()) { adresse.visibility = View.VISIBLE; adresse.requestFocus(); dire(f, s(R.string.pg_cia_cle_inconnue)); return@Action }
                val type = service?.first ?: Type.COMPATIBLE
                val r = FournisseurIA.Reglages(type, service?.second ?: adr, "", c)
                occuper(f, true)
                enFond({ if (type == Type.CLAUDE) { FournisseurIA.demander(r, "Reply with the single word OK.", "Test"); emptyList() } else FournisseurIA.chargerModeles(a, r).ifEmpty { throw FournisseurIA.ErreurIA("") } }) { res ->
                    occuper(f, false)
                    res.onSuccess { modeles ->
                        f.fermer()
                        if (type == Type.CLAUDE) { FournisseurIA.enregistrer(a, r); connectee() }
                        else choisirModele(modeles) { m -> FournisseurIA.enregistrer(a, r.copy(modele = m)); connectee() }
                    }.onFailure { dire(f, s(R.string.pg_cia_cle_refusee)) }
                }
            }))
        champ.requestFocus()
    }

    private fun connectee() {
        android.widget.Toast.makeText(a, s(R.string.pg_cia_connectee, FournisseurIA.nomIA(a)), android.widget.Toast.LENGTH_SHORT).show()
        apres()
    }

    // ---- le modèle ----

    /** Le nom court d'un modèle, pour l'écran : « Opus », « Automatique », ou son identifiant. */
    fun nomModele(m: String) = when {
        m.isBlank() || m.equals("auto", true) -> s(R.string.pg_modele_auto)
        else -> listOf("haiku", "sonnet", "opus", "fable").firstOrNull { m.contains(it, true) }?.replaceFirstChar { it.uppercase() } ?: m
    }

    /** Changer de modèle : ceux que l'IA connectée propose. */
    fun modele() {
        val r = FournisseurIA.lire(a)
        if (!r.configure) return
        val claude = r.type == Type.CLAUDE || (r.type == Type.SERVEUR && FournisseurIA.nomIA(a) == "Claude")
        val liste = when { claude -> listOf("", "haiku", "sonnet", "opus", "fable"); r.type == Type.SERVEUR -> listOf(""); else -> FournisseurIA.modelesConnus(a) }
        choisirModele(liste.ifEmpty { listOf(r.modele) }, r.modele) { FournisseurIA.enregistrer(a, r.copy(modele = it)); apres() }
    }

    private fun choisirModele(modeles: List<String>, actuel: String? = null, choisi: (String) -> Unit) {
        val e = Ecran(a)
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        val m = e.menu(boite)
        lateinit var f: Feuille.Ouverte
        for (x in modeles) {
            val oui = actuel != null && nomModele(x) == nomModele(actuel)
            e.ligneMenu(m, if (oui) R.drawable.ic_t_valider else R.drawable.ic_t_ia, nomModele(x), fleche = false) { f.fermer(); choisi(x) }
        }
        val defile = Feuille.defilant(a, boite, 0.5)
        f = Feuille.ouvrir(a, s(R.string.pg_ia_modele_titre), null, vue = defile)
    }
}
