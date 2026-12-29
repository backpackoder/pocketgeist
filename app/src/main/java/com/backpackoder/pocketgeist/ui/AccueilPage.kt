package com.backpackoder.pocketgeist.ui

import android.annotation.SuppressLint
import android.content.Intent
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.speech.RecognizerIntent
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.AgentIA
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Coupures
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Etapes
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA
import com.backpackoder.pocketgeist.pocketgeist.Lieux
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.pocketgeist.Sessions
import com.backpackoder.pocketgeist.ui.settings.SettingsActivity

/**
 * L'Accueil (27/12/2026) : parler à son IA. En haut, l'état en un mot et les conversations ; au milieu, la conversation
 * (ou « Que veux-tu faire ? » et les dernières à reprendre) ; en bas, le champ, toujours au même endroit.
 * Tant qu'il manque une autorisation : seulement les étapes ; tant qu'aucune IA n'est connectée : comment la connecter.
 * Les demandes d'une même conversation gardent le contexte (Sessions) ; l'envoi laisse la place à l'appli que l'IA pilote.
 */
@SuppressLint("ViewConstructor")
class AccueilPage(private val a: AppCompatActivity, private val demanderNotifs: () -> Unit, private val dicter: (Intent) -> Unit) {
    private val e = Ecran(a)
    private fun dp(v: Int) = e.dp(v)
    private fun c(id: Int) = ContextCompat.getColor(a, id)
    private fun s(id: Int, vararg x: Any) = a.getString(id, *x)
    private val ia = ConnexionIA(a) { rafraichir() }

