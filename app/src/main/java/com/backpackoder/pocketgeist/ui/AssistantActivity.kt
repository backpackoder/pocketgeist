package com.backpackoder.pocketgeist.ui

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran

/**
 * Pocketgeist : l'assistant, sur sa propre page. On lui donne des ordres ; les ordres d'une même session gardent le
 * contexte (« Nouvelle session » repart de zéro, « Historique » rouvre une session). Il marche avec la clé d'API ou le
 * serveur réglés dans « Ton IA » ; sans réglage, la page explique quoi faire (ou utiliser le connecteur).
 */
class AssistantActivity : AppCompatActivity() {
    companion object {
        /** Une ligne pour l'accueil : avec quoi l'assistant marche, ou ce qu'il faut régler. */
        fun resumeMoteur(c: android.content.Context): String {
            val r = com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.lire(c)
            if (!r.configure) return c.getString(R.string.pg_assistant_a_regler)
            return c.getString(R.string.pg_assistant_moteur, c.getString(when (r.type) {
                com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type.SERVEUR -> R.string.pg_ia_mode_serveur
                com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type.CLAUDE -> R.string.pg_ia_nom_claude
                com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type.OPENAI -> R.string.pg_ia_nom_openai
                com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type.COMPATIBLE -> R.string.pg_ia_nom_autre
            }))
        }
    }

