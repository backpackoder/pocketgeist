package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.widget.Toast
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Distant
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.MonCloud

/**
 * La feuille « Relier mon cloud », la même partout (onglet Appareils, Réglages) : l'adresse de la page et le code de
 * l'installation ; « Autre façon » garde la saisie d'avant (adresse de Pocketgeist Distant et jeton) ; « Retirer ce cloud »
 * quand un cloud est relié.
 */
object RelierCloud {
    fun ouvrir(a: Activity, apres: () -> Unit) {
        val adresse = Feuille.champ(a, a.getString(R.string.pg_mc_adresse_indice), MonCloud.adresse(a),
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
        val code = Feuille.champ(a, a.getString(R.string.pg_mc_code_indice), "", android.text.InputType.TYPE_CLASS_NUMBER)
        code.filters = arrayOf(android.text.InputFilter.LengthFilter(7))
        val texteDepart = a.getString(R.string.pg_mc_feuille)
        lateinit var feuille: Feuille.Ouverte
        fun dire(id: Int) {
            feuille.texte.text = a.getString(id)
            feuille.texte.setTextColor(ContextCompat.getColor(a, R.color.pg_erreur))
        }
        val relier = Feuille.Action("🔗", a.getString(R.string.pg_mc_relier_bouton), fermer = false) {
            val adr = MonCloud.normaliser(adresse.text.toString())
            val c = MonCloud.code(code.text.toString())
            when {
                !MonCloud.adresseAdmise(adr) -> dire(R.string.pg_cloud_adresse_invalide)
                c == null -> dire(R.string.pg_mc_code_format)
                else -> {
                    val b = feuille.boutons.first()
                    b.isEnabled = false; b.alpha = 0.6f; b.text = "⏳  " + a.getString(R.string.pg_mc_liaison)
                    feuille.texte.text = texteDepart; feuille.texte.setTextColor(ContextCompat.getColor(a, R.color.pg_texte_doux))
                    Thread {
                        val r = MonCloud.appairer(a, adr, c)
                        a.runOnUiThread {
                            if (a.isDestroyed) return@runOnUiThread
                            b.isEnabled = true; b.alpha = 1f; b.text = "🔗  " + a.getString(R.string.pg_mc_relier_bouton)
                            when (r) {
                                MonCloud.Resultat.OK -> {
                                    feuille.fermer()
                                    Toast.makeText(a, a.getString(R.string.pg_cloud_relie, MonCloud.nom(a).ifBlank { adr }), Toast.LENGTH_LONG).show()
                                    apres()
                                }
                                MonCloud.Resultat.CODE_FAUX -> dire(R.string.pg_mc_code_faux)
                                MonCloud.Resultat.CODE_PERIME -> dire(R.string.pg_mc_code_perime)
                                MonCloud.Resultat.TROP_D_ESSAIS -> dire(R.string.pg_mc_trop)
                                MonCloud.Resultat.INJOIGNABLE -> dire(R.string.pg_mc_injoignable)
                                else -> dire(R.string.pg_mc_pas_moncloud)
                            }
                        }
                    }.start()
                }
            }
        }
        val actions = mutableListOf(relier,
            Feuille.Action("⌨", a.getString(R.string.pg_mc_autre), Feuille.Genre.SECONDAIRE) { autreFacon(a, apres) })
        if (MonCloud.relie(a) || Distant.adresseReglee(a).isNotBlank())
            actions += Feuille.Action("🗑", a.getString(R.string.pg_cloud_oublier), Feuille.Genre.DANGER) { retirer(a, apres) }
        feuille = Feuille.ouvrir(a, a.getString(R.string.pg_mc_relier), texteDepart, Feuille.champs(a, adresse, code), actions)
    }

    /** La saisie d'avant : l'adresse de Pocketgeist Distant et le jeton (la page Mon cloud suit l'adresse qu'il annonce). */
    fun autreFacon(a: Activity, apres: () -> Unit) {
        val adresse = Feuille.champ(a, a.getString(R.string.pg_cloud_adresse_indice), Distant.adresseReglee(a),
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
        val jeton = Feuille.champ(a, a.getString(R.string.pg_cloud_jeton_indice), "",
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD)
        lateinit var feuille: Feuille.Ouverte
        // la feuille reste ouverte tant que la saisie est refusée : rien de ce qui a été tapé n'est perdu
        val enregistrer = Feuille.Action("💾", a.getString(R.string.pg_enregistrer), fermer = false) {
            val adr = MonCloud.normaliser(adresse.text.toString()); val j = jeton.text.toString().trim()
            if (!MonCloud.adresseAdmise(adr)) Toast.makeText(a, R.string.pg_cloud_adresse_invalide, Toast.LENGTH_LONG).show()
            else if (j.length < 16) Toast.makeText(a, R.string.pg_cloud_jeton_invalide, Toast.LENGTH_LONG).show()
            else { MonCloud.reglerALaMain(a, adr, j); feuille.fermer(); apres() }
        }
        feuille = Feuille.ouvrir(a, a.getString(R.string.pg_mc_autre), a.getString(R.string.pg_cloud_feuille),
            Feuille.champs(a, adresse, jeton), listOf(enregistrer))
    }

    private fun retirer(a: Activity, apres: () -> Unit) {
        Feuille.ouvrir(a, a.getString(R.string.pg_mc_retirer_titre), a.getString(R.string.pg_mc_retirer_texte),
            actions = listOf(Feuille.Action("🗑", a.getString(R.string.pg_cloud_oublier), Feuille.Genre.DANGER) { MonCloud.oublier(a); apres() }))
    }
}