    val vue = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(c(R.color.pg_fond)); setPadding(dp(18), dp(14), dp(18), dp(12)) }
    private val pastille = View(a)
    private val etat = TextView(a)
    private val boutonsHaut = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL }
    private val milieu = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
    private val defile = ScrollView(a).apply { isFillViewport = true; addView(milieu); isVerticalScrollBarEnabled = false }
    private val champ = EditText(a)
    private val nomIA = TextView(a)
    private val envoi = ImageView(a)
    private val nomLieu = TextView(a)
    private val iconeLieu = ImageView(a)
    private val choixLieu: LinearLayout
    private val saisie: LinearLayout

    init {
        vue.addView(barreHaut())
        vue.addView(defile, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f).apply { topMargin = dp(10) })
        choixLieu = construireLieu()
        vue.addView(choixLieu, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(40)).apply { topMargin = dp(8) })
        saisie = construireSaisie()
        vue.addView(saisie, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) })
    }

    // ---- en haut : l'état, l'historique, une nouvelle conversation ----

    private fun barreHaut(): View {
        val l = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val puce = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), 0, dp(16), 0); isClickable = true; isFocusable = true
            background = e.avecEffet(GradientDrawable().apply { cornerRadius = dp(21).toFloat(); setColor(c(R.color.pg_carte)); setStroke(dp(1), c(R.color.pg_bord)) })
            setOnClickListener { feuilleEtat() }
        }
        puce.addView(pastille, LinearLayout.LayoutParams(dp(9), dp(9)).apply { rightMargin = dp(9) })
        puce.addView(etat.apply { textSize = 14.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte)); maxLines = 1 })
        l.addView(puce, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(42)))
        l.addView(View(a), LinearLayout.LayoutParams(0, 1, 1f))
        boutonsHaut.addView(e.boutonIcone(R.drawable.ic_t_histo, s(R.string.pg_session_historique)) { historique() }, LinearLayout.LayoutParams(dp(42), dp(42)))
        boutonsHaut.addView(e.boutonIcone(R.drawable.ic_t_plus, s(R.string.pg_session_nouvelle)) { Sessions.nouvelle(a); champ.setText(""); rafraichir() },
            LinearLayout.LayoutParams(dp(42), dp(42)).apply { leftMargin = dp(8) })
        l.addView(boutonsHaut)
        return l
    }

    private fun majEtat(pret: Boolean) {
        val (couleur, texte) = when {
            AgentIA.enCours -> R.color.pg_accent to R.string.pg_acc_travaille
            pret -> R.color.pg_ok to R.string.pg_acc_pret
            else -> R.color.pg_alerte to R.string.pg_etat_a_configurer
        }
        pastille.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(c(couleur)) }
        etat.text = s(texte)
    }

    /** L'état en détail : l'autorisation d'accessibilité, l'IA connectée, l'appli de son IA. */
    private fun feuilleEtat() {
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        val m = e.menu(boite)
        lateinit var f: Feuille.Ouverte
        fun oui(b: Boolean) = s(if (b) R.string.pg_active else R.string.pg_inactive)
        e.ligneMenu(m, R.drawable.ic_t_main, s(R.string.pg_accessibilite), oui(Etapes.accessibiliteActive(a))) { f.fermer(); a.startActivity(Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
        e.ligneMenu(m, R.drawable.ic_t_ia, s(R.string.pg_reg_ia), if (FournisseurIA.lire(a).configure) FournisseurIA.nomIA(a) else s(R.string.pg_reg_aucune)) { f.fermer(); SettingsActivity.ouvrir(a, SettingsActivity.IA) }
        e.ligneMenu(m, R.drawable.ic_t_lien, s(R.string.pg_reg_applis), Connecteur.ias(a).joinToString(", ").ifBlank { s(R.string.pg_reg_aucune) }) { f.fermer(); SettingsActivity.ouvrir(a, SettingsActivity.APPLIS) }
        f = Feuille.ouvrir(a, etat.text, null, vue = boite, annuler = s(R.string.pg_feuille_fermer))
    }

    // ---- en bas : le champ ----

    /** Où l'IA travaille : montré seulement quand il y a le choix ; le nom de l'endroit, ou « Automatique ». */
    private fun construireLieu() = LinearLayout(a).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), 0, dp(10), 0); isClickable = true; isFocusable = true
        background = e.avecEffet(GradientDrawable().apply { cornerRadius = dp(20).toFloat(); setColor(c(R.color.pg_carte)); setStroke(dp(1), c(R.color.pg_bord)) })
        setOnClickListener { choisirLieu() }
        addView(iconeLieu.apply { imageTintList = android.content.res.ColorStateList.valueOf(c(R.color.pg_accent)) }, LinearLayout.LayoutParams(dp(18), dp(18)).apply { rightMargin = dp(8) })
        addView(nomLieu.apply { textSize = 14f; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END; maxWidth = dp(230) })
        addView(e.icone(R.drawable.ic_t_bas, c(R.color.pg_texte_doux)), LinearLayout.LayoutParams(dp(16), dp(16)).apply { leftMargin = dp(6) })
    }

    private fun majLieu() {
        val id = Sessions.lieu(a); val x = Lieux.trouver(a, id)
        nomLieu.text = if (id == Lieux.AUTO) s(R.string.pg_lieu_auto) else Lieux.nom(a, id)
        iconeLieu.setImageResource(x?.icone ?: R.drawable.ic_t_ecran)
        choixLieu.contentDescription = s(R.string.pg_lieu_titre) + " : " + nomLieu.text
        choixLieu.visibility = if (saisie.visibility == View.VISIBLE && !AgentIA.enCours && (id != Lieux.AUTO || Lieux.liste(a).size > 1)) View.VISIBLE else View.GONE
    }

    /** Le choix vaut pour la conversation ; pendant une tâche, elle recommence à l'endroit choisi. */
    private fun choisirLieu() {
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var f: Feuille.Ouverte
        val actuel = if (AgentIA.enCours) AgentIA.lieu else Sessions.lieu(a)
        fun remplir() {
            boite.removeAllViews()
            val m = e.menu(boite)
            fun ligne(id: String, icone: Int, nom: String, sous: String?, actif: Boolean) {
                val t = e.ligneMenu(m, if (id == actuel) R.drawable.ic_t_valider else icone, nom, sous = sous, fleche = false, action = if (!actif) null else ({
                    f.fermer()
                    if (id != actuel) { val agit = AgentIA.enCours; AgentIA.changerLieu(a, id); rafraichir(); if (agit && id == Lieux.ICI) a.moveTaskToBack(true) }
                }))
                if (!actif) (m.getChildAt(m.childCount - 1)).alpha = 0.45f
                t.contentDescription = nom
            }
            if (!AgentIA.enCours) ligne(Lieux.AUTO, R.drawable.ic_t_ecran, s(R.string.pg_lieu_auto), s(R.string.pg_lieu_auto_detail), true)
            for (x in Lieux.liste(a)) ligne(x.id, x.icone, x.nom, if (x.enLigne) null else s(R.string.pg_compte_hors_ligne), x.enLigne)
        }
        remplir()
        f = Feuille.ouvrir(a, s(R.string.pg_lieu_titre), null, vue = Feuille.defilant(a, boite, 0.55), annuler = s(R.string.pg_feuille_fermer))
        relireLieux { remplir() }
    }

    /** Ce qui est allumé, relu en fond : la dernière liste connue reste affichée en attendant. */
    private fun relireLieux(change: () -> Unit) {
        Thread { if (runCatching { Lieux.relire(a.applicationContext) }.getOrDefault(false)) a.runOnUiThread { if (!a.isDestroyed) { change(); majLieu() } } }.start()
    }

    private fun construireSaisie(): LinearLayout {
        val boite = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(18), dp(6), dp(10), dp(10)); contentDescription = s(R.string.pg_assistant_titre)
            background = GradientDrawable().apply { cornerRadius = dp(26).toFloat(); setColor(c(R.color.pg_carte)); setStroke(dp(1) + 1, c(R.color.pg_bord)) }
        }
        champ.apply {
            id = android.R.id.input // avec un identifiant, Android garde ce qui est écrit quand l'écran tourne
            hint = s(R.string.pg_assistant_indice); textSize = 17f; minLines = 1; maxLines = 6; background = null; setPadding(0, dp(10), dp(8), dp(8))
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE or android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(c(R.color.pg_texte)); setHintTextColor(c(R.color.pg_texte_doux))
            addTextChangedListener(object : android.text.TextWatcher {
                override fun afterTextChanged(t: android.text.Editable?) = majEnvoi()
                override fun beforeTextChanged(t: CharSequence?, x: Int, y: Int, z: Int) {}
                override fun onTextChanged(t: CharSequence?, x: Int, y: Int, z: Int) {}
            })
        }
        boite.addView(champ, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        val bas = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val choix = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; isClickable = true; isFocusable = true; setPadding(0, 0, dp(8), 0)
            val fond = android.util.TypedValue(); a.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId); setOnClickListener { ia.modele() }
        }
        choix.addView(e.icone(R.drawable.ic_t_ia, c(R.color.pg_texte_doux)), LinearLayout.LayoutParams(dp(18), dp(18)).apply { rightMargin = dp(6) })
        choix.addView(nomIA.apply { textSize = 14f; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte_doux)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END; maxWidth = dp(170) })
        choix.addView(e.icone(R.drawable.ic_t_bas, c(R.color.pg_texte_doux)), LinearLayout.LayoutParams(dp(16), dp(16)).apply { leftMargin = dp(4) })
        bas.addView(choix, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(44)))
        bas.addView(View(a), LinearLayout.LayoutParams(0, 1, 1f))
        val dictee = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        if (dictee.resolveActivity(a.packageManager) != null) bas.addView(rond(ImageView(a), R.drawable.ic_t_micro, R.string.pg_acc_dicter, R.color.pg_carte2, R.color.pg_accent) { dicter(dictee) },
            LinearLayout.LayoutParams(dp(46), dp(46)).apply { rightMargin = dp(8) })
        bas.addView(rond(envoi, R.drawable.ic_t_envoyer, R.string.pg_assistant_envoyer, R.color.pg_accent, R.color.pg_sur_bouton) { if (AgentIA.enCours) Pilotage.arreterTout("arret") else envoyer() },
            LinearLayout.LayoutParams(dp(46), dp(46)))
        boite.addView(bas)
        return boite
    }

    private fun rond(v: ImageView, image: Int, description: Int, fond: Int, teinte: Int, action: () -> Unit) = v.apply {
        setImageResource(image); imageTintList = android.content.res.ColorStateList.valueOf(c(teinte)); contentDescription = s(description); setPadding(dp(11), dp(11), dp(11), dp(11))
        background = e.avecEffet(GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(c(fond)) }); isClickable = true; isFocusable = true; setOnClickListener { action() }
    }

    private fun majEnvoi() {
        val stop = AgentIA.enCours
        envoi.setImageResource(if (stop) R.drawable.ic_t_stop else R.drawable.ic_t_envoyer)
        envoi.contentDescription = s(if (stop) R.string.pg_agent_arreter else R.string.pg_assistant_envoyer)
        envoi.alpha = if (stop || !champ.text.isNullOrBlank()) 1f else 0.45f
    }

    /** Ce qui a été dicté s'ajoute au champ : on relit avant d'envoyer. */
    fun ajouterDictee(texte: String) {
        val avant = champ.text?.toString()?.trimEnd().orEmpty()
        champ.setText(if (avant.isEmpty()) texte else "$avant $texte"); champ.setSelection(champ.text.length)
    }

    private fun envoyer() {
        val texte = champ.text?.toString()?.trim().orEmpty()
        if (texte.isEmpty() || AgentIA.enCours) { champ.requestFocus(); return }
        AgentIA.lancer(a, texte) // la demande s'ajoute à la conversation ouverte : l'IA garde le contexte
        champ.setText(""); champ.clearFocus()
        a.getSystemService(android.view.inputmethod.InputMethodManager::class.java)?.hideSoftInputFromWindow(champ.windowToken, 0)
        // l'IA va se servir de ce téléphone (ou peut le choisir) : la place est laissée ; ailleurs, on suit la conversation
        if (Sessions.lieu(a).let { it == Lieux.AUTO || it == Lieux.ICI }) a.moveTaskToBack(true)
    }

    // ---- au milieu ----

    fun rafraichir() {
        val etapes = Etapes.manquantes(a, demanderNotifs)
        val accessible = Etapes.accessibiliteActive(a)
        val configure = FournisseurIA.lire(a).configure
        val reliees = Connecteur.ias(a)
        majEtat(accessible && (configure || reliees.isNotEmpty()))
        val parler = accessible && configure
        saisie.visibility = if (parler) View.VISIBLE else View.GONE
        boutonsHaut.visibility = if (parler || Sessions.liste(a).isNotEmpty()) View.VISIBLE else View.INVISIBLE
        val m = FournisseurIA.lire(a)
        nomIA.text = if (configure) FournisseurIA.nomIA(a) + (if (ia.aDesModeles()) "  ·  " + ia.nomModele(m.modele) else "") else ""
        majEnvoi(); majLieu()
        val session = Sessions.courante(a)
        champ.hint = s(if (session?.etat == Sessions.ETAT_QUESTION) R.string.pg_assistant_repondre else R.string.pg_assistant_indice)
        milieu.removeAllViews()
        when {
            !accessible -> montrerEtapes(etapes)
            !configure -> if (reliees.isEmpty()) montrerConnexion() else montrerReliees(reliees)
            session != null && session.messages.isNotEmpty() -> montrerConversation(session)
            else -> montrerAccueil(etapes)
        }
    }

    private fun titre(texte: String) = TextView(a).apply {
        text = texte; textSize = 27f; gravity = Gravity.CENTER; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte)); setLineSpacing(0f, 1.05f)
    }
    private fun vide(poids: Float) = milieu.addView(View(a), LinearLayout.LayoutParams(1, 0, poids))

    private fun montrerEtapes(etapes: List<Etapes.Etape>) {
        vide(1f)
        milieu.addView(titre(s(if (Coupures.enCours(a)) R.string.pg_coupure_titre else R.string.pg_guide_titre)), LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(18) })
        etapes.forEachIndexed { i, x -> lignesEtape(x, if (etapes.size > 1) "${i + 1}. " else "", i == 0) }
        vide(1f)
    }

    private fun lignesEtape(x: Etapes.Etape, numero: String, plein: Boolean) {
        val m = e.menu(milieu)
        val l = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(14), dp(16), dp(14)) }
        l.addView(TextView(a).apply { text = numero + x.texte; textSize = 15.5f; setTextColor(c(R.color.pg_texte)); setLineSpacing(0f, 1.1f) })
        e.bouton(l, x.bouton, plein = plein) { x.agir() }
        m.addView(l)
    }

    private fun montrerConnexion() {
        vide(1f)
        milieu.addView(titre(s(R.string.pg_cia_titre)), LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(20) })
        ia.lignes(e, milieu)
        vide(1.3f)
    }

    /** Son IA est déjà reliée dans son appli : on y écrit. Écrire ici aussi est un choix, pas une étape qui manque. */
    private fun montrerReliees(ias: List<String>) {
        vide(1f)
        milieu.addView(titre(if (ias.size == 1) s(R.string.pg_acc_reliee, ias[0]) else s(R.string.pg_acc_reliees, ias.joinToString(", "))))
        milieu.addView(TextView(a).apply { text = s(R.string.pg_acc_reliee_detail); textSize = 15.5f; gravity = Gravity.CENTER; setTextColor(c(R.color.pg_texte_doux)); setPadding(dp(12), dp(8), dp(12), dp(10)) })
        for ((i, x) in ias.withIndex()) if (x in ConnexionIA.APPLIS_IA) e.bouton(milieu, "💬  " + s(R.string.pg_acc_ouvrir, x), plein = i == 0) { ia.ouvrirAppli(x) }
        vide(1f)
        milieu.addView(TextView(a).apply { text = s(R.string.pg_acc_aussi_ici); textSize = 13.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte_doux)); setPadding(dp(4), dp(8), 0, dp(8)) })
        ia.lignes(e, milieu, ici = true)
    }

    private val jour = java.text.SimpleDateFormat("d MMM", a.resources.configuration.locales[0])
    private fun quand(t: Long) = if (android.text.format.DateUtils.isToday(t)) android.text.format.DateFormat.getTimeFormat(a).format(java.util.Date(t)) else jour.format(java.util.Date(t))

    /** Aucune conversation ouverte : la question, et les trois dernières à reprendre s'il y en a. */
    private fun montrerAccueil(etapes: List<Etapes.Etape>) {
        vide(1f)
        milieu.addView(titre(s(R.string.pg_acc_question)))
        vide(1f)
        etapes.firstOrNull()?.let { lignesEtape(it, "", false) } // batterie ou notifications : l'IA marche, mais mieux avec
        val liste = Sessions.liste(a).take(3)
        if (liste.isEmpty()) return
        milieu.addView(TextView(a).apply { text = s(R.string.pg_acc_reprendre); textSize = 13.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(c(R.color.pg_texte_doux)); setPadding(dp(4), dp(8), 0, dp(8)) })
        val m = e.menu(milieu)
        for (x in liste) e.ligneMenu(m, R.drawable.ic_t_bulle, x.titre, quand(x.messages.last().date)) { Sessions.ouvrir(a, x.id); rafraichir() }
    }

    /** Les « **mots** » d'une réponse de l'IA, en gras. */
    private fun enGras(texte: String): CharSequence {
        val b = android.text.SpannableStringBuilder(); var i = 0
        for (m in Regex("\\*\\*(.+?)\\*\\*").findAll(texte)) {
            b.append(texte, i, m.range.first)
            b.append(m.groupValues[1], android.text.style.StyleSpan(Typeface.BOLD), android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            i = m.range.last + 1
        }
        return b.append(texte, i, texte.length)
    }

    private fun montrerConversation(session: Sessions.Session) {
        vide(1f)
        val large = (a.resources.displayMetrics.widthPixels * 0.78).toInt()
        fun bulle(texte: String, moi: Boolean) = milieu.addView(TextView(a).apply {
            text = if (moi) texte else enGras(texte); textSize = 15.5f; setLineSpacing(0f, 1.12f); setTextIsSelectable(true); maxWidth = large; setPadding(dp(14), dp(10), dp(14), dp(10))
            setTextColor(c(if (moi) R.color.pg_sur_bouton else R.color.pg_texte))
            val r = dp(18).toFloat(); val coin = dp(5).toFloat()
            background = GradientDrawable().apply {
                setColor(c(if (moi) R.color.pg_accent else R.color.pg_carte)); if (!moi) setStroke(dp(1), c(R.color.pg_bord))
                cornerRadii = floatArrayOf(r, r, r, r, if (moi) coin else r, if (moi) coin else r, if (moi) r else coin, if (moi) r else coin)
            }
        }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { gravity = if (moi) Gravity.END else Gravity.START; topMargin = dp(8) })
        session.messages.takeLast(40).forEach { bulle(it.texte, it.role == Sessions.MOI) }
        if (AgentIA.enCours) milieu.addView(TextView(a).apply {
            text = synchronized(AgentIA.journal) { AgentIA.journal.lastOrNull() } ?: s(R.string.pg_acc_travaille); textSize = 14f; setTextColor(c(R.color.pg_texte_doux)); setPadding(dp(6), dp(12), 0, dp(4))
        })
        if (AgentIA.enCours && AgentIA.lieu != Lieux.AUTO && Lieux.liste(a).size > 1) ligneLieu()
        // « Annuler ce qui a été fait » : seulement sur le moment, pour la dernière action (pas pour une vieille conversation)
        val derniereIA = session.messages.lastOrNull { it.role == Sessions.IA }
        val surLeMoment = derniereIA != null && derniereIA.details.isNotBlank().or(FournisseurIA.lire(a).type == FournisseurIA.Type.SERVEUR) &&
            Sessions.liste(a).firstOrNull()?.id == session.id && System.currentTimeMillis() - derniereIA.date < 10 * 60_000L
        // (une tâche faite sur un site ou un PC ne se défait pas depuis ce téléphone)
        if (!AgentIA.enCours && surLeMoment && AgentIA.lieu.let { it == Lieux.AUTO || it == Lieux.ICI }) e.bouton(milieu, "↩  " + s(R.string.pg_annuler)) {
            Feuille.ouvrir(a, texte = s(R.string.pg_annuler_confirmer), actions = listOf(Feuille.Action("↩", s(R.string.pg_annuler), Feuille.Genre.DANGER) { AgentIA.annuler(a); a.moveTaskToBack(true) }))
        }
        defile.post { defile.fullScroll(View.FOCUS_DOWN) }
    }

    /** « Je le fais sur … », et de quoi changer d'endroit. */
    private fun ligneLieu() {
        val l = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(6), dp(4), 0, dp(4)) }
        l.addView(TextView(a).apply { text = s(R.string.pg_lieu_je_fais, Lieux.nom(a, AgentIA.lieu)); textSize = 14.5f; setTextColor(c(R.color.pg_texte)) }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val b = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL }
        e.bouton(b, "🔄  " + s(R.string.pg_lieu_changer)) { choisirLieu() }
        l.addView(b, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { leftMargin = dp(10) })
        milieu.addView(l)
    }

    /** Toutes les conversations : en rouvrir une, en effacer une, ou tout effacer. */
    private fun historique() {
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var f: Feuille.Ouverte
        val liste = Sessions.liste(a)
        if (liste.isNotEmpty()) e.menu(boite).let { m ->
            for (x in liste.take(100)) e.ligneMenu(m, R.drawable.ic_t_bulle, x.titre.ifBlank { "…" }, sous = quand(x.messages.last().date),
                fin = Triple(R.drawable.ic_t_corbeille, s(R.string.pg_session_effacer)) {
                    f.fermer()
                    Feuille.ouvrir(a, texte = s(R.string.pg_session_effacer_confirmer), actions = listOf(Feuille.Action("🗑", s(R.string.pg_session_effacer), Feuille.Genre.DANGER) { Sessions.supprimer(a, x.id); rafraichir(); historique() }))
                }) { f.fermer(); Sessions.ouvrir(a, x.id); rafraichir() }
        }
        val defile = Feuille.defilant(a, boite, 0.55)
        f = Feuille.ouvrir(a, s(R.string.pg_session_historique), if (liste.isEmpty()) s(R.string.pg_session_vide) else null, vue = defile, annuler = s(R.string.pg_feuille_fermer),
            actions = if (liste.size < 2) emptyList() else listOf(Feuille.Action("🗑", s(R.string.pg_session_tout_effacer), Feuille.Genre.SECONDAIRE) {
                Feuille.ouvrir(a, texte = s(R.string.pg_session_tout_effacer_confirmer), actions = listOf(Feuille.Action("🗑", s(R.string.pg_session_tout_effacer), Feuille.Genre.DANGER) { Sessions.toutSupprimer(a); rafraichir() }))
            }))
    }

    // ---- la vie de la page ----

    fun montrer() {
        AgentIA.surJournal = { a.runOnUiThread { rafraichir() } }
        Sessions.surChangement = { a.runOnUiThread { rafraichir() } }
        // une conversation laissée depuis plus d'une heure se retrouve dans « Reprendre » ; l'Accueil repart de la question
        val s = Sessions.courante(a)
        if (s != null && !AgentIA.enCours && s.etat != Sessions.ETAT_QUESTION && System.currentTimeMillis() - (s.messages.lastOrNull()?.date ?: 0) > 3_600_000L) Sessions.nouvelle(a)
        rafraichir()
        relireLieux { }
        // les applis d'IA reliées ont pu changer (reliée ou retirée là-bas) : relues en fond
        if (Connecteur.actif(a)) Thread { val avant = Connecteur.ias(a); val l = runCatching { Connecteur.relireIas(a) }.getOrNull(); if (l != null && l != avant) a.runOnUiThread { if (!a.isDestroyed) rafraichir() } }.start()
    }

    /** Le champ perd le curseur : au retour, le clavier ne se rouvre pas tout seul. */
    fun cacher() { AgentIA.surJournal = null; Sessions.surChangement = null; champ.clearFocus() }

    /** L'onglet touché de nouveau : une nouvelle conversation. */
    fun enHaut() { if (!AgentIA.enCours && Sessions.courante(a) != null) { Sessions.nouvelle(a); rafraichir() } }

    fun retour(): Boolean { if (!AgentIA.enCours && Sessions.courante(a) != null) { Sessions.nouvelle(a); rafraichir(); return true }; return false }
}