    private lateinit var e: Ecran
    private lateinit var conversationVue: android.widget.TextView
    private lateinit var champBut: android.widget.EditText
    private lateinit var boutonEffacer: android.widget.ImageButton
    private lateinit var boutonArreter: android.view.View
    private lateinit var boutonAnnuler: android.view.View
    private lateinit var historiqueVue: android.widget.LinearLayout
    private lateinit var moteur: android.widget.TextView
    private lateinit var nonRegle: android.widget.LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        e = Ecran(this)
        e.entete(getString(R.string.pg_assistant_titre), null)
        moteur = e.note(e.colonne, "")
        // sans clé d'API ni serveur : ce qu'il faut faire
        nonRegle = e.carte(null, getString(R.string.pg_assistant_non_regle))
        e.bouton(nonRegle, "⚙  " + getString(R.string.pg_assistant_regler), plein = true) { startActivity(Intent(this, com.backpackoder.pocketgeist.ui.settings.AssistantReglagesActivity::class.java)) }
        val assistant = e.carte(null, getString(R.string.pg_assistant_detail))
        val sessions = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL }
        e.bouton(sessions, "➕  " + getString(R.string.pg_session_nouvelle)) {
            com.backpackoder.pocketgeist.pocketgeist.Sessions.nouvelle(this); champBut.setText("")
            historiqueVue.visibility = android.view.View.GONE; afficherJournal(); champBut.requestFocus()
        }.layoutParams = android.widget.LinearLayout.LayoutParams(0, e.dp(52), 1f).apply { topMargin = e.dp(10); marginEnd = e.dp(6) }
        e.bouton(sessions, "🕘  " + getString(R.string.pg_session_historique)) { basculerHistorique() }
            .layoutParams = android.widget.LinearLayout.LayoutParams(0, e.dp(52), 1f).apply { topMargin = e.dp(10); marginStart = e.dp(6) }
        assistant.addView(sessions)
        historiqueVue = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; visibility = android.view.View.GONE }
        assistant.addView(historiqueVue)
        conversationVue = android.widget.TextView(this).apply {
            textSize = 14.5f; setLineSpacing(0f, 1.15f); setTextIsSelectable(true)
            setTextColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_texte))
            setPadding(e.dp(4), e.dp(4), e.dp(4), e.dp(8))
        }
        assistant.addView(conversationVue)

        // Un vrai champ de texte, sur toute la largeur ; dessous : dicter, effacer, et Envoyer
        champBut = android.widget.EditText(this).apply {
            hint = getString(R.string.pg_assistant_indice); textSize = 16f; minLines = 3; maxLines = 8
            gravity = android.view.Gravity.TOP or android.view.Gravity.START
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_texte))
            setHintTextColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_texte_doux))
            setPadding(e.dp(14), e.dp(12), e.dp(14), e.dp(12))
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = e.dp(16).toFloat()
                setColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_fond))
                setStroke(e.dp(1), androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_bord))
            }
        }
        assistant.addView(champBut, android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.MATCH_PARENT,
            android.widget.LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = e.dp(12) })
        val ligne = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL; setPadding(0, e.dp(6), 0, 0)
        }
        boutonEffacer = icone(ligne, R.drawable.ic_pg_effacer, R.string.pg_effacer_desc) { champBut.setText("") }
        ligne.addView(android.view.View(this), android.widget.LinearLayout.LayoutParams(0, 1, 1f))
        val envoyerB = com.google.android.material.button.MaterialButton(this).apply {
            text = "➤  " + getString(R.string.pg_assistant_envoyer); isAllCaps = false; textSize = 15f; letterSpacing = 0f; cornerRadius = e.dp(14)
            backgroundTintList = android.content.res.ColorStateList.valueOf(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_accent))
            setTextColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_sur_bouton))
            setOnClickListener { envoyer() }
        }
        ligne.addView(envoyerB, android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.WRAP_CONTENT, e.dp(48)))
        assistant.addView(ligne)
        champBut.addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(t: android.text.Editable?) { majBoutonEffacer() }
            override fun beforeTextChanged(t: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(t: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        majBoutonEffacer()

        boutonArreter = e.bouton(assistant, "⏹  " + getString(R.string.pg_agent_arreter), plein = true) {
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.arreterTout("arret")
        }
        // « Annuler ce qui a été fait » : un petit lien discret, seulement quand l'IA a agi dans cette session
        boutonAnnuler = android.widget.TextView(this).apply {
            text = getString(R.string.pg_annuler); textSize = 13.5f; paintFlags = paintFlags or android.graphics.Paint.UNDERLINE_TEXT_FLAG
            setTextColor(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_texte_doux)); setPadding(0, e.dp(14), 0, e.dp(4))
            setOnClickListener {
                com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this@AssistantActivity, texte = getString(R.string.pg_annuler_confirmer),
                    actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("↩", getString(R.string.pg_annuler), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                        com.backpackoder.pocketgeist.pocketgeist.AgentIA.annuler(this@AssistantActivity)
                        moveTaskToBack(true)
                    }))
            }
        }
        assistant.addView(boutonAnnuler)


        e.bouton(e.colonne, "⚙  " + getString(R.string.pg_assistant_reglages)) {
            startActivity(Intent(this, com.backpackoder.pocketgeist.ui.settings.AssistantReglagesActivity::class.java))
        }
        setContentView(e.racine)
    }

    override fun onResume() {
        super.onResume()
        val pret = com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.lire(this).configure
        moteur.text = resumeMoteur(this)
        nonRegle.parent?.let { (it as android.view.View).visibility = if (pret) android.view.View.GONE else android.view.View.VISIBLE }
        champBut.isEnabled = pret
        com.backpackoder.pocketgeist.pocketgeist.AgentIA.surJournal = { runOnUiThread { afficherJournal() } }
        com.backpackoder.pocketgeist.pocketgeist.Sessions.surChangement = { runOnUiThread { afficherJournal() } }
        afficherJournal()
    }

    override fun onPause() {
        com.backpackoder.pocketgeist.pocketgeist.AgentIA.surJournal = null
        com.backpackoder.pocketgeist.pocketgeist.Sessions.surChangement = null
        super.onPause()
    }

    /** L'historique s'ouvre dans la page (pas de fenêtre) : une carte par session, la session ouverte en violet. */
    private fun basculerHistorique() {
        if (historiqueVue.visibility == android.view.View.VISIBLE) { historiqueVue.visibility = android.view.View.GONE; return }
        historiqueVue.removeAllViews()
        val c = { id: Int -> androidx.core.content.ContextCompat.getColor(this, id) }
        // titre, et « Tout effacer » à droite
        val haut = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL }
        haut.addView(android.widget.TextView(this).apply {
            text = getString(R.string.pg_session_historique); textSize = 13f; letterSpacing = 0.08f
            setTypeface(typeface, android.graphics.Typeface.BOLD); setTextColor(c(R.color.pg_accent)); setPadding(e.dp(2), e.dp(14), 0, e.dp(4))
        }, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
        if (com.backpackoder.pocketgeist.pocketgeist.Sessions.liste(this).isNotEmpty()) haut.addView(android.widget.TextView(this).apply {
            text = getString(R.string.pg_session_tout_effacer); textSize = 13.5f; setTextColor(c(R.color.pg_alerte)); setPadding(e.dp(8), e.dp(14), e.dp(4), e.dp(4))
            setOnClickListener {
                com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this@AssistantActivity, texte = getString(R.string.pg_session_tout_effacer_confirmer),
                    actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🗑", getString(R.string.pg_session_tout_effacer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                        com.backpackoder.pocketgeist.pocketgeist.Sessions.toutSupprimer(this@AssistantActivity)
                        historiqueVue.visibility = android.view.View.GONE; afficherJournal()
                    }))
            }
        })
        historiqueVue.addView(haut)
        val liste = com.backpackoder.pocketgeist.pocketgeist.Sessions.liste(this)
        val ouverte = com.backpackoder.pocketgeist.pocketgeist.Sessions.courante(this)?.id
        if (liste.isEmpty()) e.note(historiqueVue, getString(R.string.pg_session_vide))
        val jour = java.text.SimpleDateFormat("EEE d MMM, HH:mm", resources.configuration.locales[0])
        liste.take(30).forEach { s ->
            val carte = android.widget.LinearLayout(this).apply {
                orientation = android.widget.LinearLayout.VERTICAL; setPadding(e.dp(14), e.dp(10), e.dp(14), e.dp(10))
                background = android.graphics.drawable.GradientDrawable().apply {
                    cornerRadius = e.dp(14).toFloat(); setColor(c(R.color.pg_fond))
                    setStroke(e.dp(if (s.id == ouverte) 2 else 1), c(if (s.id == ouverte) R.color.pg_accent else R.color.pg_bord))
                }
                setOnClickListener {
                    com.backpackoder.pocketgeist.pocketgeist.Sessions.ouvrir(this@AssistantActivity, s.id)
                    historiqueVue.visibility = android.view.View.GONE; afficherJournal()
                }
            }
            val ligneTitre = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL }
            ligneTitre.addView(android.widget.TextView(this).apply {
                text = s.titre.ifBlank { "…" }; textSize = 15f; maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END
                setTextColor(c(R.color.pg_texte))
            }, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
            ligneTitre.addView(android.widget.ImageButton(this).apply {
                setImageResource(R.drawable.ic_pg_effacer); setColorFilter(c(R.color.pg_texte_doux))
                contentDescription = getString(R.string.pg_session_effacer)
                val fond = android.util.TypedValue(); theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
                setBackgroundResource(fond.resourceId)
                setOnClickListener {
                    com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this@AssistantActivity, texte = getString(R.string.pg_session_effacer_confirmer),
                        actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🗑", getString(R.string.pg_session_effacer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                            com.backpackoder.pocketgeist.pocketgeist.Sessions.supprimer(this@AssistantActivity, s.id)
                            historiqueVue.visibility = android.view.View.GONE; basculerHistorique(); afficherJournal()
                        }))
                }
            }, android.widget.LinearLayout.LayoutParams(e.dp(40), e.dp(40)))
            carte.addView(ligneTitre)
            val ordres = s.messages.count { it.role == com.backpackoder.pocketgeist.pocketgeist.Sessions.MOI }
            carte.addView(android.widget.TextView(this).apply {
                text = jour.format(java.util.Date(s.debut)) + " · " + resources.getQuantityString(R.plurals.pg_nb_ordres, ordres, ordres)
                textSize = 12.5f; setTextColor(c(R.color.pg_texte_doux)); setPadding(0, e.dp(2), 0, 0)
            })
            historiqueVue.addView(carte, android.widget.LinearLayout.LayoutParams(android.widget.LinearLayout.LayoutParams.MATCH_PARENT,
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = e.dp(8) })
        }
        historiqueVue.visibility = android.view.View.VISIBLE
    }

    private fun icone(dans: android.widget.LinearLayout, image: Int, description: Int, action: () -> Unit) =
        android.widget.ImageButton(this).apply {
            setImageResource(image); contentDescription = getString(description)
            setColorFilter(androidx.core.content.ContextCompat.getColor(this@AssistantActivity, R.color.pg_accent))
            val fond = android.util.TypedValue()
            theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId)
            setOnClickListener { action() }
            dans.addView(this, android.widget.LinearLayout.LayoutParams(e.dp(44), e.dp(44)))
        }

    private fun majBoutonEffacer() {
        boutonEffacer.visibility = if (champBut.text.isNullOrEmpty()) android.view.View.GONE else android.view.View.VISIBLE
    }

    private fun envoyer() {
        val r = com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.lire(this)
        val texte = champBut.text?.toString()?.trim().orEmpty()
        when {
            !r.configure -> Toast.makeText(this, R.string.pg_agent_non_configure, Toast.LENGTH_LONG).show()
            texte.isEmpty() -> champBut.error = getString(R.string.pg_assistant_vide)
            com.backpackoder.pocketgeist.pocketgeist.AgentIA.enCours -> Toast.makeText(this, R.string.pg_agent_occupe, Toast.LENGTH_SHORT).show()
            else -> {
                // la demande s'ajoute à la session en cours : l'IA garde le contexte des ordres précédents
                com.backpackoder.pocketgeist.pocketgeist.AgentIA.lancer(this, texte)
                champBut.setText("")
                moveTaskToBack(true) // laisse la place à l'appli que l'assistant va piloter
            }
        }
    }


    /** Les ordres et résultats de la session en cours, avec l'étape en cours si l'assistant travaille. */
    private fun afficherJournal() {
        val session = com.backpackoder.pocketgeist.pocketgeist.Sessions.courante(this)
        val enCours = com.backpackoder.pocketgeist.pocketgeist.AgentIA.enCours
        val texte = android.text.SpannableStringBuilder()
        val accent = androidx.core.content.ContextCompat.getColor(this, R.color.pg_accent)
        val doux = androidx.core.content.ContextCompat.getColor(this, R.color.pg_texte_doux)
        session?.messages?.takeLast(12)?.forEach { m ->
            if (texte.isNotEmpty()) texte.append("\n\n")
            val nom = getString(if (m.role == com.backpackoder.pocketgeist.pocketgeist.Sessions.MOI) R.string.pg_moi else R.string.pg_ia)
            val debut = texte.length
            texte.append(nom).append("  ")
            texte.setSpan(android.text.style.StyleSpan(android.graphics.Typeface.BOLD), debut, debut + nom.length, 0)
            texte.setSpan(android.text.style.ForegroundColorSpan(if (m.role == com.backpackoder.pocketgeist.pocketgeist.Sessions.MOI) doux else accent),
                debut, debut + nom.length, 0)
            texte.append(m.texte)
        }
        if (enCours) {
            val etape = synchronized(com.backpackoder.pocketgeist.pocketgeist.AgentIA.journal) { com.backpackoder.pocketgeist.pocketgeist.AgentIA.journal.lastOrNull() }
            if (etape != null) {
                if (texte.isNotEmpty()) texte.append("\n\n")
                val debut = texte.length
                texte.append("… ").append(etape)
                texte.setSpan(android.text.style.ForegroundColorSpan(doux), debut, texte.length, 0)
            }
        }
        if (texte.isEmpty()) {
            texte.append(getString(R.string.pg_session_nouvelle_vide))
            texte.setSpan(android.text.style.ForegroundColorSpan(doux), 0, texte.length, 0)
        }
        conversationVue.text = texte
        conversationVue.visibility = android.view.View.VISIBLE
        boutonArreter.visibility = if (enCours) android.view.View.VISIBLE else android.view.View.GONE
        // « Annuler ce qui a été fait » : seulement sur le moment, pour la dernière action (pas pour une vieille session)
        val derniereIA = session?.messages?.lastOrNull { it.role == com.backpackoder.pocketgeist.pocketgeist.Sessions.IA }
        val plusRecente = com.backpackoder.pocketgeist.pocketgeist.Sessions.liste(this).firstOrNull()?.id == session?.id
        val surLeMoment = derniereIA != null && plusRecente && System.currentTimeMillis() - derniereIA.date < 10 * 60_000L
        boutonAnnuler.visibility = if (!enCours && surLeMoment) android.view.View.VISIBLE else android.view.View.GONE
        champBut.hint = getString(
            if (session?.etat == com.backpackoder.pocketgeist.pocketgeist.Sessions.ETAT_QUESTION) R.string.pg_assistant_repondre
            else R.string.pg_assistant_indice)
    }

}
