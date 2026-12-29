package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.SystemClock
import android.text.TextUtils
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Etat
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Geste
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Lieu

/**
 * Plusieurs IA, une seule bulle (29/12/2026) : leur nombre sur le fantôme, et leur liste à côté quand on le touche. Avec une
 * seule IA, rien de tout cela n'apparaît. Une IA qui a besoin de moi ouvre la liste, sa ligne en premier.
 */
object BulleTravaux {
    @Volatile var vue: LinearLayout? = null; private set
    var params: WindowManager.LayoutParams? = null; private set
    private var nombre: TextView? = null
    private var affiches: List<Travaux.Travail> = emptyList()
    private var signales: Set<String> = emptySet()
    val ouverte get() = vue != null

    fun pastille(c: Context) = TextView(c).apply {
        val d = c.resources.displayMetrics.density
        gravity = Gravity.CENTER; textSize = 11f; setTextColor(0xFFFFFFFF.toInt()); setTypeface(typeface, android.graphics.Typeface.BOLD)
        includeFontPadding = false; elevation = 9 * d; visibility = View.GONE
        background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(0xFF6A48E8.toInt()); setStroke((2 * d).toInt(), 0xFFFFFFFF.toInt()) }
        nombre = this
    }

    private fun cleDemande(t: Travaux.Travail) = t.cle + t.etat

    /** Fil principal, à chaque changement. */
    fun maj(c: Context, l: List<Travaux.Travail>, visible: Boolean, rangee: Boolean) {
        val n = l.size
        nombre?.let { p ->
            if (n > 1 && visible) {
                p.text = n.toString(); p.contentDescription = c.resources.getQuantityString(R.plurals.pg_travaux_nombre, n, n)
                if (p.visibility != View.VISIBLE) { p.scaleX = 0f; p.scaleY = 0f; p.visibility = View.VISIBLE; p.animate().scaleX(1f).scaleY(1f).setDuration(180).start() }
            } else p.visibility = View.GONE
        }
        val attendent = l.filter { it.attend && !it.principal }.map { cleDemande(it) }.toSet()
        val nouvelle = (attendent - signales).isNotEmpty(); signales = attendent
        if (nouvelle) Sons.demande(c)
        if (n < 2 || !visible || rangee || Pilotage.verrouille()) { fermer(); return }
        if (ouverte) { if (l != affiches) dessiner(l) } else if (nouvelle) ouvrir(c, l)
    }

    fun ouvrir(appli: Context, l: List<Travaux.Travail>) {
        // cette sorte de fenêtre n'est permise qu'au service d'accessibilité, pas au contexte de l'appli
        val c: Context = com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance() ?: appli
        if (ouverte || Pilotage.placeBulle() == null) return
        Pilotage.fermerBoutons()
        val d = c.resources.displayMetrics.density
        val v = object : LinearLayout(c) {
            override fun dispatchTouchEvent(e: MotionEvent): Boolean {
                if (e.actionMasked == MotionEvent.ACTION_DOWN) Pilotage.toucheBulle = SystemClock.elapsedRealtime()
                return super.dispatchTouchEvent(e)
            }
        }.apply {
            orientation = LinearLayout.VERTICAL; setPadding((8 * d).toInt(), (6 * d).toInt(), (8 * d).toInt(), (6 * d).toInt())
            background = GradientDrawable().apply { cornerRadius = 20 * d; setColor(0xFF1B1729.toInt()); setStroke(d.toInt().coerceAtLeast(1), 0xCC7C5CFA.toInt()) }
            clipToOutline = true
        }
        val p = WindowManager.LayoutParams(minOf(c.resources.displayMetrics.widthPixels - (24 * d).toInt(), (340 * d).toInt()), WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH, PixelFormat.TRANSLUCENT)
            .apply { gravity = Gravity.TOP or Gravity.START; title = "Pocketgeist" }
        v.setOnTouchListener { _, e ->
            if (e.actionMasked == MotionEvent.ACTION_OUTSIDE && !Pilotage.gesteIARecent()) { // l'IA qui touche l'écran ne referme pas ma liste
                val b = Pilotage.placeBulle()
                if (b == null || !b.contains(e.rawX.toInt(), e.rawY.toInt())) v.post { fermer() } }
            false
        }
        vue = v; params = p
        Pilotage.voilerTexte(true)
        dessiner(l)
        try { (c.getSystemService(Context.WINDOW_SERVICE) as WindowManager).addView(v, p) } catch (e: Exception) { Journal.ignoree("BulleTravaux.ouvrir", e); vue = null; params = null; Pilotage.voilerTexte(false); return }
        v.alpha = 0f; v.scaleX = 0.92f; v.scaleY = 0.92f
        v.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(160).start()
    }

    fun fermer() {
        val v = vue ?: return; vue = null; params = null; affiches = emptyList()
        Pilotage.voilerTexte(false)
        v.animate().alpha(0f).scaleX(0.92f).scaleY(0.92f).setDuration(120).withEndAction { enlever(v) }.start()
    }
    fun detacher() { vue?.let { enlever(it) }; vue = null; params = null; affiches = emptyList(); nombre = null; signales = emptySet() }
    private fun enlever(v: View) { try { (v.context.getSystemService(Context.WINDOW_SERVICE) as WindowManager).removeViewImmediate(v) } catch (e: Exception) { Journal.ignoree("BulleTravaux.enlever", e) } }

    private fun dessiner(l: List<Travaux.Travail>) {
        val v = vue ?: return; val c = v.context; affiches = l
        v.removeAllViews()
        // celles qui m'attendent d'abord ; au plus 5 lignes, la bulle ne couvre jamais tout l'écran
        l.sortedBy { if (it.attend) 0 else 1 }.take(5).forEachIndexed { i, t -> if (i > 0) v.addView(trait(c)); v.addView(ligne(c, t)) }
        placer(c)
    }
    private fun placer(c: Context) {
        val v = vue ?: return; val p = params ?: return; val b = Pilotage.placeBulle() ?: return
        val d = c.resources.displayMetrics; val marge = (12 * d.density).toInt(); val bas = (c.getSystemService(Context.WINDOW_SERVICE) as WindowManager).maximumWindowMetrics.bounds.height()
        v.measure(View.MeasureSpec.makeMeasureSpec(p.width, View.MeasureSpec.EXACTLY), View.MeasureSpec.UNSPECIFIED)
        val h = v.measuredHeight
        p.x = (b.centerX() - p.width / 2).coerceIn(marge, (d.widthPixels - p.width - marge).coerceAtLeast(marge))
        p.y = if (b.bottom + marge / 2 + h < bas - 4 * marge) b.bottom + marge / 2 else (b.top - marge / 2 - h).coerceAtLeast(3 * marge)
        v.pivotX = (b.centerX() - p.x).toFloat(); v.pivotY = if (p.y > b.top) 0f else h.toFloat()
        if (v.isAttachedToWindow) try { (c.getSystemService(Context.WINDOW_SERVICE) as WindowManager).updateViewLayout(v, p) } catch (e: Exception) { Journal.ignoree("BulleTravaux.placer", e) }
    }
    private fun trait(c: Context) = View(c).apply { setBackgroundColor(0x22FFFFFF)
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 1) }

    private fun ligne(c: Context, t: Travaux.Travail): View {
        val d = c.resources.displayMetrics.density; fun dp(n: Int) = (n * d).toInt()
        val couleur = if (t.attend) 0xFFFFC440.toInt() else 0xFFB9A8FF.toInt()
        return LinearLayout(c).apply {
            gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(60); setPadding(dp(4), dp(6), 0, dp(6))
            addView(ImageView(c).apply {
                setImageResource(when (t.lieu) { Lieu.ECRAN, Lieu.TELEPHONE -> R.drawable.ic_t_tel; Lieu.FOND -> R.drawable.ic_t_globe; Lieu.CLOUD -> R.drawable.ic_pg_nuage; Lieu.PC -> R.drawable.ic_t_pc })
                imageTintList = ColorStateList.valueOf(couleur)
            }, LinearLayout.LayoutParams(dp(22), dp(22)))
            addView(LinearLayout(c).apply {
                orientation = LinearLayout.VERTICAL; setPadding(dp(10), 0, dp(6), 0)
                addView(TextView(c).apply { text = listOf(t.nomLieu, etat(c, t)).filter { it.isNotBlank() }.joinToString(" · "); textSize = 12f; maxLines = 1; ellipsize = TextUtils.TruncateAt.END
                    setTextColor(couleur); setTypeface(typeface, android.graphics.Typeface.BOLD) })
                if (t.texte.isNotBlank()) addView(TextView(c).apply { text = t.texte; textSize = 14f; maxLines = if (t.attend) 3 else 2; ellipsize = TextUtils.TruncateAt.END; setTextColor(0xFFFFFFFF.toInt()) })
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            if (t.principal) { // l'IA de la bulle : ses boutons habituels, autour du fantôme
                background = RippleDrawable(ColorStateList.valueOf(0x33FFFFFF), null, GradientDrawable().apply { cornerRadius = 14 * d; setColor(-1) })
                addView(ImageView(c).apply { setImageResource(R.drawable.ic_t_chevron); imageTintList = ColorStateList.valueOf(0xCCFFFFFF.toInt()) }, LinearLayout.LayoutParams(dp(20), dp(20)).apply { rightMargin = dp(8) })
                setOnClickListener { fermer(); Pilotage.ouvrirBoutons() }
            } else Travaux.gestes(t).forEach { g -> addView(bouton(c, t, g)) }
        }
    }
    private fun etat(c: Context, t: Travaux.Travail) = when (t.etat) {
        Etat.DEMANDE -> c.getString(R.string.pg_travail_demande); Etat.A_TOI -> c.getString(R.string.pg_travail_a_toi)
        Etat.QUESTION -> c.getString(R.string.pg_travail_question); Etat.PAUSE -> c.getString(R.string.pg_travail_pause); Etat.TRAVAILLE -> t.ia
    }

    private fun bouton(c: Context, t: Travaux.Travail, g: Geste) = ImageView(c).apply {
        val d = c.resources.displayMetrics.density; val m = (11 * d).toInt()
        val (image, texte, fond) = when (g) {
            Geste.VOIR -> Triple(R.drawable.ic_pg_voir, R.string.pg_travail_voir, 0xFF3A3154)
            Geste.ACCEPTER -> Triple(R.drawable.ic_pg_valider, R.string.pg_bulle_autoriser, 0xFF2E9E5B)
            Geste.REFUSER -> Triple(R.drawable.ic_pg_effacer, R.string.pg_bulle_refuser, 0xFFE5484D)
            Geste.PAUSE -> Triple(R.drawable.ic_pg_pause, R.string.pg_bulle_pause, 0xFF3A3154)
            Geste.REPRENDRE -> Triple(if (t.etat == Etat.A_TOI) R.drawable.ic_pg_valider else R.drawable.ic_pg_lecture, if (t.etat == Etat.A_TOI) R.string.pg_bulle_fini else R.string.pg_bulle_reprendre, 0xFF2E9E5B)
            Geste.REPONDRE -> Triple(R.drawable.ic_pg_question, R.string.pg_bulle_repondre, 0xFF6A48E8)
            Geste.ARRETER -> Triple(R.drawable.ic_pg_stop, R.string.pg_travail_arreter, 0xFFE5484D)
        }
        setImageResource(image); imageTintList = ColorStateList.valueOf(0xFFFFFFFF.toInt()); contentDescription = c.getString(texte) + " : " + t.nomLieu
        setPadding(m, m, m, m)
        background = RippleDrawable(ColorStateList.valueOf(0x55FFFFFF), GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(fond.toInt()) }, null)
        layoutParams = LinearLayout.LayoutParams((42 * d).toInt(), (42 * d).toInt()).apply { leftMargin = (6 * d).toInt() }
        setOnClickListener { Pilotage.gesteSur(c, t, g) }
    }

    /** « Voir » : la page où elle travaille, ou l'autre appareil. */
    fun voir(c: Context, t: Travaux.Travail) {
        fun ouvrir(i: Intent) = try { c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)) } catch (e: Exception) { Journal.ignoree("BulleTravaux.voir", e) }
        when (t.lieu) {
            Lieu.FOND -> ouvrir(Intent(c, com.backpackoder.pocketgeist.ui.NavigateurActivity::class.java).putExtra(com.backpackoder.pocketgeist.ui.NavigateurActivity.EXTRA_SEANCE, NavigateurFond.seanceOuverte()))
            Lieu.CLOUD -> { Distant.montrer(t.cle); ouvrir(Intent(c, com.backpackoder.pocketgeist.ui.VoirActivity::class.java).putExtra(com.backpackoder.pocketgeist.ui.VoirActivity.ADRESSE, Distant.voir(c))) }
            Lieu.TELEPHONE, Lieu.PC -> Thread({
                val url = try { Connecteur.compteOuvrir(c, t.cle.substringBefore('/')).optString("url") } catch (e: Exception) { Journal.ignoree("BulleTravaux.voir", e); "" }
                android.os.Handler(android.os.Looper.getMainLooper()).post {
                    if (url.isBlank()) android.widget.Toast.makeText(c, R.string.pg_compte_appareil_hors_ligne, android.widget.Toast.LENGTH_LONG).show()
                    else ouvrir(Intent(c, com.backpackoder.pocketgeist.ui.CloudCompteActivity::class.java).putExtra(com.backpackoder.pocketgeist.ui.CloudCompteActivity.EXTRA_ADRESSE, url))
                }
            }, "pg-voir-ailleurs").start()
            Lieu.ECRAN -> {}
        }
    }
}
