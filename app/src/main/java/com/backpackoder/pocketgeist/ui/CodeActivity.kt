package com.backpackoder.pocketgeist.ui

import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur

/**
 * Pocketgeist : le code de connexion du connecteur (appli Claude), en grand, avec « Copier le code » et le temps qui
 * reste (2 minutes). S'ouvre depuis Réglages → Connecteur, ou directement depuis la page de connexion du connecteur
 * (lien pocketgeist://code) : pas besoin de savoir où le chercher. Le connecteur est activé s'il ne l'était pas.
 */
class CodeActivity : AppCompatActivity() {

    // écran de Pocketgeist : protégé comme ses réglages (l'IA ne le modifie pas sans « Laisser l'IA modifier les réglages » ; audit)
    override fun onResume() { super.onResume(); com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = true }
    override fun onPause() { com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
    private val principal = Handler(Looper.getMainLooper())
    private var finA = 0L
    private var code = ""
    private lateinit var grand: TextView
    private lateinit var reste: TextView
    private lateinit var copier: Button

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun couleur(id: Int) = ContextCompat.getColor(this, id)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val fond = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
            setBackgroundColor(couleur(R.color.pg_fond)); setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        val carte = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(24), dp(28), dp(24), dp(24))
            background = GradientDrawable().apply {
                cornerRadius = dp(24).toFloat(); setColor(couleur(R.color.pg_carte)); setStroke(dp(1), couleur(R.color.pg_bord))
            }
        }
        fond.addView(carte, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        carte.addView(TextView(this).apply {
            text = getString(R.string.pg_conn_accueil_titre); textSize = 22f; setTypeface(typeface, Typeface.BOLD)
            setTextColor(couleur(R.color.pg_texte)); gravity = Gravity.CENTER
        })
        carte.addView(TextView(this).apply {
            text = getString(R.string.pg_conn_accueil_detail); textSize = 14.5f; setTextColor(couleur(R.color.pg_texte_doux))
            gravity = Gravity.CENTER; setPadding(0, dp(8), 0, dp(22)); setLineSpacing(0f, 1.15f)
        })
        grand = TextView(this).apply {
            text = "··· ···"; textSize = 46f; typeface = Typeface.create("monospace", Typeface.BOLD); letterSpacing = 0.08f
            setTextColor(couleur(R.color.pg_accent)); gravity = Gravity.CENTER; setTextIsSelectable(true)
            setPadding(dp(16), dp(14), dp(16), dp(14))
            background = GradientDrawable().apply {
                cornerRadius = dp(18).toFloat(); setColor(couleur(R.color.pg_fond)); setStroke(dp(1), couleur(R.color.pg_accent_fonce))
            }
        }
        carte.addView(grand, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        reste = TextView(this).apply {
            textSize = 13.5f; setTextColor(couleur(R.color.pg_texte_doux)); gravity = Gravity.CENTER; setPadding(0, dp(10), 0, dp(18))
        }
        carte.addView(reste)
        copier = bouton(getString(R.string.pg_code_copier), plein = true) { copierCode() }
        carte.addView(copier, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(54)))
        carte.addView(bouton(getString(R.string.pg_code_fermer), plein = false) { finish() },
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(50)).apply { topMargin = dp(10) })
        setContentView(fond)
        demander()
    }

    private fun bouton(texte: String, plein: Boolean, action: () -> Unit) = Button(this).apply {
        text = texte; isAllCaps = false; textSize = 16f; letterSpacing = 0f
        setTextColor(if (plein) couleur(R.color.pg_sur_bouton) else couleur(R.color.pg_accent))
        background = GradientDrawable().apply {
            cornerRadius = dp(16).toFloat()
            if (plein) setColor(couleur(R.color.pg_accent)) else { setColor(0); setStroke(dp(1), couleur(R.color.pg_accent_fonce)) }
        }
        stateListAnimator = null
        setOnClickListener { action() }
    }

    /** Un nouveau code (le connecteur est activé s'il ne l'était pas). */
    private fun demander() {
        // ouvert par un lien, connecteur éteint : on demande avant de l'allumer (un lien ne doit pas le faire tout seul)
        if (!Connecteur.actif(this)) {
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, texte = getString(R.string.pg_conn_activer_question),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🔗", getString(R.string.pg_avert_activer)) { Connecteur.regler(this, true, Connecteur.adresse(this)); demander() }),
                surAbandon = { finish() })
            return
        }
        code = ""; copier.isEnabled = false; copier.alpha = 0.5f
        reste.text = getString(R.string.pg_code_attente)
        Thread {
            val r = try {
                Result.success(Connecteur.demanderCode(this))
            } catch (e: Exception) { Result.failure(e) }
            runOnUiThread {
                r.onSuccess { c ->
                    code = c; finA = System.currentTimeMillis() + 120_000
                    grand.text = c.substring(0, 3) + " " + c.substring(3)
                    copier.isEnabled = true; copier.alpha = 1f
                    compter()
                }.onFailure { e -> reste.text = getString(R.string.pg_conn_erreur, e.message ?: "?") }
            }
        }.start()
    }

    private val tic = object : Runnable {
        override fun run() { compter() }
    }

    private fun compter() {
        principal.removeCallbacks(tic)
        val s = ((finA - System.currentTimeMillis()) / 1000).toInt()
        if (s <= 0) {
            reste.text = getString(R.string.pg_code_expire)
            grand.alpha = 0.35f
            copier.text = getString(R.string.pg_code_nouveau)
            copier.setOnClickListener { grand.alpha = 1f; copier.text = getString(R.string.pg_code_copier); copier.setOnClickListener { copierCode() }; demander() }
            return
        }
        reste.text = getString(R.string.pg_code_reste, s / 60, s % 60)
        principal.postDelayed(tic, 1000)
    }

    private fun copierCode() {
        if (code.isEmpty()) return
        val pp = getSystemService(CLIPBOARD_SERVICE) as android.content.ClipboardManager
        val clip = android.content.ClipData.newPlainText("Pocketgeist", code)
        clip.description.extras = android.os.PersistableBundle().apply { // code d'appairage : pas d'aperçu à l'écran
            if (android.os.Build.VERSION.SDK_INT >= 33) putBoolean(android.content.ClipDescription.EXTRA_IS_SENSITIVE, true)
            putBoolean("android.content.extra.IS_SENSITIVE", true)
        }
        pp.setPrimaryClip(clip)
        Toast.makeText(this, R.string.pg_code_copie, Toast.LENGTH_LONG).show()
        copier.text = getString(R.string.pg_code_copie_court)
        principal.postDelayed({ if (!isFinishing && code.isNotEmpty()) copier.text = getString(R.string.pg_code_copier) }, 2500)
    }

    override fun onDestroy() {
        principal.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
}
