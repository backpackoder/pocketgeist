package com.backpackoder.pocketgeist.ui

import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Pilotage

/**
 * Pocketgeist : la question de l'IA pendant une séance (16/11/2026). Au lieu de couper la séance pour demander dans sa
 * conversation, l'IA pose sa question : la bulle le dit, un appui ouvre cette page. On y voit ce que l'IA a fait, les
 * questions et réponses d'avant, sa question, ses réponses toutes prêtes ; on écrit (ou dicte avec le micro du clavier)
 * puis « Répondre et reprendre » : la réponse repart à l'IA, la page se ferme et la séance continue.
 * Écran de Pocketgeist : l'IA ne peut ni le lire ni y agir (et la séance est en pause tant que la question attend).
 */
class QuestionActivity : AppCompatActivity() {
    private lateinit var e: Ecran
    private lateinit var champ: EditText
    private val principal = Handler(Looper.getMainLooper())
    private var numero = 0
    private val surveiller = object : Runnable {
        override fun run() {
            val attend = Pilotage.questionEtat == "attente"
            if (!Pilotage.occupe() && !attend) {
                Toast.texte(this@QuestionActivity, getString(R.string.pg_echanges_aucune)); finish(); return
            }
            // une nouvelle question, ou la question répondue ailleurs : la page se met à jour (sans perdre ce que j'écris)
            // … ou une réponse de l'IA à ce que je lui ai écrit
            if (attend != attenteVue || (attend && Pilotage.questionNum != numero) || Pilotage.echanges.size != echangesVus) {
                val brouillon = champ.text?.toString().orEmpty()
                construire(); champ.setText(brouillon); champ.setSelection(brouillon.length)
            }
            principal.postDelayed(this, 1_000)
        }
    }
    private var attenteVue = false
    private var echangesVus = 0

