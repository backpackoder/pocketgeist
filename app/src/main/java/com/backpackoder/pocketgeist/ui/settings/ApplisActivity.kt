package com.backpackoder.pocketgeist.ui.settings

import android.content.Intent
import android.os.Bundle
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Pilotage

/** Pocketgeist : les applis permises à l'IA (toutes sauf celles cochées, ou seulement celles cochées). */
class ApplisActivity : AppCompatActivity() {

    // écran de Pocketgeist : protégé comme ses réglages (l'IA ne le modifie pas sans « Laisser l'IA modifier les réglages » ; audit)
    override fun onResume() { super.onResume(); com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = true }
    override fun onPause() { com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
    private lateinit var liste: LinearLayout
    private val coches = HashSet<String>()
    private var applis: List<Pair<String, String>> = emptyList()
    private val calmes = HashSet<String>() // « ne pas déranger » : indépendant d'interdite, une appli peut être l'un, l'autre ou les deux

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val e = Ecran(this)
        e.entete(getString(R.string.pg_applis_titre)) { finish() }
        coches.addAll(Pilotage.listeApplis(this)); calmes.addAll(Pilotage.listeCalmes(this))
        val carte = e.carte(null, getString(R.string.pg_applis_detail) + "\n\n" + getString(R.string.pg_calmes_detail))
        val recherche = EditText(this).apply {
            hint = getString(R.string.pg_applis_chercher); textSize = 15f; isSingleLine = true
            setTextColor(ContextCompat.getColor(this@ApplisActivity, R.color.pg_texte))
            setHintTextColor(ContextCompat.getColor(this@ApplisActivity, R.color.pg_texte_doux))
        }
        val groupe = android.widget.RadioGroup(this).apply { orientation = android.widget.RadioGroup.VERTICAL }
        listOf("sauf" to R.string.pg_applis_sauf, "seulement" to R.string.pg_applis_seulement).forEachIndexed { i, (cle, t) ->
            groupe.addView(android.widget.RadioButton(this).apply {
                id = 7400 + i; text = getString(t); textSize = 15f; setTextColor(ContextCompat.getColor(this@ApplisActivity, R.color.pg_texte))
                isChecked = Pilotage.modeApplis(this@ApplisActivity) == cle
            })
        }
        groupe.setOnCheckedChangeListener { _, id -> Pilotage.setModeApplis(this, if (id == 7401) "seulement" else "sauf"); afficher(recherche.text.toString()) }
        carte.addView(groupe)
        carte.addView(recherche)
        liste = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        carte.addView(liste)
        recherche.addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(x: android.text.Editable?) { afficher(x?.toString().orEmpty()) }
            override fun beforeTextChanged(x: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(x: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        setContentView(e.racine)
        Thread {
            val pm = packageManager
            val l = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                .map { it.activityInfo.packageName to it.loadLabel(pm).toString() }
                .filter { it.first != packageName }.distinctBy { it.first }.sortedBy { it.second.lowercase() }
            runOnUiThread { applis = l; afficher(recherche.text.toString()) }
        }.start()
    }

    private fun afficher(filtre: String) {
        liste.removeAllViews()
        val couleur = ContextCompat.getColor(this, R.color.pg_texte)
        val seulement = Pilotage.modeApplis(this) == "seulement"
        // les applis cochées d'abord, puis les autres
        applis.filter { filtre.isBlank() || it.second.contains(filtre, true) }.sortedBy { if (it.first in coches || it.first in calmes) 0 else 1 }
            .forEach { (paquet, nom) ->
                liste.addView(android.widget.TextView(this).apply { text = nom; textSize = 15f; setTextColor(couleur); setPadding(0, (10 * resources.displayMetrics.density).toInt(), 0, 0) })
                val ligne = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
                ligne.addView(CheckBox(this).apply {
                    text = getString(R.string.pg_appli_calme); textSize = 13f; isChecked = paquet in calmes; setTextColor(couleur)
                    setOnCheckedChangeListener { _, c -> if (c) calmes.add(paquet) else calmes.remove(paquet); Pilotage.setListeCalmes(this@ApplisActivity, calmes) }
                }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
                ligne.addView(CheckBox(this).apply {
                    text = getString(if (seulement) R.string.pg_appli_permise else R.string.pg_appli_interdite); textSize = 13f; isChecked = paquet in coches; setTextColor(couleur)
                    setOnCheckedChangeListener { _, c -> if (c) coches.add(paquet) else coches.remove(paquet); Pilotage.setListeApplis(this@ApplisActivity, coches) }
                }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
                liste.addView(ligne)
            }
    }
}
