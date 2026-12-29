package com.backpackoder.pocketgeist.ui

import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Distant
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Pilotage

/** La question d'une IA du cloud pendant qu'une autre tient la bulle de ce téléphone (29/12/2026). */
class QuestionCloudActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val cle = intent.getStringExtra("cle").orEmpty()
        val (question, choix) = Distant.question(cle) ?: run { finish(); return }
        val e = Ecran(this); fun c(id: Int) = ContextCompat.getColor(this, id)
        e.entete(intent.getStringExtra("nom").orEmpty(), getString(R.string.pg_travail_question))
        val carte = e.carte(null)
        carte.addView(TextView(this).apply { text = question; textSize = 19f; setLineSpacing(0f, 1.18f); setTextIsSelectable(true); setTextColor(c(R.color.pg_texte)); setPadding(0, e.dp(4), 0, e.dp(8)) })
        val champ = EditText(this).apply {
            id = android.R.id.edit // avec un identifiant, Android garde ce qui est écrit quand l'écran tourne
            hint = getString(R.string.pg_echanges_reponse); textSize = 16f; minLines = 3; maxLines = 8; gravity = Gravity.TOP or Gravity.START
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(c(R.color.pg_texte)); setHintTextColor(c(R.color.pg_texte_doux)); setPadding(e.dp(14), e.dp(12), e.dp(14), e.dp(12))
            background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = e.dp(16).toFloat(); setColor(c(R.color.pg_fond)); setStroke(e.dp(1), c(R.color.pg_bord)) }
        }
        fun envoyer(t: String) { if (t.isBlank()) { champ.error = getString(R.string.pg_echanges_vide); return }; Distant.repondreA(applicationContext, cle, "reponse_question", t); finishAndRemoveTask() }
        choix.forEachIndexed { i, x -> e.bouton(carte, "${i + 1}.  $x") { envoyer(x) }.apply { gravity = Gravity.START or Gravity.CENTER_VERTICAL; textAlignment = View.TEXT_ALIGNMENT_VIEW_START } }
        carte.addView(champ, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = e.dp(12) })
        e.bouton(carte, "➤  " + getString(R.string.pg_echanges_envoyer), plein = true) { envoyer(champ.text.toString().trim()) }
        carte.addView(TextView(this).apply { text = getString(R.string.pg_question_secret); textSize = 12.5f; setTextColor(c(R.color.pg_texte_doux)); setPadding(e.dp(4), e.dp(6), 0, 0) })
        setContentView(e.racine)
    }
    // écran de Pocketgeist : protégé comme ses réglages
    override fun onResume() { super.onResume(); Pilotage.reglagesPocketgeistOuverts = true }
    override fun onPause() { Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
}