    private object Toast {
        fun texte(c: android.content.Context, t: String) = android.widget.Toast.makeText(c, t, android.widget.Toast.LENGTH_LONG).show()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        construire()
        // tourner le téléphone ou changer de thème refait la page : ce qui est déjà écrit reste
        savedInstanceState?.getString("brouillon")?.let { champ.setText(it); champ.setSelection(it.length) }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("brouillon", champ.text?.toString().orEmpty())
    }

    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        val brouillon = champ.text?.toString().orEmpty()
        construire(); champ.setText(brouillon); champ.setSelection(brouillon.length) // une nouvelle question pendant que la page est ouverte
    }

    private fun construire() {
        e = Ecran(this)
        val c = { id: Int -> ContextCompat.getColor(this, id) }
        val qui = Pilotage.nomIA ?: getString(R.string.pg_ia_defini).replaceFirstChar { it.uppercase() } // en début de phrase
        val quiDans = Pilotage.complementIA(this) // au milieu d'une phrase : « l'IA », pas « L'IA »
        numero = Pilotage.questionNum
        val attend = Pilotage.questionEtat == "attente"
        attenteVue = attend
        echangesVus = Pilotage.echanges.size
        val enSeance = Pilotage.occupe()
        // les échanges avec l'IA (26/11/2026) : ce qui m'attend en haut, un seul champ pour répondre ou lui écrire
        val etat = when {
            attend -> getString(R.string.pg_echanges_attend, qui)
            !enSeance -> getString(R.string.pg_echanges_aucune)
            Pilotage.enPause() -> getString(R.string.pg_echanges_pause, qui)
            else -> getString(R.string.pg_echanges_travaille, qui)
        }
        e.entete(getString(R.string.pg_echanges_titre, quiDans), etat)

        if (attend) {
            val carte = e.carte(null)
            carte.addView(TextView(this).apply {
                text = "❓ " + getString(R.string.pg_echanges_sa_question); textSize = 12.5f
                setTypeface(typeface, android.graphics.Typeface.BOLD); setTextColor(c(R.color.pg_accent))
            })
            carte.addView(TextView(this).apply {
                text = Pilotage.questionTexte; textSize = 19f; setLineSpacing(0f, 1.18f); setTextIsSelectable(true)
                setTextColor(c(R.color.pg_texte)); setPadding(0, e.dp(4), 0, e.dp(8))
            })
            // les réponses toutes prêtes, numérotées : un appui l'envoie tout de suite (avec ce qui est déjà écrit)
            val numeros = listOf("①", "②", "③", "④", "⑤", "⑥")
            Pilotage.questionChoix.forEachIndexed { i, choix ->
                e.bouton(carte, "${numeros.getOrElse(i) { "•" }}  $choix") { val plus = champ.text?.toString()?.trim().orEmpty(); envoyer(if (plus.isEmpty()) choix else "$choix — $plus") }
                    .apply { gravity = Gravity.START or Gravity.CENTER_VERTICAL; textAlignment = View.TEXT_ALIGNMENT_VIEW_START }
            }
        }
        // la dernière réponse de l'IA à ce que je lui ai écrit : en haut, bien visible (18/12/2026)
        val dernier = Pilotage.echanges.lastOrNull()
        if (!attend && dernier != null && dernier.question.isNotBlank() && dernier.reponse.isBlank()) {
            val carte = e.carte(null)
            carte.addView(TextView(this).apply {
                text = "💬 " + getString(R.string.pg_echanges_sa_reponse, quiDans); textSize = 12.5f
                setTypeface(typeface, android.graphics.Typeface.BOLD); setTextColor(c(R.color.pg_accent))
            })
            carte.addView(TextView(this).apply {
                text = dernier.question; textSize = 17f; setLineSpacing(0f, 1.18f); setTextIsSelectable(true)
                setTextColor(c(R.color.pg_texte)); setPadding(0, e.dp(4), 0, e.dp(4))
            })
        }
        champ = EditText(this).apply {
            hint = if (attend) getString(R.string.pg_echanges_reponse) else getString(R.string.pg_echanges_indice, quiDans)
            textSize = 16f; minLines = 3; maxLines = 8; gravity = Gravity.TOP or Gravity.START
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(c(R.color.pg_texte)); setHintTextColor(c(R.color.pg_texte_doux))
            setPadding(e.dp(14), e.dp(12), e.dp(14), e.dp(12))
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = e.dp(16).toFloat(); setColor(c(R.color.pg_fond)); setStroke(e.dp(1), c(R.color.pg_bord))
            }
        }
        if (enSeance) {
            val carte = e.carte(null)
            carte.addView(champ, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            e.bouton(carte, "➤  " + getString(R.string.pg_echanges_envoyer), plein = true) { envoyer() }
            if (!attend && Pilotage.pausePourEcrire && Pilotage.enPause())
                e.bouton(carte, "▶  " + getString(R.string.pg_echanges_reprendre)) { Pilotage.pausePourEcrire = false; Pilotage.reprendre(); finish() }
            carte.addView(TextView(this).apply {
                text = getString(R.string.pg_question_secret); textSize = 12.5f; setTextColor(c(R.color.pg_texte_doux)); setPadding(e.dp(4), e.dp(6), 0, 0)
            })
        }
        // dessous, repliés : les échanges d'avant (en bulles, le plus récent d'abord) et ce que l'IA a fait
        if (Pilotage.echanges.isNotEmpty()) repli("🕘 " + getString(R.string.pg_echanges_avant) + " (${Pilotage.echanges.size})") { boite ->
            Pilotage.echanges.reversed().forEach { x ->
                if (x.question.isNotBlank()) boite.addView(bulle(x.question, deMoi = false, reponseIA = x.reponse.isBlank()))
                if (x.reponse.isNotBlank()) boite.addView(bulle(x.reponse, deMoi = true))
            }
        }
        val etapes = Pilotage.etapesSeance()
        if (etapes.isNotEmpty()) repli("📋 " + getString(R.string.pg_question_etapes, quiDans)) { boite ->
            etapes.takeLast(15).reversed().forEach { t ->
                boite.addView(TextView(this).apply { text = "· $t"; textSize = 13.5f; setTextColor(c(R.color.pg_texte_doux)); setPadding(0, e.dp(3), 0, e.dp(3)) })
            }
        }
        setContentView(e.racine)
        if (enSeance) champ.requestFocus()
        principal.removeCallbacks(surveiller); principal.postDelayed(surveiller, 1_000)
    }

    /** Une bulle de conversation : l'IA à gauche, moi à droite. */
    private fun bulle(texte: String, deMoi: Boolean, reponseIA: Boolean = false) = TextView(this).apply {
        val c = { id: Int -> ContextCompat.getColor(this@QuestionActivity, id) }
        // de l'IA : ❓ pour une question, 💬 pour une réponse à ce que je lui ai écrit
        text = if (deMoi) texte else (if (reponseIA) "💬 " else "❓ ") + texte; textSize = 14.5f; setLineSpacing(0f, 1.12f)
        setTextColor(if (deMoi) c(R.color.pg_sur_bouton) else c(R.color.pg_texte))
        setPadding(e.dp(12), e.dp(9), e.dp(12), e.dp(9))
        background = android.graphics.drawable.GradientDrawable().apply {
            cornerRadius = e.dp(14).toFloat()
            if (deMoi) setColor(c(R.color.pg_accent)) else { setColor(c(R.color.pg_fond)); setStroke(e.dp(1), c(R.color.pg_bord)) }
        }
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            gravity = if (deMoi) Gravity.END else Gravity.START; topMargin = e.dp(6)
        }
    }

    /** Une carte repliée : son titre est un bouton qui l'ouvre ou la ferme. */
    private fun repli(titre: String, remplir: (LinearLayout) -> Unit) {
        val carte = e.carte(null)
        val boite = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val tete = TextView(this).apply {
            text = "$titre  ▸"; textSize = 15f; setTypeface(typeface, android.graphics.Typeface.BOLD)
            setTextColor(ContextCompat.getColor(this@QuestionActivity, R.color.pg_texte)); setPadding(0, e.dp(4), 0, e.dp(4))
            setOnClickListener {
                val ouvrir = boite.visibility != View.VISIBLE
                boite.visibility = if (ouvrir) View.VISIBLE else View.GONE
                text = "$titre  " + if (ouvrir) "▾" else "▸"
            }
        }
        carte.addView(tete); carte.addView(boite); remplir(boite)
    }

    private fun envoyer(choisi: String? = null) {
        val texte = choisi ?: champ.text?.toString()?.trim().orEmpty()
        if (texte.isEmpty()) { champ.error = getString(R.string.pg_echanges_vide); return }
        principal.removeCallbacks(surveiller)
        if (Pilotage.questionEtat == "attente") Pilotage.repondreQuestion(this, texte) else Pilotage.ecrireALIA(this, texte)
        champ.clearFocus()
        (getSystemService(INPUT_METHOD_SERVICE) as? android.view.inputmethod.InputMethodManager)?.hideSoftInputFromWindow(champ.windowToken, 0)
        // la page s'en va et l'écran revient à l'appli où travaille l'IA (sa propre tâche : jamais Pocketgeist derrière,
        // 23/12/2026) ; la bulle revient, la séance reprend
        finishAndRemoveTask()
    }

    // écran de Pocketgeist : protégé comme ses réglages
    override fun onResume() { super.onResume(); Pilotage.reglagesPocketgeistOuverts = true; Pilotage.rangerPourQuestion() }
    override fun onPause() { Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
    // en quittant la page (réponse envoyée, ou sortie sans répondre : la question attend encore), la bulle revient
    override fun onStop() { Pilotage.ramenerApresQuestion(); super.onStop() }
    override fun onDestroy() { principal.removeCallbacks(surveiller); super.onDestroy() }
}
