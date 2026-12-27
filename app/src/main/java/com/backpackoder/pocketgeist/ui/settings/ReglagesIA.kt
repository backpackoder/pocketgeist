package com.backpackoder.pocketgeist.ui.settings

import android.app.Activity
import android.text.InputType
import android.view.View
import android.widget.ArrayAdapter
import android.widget.AutoCompleteTextView
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Conso
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type

/**
 * Pocketgeist : réglages de l'IA, en trois cartes.
 * 1. L'IA connectée : son nom, son modèle, déconnecter ; ou les façons de la connecter (ui/ConnexionIA.kt).
 * 2. Limites et dépenses : étapes, durée, tokens et dollars par tâche, jour, semaine, mois ; relance avec le plus
 *    intelligent ; prix de son fournisseur pour estimer le coût.
 * 3. Consommation : ce qui a été dépensé (aujourd'hui, 7 jours, 30 jours) et le détail des dernières tâches.
 */
class ReglagesIA(private val a: Activity, private val e: Ecran) {
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)
    private fun s(id: Int, vararg args: Any) = a.getString(id, *args)

    private fun texte(dans: LinearLayout, t: String, taille: Float = 14f, doux: Boolean = false, haut: Int = 12) =
        TextView(a).apply {
            text = t; textSize = taille; setTextColor(couleur(if (doux) R.color.pg_texte_doux else R.color.pg_texte))
            setPadding(0, e.dp(haut), 0, e.dp(2)); dans.addView(this)
        }

    private fun champ(dans: LinearLayout, indice: String, valeur: String, type: Int = InputType.TYPE_CLASS_TEXT) =
        EditText(a).apply {
            setText(valeur); hint = indice; textSize = 15f; isSingleLine = true; inputType = type
            setTextColor(couleur(R.color.pg_texte)); setHintTextColor(couleur(R.color.pg_texte_doux))
            dans.addView(this)
        }

    /** Ligne « libellé ............ [champ court] unité ». */
    private fun ligneNombre(dans: LinearLayout, libelle: String, valeur: String, unite: String, decimal: Boolean = false): EditText {
        val ligne = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL }
        ligne.addView(TextView(a).apply { text = libelle; textSize = 14f; setTextColor(couleur(R.color.pg_texte)) },
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val ch = EditText(a).apply {
            setText(valeur); textSize = 15f; gravity = android.view.Gravity.END; isSingleLine = true
            inputType = if (decimal) InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL else InputType.TYPE_CLASS_NUMBER
            setTextColor(couleur(R.color.pg_texte)); hint = "0"; setHintTextColor(couleur(R.color.pg_texte_doux))
        }
        ligne.addView(ch, LinearLayout.LayoutParams(e.dp(96), LinearLayout.LayoutParams.WRAP_CONTENT))
        ligne.addView(TextView(a).apply { text = unite; textSize = 13f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(e.dp(6), 0, 0, 0) },
            LinearLayout.LayoutParams(e.dp(56), LinearLayout.LayoutParams.WRAP_CONTENT))
        dans.addView(ligne)
        return ch
    }

    fun construire() {
        carteIA()
        carteLimites()
        carteConso()
    }

    // ---- 1. L'IA connectée ---------------------------------------------------------------------------------------
    private val boiteIA = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
    private val connexion = com.backpackoder.pocketgeist.ui.ConnexionIA(a) { rafraichir() }

    private fun carteIA() { e.colonne.addView(boiteIA); rafraichir() }

    /** Connectée : son nom (donné par la connexion), son modèle, « Déconnecter » ; sinon les façons de la connecter. */
    fun rafraichir() {
        boiteIA.removeAllViews()
        val r = FournisseurIA.lire(a)
        if (!r.configure) { connexion.lignes(e, boiteIA); return }
        val m = e.menu(boiteIA)
        e.ligneMenu(m, R.drawable.ic_t_ia, FournisseurIA.nomIA(a), sous = if (r.type == Type.SERVEUR) r.adresse else s(R.string.pg_ia_cle), action = null)
        e.ligneMenu(m, R.drawable.ic_t_avance, s(R.string.pg_ia_modele_titre), connexion.nomModele(r.modele)) { connexion.modele() }
        e.ligneMenu(m, R.drawable.ic_t_sortie, s(R.string.pg_cia_deconnecter)) {
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(a, s(R.string.pg_cia_deconnecter), s(R.string.pg_cia_deconnecter_detail), actions = listOf(
                com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🔌", s(R.string.pg_cia_deconnecter), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) { FournisseurIA.deconnecter(a); rafraichir() }))
        }
    }

    // ---- 2. Limites et dépenses ---------------------------------------------------------------------------------
    private fun carteLimites() {
        val carte = e.carte(s(R.string.pg_section_limites), s(R.string.pg_limites_detail))
        val etapes = ligneNombre(carte, s(R.string.pg_limite_etapes), FournisseurIA.etapesMax(a).toString(), s(R.string.pg_unite_etapes))
        val minutes = ligneNombre(carte, s(R.string.pg_limite_duree), FournisseurIA.limiteMinutes(a).toString(), "min")

        texte(carte, s(R.string.pg_limite_tokens_titre), 14f, haut = 16)
        val periodes = Conso.Periode.values()
        val nomsPeriodes = listOf(R.string.pg_par_tache, R.string.pg_par_jour, R.string.pg_par_semaine, R.string.pg_par_mois)
        val champsTokens = periodes.mapIndexed { i, p ->
            ligneNombre(carte, s(nomsPeriodes[i]), Conso.limiteTokens(a, p).takeIf { it > 0 }?.toString() ?: "", "tokens")
        }
        texte(carte, s(R.string.pg_limite_usd_titre), 14f, haut = 16)
        val champsUsd = periodes.mapIndexed { i, p ->
            ligneNombre(carte, s(nomsPeriodes[i]), Conso.limiteUsd(a, p).takeIf { it > 0 }?.let { "%.2f".format(java.util.Locale.US, it) } ?: "", "$", decimal = true)
        }
        texte(carte, s(R.string.pg_limite_usd_note), 12.5f, doux = true, haut = 4)

        val relance = e.interrupteur(carte, s(R.string.pg_relance), s(R.string.pg_relance_detail))
        relance.isChecked = FournisseurIA.escaladeActive(a)
        relance.setOnCheckedChangeListener { _, c -> FournisseurIA.setEscaladeActive(a, c) }

        texte(carte, s(R.string.pg_prix_titre), 14f, haut = 16)
        texte(carte, s(R.string.pg_prix_detail), 12.5f, doux = true, haut = 0)
        val (pe, ps) = Conso.prixPerso(a)
        val prixEntree = ligneNombre(carte, s(R.string.pg_prix_entree), if (pe > 0) pe.toString() else "", "$/M", decimal = true)
        val prixSortie = ligneNombre(carte, s(R.string.pg_prix_sortie), if (ps > 0) ps.toString() else "", "$/M", decimal = true)

        e.bouton(carte, "💾  " + s(R.string.pg_enregistrer), plein = true) {
            etapes.text.toString().toIntOrNull()?.let { FournisseurIA.enregistrerEtapesMax(a, it) }
            minutes.text.toString().toIntOrNull()?.let { FournisseurIA.enregistrerLimiteMinutes(a, it) }
            periodes.forEachIndexed { i, p ->
                Conso.setLimites(a, p, champsTokens[i].text.toString().toLongOrNull() ?: 0,
                    champsUsd[i].text.toString().replace(',', '.').toDoubleOrNull() ?: 0.0)
            }
            Conso.setPrixPerso(a, prixEntree.text.toString().replace(',', '.').toDoubleOrNull() ?: 0.0,
                prixSortie.text.toString().replace(',', '.').toDoubleOrNull() ?: 0.0)
            etapes.setText(FournisseurIA.etapesMax(a).toString()); minutes.setText(FournisseurIA.limiteMinutes(a).toString())
            Toast.makeText(a, R.string.pg_enregistre, Toast.LENGTH_SHORT).show()
        }
    }

    // ---- 3. Consommation ----------------------------------------------------------------------------------------
    private fun carteConso() {
        val carte = e.carte(s(R.string.pg_section_conso), s(R.string.pg_conso_detail))
        fun ligne(libelle: Int, p: Conso.Periode) {
            val (t, u) = Conso.total(a, p)
            val l = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, e.dp(6), 0, e.dp(2)) }
            l.addView(TextView(a).apply { text = s(libelle); textSize = 14f; setTextColor(couleur(R.color.pg_texte)) },
                LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            l.addView(TextView(a).apply {
                text = s(R.string.pg_conso_ligne, java.text.NumberFormat.getIntegerInstance().format(t), "%.2f".format(u))
                textSize = 14f; setTextColor(couleur(R.color.pg_accent))
            })
            carte.addView(l)
        }
        ligne(R.string.pg_aujourdhui, Conso.Periode.JOUR)
        ligne(R.string.pg_7_jours, Conso.Periode.SEMAINE)
        ligne(R.string.pg_30_jours, Conso.Periode.MOIS)
        e.bouton(carte, "📊  " + s(R.string.pg_conso_details)) { details() }
    }

    private fun details() {
        val format = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT)
        val lignes = Conso.lignes(a).takeLast(50).reversed()
        val texte = if (lignes.isEmpty()) s(R.string.pg_conso_vide) else lignes.joinToString("\n\n") { l ->
            val cout = when {
                l.coutUsd == null -> s(R.string.pg_conso_cout_inconnu)
                l.abonnement -> s(R.string.pg_conso_cout_serveur, "%.3f".format(l.coutUsd))
                else -> s(R.string.pg_conso_cout_estime, "%.3f".format(l.coutUsd))
            }
            "${format.format(java.util.Date(l.date))} · ${l.modele.ifBlank { l.fournisseur }}\n« ${l.demande} »\n" +
                s(R.string.pg_conso_tokens, l.entree, l.sortie, l.cache) + " · " + cout
        }
        com.backpackoder.pocketgeist.pocketgeist.Feuille.expliquer(a, s(R.string.pg_section_conso), texte)
    }
}
