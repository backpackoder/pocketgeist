package com.backpackoder.pocketgeist.ui.settings

import android.os.Bundle
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran

/**
 * Les composants libres de Pocketgeist et leurs licences (27/11/2026) : chaque licence demande de garder sa notice,
 * comme dans toutes les applis. Une ligne par composant ; un appui déplie le texte complet de sa licence.
 */
class LicencesActivity : AppCompatActivity() {

    private class Composant(val nom: String, val licence: String, val fichier: String)

    private val composants = listOf(
        Composant("Mobilerun Portal", "MIT", "mobilerun-portal-MIT.txt"),
        Composant("Java-WebSocket", "MIT", "java-websocket-MIT.txt"),
        Composant("Anthropic Java SDK", "Apache 2.0", "apache-2.0.txt"),
        Composant("AndroidX (Core, AppCompat, RecyclerView, SwipeRefreshLayout)", "Apache 2.0", "apache-2.0.txt"),
        Composant("Material Components for Android", "Apache 2.0", "apache-2.0.txt"),
        Composant("Kotlin", "Apache 2.0", "apache-2.0.txt"),
        Composant("OkHttp, Jackson", "Apache 2.0", "apache-2.0.txt"),
        Composant("Geist", "SIL Open Font License", "geist-OFL.txt"),
        Composant("IBM Plex Mono", "SIL Open Font License", "ibm-plex-mono-OFL.txt"),
        Composant("Abhaya Libre", "SIL Open Font License", "abhaya-libre-OFL.txt"),
        Composant("Anonymous Pro", "SIL Open Font License", "anonymous-pro-OFL.txt"),
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val e = Ecran(this)
        val c = { id: Int -> ContextCompat.getColor(this, id) }
        e.entete(getString(R.string.pg_licences_titre), getString(R.string.pg_licences_detail))
        val carte = e.carte(null)
        composants.forEach { x ->
            val texte = TextView(this).apply {
                textSize = 12f; setTextColor(c(R.color.pg_texte_doux)); visibility = View.GONE; setTextIsSelectable(true)
                setPadding(0, e.dp(6), 0, e.dp(10))
            }
            val tete = TextView(this).apply {
                text = "📄  ${x.nom}\n      ${x.licence}  ▸"; textSize = 15f; setTextColor(c(R.color.pg_texte))
                setPadding(0, e.dp(10), 0, e.dp(10))
                setOnClickListener {
                    val ouvrir = texte.visibility != View.VISIBLE
                    if (ouvrir && texte.text.isEmpty()) texte.text = runCatching { assets.open("licenses/${x.fichier}").bufferedReader().readText() }.getOrDefault("")
                    texte.visibility = if (ouvrir) View.VISIBLE else View.GONE
                    text = "📄  ${x.nom}\n      ${x.licence}  " + if (ouvrir) "▾" else "▸"
                }
            }
            carte.addView(tete); carte.addView(texte, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        }
        setContentView(e.racine)
    }
}
