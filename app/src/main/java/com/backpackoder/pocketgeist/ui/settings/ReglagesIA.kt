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
 * 1. Ton IA : le fournisseur, puis seulement les champs utiles pour lui (adresse, clé), le modèle dans une liste
 *    (ou écrit à la main), et l'aide d'installation au moment où on en a besoin.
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

    // ---- 1. Ton IA ----------------------------------------------------------------------------------------------
    private fun carteIA() {
        val carte = e.carte(s(R.string.pg_section_ia), s(R.string.pg_ia_detail))
        val actuel = FournisseurIA.lire(a)
        // Deux façons : « Mon serveur » ou « Clé d'API » (puis le fournisseur dans une liste) ; un « ? » explique chacune
        val fournisseurs = listOf(Type.CLAUDE, Type.OPENAI, Type.COMPATIBLE)
        fun ligneChoix(libelle: Int, aide: () -> Unit): RadioButton {
            val ligne = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL }
            val r = RadioButton(a).apply { text = s(libelle); textSize = 15f; setTextColor(couleur(R.color.pg_texte)) }
            ligne.addView(r)
            carte.addView(ligne)
            return r
        }
        fun expliquerType(t: Type) {
            com.backpackoder.pocketgeist.pocketgeist.Feuille.expliquer(a, null, s(when (t) {
                Type.SERVEUR -> R.string.pg_ia_aide_serveur
                Type.CLAUDE -> R.string.pg_ia_aide_claude
                Type.OPENAI -> R.string.pg_ia_aide_openai
                Type.COMPATIBLE -> R.string.pg_ia_aide_compatible
            }), if (t == Type.SERVEUR) listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("📖", s(R.string.pg_ia_comment_installer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.SECONDAIRE) { aideRelais() })
                else emptyList())
        }
        val liste = android.widget.Spinner(a)
        val rServeur = ligneChoix(R.string.pg_ia_mode_serveur) { expliquerType(Type.SERVEUR) }
        val rCle = ligneChoix(R.string.pg_ia_mode_cle) { expliquerType(fournisseurs[liste.selectedItemPosition.coerceIn(0, 2)]) }
        liste.adapter = ArrayAdapter(a, android.R.layout.simple_spinner_dropdown_item,
            listOf(s(R.string.pg_ia_nom_claude), s(R.string.pg_ia_nom_openai), s(R.string.pg_ia_nom_autre)))
        carte.addView(liste, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            leftMargin = e.dp(32) })
        val aideChoix = texte(carte, "", 13f, doux = true, haut = 6)
        val lienInstaller = e.bouton(carte, "📖  " + s(R.string.pg_ia_comment_installer)) { aideRelais() }
        rServeur.isChecked = actuel.type == Type.SERVEUR
        rCle.isChecked = actuel.type != Type.SERVEUR
        liste.setSelection(fournisseurs.indexOf(actuel.type).coerceAtLeast(0))

        // Bloc qui change selon le fournisseur
        val bloc = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        carte.addView(bloc)
        val titreAdresse = texte(bloc, "", 14f)
        val champAdresse = champ(bloc, "", actuel.adresse, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        val titreCle = texte(bloc, s(R.string.pg_ia_cle_titre), 14f)
        val champCle = champ(bloc, s(if (actuel.cle.isNotBlank()) R.string.pg_ia_cle_enregistree else R.string.pg_ia_cle), "",
            InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
        texte(bloc, s(R.string.pg_ia_modele_titre), 14f)
        val champModele = AutoCompleteTextView(a).apply {
            textSize = 15f; isSingleLine = true; threshold = 0
            setTextColor(couleur(R.color.pg_texte)); setHintTextColor(couleur(R.color.pg_texte_doux))
            hint = s(R.string.pg_ia_modele_indice)
            setOnClickListener { showDropDown() }
            setOnFocusChangeListener { _, f -> if (f) showDropDown() }
        }
        bloc.addView(champModele)
        val explication = texte(bloc, "", 13f, doux = true, haut = 4)

        val auto = s(R.string.pg_modele_auto)
        fun typeChoisi() = if (rServeur.isChecked) Type.SERVEUR else fournisseurs[liste.selectedItemPosition.coerceIn(0, 2)]
        fun modeleSaisi(): String = champModele.text.toString().trim().let { if (it == auto) "" else it }

        fun expliquer() {
            val t = typeChoisi(); val m = modeleSaisi()
            explication.text = when {
                (t == Type.SERVEUR || t == Type.CLAUDE) && (m.isBlank() || m.equals("auto", true)) ->
                    s(if (FournisseurIA.escaladeActive(a)) R.string.pg_modele_auto_explication else R.string.pg_modele_auto_sans_relance)
                m.contains("haiku", true) -> s(R.string.pg_modele_haiku_explication)
                m.contains("sonnet", true) -> s(R.string.pg_modele_sonnet_explication)
                m.contains("opus", true) -> s(R.string.pg_modele_opus_explication)
                m.contains("fable", true) -> s(R.string.pg_modele_fable_explication)
                else -> ""
            }
            explication.visibility = if (explication.text.isNullOrEmpty()) View.GONE else View.VISIBLE
        }

        fun majBloc() {
            val t = typeChoisi()
            val propositions = when (t) {
                Type.SERVEUR -> listOf(auto, "haiku", "sonnet", "opus", "fable")
                Type.CLAUDE -> listOf(auto) + FournisseurIA.MODELES_CLAUDE
                else -> FournisseurIA.modelesConnus(a)
            }
            champModele.setAdapter(ArrayAdapter(a, android.R.layout.simple_dropdown_item_1line, propositions))
            liste.visibility = if (t == Type.SERVEUR) View.GONE else View.VISIBLE
            aideChoix.text = s(when (t) {
                Type.SERVEUR -> R.string.pg_ia_aide_serveur
                Type.CLAUDE -> R.string.pg_ia_aide_claude
                Type.OPENAI -> R.string.pg_ia_aide_openai
                Type.COMPATIBLE -> R.string.pg_ia_aide_compatible
            })
            lienInstaller.visibility = if (t == Type.SERVEUR) View.VISIBLE else View.GONE
            val avecAdresse = t == Type.SERVEUR || t == Type.COMPATIBLE
            titreAdresse.visibility = if (avecAdresse) View.VISIBLE else View.GONE
            champAdresse.visibility = titreAdresse.visibility
            titreAdresse.text = s(if (t == Type.SERVEUR) R.string.pg_ia_adresse_relais else R.string.pg_ia_adresse_fournisseur)
            champAdresse.hint = if (t == Type.SERVEUR) "100.64.0.1:8790" else "https://openrouter.ai/api/v1"
            val avecCle = t != Type.SERVEUR
            titreCle.visibility = if (avecCle) View.VISIBLE else View.GONE
            champCle.visibility = titreCle.visibility
            if ((t == Type.SERVEUR || t == Type.CLAUDE) && champModele.text.isNullOrBlank()) champModele.setText(auto, false)
            expliquer()
        }
        champModele.setText(if (actuel.automatique && (actuel.type == Type.SERVEUR || actuel.type == Type.CLAUDE)) auto else actuel.modele, false)
        champModele.setOnItemClickListener { _, _, _, _ -> expliquer() }
        champModele.addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(x: android.text.Editable?) { expliquer() }
            override fun beforeTextChanged(x: CharSequence?, p1: Int, p2: Int, p3: Int) {}
            override fun onTextChanged(x: CharSequence?, p1: Int, p2: Int, p3: Int) {}
        })
        fun changer() { champModele.setText("", false); majBloc() }
        rServeur.setOnClickListener { rServeur.isChecked = true; rCle.isChecked = false; changer() }
        rCle.setOnClickListener { rCle.isChecked = true; rServeur.isChecked = false; changer() }
        var premier = true
        liste.onItemSelectedListener = object : android.widget.AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: android.widget.AdapterView<*>?, v: View?, pos: Int, id: Long) { if (premier) premier = false else changer() }
            override fun onNothingSelected(p: android.widget.AdapterView<*>?) {}
        }
        majBloc()

        fun saisis(): FournisseurIA.Reglages {
            val ancien = FournisseurIA.lire(a)
            return FournisseurIA.Reglages(typeChoisi(), champAdresse.text.toString(), modeleSaisi(),
                champCle.text.toString().ifBlank { ancien.cle })
        }
        e.bouton(carte, "💾  " + s(R.string.pg_enregistrer), plein = true) {
            val r = saisis()
            FournisseurIA.enregistrer(a, r)
            champCle.setText(""); champCle.hint = s(if (r.cle.isNotBlank()) R.string.pg_ia_cle_enregistree else R.string.pg_ia_cle)
            Toast.makeText(a, if (r.configure) R.string.pg_enregistre else R.string.pg_ia_incomplet, Toast.LENGTH_SHORT).show()
        }
        e.bouton(carte, "🧪  " + s(R.string.pg_ia_tester)) {
            val r = saisis()
            Toast.makeText(a, R.string.pg_ia_test_en_cours, Toast.LENGTH_SHORT).show()
            Thread {
                val message = try {
                    val rep = if (r.type == Type.SERVEUR) FournisseurIA.testerServeur(r)
                    else {
                        if (r.type == Type.OPENAI || r.type == Type.COMPATIBLE) FournisseurIA.chargerModeles(a, r)
                        if (r.configure) FournisseurIA.demander(r, "Reply with the single word OK.", "Test").texte else "OK"
                    }
                    s(R.string.pg_ia_test_ok, rep.trim().take(40))
                } catch (ex: Exception) { s(R.string.pg_ia_test_echec, ex.message ?: "?") }
                a.runOnUiThread {
                    majBloc()
                    com.backpackoder.pocketgeist.pocketgeist.Feuille.expliquer(a, null, message)
                }
            }.start()
        }
        if (actuel.cle.isNotBlank()) {
            lateinit var oublier: View
            oublier = e.bouton(carte, "🗑  " + s(R.string.pg_ia_oublier)) {
                FournisseurIA.oublierCle(a)
                champCle.hint = s(R.string.pg_ia_cle)
                oublier.visibility = View.GONE
                Toast.makeText(a, R.string.pg_ia_cle_oubliee, Toast.LENGTH_SHORT).show()
            }
        }
    }

    /** Aide affichée seulement quand l'utilisateur choisit « Mon serveur ». */
    private fun aideRelais() {
        com.backpackoder.pocketgeist.pocketgeist.Feuille.expliquer(a, s(R.string.pg_ia_comment_installer), s(R.string.pg_ia_aide_relais_etapes))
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
