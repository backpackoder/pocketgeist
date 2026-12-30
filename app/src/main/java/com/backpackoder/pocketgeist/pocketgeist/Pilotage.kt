package com.backpackoder.pocketgeist.pocketgeist

import android.accessibilityservice.AccessibilityService
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.Shader
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent

/**
 * Pocketgeist : savoir quand le téléphone est piloté, et laisser la main à l'utilisateur.
 * - Halo : un liseré lumineux autour de l'écran tant que le téléphone est piloté (s'éteint 4 s après la dernière demande).
 * - Reprise en main : si l'utilisateur touche l'écran pendant le pilotage (clic, défilement, saisie qui ne vient pas
 *   de l'IA), le pilotage est mis en pause : les actions de l'IA sont refusées (« l'utilisateur a la main »)
 *   jusqu'à 15 s sans geste de sa part. Réglable (Réglages → Pendant le pilotage).
 * - Arrêt : bouton « Arrêter » de la notification ou de l'appli, ou bulle flottante (déplaçable comme une bulle de
 *   discussion) affichée pendant le pilotage : pause de 2 minutes, tâche en cours annulée.
 */
object Pilotage {
    private const val PREFS = "pg_pilotage"
    private const val HALO_DUREE_MS = 4_000L
    private const val MARGE_GESTE_IA_MS = 1_200L
    private const val PAUSE_ARRET_MS = 5_000L // coupe une boucle automatique ; la personne peut redemander tout de suite

    @Volatile private var derniereDemande = 0L
    @Volatile private var derniereActionIA = 0L
    @Volatile private var pauseJusqua = 0L
    /** Une tâche de l'assistant de l'appli est en cours (AgentIA). Avec « Mon serveur », c'est le relais qui pilote : la première
     *  session qui se présente pendant la tâche est retenue comme la sienne ; les autres attendent (relecture du 01/12/2026). */
    @Volatile var tacheEnCours = false
        set(v) { field = v; sessionTache = null; sessionAvantTache = if (v) sessionPilote else null }
    @Volatile private var sessionTache: String? = null
    @Volatile private var sessionAvantTache: String? = null
    @Volatile var raisonPause: String? = null
        private set
    var surArret: (() -> Unit)? = null

    private val principal = Handler(Looper.getMainLooper())
    private var halo: VueHalo? = null
    private var bulle: android.widget.FrameLayout? = null
    private var boutonPause: android.widget.ImageView? = null
    private var boutonAnnuler: android.widget.ImageView? = null
    private var fantome: android.widget.ImageView? = null
    private val boutonsBulle = ArrayList<android.widget.ImageView>()
    private var bulleOuverte = false
    private var fantomeX = 0; private var fantomeY = 0
    /** La bulle rangée contre un bord (15/11/2026) : seule la tête du fantôme dépasse ; un glissé vers l'écran la ramène. */
    @Volatile var rangee = false
    private var rangeeADroite = true
    private var vueRangee: VueRangee? = null
    /** Ramène la bulle rangée ; parLaPersonne : elle l'a touchée pour s'en servir (ses boutons s'ouvrent). */
    private var ramener: ((Boolean) -> Unit)? = null
    private var ranger: (Boolean) -> Unit = {}

    /** Le fantôme caché derrière le bord : la tête qui dépasse, un œil qui regarde à peine, la pochette et ses deux mains. */
    private class VueRangee(c: Context) : View(c) {
        var aDroite = true
        private var phase = 0f
        private val pulse = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 1_100; repeatMode = android.animation.ValueAnimator.REVERSE; repeatCount = android.animation.ValueAnimator.INFINITE
            addUpdateListener { phase = it.animatedValue as Float; invalidate() }
        }
        private val lueur = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
        var attention = false
            set(v) { if (field != v) { field = v; if (v) pulse.start() else pulse.cancel(); invalidate() } }
        private val blanc = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFF4F1FF.toInt() }
        private val ombre = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0x55000000 }
        private val oeil = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF2A2340.toInt() }
        private val poche = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF7C5CFA.toInt() }
        private val bordPoche = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF5B3FD6.toInt(); style = android.graphics.Paint.Style.STROKE }
        private val bordMain = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0x667C5CFA; style = android.graphics.Paint.Style.STROKE; strokeWidth = 3f }
        override fun onDraw(cv: Canvas) {
            val t = width.toFloat()
            // le fantôme couché sur le côté : dessiné debout, puis tourné pour que sa tête sorte du bord vers l'écran
            // (à droite : tête vers la gauche ; à gauche : vers la droite). Seul le haut (tête, yeux, mains) dépasse.
            cv.save()
            cv.rotate(if (aDroite) -90f else 90f, t / 2, t / 2)
            if (attention) { // quelque chose m'attend : lueur jaune qui pulse autour de la tête
                lueur.shader = android.graphics.RadialGradient(0.5f * t, 0.30f * t, 0.42f * t,
                    intArrayOf(android.graphics.Color.argb((150 + 100 * phase).toInt(), 255, 196, 64), 0x00FFC440), floatArrayOf(0.55f, 1f),
                    android.graphics.Shader.TileMode.CLAMP)
                cv.drawCircle(0.5f * t, 0.30f * t, 0.42f * t, lueur)
            }
            bordPoche.strokeWidth = t * 0.03f
            cv.drawCircle(0.51f * t, 0.31f * t, 0.25f * t, ombre)
            cv.drawCircle(0.50f * t, 0.30f * t, 0.24f * t, blanc)                       // la tête
            cv.drawOval(0.36f * t, 0.20f * t, 0.48f * t, 0.28f * t, oeil)               // les yeux, tournés vers l'écran
            cv.drawOval(0.52f * t, 0.20f * t, 0.64f * t, 0.28f * t, oeil)
            val r = android.graphics.RectF(0.22f * t, 0.47f * t, 0.78f * t, 0.87f * t)  // la pochette (derrière le bord)
            cv.drawRoundRect(r, 0.10f * t, 0.10f * t, poche); cv.drawRoundRect(r, 0.10f * t, 0.10f * t, bordPoche)
            cv.drawOval(0.22f * t, 0.41f * t, 0.36f * t, 0.51f * t, blanc)             // ses deux mains, agrippées au rebord
            cv.drawOval(0.64f * t, 0.41f * t, 0.78f * t, 0.51f * t, blanc)
            cv.drawOval(0.22f * t, 0.41f * t, 0.36f * t, 0.51f * t, bordMain)
            cv.drawOval(0.64f * t, 0.41f * t, 0.78f * t, 0.51f * t, bordMain)
            cv.restore()
        }
    }
    @Volatile private var bulleJusqua = 0L
    private var bulleParams: WindowManager.LayoutParams? = null

    // Halo et bulle toujours là : sans bulle, la demande d'accord n'apparaissait jamais (réglages retirés le 05/11/2026)
    fun haloActive(c: Context) = true
    fun bulleActive(c: Context) = true
    /** Réglage « Bulle » (01/12/2026) : « Bulle et notifications » (par défaut) ou « Notifications seulement » (DemandesIA). */
    fun modeBulle(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("bulle_mode", DemandesIA.MODE_BULLE) ?: DemandesIA.MODE_BULLE
    fun setModeBulle(c: Context, v: String) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("bulle_mode", v).apply()
        principal.post { actualiserHalo() }
    }
    fun notificationsSeulement(c: Context) = modeBulle(c) == DemandesIA.MODE_NOTIFS
    fun pauseSiUtilisateur(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("pause_utilisateur", true)
    fun setPauseSiUtilisateur(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("pause_utilisateur", v).apply()

    // ---- Accord avant que l'IA commence --------------------------------------------------------------------------
    // Réglage « Avant que l'IA commence » : demander (par défaut), compte à rebours de 3 s (annulable), ou rien.
    // Valable pour une séance ; l'assistant de l'appli (ordre donné par l'utilisateur) n'en a pas besoin.
    fun modeAccord(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("accord", "demander") ?: "demander"
    fun setModeAccord(c: Context, v: String) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("accord", v).apply()
    @Volatile private var accordDonne = false
    @Volatile private var refusJusqua = 0L
    /** Une IA attend l'accord : la bulle apparaît (sans halo) avec le texte ; on la touche pour Autoriser ou Refuser. */
    @Volatile var demandeAccord = false
    @Volatile private var derniereDemandeAccord = 0L
    @Volatile private var reboursFin = 0L

    // ---- Une seule IA à la fois : la session qui a eu l'accord pilote ; les autres attendent qu'elle ait fini (sans rien afficher) ----
    @Volatile private var sessionPilote: String? = null
    /** Session de l'IA qui envoie la requête HTTP en cours (en-tête X-Pocketgeist-Session). */
    val sessionRequete = ThreadLocal<String>()
    /** Cette IA a-t-elle une séance acceptée en ce moment ? */
    fun aUneSeance(session: String) = (seanceOuverte || accordDonne) && sessionPilote != null && sessionPilote == idExterne(session)
    /** Cette IA pilote ou demande en ce moment (une tâche écrite dans l'appli compte : le relais agit pour elle). */
    fun pilotePar(session: String) = tacheEnCours || AgentIA.enCours || sessionPilote == idExterne(session)
    /** Cette IA est celle qui pilote (ou l'assistant de l'appli lui-même) : elle seule lit les messages et les réponses. */
    fun piloteVraiment(session: String) = (AgentIA.enCours && Thread.currentThread() === AgentIA.fil) ||
        Regles.pilote(idExterne(session), tacheEnCours || AgentIA.enCours, AgentIA.parServeur, sessionTache, sessionPilote)
    /** L'IA qui a posé la dernière question : elle seule en lit la réponse, même si la séance vient de finir. */
    @Volatile private var questionDe: String? = null
    fun noterQuestionDe(session: String) { questionDe = idExterne(session) }
    fun questionEstDe(session: String) = piloteVraiment(session) || questionDe == idExterne(session)
    /** Une annonce vient-elle de l'IA qui pilote (ou de personne d'autre en ce moment) ? */
    fun annonceDeLaSessionQuiPilote(session: String): Boolean {
        val p = sessionPilote ?: return true
        return session.isBlank() || idExterne(session) == p || !(seanceOuverte || accordDonne || demandeAccord)
    }

    const val ATTENTE_ACCORD = "PAUSE: en attente de l'accord de l'utilisateur"
    /** null = l'IA peut agir ; sinon le message à lui renvoyer (« PAUSE: … » : elle attend et réessaie). */
    /** ■ Arrêter a été touché : la prochaine séance redemande l'accord, même en mode « tout de suite » ou « compte à rebours ». */
    @Volatile internal var apresArret = false   // aussi après une séance finie pendant une pause de la personne (29/12/2026)
    private fun idExterne(session: String) = session.ifBlank { "?" }.let { if (it == "distant" || it == Tutoriel.SESSION) "ia-$it" else it }

    // ---- Plusieurs IA en même temps (29/12/2026) : une à l'écran, une dans le navigateur en arrière-plan, d'autres dans le cloud
    // ou sur un autre appareil. Pilotage garde celle que montre la bulle ; les autres sont dans sa liste (travaux). ----
    @Volatile private var arreteDe: String? = null
    @Volatile private var arreteA = 0L
    /** Une IA a une séance (ou la demande) sur ce téléphone : celles du cloud s'affichent à côté. */
    fun seanceLocale() = !distant && (seanceOuverte || demandeAccord || accordDonne && SystemClock.elapsedRealtime() - accordA < 120_000L)
    fun idDe(session: String) = idExterne(session)
    /** Une autre IA que celle-ci tient ce téléphone (le cloud ne compte pas : il laisse la place). */
    fun occupeParUneAutre(session: String): Boolean {
        val id = idExterne(session)
        if (AgentIA.enCours && !AgentIA.parServeur) return Thread.currentThread() !== AgentIA.fil
        if (tacheEnCours) return sessionTache != null && sessionTache != id
        return sessionPilote != null && sessionPilote != id && seanceLocale()
    }
    /** L'IA de la bulle n'a pas besoin de l'écran (elle est dans le cloud, ou dans le navigateur en arrière-plan) : elle passe à
     *  côté et continue ; celle qui demande l'écran prend la bulle. Faux : elle s'en sert, l'autre attend. */
    private fun laisserLEcran(): Boolean {
        if (demandeAccord) return false // jamais pendant une demande : un ✓ irait à la mauvaise IA
        if (distant) {
            distant = false; Journal.note("a_cote", "quoi" to "cloud")
            fermerSeance(silencieuse = true); demandeAccord = false; reboursFin = 0L; nomIA = null
            Distant.mettreACote(); return true
        }
        val p = sessionPilote ?: return false
        if (!seanceOuverte || ecranUtilise || demandeAccord || droit != null || questionEtat == "attente" || SeanceFond.actif() ||
            tacheEnCours || AgentIA.enCours || Tutoriel.enCours || NavigateurFond.seanceOuverte() == null) return false
        if (enPause() && raisonPause !in setOf("manuelle", "a_toi")) return false
        Journal.note("a_cote", "quoi" to "fond")
        SeanceFond.adopter(SeanceFond.Etat(p, nomIA.orEmpty(), synchronized(annonces) { annonces.lastOrNull { it != ligneDemande } }.orEmpty(),
            if (enPause()) raisonPause else null, if (raisonPause == "a_toi") texteAToi else "", permis.toSet()))
        fermerSeance(silencieuse = true); nomIA = null
        return true
    }
    private fun reprendreDuFond(e: SeanceFond.Etat) {
        sessionPilote = e.id; nomIA = e.ia.ifBlank { null }; accordDonne = true; accordA = SystemClock.elapsedRealtime(); raisonAccord = ""
        permis.addAll(e.permis)
        ouvrirSeance(silencieuse = true)
        if (e.texte.isNotBlank()) annoncer(e.texte)
        if (e.pause != null) { texteAToi = e.aToi; pauseJusqua = Long.MAX_VALUE; raisonPause = e.pause }
        principal.post { actualiserHalo() }
    }
    /** Séance finie, demande refusée ou restée sans réponse : la bulle passe à l'IA qui continue (sinon elle disparaissait, 29/12/2026). */
    private fun rendreLaBulle() { principal.postDelayed({ releve() }, 600) }
    /** La bulle vient de se libérer : l'IA qui continuait en arrière-plan, sinon celle du cloud, la reprend. */
    private fun releve() {
        val c = contexteService ?: return
        if (seanceOuverte || demandeAccord || tacheEnCours || AgentIA.enCours) return
        val e = synchronized(this) { if (seanceLocale()) null else SeanceFond.rendre()?.also { reprendreDuFond(it) } }
        if (e == null) Distant.reprendreLaBulle(c)
        travauxChanges()
    }
    /** L'accord et la pause de l'IA qui travaille en arrière-plan à côté d'une autre (null : elle peut agir). */
    fun porteFond(c: Context, session: String): String? {
        val id = idExterne(session)
        if (verrouille() && !SeanceFond.est(id)) return "$ATTENTE_ACCORD (téléphone verrouillé) ; réessaie dans quelques secondes"
        return SeanceFond.porte(c, id, nomsIA[id].orEmpty(), raisonsEnAttente.remove(id) ?: if (SeanceFond.est(id)) "" else c.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_nav_fond))
    }
    // ---- L'œil et la main, quand l'IA de la bulle travaille en arrière-plan (30/12/2026) ----
    /** Elle va travailler dans le navigateur sans l'écran : l'œil est dans la bulle avant même que sa page soit ouverte. */
    @Volatile private var fondPrevu = false
    @Volatile private var voirDesQuePrete = false
    fun travailleEnFond(session: String, dansUnePage: Boolean = true) {
        // elle quitte la session qu'elle avait à l'écran : celle-ci est de nouveau à moi
        if (dansUnePage && !distant && idExterne(session) == sessionPilote) pageALEcran = null
        if (fondPrevu || distant || idExterne(session) != sessionPilote) return
        fondPrevu = true; vueChangee(); principal.post { bulle?.let { if (bulleOuverte) ouvrirBulle(it.resources.displayMetrics.density) } }
    }
    private fun enFond() = !distant && (NavigateurFond.seanceOuverte() != null && !NavigateurFond.aSeanceFond() || fondPrevu && !ecranUtilise)
    /** La page vient de s'ouvrir : montrée si l'œil a été touché avant. */
    fun pageFondOuverte() { principal.post { if (voirDesQuePrete) { voirDesQuePrete = false; voirLeFond() }; travauxChanges() } }
    private fun voirLeFond() {
        val c = contexteService ?: return
        val id = NavigateurFond.seanceOuverte()
        if (id == null) { voirDesQuePrete = true; com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance()?.let { etiquette(it, it.getString(com.backpackoder.pocketgeist.R.string.pg_voir_bientot), null) }; return }
        try { c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.NavigateurActivity::class.java)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP)
            .putExtra(com.backpackoder.pocketgeist.ui.NavigateurActivity.EXTRA_SEANCE, id)) } catch (e: Exception) { Journal.ignoree("Pilotage.voirLeFond", e) }
    }
    /** La page de l'IA est à l'écran. */
    private fun fondAffiche() = NavigateurFond.seanceOuverte()?.let { it == com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.laSeance } == true

    /** La session que l'IA de la bulle a ouverte à l'écran : elle y travaille avec les outils de l'écran. */
    @Volatile var pageALEcran: String? = null
    private fun surPageDuFond(seance: String) = NavigateurFond.seanceOuverte() == seance && NavigateurFond.aSeanceFond()
    /** [outils] : l'IA de la bulle ; la barre de la page porte alors tous les boutons de la bulle, qui se cache (30/12/2026). */
    class MainPage(val etat: Travaux.Main, val ia: String, val texte: String, val outils: Boolean = false)
    /** Qui a la main sur cette page du navigateur ; null : aucune IA n'y travaille. */
    fun mainSurPage(seance: String): MainPage? {
        if (NavigateurFond.seanceOuverte() != seance && pageALEcran != seance) return null
        val vague = contexteService?.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_nav_fond) // ne dit rien de plus que la barre
        if (surPageDuFond(seance)) return SeanceFond.mainSurPage().let { MainPage(it.first, it.second, it.third.takeIf { t -> t != vague }.orEmpty()) }
        if (!seanceOuverte || distant) return null
        val m = Travaux.main(enPause(), raisonPause, droit != null)
        return MainPage(m, nomIA.orEmpty(), when (m) {
            Travaux.Main.A_TOI -> texteAToi
            Travaux.Main.QUESTION -> questionTexte
            Travaux.Main.ACCORD -> contexteService?.let { texteDroit(it) } ?: droitRaison // ce qu'elle demande, pas seulement pourquoi
            Travaux.Main.MOI -> ""
            Travaux.Main.IA -> synchronized(annonces) { annonces.lastOrNull { it != vague && it != ligneDemande } }.orEmpty()
        }, outils = true)
    }
    /** Je regarde la page de l'IA et sa barre dit tout : pas de bulle par-dessus. Plusieurs IA, ou une demande d'une autre : la bulle reste. */
    private fun barreRemplaceBulle(c: Context) = DemandesIA.barreRemplaceBulle(
        com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.laSeance?.let { mainSurPage(it) }?.outils == true, demandeAccord, Tutoriel.enCours, travaux(c).size)
    @Volatile private var bulleRemplacee = false
    /** Les boutons de la bulle, posés sur la barre de la page. */
    fun droitSurPage(c: Context, reponse: String) { repondreDroit(c, reponse); principal.post { actualiserHalo() } }
    fun annulerPossible(c: Context) = AgentIA.enCours || annulationPossible(c)
    fun sonsChanges() { principal.post { majBoutonSon() } }
    /** Je touche la page où l'IA travaille (ou « Prendre la main ») : elle attend jusqu'à ce que je lui rende la main. */
    fun prendreLaPage(seance: String) {
        if (mainSurPage(seance)?.etat != Travaux.Main.IA) return
        // la barre de la page porte déjà « Rendre la main » : la bulle n'ouvre pas ses boutons par-dessus
        if (surPageDuFond(seance)) SeanceFond.mettreEnPause() else { mettreEnPause(); repliParBouton = true }
    }
    fun rendreLaPage(seance: String) {
        when (mainSurPage(seance)?.etat) {
            Travaux.Main.MOI, Travaux.Main.A_TOI -> if (surPageDuFond(seance)) SeanceFond.reprendre() else reprendre()
            Travaux.Main.QUESTION -> ouvrirQuestion()
            else -> Unit
        }
        bulle?.let { if (bulleOuverte && !surPageDuFond(seance)) fermerBulle(it.resources.displayMetrics.density, force = true) }
    }
    /** La page de l'IA apparaît à l'écran ou le quitte : l'œil et le halo suivent. */
    fun pageAffichee() { vueChangee(); principal.post { actualiserHalo() } }

    fun fermerPageFond() { principal.post { NavigateurFond.finDeSeance() } }

    /** Le travail que montre la bulle elle-même, ou null. */
    private fun travailPrincipal(c: Context): Travaux.Travail? {
        val actif = demandeAccord || seanceOuverte || tacheEnCours || AgentIA.enCours
        if (!actif || Tutoriel.enCours) return null
        val fond = !distant && !ecranUtilise && NavigateurFond.seanceOuverte() != null
        val lieu = if (distant) Travaux.Lieu.CLOUD else if (fond) Travaux.Lieu.FOND else Travaux.Lieu.ECRAN
        val etat = when {
            demandeAccord || droit != null -> Travaux.Etat.DEMANDE
            enPause() && raisonPause == "a_toi" -> Travaux.Etat.A_TOI
            enPause() && raisonPause == "question" -> Travaux.Etat.QUESTION
            enPause() -> Travaux.Etat.PAUSE
            else -> Travaux.Etat.TRAVAILLE
        }
        val texte = when (etat) {
            Travaux.Etat.DEMANDE -> if (droit != null) droitRaison else raisonAccord
            Travaux.Etat.A_TOI -> texteAToi
            Travaux.Etat.QUESTION -> questionTexte
            else -> synchronized(annonces) { annonces.lastOrNull() }.orEmpty()
        }
        return Travaux.Travail(sessionPilote?.let { "p-" + it.hashCode().toUInt().toString(16) } ?: "assistant", lieu, when (lieu) {
            Travaux.Lieu.CLOUD -> Distant.nom.ifBlank { c.getString(com.backpackoder.pocketgeist.R.string.pg_travail_cloud) }
            Travaux.Lieu.FOND -> c.getString(com.backpackoder.pocketgeist.R.string.pg_travail_fond)
            else -> c.getString(com.backpackoder.pocketgeist.R.string.pg_travail_ecran)
        }, nomIA.orEmpty(), texte, etat, principal = true)
    }
    /** Toutes les IA qui travaillent pour moi en ce moment, celle de la bulle d'abord. Vide si la bulle n'a rien à montrer. */
    fun travaux(c: Context): List<Travaux.Travail> {
        val p = travailPrincipal(c) ?: return emptyList()
        return listOf(p) + listOfNotNull(SeanceFond.travail(c)) + Distant.travaux(c) + AutresAppareils.travaux()
    }
    /** Les mêmes, même sans IA dans la bulle : pour la page des appareils. */
    fun tousLesTravaux(c: Context): List<Travaux.Travail> =
        listOfNotNull(travailPrincipal(c), SeanceFond.travail(c)) + Distant.travaux(c) + AutresAppareils.travaux()
    /** Un travail a commencé, changé ou fini, ici ou ailleurs. */
    fun travauxChanges() { principal.post { contexteService?.let { AutresAppareils.dire(it, travauxDIci(it)) }; majListe()
        com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.majMain(); com.backpackoder.pocketgeist.ui.AppareilsPage.affichee?.travauxChanges() } }
    private fun travauxDIci(c: Context) = listOfNotNull(travailPrincipal(c), SeanceFond.travail(c)?.let { it.copy(cle = "fond") }).filter { !it.ailleurs && it.lieu != Travaux.Lieu.CLOUD }
    private fun majListe() {
        val c = contexteService ?: return
        val b = bulle; val l = travaux(c)
        // une deuxième IA arrive pendant que la barre remplace la bulle : la bulle revient tout de suite, elle seule les montre toutes
        if (bulleRemplacee && b != null && !barreRemplaceBulle(c)) { actualiserHalo(); return }
        BulleTravaux.maj(c, l, b != null && b.visibility == View.VISIBLE, rangee)
        NotifDemandes.aCote(c, l.firstOrNull { it.attend && !it.principal })
    }
    /** Un geste venu d'un autre appareil du compte : seulement pour ralentir l'IA d'ici. */
    fun ordreDAilleurs(cle: String, quoi: String) = principal.post {
        Journal.note("ordre_ailleurs", "quoi" to quoi)
        val c = contexteService ?: return@post
        if (cle == "fond") when (quoi) { "pause" -> SeanceFond.mettreEnPause(); "arret" -> SeanceFond.arreter(); "non" -> if (!SeanceFond.ouverte()) SeanceFond.refuser() }
        else if (travailPrincipal(c)?.takeIf { it.cle == cle && it.lieu != Travaux.Lieu.CLOUD } != null) when (quoi) {
            "pause" -> if (!enPause()) mettreEnPause()
            "arret" -> arreterTout("arret")
            "non" -> if (demandeAccord) refuserAccord() else if (droit != null) { // une autorisation demandée en cours de séance
                repondreDroit(c, "non"); bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) }; travauxChanges()
            }
        }
    }
    internal fun apres(ms: Long, f: () -> Unit) { principal.postDelayed(f, ms) }
    internal fun gesteIARecent() = SystemClock.elapsedRealtime() - derniereActionIA < MARGE_GESTE_IA_MS
    /** Le texte de la bulle s'efface pendant que la liste est ouverte à sa place. */
    internal fun voilerTexte(oui: Boolean) { ficheCadre?.animate()?.alpha(if (oui) 0f else 1f)?.setDuration(120)?.start(); fleche?.animate()?.alpha(if (oui) 0f else 1f)?.setDuration(120)?.start() }
    internal fun fermerBoutons() { bulle?.let { if (bulleOuverte) fermerBulle(it.resources.displayMetrics.density) } }
    /** Un bouton de la liste (ou de la notification) d'une IA qui n'est pas celle de la bulle. */
    internal fun gesteSur(c: Context, t: Travaux.Travail, g: Travaux.Geste) {
        if (verrouille()) return
        Journal.note("a_cote", "geste" to g.name, "lieu" to t.lieu.name)
        if (g == Travaux.Geste.VOIR) { BulleTravaux.fermer(); BulleTravaux.voir(c, t); return }
        if (g == Travaux.Geste.REPONDRE) {
            BulleTravaux.fermer()
            try { c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.QuestionCloudActivity::class.java).putExtra("cle", t.cle).putExtra("nom", t.nomLieu)
                .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (e: Exception) { Journal.ignoree("Pilotage.gesteSur", e) }
            return
        }
        when {
            t.ailleurs -> AutresAppareils.ordonner(t.cle, when (g) { Travaux.Geste.PAUSE -> "pause"; Travaux.Geste.REFUSER -> "non"; else -> "arret" })
            t.lieu == Travaux.Lieu.CLOUD -> Distant.repondreA(c, t.cle, when (g) { Travaux.Geste.ACCEPTER -> "oui"; Travaux.Geste.REFUSER -> "non"; Travaux.Geste.PAUSE -> "pause"; Travaux.Geste.REPRENDRE -> "reprendre"; else -> "arret" })
            else -> when (g) {
                Travaux.Geste.ACCEPTER -> SeanceFond.accepter(); Travaux.Geste.REFUSER -> SeanceFond.refuser()
                Travaux.Geste.PAUSE -> SeanceFond.mettreEnPause(); Travaux.Geste.REPRENDRE -> SeanceFond.reprendre(); else -> SeanceFond.arreter()
            }
        }
    }
    /** Le même bouton, touché dans la notification. */
    private fun coteParNotification(c: Context, geste: String, jeton: String) {
        val t = travaux(c).firstOrNull { !it.principal && NotifDemandes.jeton(it) == jeton } ?: return
        val g = Travaux.Geste.entries.firstOrNull { it.name == geste } ?: return
        if (g in Travaux.gestes(t)) gesteSur(c, t, g)
    }
    /** Où est la bulle (sur l'écran), pour poser sa liste à côté. */
    internal fun placeBulle(): android.graphics.Rect? = bulle?.takeIf { it.visibility == View.VISIBLE && !rangee }?.let {
        val t = (TAILLE_FANTOME * it.resources.displayMetrics.density).toInt(); android.graphics.Rect(fantomeX, fantomeY, fantomeX + t, fantomeY + t) }
    /** La ligne de l'IA de la bulle : ses boutons habituels. */
    internal fun ouvrirBoutons() { bulle?.let { ouvrirBulle(it.resources.displayMetrics.density) } }

    @Synchronized
    fun accord(c: Context, session: String = ""): String? {
        // « distant » et « tutoriel » sont des séances internes : une IA extérieure ne peut pas se présenter sous ces noms
        // (elle hériterait de l'accord donné pour l'appareil distant ; évaluation du 14/11/2026)
        val id = idExterne(session)
        // l'assistant de l'appli agit sans accord (la personne vient de lui parler) ; une IA extérieure attend qu'il ait
        // fini. Ce test passe AVANT tacheEnCours (sinon toute IA extérieure agissait sans accord pendant une tâche).
        // Avec « Mon serveur », c'est le relais qui pilote de l'extérieur pour l'assistant : il passe.
        if (AgentIA.enCours && !AgentIA.parServeur) return if (Thread.currentThread() === AgentIA.fil) null
            else "PAUSE: OCCUPE: l'assistant de Pocketgeist travaille sur ce téléphone ; attends qu'il ait fini"
        if (tacheEnCours) {
            // seule la session du relais passe sans accord : la première (autre que celle qui pilotait avant la tâche) qui se
            // présente ; une autre IA reliée au téléphone attend la fin de la tâche (avant : toute IA agissait sans accord)
            val retenue = sessionTache ?: if (session.isNotBlank() && id != sessionAvantTache) id.also { sessionTache = it } else null
            return if (retenue != null && retenue == id) null
                else "PAUSE: OCCUPE: l'assistant de Pocketgeist travaille sur ce téléphone ; attends qu'il ait fini"
        }
        val maintenant0 = SystemClock.elapsedRealtime()
        // ■ Arrêter : pendant 5 secondes, toute demande est refusée ; ensuite l'accord est redemandé (apresArret)
        if (enPause() && raisonPause == "arret")
            return "STOPPED: l'utilisateur a arrêté le pilotage. Ne réessaie pas tout seul : demande-lui dans la conversation."
        // accord donné mais l'IA n'est jamais revenue (2 min) : il ne vaut plus (sinon des jours plus tard elle agit sans demander)
        if (accordDonne && !seanceOuverte && maintenant0 - accordA > 120_000L) { accordDonne = false; sessionPilote = null }
        var pilote = sessionPilote
        // (plus de relève au bout de 30 s : une IA qui réfléchit garde sa séance ; elle se termine seule après 3 min sans signe de vie)
        // ■ ne vaut que pour l'IA arrêtée : une autre a pu reprendre la bulle entre-temps (29/12/2026)
        if (id == arreteDe && maintenant0 - arreteA < PAUSE_ARRET_MS)
            return "STOPPED: l'utilisateur a arrêté le pilotage. Ne réessaie pas tout seul : demande-lui dans la conversation."
        if (pilote != null && pilote != id && (seanceOuverte || accordDonne || demandeAccord) && laisserLEcran()) pilote = null
        if (SeanceFond.est(id) && pilote == null) SeanceFond.rendre()?.let { reprendreDuFond(it); return null } // seule de nouveau : l'écran lui est permis aussi
        if (pilote != null && pilote != id && (seanceOuverte || accordDonne || demandeAccord)) {
            autresIA[id] = SystemClock.elapsedRealtime() // une petite notification le dit (09/12/2026 : plus dans la bulle)
            contexteService?.let { cx -> principal.post { majAutresIA(cx) } }
            return "PAUSE: OCCUPE: une autre IA pilote déjà ce téléphone ; attends qu'elle ait fini (tes outils réessaient tout seuls)"
        }
        if (pilote != id) raisonsEnAttente.remove(id)?.let { raisonAccord = it; raisonA = maintenant0 } // sa tâche, dite pendant qu'elle attendait son tour
        sessionPilote = id; nomIA = nomsIA[id]
        if (accordDonne) return null
        val maintenant = SystemClock.elapsedRealtime()
        // refusé : une demande qui revient dans les 5 s (une boucle automatique) est refusée ; ensuite (l'IA t'a reparlé
        // et tu lui as dit de recommencer), la question est reposée normalement
        // la personne a choisi un autre appareil dans la demande : on le dit à l'IA, une seule fois
        autreAppareil?.let { autreAppareil = null; if (maintenant - autreAppareilA < 120_000L) return it }
        if (refusJusqua > 0) {
            if (maintenant - refusJusqua < 5_000L)
                return "REFUSED: l'utilisateur a refusé que tu pilotes son téléphone. Ne réessaie pas : dis-le-lui dans la conversation et demande-lui ce qu'il préfère."
            refusJusqua = 0L
        }
        // une appli où la personne ne veut pas être dérangée (un jeu) : la demande attend qu'elle en sorte, rien ne s'affiche
        if (appliCalme(c)) {
            if (demandeAccord) { demandeAccord = false; reboursFin = 0L; principal.post { actualiserHalo(); majFiche() } }
            return "PAUSE: la personne est dans une appli où elle ne veut pas être dérangée : ta demande d'accord partira quand elle en sortira. Réessaie plus tard, ou dis-lui dans la conversation que tu attends."
        }
        // après ■, la personne doit dire oui elle-même : avant, l'IA repartait seule au bout de 5 s dans ces deux modes
        val mode = if (apresArret) "demander" else modeAccord(c)
        if (mode == "rien") { accordDonne = true; return null }
        if (reboursFin > 0 && maintenant >= reboursFin) { accepterAccord(); if (accordDonne) return null } // refusé si le téléphone est verrouillé
        if (mode == "rebours" && demandeAccord && reboursFin == 0L && !verrouille()) { reboursFin = maintenant + 3_000; principal.post { actualiserHalo() } } // déverrouillé : ses 3 secondes
        if (!demandeAccord) {
            derniereDemandeAccord = maintenant // avant : la bulle la croirait vieille d'une minute et l'effacerait
            demandeAccord = true; choixAppareil = false
            // la demande : bulle repliée, texte simple (pas la boîte, qui polluait l'écran) : on sait tout de suite de quoi il s'agit
            setFicheVisible(c, true); setFicheDetaillee(c, false); principal.post { majBoutonInfos(); majPastilles() }
            Sons.demande(c)
            reboursFin = if (mode == "rebours" && !verrouille()) maintenant + 3_000 else 0L
            principal.post { actualiserHalo() }
        }
        derniereDemandeAccord = maintenant
        return "$ATTENTE_ACCORD (il doit toucher la bulle de Pocketgeist et autoriser) ; réessaie dans quelques secondes"
    }

    // ---- Tutoriel : une vraie séance, menée par Pocketgeist lui-même ----
    fun contexte(): Context? = contexteService
    fun demarrerTutoriel(c: Context) {
        sessionPilote = Tutoriel.SESSION
        refusJusqua = 0L
        pauseJusqua = 0L; raisonPause = null
        if (modeAccord(c) == "rien") { accordDonne = true } else {
            demandeAccord = true; choixAppareil = false; derniereDemandeAccord = SystemClock.elapsedRealtime()
            reboursFin = if (modeAccord(c) == "rebours") SystemClock.elapsedRealtime() + 3_000 else 0L
            Sons.demande(c)
        }
        principal.post { actualiserHalo() }
    }
    /** Vrai une fois l'accord donné ; ouvre alors la séance (halo, son du début). */
    fun tutorielAccepte(): Boolean {
        if (demandeAccord) { derniereDemandeAccord = SystemClock.elapsedRealtime(); return false }
        if (!accordDonne) return false
        if (!seanceOuverte) ouvrirSeance()
        derniereDemande = SystemClock.elapsedRealtime() // Pocketgeist est là : pas de « réfléchit », pas de fin automatique
        return true
    }
    fun tutorielArrete() = (enPause() && raisonPause == "arret") || (refusJusqua > 0 && !demandeAccord && !accordDonne)
    fun finirTutoriel() {
        cibleTuto = null
        if (seanceOuverte) fermerSeance()
        sessionPilote = null; accordDonne = false; refusJusqua = 0L; nomIA = null
        synchronized(annonces) { annonces.clear(); totalAnnonces = 0 }
        principal.post { actualiserHalo() }
    }

    /** L'IA peut-elle agir sans (nouvel) accord ? */
    fun accordAcquis(c: Context) = accordDonne || AgentIA.enCours || tacheEnCours || modeAccord(c) == "rien"

    /** La personne ouvre Pocketgeist : un refus passé est oublié (la prochaine demande repose la question). */
    fun oublierRefus() { refusJusqua = 0L }

    @Volatile private var accordA = 0L
    /** L'IA travaille sur un autre appareil : la bulle suit, mais mes gestes ici ne la concernent pas. */
    @Volatile var distant = false
        private set
    fun demandeDistante(c: Context, raison: String, nom: String) {
        if (seanceOuverte && !distant) return // une séance est en cours sur ce téléphone : pas de demande par-dessus
        derniereDemandeAccord = SystemClock.elapsedRealtime()
        if (demandeAccord) return
        distant = true; sessionPilote = "distant"; nomIA = nommer(nom) ?: nom.ifBlank { null } // « claude-ai » → « Claude »
        raisonAccord = raison.trim().take(220); raisonA = SystemClock.elapsedRealtime()
        demandeAccord = true; choixAppareil = false
        setFicheVisible(c, true); setFicheDetaillee(c, false); Sons.demande(c)
        principal.post { majBoutonInfos(); majPastilles(); actualiserHalo() }
    }
    /** L'assistant passe au navigateur du cloud pendant sa tâche : la séance ouverte sur ce téléphone se ferme, sinon elle
     *  cacherait la demande d'accord du navigateur (27/12/2026). */
    fun laisserPlaceAuDistant() { if (seanceOuverte && !distant) fermerSeance() }
    fun droitPermanent(c: Context, cle: String) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(cle, false)

    fun seanceDistante() {
        if (!distant) { distant = true; sessionPilote = "distant" }
        // accepté ici ou sur un autre appareil (le PC) : la demande disparaît partout
        if (demandeAccord) { demandeAccord = false; reboursFin = 0L; principal.post { bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) } } }
        accordDonne = true
        derniereDemande = SystemClock.elapsedRealtime()
        if (!seanceOuverte) ouvrirSeance()
        principal.post { actualiserHalo() }
    }
    /** Pendant mon tour sur l'appareil distant : je suis entré dans son écran (le ▶ est devenu ✓ « J'ai fini »). */
    @Volatile var aToiOuvert = false
    /** L'écran de l'appareil où l'IA travaille (l'œil, ou le ▶ quand c'est à moi). */
    fun ouvrirVue() {
        val c = contexteService ?: return
        if (raisonPause == "a_toi") aToiOuvert = true
        principal.post {
            if (com.backpackoder.pocketgeist.ui.VoirActivity.ouverte) return@post
            try {
                c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.VoirActivity::class.java)
                    .putExtra(com.backpackoder.pocketgeist.ui.VoirActivity.ADRESSE, Distant.voir(c))
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)) // la même page si elle existe
            } catch (e: Exception) { Journal.note("distant_erreur", "erreur" to e.message) }
            principal.postDelayed({ vueChangee() }, 400)
        }
    }
    fun finDistante() {
        // la page du navigateur reste affichée si je la regarde : je peux continuer à m'en servir après la séance
        val c = contexteService
        distant = false; demandeAccord = false
        if (seanceOuverte) fermerSeance() else { sessionPilote = null; rendreLaBulle() }
        if (c != null) principal.post { actualiserHalo() }
    }

    fun accepterAccord() {
        if (verrouille()) { reboursFin = 0L; return } // jamais depuis l'écran de verrouillage
        apresArret = false
        choixAppareil = false
        webPossible = false
        Journal.note("accord", "accepte" to true, "seance" to sessionPilote?.take(6))
        accordA = SystemClock.elapsedRealtime()
        accordDonne = true; demandeAccord = false; reboursFin = 0L
        if (distant) contexteService?.let { Distant.repondre(it, "oui"); seanceDistante() }
        principal.post { bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) }; actualiserHalo() }
    }

    /** Choix de l'appareil dans la demande : c'est moi qui décide où l'IA travaille, pas elle. */
    /** Après ✓ : la bulle demande où faire la tâche (« Cet appareil » ou « Via l'appli »), décidé le 08/11/2026. */
    @Volatile var choixAppareil = false
    /** L'IA a dit que sa tâche peut aussi se faire sur le web : seulement alors, la bulle propose le choix de l'appareil (décidé le 09/11/2026 ;
     *  sans indication, ✓ / ✕ seulement). */
    @Volatile var webPossible = false
    private var boutonIci: android.widget.ImageView? = null
    private var boutonAppli: android.widget.ImageView? = null
    private val etiquettes = HashMap<android.widget.ImageView, android.widget.TextView>()
    @Volatile private var autreAppareil: String? = null
    private var autreAppareilA = 0L
    fun choisirAutreAppareil() {
        choixAppareil = false
        webPossible = false
        val versTelephone = distant
        Journal.note("appareil", "choix" to if (versTelephone) "telephone" else "distant")
        if (versTelephone) { contexteService?.let { Distant.repondre(it, "telephone") }; distant = false }
        else {
            autreAppareil = "APPAREIL: la personne veut que tu fasses cette tâche sur son navigateur distant" + Distant.nom.let { if (it.isBlank()) "" else " ($it)" } + " (Pocketgeist Distant), " +
                "pas sur ce téléphone. Utilise l'action « navigateur » (connecteur Pocketgeist) ou les outils de ce navigateur ; ne réessaie pas ici."
            autreAppareilA = SystemClock.elapsedRealtime()
        }
        sessionPilote = null
        demandeAccord = false; reboursFin = 0L
        principal.post { bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) }; actualiserHalo() }; rendreLaBulle()
    }

    fun refuserAccord() {
        choixAppareil = false
        webPossible = false
        Journal.note("accord", "accepte" to false, "seance" to sessionPilote?.take(6))
        if (distant) { contexteService?.let { Distant.repondre(it, "non") }; distant = false }
        sessionPilote = null; raisonAccord = ""; nomIA = null
        demandeAccord = false; reboursFin = 0L; refusJusqua = SystemClock.elapsedRealtime()
        principal.post { bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) }; actualiserHalo() }; rendreLaBulle()
    }

    // ---- « À toi » : l'IA demande un geste qu'elle ne peut pas faire (Installer de Play Protect, mot de passe…) ----
    @Volatile private var texteAToi = ""
    fun aToi(texte: String, element: String? = null) {
        texteAToi = texte.trim().trimEnd('.').take(200)
        cibleAToi = element?.trim()?.trim('«', '»', '"', '“', '”', ' ')?.takeIf { it.isNotEmpty() }?.take(160)
        Journal.note("a_toi", "texte" to texteAToi, "element" to cibleAToi)
        contexteService?.let { Sons.aToi(it) } // c'est à la personne d'agir : elle doit l'entendre
        contexteService?.let { c ->
            synchronized(annonces) {
                annonces.addLast(c.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_consigne, texteAToi)); totalAnnonces++
                limiterAnnonces()
            }
            derniereEstConsigne = true
            if (!ficheVisible(c) || rangee) nonLus++
        }
        pauseJusqua = Long.MAX_VALUE; raisonPause = "a_toi"; repliParBouton = false
        principal.post { actualiserHalo(); majSurbrillance() }
    }

    // ---- Question de l'IA (16/11/2026) : au lieu de couper la séance, l'IA pose sa question ; la séance attend, la bulle le
    // dit, un appui ouvre la discussion dans Pocketgeist (QuestionActivity), la réponse repart à l'IA et la séance reprend.
    class Echange(val question: String, val reponse: String)
    @Volatile var questionTexte = ""; private set
    @Volatile var questionChoix: List<String> = emptyList(); private set
    @Volatile var questionNum = 0; private set
    /** "" (aucune), "attente", "repondue", "retiree" */
    @Volatile var questionEtat = ""; private set
    @Volatile var questionReponse = ""; private set
    val echanges = java.util.concurrent.CopyOnWriteArrayList<Echange>()

    /** L'IA pose une question (sur ce téléphone, ou sur l'appareil distant que ce téléphone suit). Renvoie son numéro. */
    fun question(texte: String, choix: List<String>): Int {
        val t = texte.trim().take(600)
        if (questionEtat == "attente" && t == questionTexte) return questionNum // l'IA rappelle l'outil pour attendre encore
        questionTexte = t; questionChoix = choix.map { it.trim().take(80) }.filter { it.isNotEmpty() }.distinct().take(6)
        questionNum++; questionEtat = "attente"; questionReponse = ""
        Journal.note("question", "choix" to questionChoix.size)
        contexteService?.let { c -> Sons.demande(c); if (!ficheVisible(c) || rangee) nonLus++ }
        pauseJusqua = Long.MAX_VALUE; raisonPause = "question"; repliParBouton = false
        principal.post { actualiserHalo() }
        // l'IA a la main sur ce téléphone : la question s'ouvre d'elle-même (téléphone verrouillé : elle attend la bulle) ;
        // séance sur un autre appareil (NAS) : je me sers de mon téléphone, la bulle suffit (17/11/2026)
        if (!distant && !verrouille()) ouvrirQuestion()
        return questionNum
    }

    /** Ma réponse, depuis la discussion : elle repart à l'IA et la séance reprend. */
    fun repondreQuestion(c: Context, reponse: String) {
        if (questionEtat != "attente") return
        val r = reponse.trim().take(2000)
        echanges.add(Echange(questionTexte, r))
        questionReponse = r; questionEtat = "repondue"
        Journal.note("question_repondue")
        if (distant) Distant.repondre(c, "reponse_question", r)
        repriseA = SystemClock.elapsedRealtime()
        if (raisonPause == "question") { pauseJusqua = 0; raisonPause = null }
        principal.post { actualiserHalo() }
    }

    /** Ce que la personne écrit à l'IA, remis avec la réponse de son prochain outil (session/etat). */
    private val messagesADonner = java.util.concurrent.ConcurrentLinkedQueue<String>()
    @Volatile var pausePourEcrire = false

    /** La personne écrit à l'IA (une question, une précision) sans attendre qu'elle demande. */
    fun ecrireALIA(c: Context, texte: String): Boolean {
        val t = texte.trim().take(2000)
        if (t.isEmpty() || !occupe()) return false
        messagesADonner.add(t)
        echanges.add(Echange("", t)) // dans l'historique : un message de la personne (sans question avant)
        Journal.note("message_personne")
        if (distant) Distant.repondre(c, "message", t)
        if (pausePourEcrire && raisonPause == "manuelle") { pausePourEcrire = false; reprendre() }
        return true
    }

    fun prendreMessages(): List<String> = generateSequence { messagesADonner.poll() }.toList()

    /** L'IA répond à ce que la personne lui a écrit (18/12/2026) : la réponse s'affiche dans la bulle et en haut de la page
     *  des échanges. Avant, l'IA répondait dans sa conversation, que la personne ne voit pas depuis son téléphone. */
    @Volatile var derniereReponseIA = ""
        private set
    fun repondreALaPersonne(c: Context, texte: String, distante: Boolean = false): Boolean {
        val t = texte.trim().take(2000)
        if (t.isEmpty() || (!seanceOuverte && !distante)) return false
        echanges.add(Echange(t, ""))
        derniereReponseIA = t
        Journal.note("reponse_ia")
        Sons.demande(c)
        annoncer("💬 " + t)
        return true
    }

    /** Le bouton des échanges : la page s'ouvre, et l'IA attend pendant que j'écris (quel que soit le mode). */
    fun ouvrirEchanges() {
        if (seanceOuverte && !enPause()) { pausePourEcrire = true; mettreEnPause() }
        ouvrirQuestion()
    }

    /** L'IA retire sa question (la personne a répondu dans la conversation) ou la séance se termine. */
    fun retirerQuestion() {
        if (questionEtat != "attente") return
        questionEtat = "retiree"; Journal.note("question_retiree")
        if (raisonPause == "question") { pauseJusqua = 0; raisonPause = null }
        principal.post { actualiserHalo() }
    }

    fun ouvrirQuestion() {
        val c = contexteService ?: return
        principal.post {
            try {
                c.startActivity(android.content.Intent(c, com.backpackoder.pocketgeist.ui.QuestionActivity::class.java)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP))
            } catch (e: Exception) { Journal.note("question_erreur", "erreur" to e.message) }
        }
    }

    /** Pendant que je réponds dans Pocketgeist, la bulle ne sert à rien : elle se range sur le côté, sans texte, puis revient. */
    @Volatile private var rangeeParQuestion = false
    fun rangerPourQuestion() = principal.post { if (!rangee && bulle != null) { rangeeParQuestion = true; ranger(rangeeADroite) } }
    fun ramenerApresQuestion() = principal.post { if (rangeeParQuestion) { rangeeParQuestion = false; if (rangee) ramener?.invoke(false) } }

    // ---- Téléphone verrouillé (16/11/2026) : la bulle reste rangée sur le côté, sans texte ni boutons (n'importe qui pouvait lire
    // ce que fait l'IA et appuyer sur ✓ sans déverrouiller) ; elle revient au déverrouillage. L'IA est prévenue (VERROUILLE).
    @Volatile private var rangeeParVerrou = false
    fun verrouille(): Boolean = try {
        (contexteService?.getSystemService(Context.KEYGUARD_SERVICE) as? android.app.KeyguardManager)?.isKeyguardLocked == true
    } catch (_: Exception) { false }
    private fun suivreVerrou() {
        if (android.os.Looper.myLooper() != android.os.Looper.getMainLooper()) { principal.post { suivreVerrou() }; return }
        if (bulle == null) return
        val v = verrouille()
        if (v && !rangee) { rangeeParVerrou = true; ranger(rangeeADroite) }
        else if (!v && rangeeParVerrou) { rangeeParVerrou = false; if (rangee && !rangeeParQuestion) ramener?.invoke(false) }
    }
    /** Pour l'IA : rien à lire ni à faire sur l'écran tant que le téléphone est verrouillé. */
    fun refusVerrou(): String? = if ((seanceOuverte || tacheEnCours || AgentIA.enCours) && verrouille() && !Tutoriel.enCours)
        "VERROUILLE: le téléphone est verrouillé : tu ne vois que l'écran de verrouillage et tu ne peux pas le déverrouiller (ne tape jamais son code). " +
            "Demande à la personne de le déverrouiller (telephone_question, ou dans la conversation), puis rappelle l'outil." else null

    /** Ce que l'IA a fait depuis le début de la séance (les textes de la bulle), pour la discussion. */
    fun etapesSeance(): List<String> = synchronized(annonces) { annonces.toList() }

    /** Consigne du tutoriel : reste affichée (même en pause) jusqu'à la suivante, sans points. */
    fun consigneTuto(texte: String) {
        synchronized(annonces) {
            if (annonces.lastOrNull() != texte) { annonces.addLast(texte); totalAnnonces++; limiterAnnonces() }
        }
        derniereEstConsigne = true
        contexteService?.let { if (!ficheVisible(it) || rangee) nonLus++ }
        principal.post { majPastilles(); majFiche() }
    }

    /** Début du tutoriel : texte visible et court. */
    fun preparerTutoriel(c: Context) {
        setFicheVisible(c, true); setFicheDetaillee(c, false); nonLus = 0
        principal.post { majBoutonInfos(); dernierAffiche = ""; majPastilles(); majFiche() }
    }

    fun bulleEstOuverte() = bulleOuverte

    /** Ouvre l'accueil de Pocketgeist (tutoriel : après l'accueil, les applis récentes ou le retour). */
    fun ouvrirPocketgeist() {
        val c = contexteService ?: return
        val i = c.packageManager.getLaunchIntentForPackage(c.packageName) ?: return
        i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
        i.putExtra(Onglets.EXTRA, Onglets.ACCUEIL) // sa page d'accueil, même si les réglages étaient ouverts
        derniereActionIA = SystemClock.elapsedRealtime() // ce n'est pas un geste de la personne
        try { c.startActivity(i) } catch (e: Exception) { Journal.ignoree("Pilotage.ouvrirPocketgeist", e) }
    }

    fun pocketgeistDevant(): Boolean {
        val c = contexteService ?: return false
        return com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance()?.rootInActiveWindow?.packageName?.toString() == c.packageName
    }

    // ---- Gestes de la personne : leur nature, pour que le tutoriel vérifie le bon (toucher, volume, accueil…) ----
    private val gestes = ArrayDeque<Pair<String, Long>>()
    @Volatile private var derniereToucheVolume = 0L
    @Volatile var deplacements = 0 // la bulle a été déplacée (tutoriel)
        private set
    fun gesteVu(types: Set<String>, depuis: Long) = synchronized(gestes) { gestes.any { it.first in types && it.second >= depuis } }
    fun dernierGeste(depuis: Long): String? = synchronized(gestes) { gestes.lastOrNull { it.second >= depuis }?.first }
    fun derniersGestes(): List<String> = synchronized(gestes) { gestes.takeLast(8).map { it.first } }
    /** Millisecondes depuis le dernier geste de la personne (-1 : aucun) : les outils le disent à l'IA. */
    fun msDepuisGeste(): Long = synchronized(gestes) { gestes.lastOrNull()?.let { SystemClock.elapsedRealtime() - it.second } ?: -1L }
    fun typeTouche(code: Int) = when (code) {
        android.view.KeyEvent.KEYCODE_VOLUME_UP, android.view.KeyEvent.KEYCODE_VOLUME_DOWN, android.view.KeyEvent.KEYCODE_VOLUME_MUTE -> "volume"
        android.view.KeyEvent.KEYCODE_BACK -> "retour"
        android.view.KeyEvent.KEYCODE_HOME -> "accueil"
        android.view.KeyEvent.KEYCODE_APP_SWITCH -> "recentes"
        android.view.KeyEvent.KEYCODE_POWER -> "ecran"
        else -> "touche"
    }

    // ---- Surbrillance : un cadre orange qui pulse autour de ce que la personne doit toucher ----
    // Le tutoriel donne sa cible (la bulle, le texte, ▶…) ; une IA la donne par « element » de telephone_a_toi.
    enum class Cible { BULLE, TEXTE, REPLIER, INFOS, REPRENDRE, ARRET }
    @Volatile var cibleTuto: (() -> android.graphics.Rect?)? = null
        set(v) { field = v; principal.post { majSurbrillance() } }
    @Volatile private var cibleAToi: String? = null
    private var surbrillance: VueSurbrillance? = null
    private var surbrillanceParams: WindowManager.LayoutParams? = null
    // chercher l'élément à entourer lit tout l'écran : jamais sur le fil principal, qui se figeait (30/12/2026)
    private val chercheur = java.util.concurrent.Executors.newSingleThreadExecutor()
    @Volatile private var cherche: Pair<String, android.graphics.Rect?>? = null
    @Volatile private var chercheEnCours = false
    @Volatile private var chercheA = 0L
    private fun rectCherche(texte: String): android.graphics.Rect? {
        if (!chercheEnCours && SystemClock.elapsedRealtime() - chercheA > 200) {
            chercheEnCours = true
            chercheur.execute {
                val r = try { rectElement(texte) } catch (_: Exception) { null }
                if (cibleAToi == texte) cherche = texte to r
                chercheA = SystemClock.elapsedRealtime(); chercheEnCours = false
            }
        }
        return cherche?.takeIf { it.first == texte }?.second
    }
    private val boucleSurbrillance = Runnable { majSurbrillance() }

    private fun rectVue(v: View?): android.graphics.Rect? {
        if (v == null || !v.isShown || v.width == 0 || v.alpha < 0.5f) return null
        val p = IntArray(2); v.getLocationOnScreen(p)
        return android.graphics.Rect(p[0], p[1], p[0] + v.width, p[1] + v.height)
    }
    fun rectCible(c: Cible): android.graphics.Rect? = when (c) {
        Cible.BULLE -> rectVue(bulle) // la fenêtre du fantôme : elle ne rétrécit pas quand les boutons s'ouvrent
        Cible.TEXTE -> rectVue(ficheCadre)
        Cible.REPLIER -> rectVue(boutonReplier)
        Cible.INFOS -> rectVue(boutonInfos)
        Cible.REPRENDRE -> if (bulleOuverte) rectVue(boutonPause) else rectVue(fantome)
        Cible.ARRET -> if (bulleOuverte) rectVue(boutonArret) else rectVue(fantome)
    }

    /** L'élément de l'écran dont le texte (ou la description) est « texte » : d'abord le texte exact, sinon contenu. */
    /** Mots d'un bouton qui dit non : jamais entouré à la place du bon (leçon : « Don't install app » pour « Install »). */
    private val MOTS_NON = listOf("don't", "do not", "dont ", "not now", "cancel", "ne pas", "n'installez", "annuler",
        "plus tard", "later", "refuser", "deny", "decline", "no thanks", "non merci",
        // Play Protect : toujours proposer l'analyse, jamais « installer sans analyse » (décision du 04/11/2026)
        "without scan", "sans analy", "don't scan", "ne pas analyser", "skip")

    /**
     * L'élément de l'écran à entourer : plusieurs noms possibles séparés par « | » (selon la langue). D'abord un nom
     * exact (dans l'ordre donné), sinon un nom qui le contient, mais jamais un bouton qui dit non.
     */
    fun rectElement(texte: String): android.graphics.Rect? {
        val noms = texte.split('|').map { it.trim().lowercase() }.filter { it.isNotEmpty() }
        if (noms.isEmpty()) return null
        val s = com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance() ?: return null
        val racine = s.rootInActiveWindow ?: return null
        // un élément sans texte (icône ⋮ …) se désigne par son identifiant (« id:xxx ») ou sa position (« x,y »)
        rectSansTexte(racine, texte.trim())?.let { return it }
        val vus = ArrayList<Pair<String, android.graphics.Rect>>()
        val pile = ArrayDeque<android.view.accessibility.AccessibilityNodeInfo>(); pile.addLast(racine)
        var n = 0
        while (pile.isNotEmpty() && n++ < 1500) {
            val x = pile.removeFirst()
            if (x.isVisibleToUser) for (t in listOfNotNull(x.text?.toString(), x.contentDescription?.toString())) {
                val t0 = t.trim().lowercase()
                if (t0.isEmpty()) continue
                val r = android.graphics.Rect(); x.getBoundsInScreen(r)
                if (!r.isEmpty) vus.add(t0 to r)
            }
            for (i in 0 until x.childCount) x.getChild(i)?.let { pile.addLast(it) }
        }
        for (nom in noms) vus.firstOrNull { it.first == nom }?.let { return it.second }
        // un nom approchant : seulement s'il est court (pas une phrase qui contient le mot : « This app looks safe »)
        // le nom doit y être en mots entiers : « Update » n'est pas « Updates » (27/11/2026 : l'onglet « Updates » de WhatsApp
        // s'entourait pendant une installation)
        for (nom in noms) {
            val motEntier = Regex("(^|[^\\p{L}\\p{N}])" + Regex.escape(nom) + "($|[^\\p{L}\\p{N}])")
            vus.firstOrNull { (t, _) -> motEntier.containsMatchIn(t) && t.length <= nom.length * 2 + 4 && MOTS_NON.none { it in t } }?.let { return it.second }
        }
        return null
    }

    private class VueSurbrillance(c: Context) : View(c) {
        private val d = c.resources.displayMetrics.density
        private val trait = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            style = android.graphics.Paint.Style.STROKE; strokeWidth = 3 * d; color = 0xFFFFA62B.toInt()
        }
        private val fond = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0x30FFA62B }
        var rond = false
        private val anim = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 700; repeatMode = android.animation.ValueAnimator.REVERSE; repeatCount = android.animation.ValueAnimator.INFINITE
            addUpdateListener { invalidate() }
        }
        override fun onAttachedToWindow() { super.onAttachedToWindow(); anim.start() }
        override fun onDetachedFromWindow() { anim.cancel(); super.onDetachedFromWindow() }
        override fun onDraw(cv: android.graphics.Canvas) {
            val t = anim.animatedValue as Float
            val m = 2 * d + (1 - t) * 5 * d // le cadre se resserre puis s'élargit
            trait.alpha = (140 + 115 * t).toInt()
            val rayon = if (rond) minOf(width, height) / 2f - m else 14 * d
            cv.drawRoundRect(m, m, width - m, height - m, rayon, rayon, fond)
            cv.drawRoundRect(m, m, width - m, height - m, rayon, rayon, trait)
        }
    }

    private fun rectSansTexte(racine: android.view.accessibility.AccessibilityNodeInfo, cible: String): android.graphics.Rect? {
        val point = Regex("^(\\d+)\\s*[,;]\\s*(\\d+)$").find(cible)?.destructured?.let { (a, b) -> a.toInt() to b.toInt() }
        val id = cible.takeIf { it.startsWith("id:") }?.removePrefix("id:")?.trim()
        if (point == null && id.isNullOrEmpty()) return null
        var meilleur: android.graphics.Rect? = null
        val pile = ArrayDeque<android.view.accessibility.AccessibilityNodeInfo>(); pile.addLast(racine)
        var n = 0
        while (pile.isNotEmpty() && n++ < 1500) {
            val x = pile.removeFirst()
            val r = android.graphics.Rect(); x.getBoundsInScreen(r)
            if (x.isVisibleToUser && !r.isEmpty) {
                if (id != null && x.viewIdResourceName?.substringAfterLast('/') == id) return r
                if (point != null && r.contains(point.first, point.second) &&
                    (meilleur == null || r.width() * r.height() < meilleur!!.width() * meilleur!!.height())) meilleur = r
            }
            for (i in 0 until x.childCount) x.getChild(i)?.let { pile.addLast(it) }
        }
        return meilleur ?: point?.let { android.graphics.Rect(it.first - 60, it.second - 60, it.first + 60, it.second + 60) }
    }

    // Même appui répété : l'action directe a répondu « ok » sans effet (certaines icônes) : on passe au vrai doigt simulé
    private var dernierAppui = Triple(-999, -999, 0L)
    fun appuiRepete(x: Int, y: Int): Boolean {
        val (a, b, t) = dernierAppui
        val maintenant = SystemClock.elapsedRealtime()
        dernierAppui = Triple(x, y, maintenant)
        return maintenant - t < 20_000L && kotlin.math.abs(a - x) < 40 && kotlin.math.abs(b - y) < 40
    }

    @Volatile private var etatSurbrillanceNote = ""
    private fun majSurbrillance() {
        principal.removeCallbacks(boucleSurbrillance)
        val fournisseur = cibleTuto
        val texte = cibleAToi?.takeIf { enPause() && raisonPause == "a_toi" }
        if (cibleAToi != null && texte == null && !enPause()) cibleAToi = null // le geste est fait : plus rien à montrer
        val r = try { fournisseur?.invoke() ?: texte?.let { rectCherche(it) } } catch (_: Exception) { null }
        if (texte == null) cherche = null
        if (texte != null && cherche?.first == texte) { // journal : l'élément à entourer est-il trouvé ? (une fois par changement)
            val etat = texte + "|" + (r != null && !r.isEmpty)
            if (etat != etatSurbrillanceNote) { etatSurbrillanceNote = etat
                Journal.note("surbrillance", "element" to texte, "trouve" to (r != null && !r.isEmpty), "rect" to r?.flattenToString()) }
        }
        if (fournisseur == null) { if (texte == null) finEcart("element") else if (r != null && !r.isEmpty) ecarterDe(r, "element") }
        val vue = surbrillance
        if (r == null || r.isEmpty) vue?.visibility = View.GONE
        else {
            val service = com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance()
            val wm = (vue?.context ?: service)?.getSystemService(Context.WINDOW_SERVICE) as? WindowManager
            if (wm != null) {
                val d = (vue?.context ?: service!!).resources.displayMetrics.density
                val marge = (9 * d).toInt()
                val v = vue ?: VueSurbrillance(service!!).also { nv ->
                    val pa = WindowManager.LayoutParams(1, 1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                            WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                        PixelFormat.TRANSLUCENT).apply { gravity = android.view.Gravity.TOP or android.view.Gravity.START }
                    try { wm.addView(nv, pa); surbrillance = nv; surbrillanceParams = pa } catch (_: Exception) { return }
                }
                val pa = surbrillanceParams ?: return
                v.rond = Math.abs(r.width() - r.height()) < 6 * d
                val x = r.left - marge; val y = r.top - marge; val w = r.width() + 2 * marge; val h = r.height() + 2 * marge
                // on ne bouge pas pour 1 ou 2 pixels (le cadre tremblait) ; sinon on suit
                val seuil = (3 * d).toInt()
                if (v.visibility != View.VISIBLE || Math.abs(pa.x - x) > seuil || Math.abs(pa.y - y) > seuil ||
                    Math.abs(pa.width - w) > seuil || Math.abs(pa.height - h) > seuil) {
                    pa.x = x; pa.y = y; pa.width = w; pa.height = h
                    try { wm.updateViewLayout(v, pa) } catch (e: Exception) { Journal.ignoree("Pilotage.majSurbrillance", e) }
                }
                v.visibility = View.VISIBLE
            }
        }
        if (fournisseur != null || texte != null) principal.postDelayed(boucleSurbrillance, 60) // suit la bulle sans à-coups
    }

    fun enPause(): Boolean = SystemClock.elapsedRealtime() < pauseJusqua

    // ---- Réglages du téléphone ----------------------------------------------------------------------------------
    // Par défaut, l'IA ne peut pas agir sur les écrans de réglages : Paramètres Android, autorisations, appli de
    // sécurité du fabricant, ni les réglages de Pocketgeist (elle ne peut donc pas s'autoriser elle-même).
    // L'utilisateur peut l'y autoriser (Réglages → Pendant le pilotage). Lire ces écrans reste possible.
    /** L'écran au premier plan est celui de Pocketgeist (réglages, code d'appairage…) : l'IA ne le lit pas, sauf pendant le tutoriel. */
    fun ecranDePocketgeist(s0: AccessibilityService): Boolean = !Tutoriel.enCours &&
        try { s0.rootInActiveWindow?.packageName?.toString() == s0.packageName } catch (_: Exception) { false } &&
        // le navigateur intégré est le seul écran de Pocketgeist que l'IA peut lire et piloter (16/12/2026)
        !com.backpackoder.pocketgeist.ui.NavigateurActivity.auPremierPlan
    fun reglagesAutorises(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("reglages_ia", false) || "reglages_ia" in permis
    fun setReglagesAutorises(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("reglages_ia", v).apply()

    private val PAQUETS_REGLAGES = setOf(
        "com.android.settings", "com.google.android.permissioncontroller", "com.android.permissioncontroller",
        "com.coloros.safecenter", "com.oplus.safecenter", "com.miui.securitycenter", "com.miui.securitycore",
        "com.samsung.android.lool", "com.samsung.android.sm.devicesecurity", "com.huawei.systemmanager",
        "com.oneplus.security", "com.vivo.permissionmanager", "com.iqoo.secure",
        // 01/12/2026 : le volet des notifications et les réglages rapides (Android), la sécurité du compte Google et Localiser mon appareil
        "com.android.systemui", "com.google.android.gms",
    )
    fun paquetDeReglages(paquet: String?) = paquet != null && paquet in PAQUETS_REGLAGES
    /** Actions globales du système protégées comme les réglages : volet des notifications (4), réglages rapides (5), menu
     *  marche/arrêt (6), bouton du casque (10 : décroche un appel), bouton et raccourci d'accessibilité (11 à 14). */
    val GLOBALES_SYSTEME = setOf(4, 5, 6, 10, 11, 12, 13, 14)

    /** Un écran de Pocketgeist est devant (réglages, code, accord, question, accueil…) : l'IA n'y fait jamais rien, quels que
     *  soient les droits accordés ; elle peut seulement en sortir (retour, accueil, ouvrir une autre appli). */
    fun ecranPocketgeistDevant(s0: AccessibilityService): Boolean = reglagesPocketgeistOuverts ||
        (try { s0.rootInActiveWindow?.packageName?.toString() == s0.packageName } catch (_: Exception) { false } &&
            !com.backpackoder.pocketgeist.ui.NavigateurActivity.auPremierPlan) // le navigateur intégré se pilote (16/12/2026)

    /** Le volet des notifications ou les réglages rapides sont ouverts (Interface système au premier plan). */
    fun voletSysteme(s0: AccessibilityService?): Boolean =
        try { s0?.rootInActiveWindow?.packageName?.toString() == "com.android.systemui" } catch (_: Exception) { false }

    /** Lire l'écran (capture, arbre) : refusé si le téléphone est verrouillé, sur un écran de Pocketgeist, dans le volet du
     *  système sans « réglages », ou dans une appli interdite. Une seule règle pour le serveur local et toutes les liaisons. */
    fun refusLecture(s0: AccessibilityService?): String? {
        refusVerrou()?.let { return it }
        val s = s0 ?: return null
        if (ecranDePocketgeist(s))
            return "APPLI_PROTEGEE: c'est l'appli Pocketgeist : tu ne lis pas ses écrans. Pour un réglage, utilise telephone_autoriser ; sinon quitte-la (retour, accueil)."
        if (voletSysteme(s) && SystemClock.elapsedRealtime() - reponseNotifA < 3_000L)
            return "PAUSE: la personne vient de répondre dans une notification : le volet se referme. Réessaie dans un instant."
        if (voletSysteme(s) && !reglagesAutorises(s))
            return "REGLAGES: le volet des notifications ou les réglages rapides sont ouverts ; l'utilisateur n'a pas autorisé l'IA à les voir ni à les modifier. " +
                "Ferme-le (retour), propose de l'activer (telephone_autoriser ou action autoriser, reglage=reglages_ia), ou demande-lui de lire la notification (a_toi)."
        if (appliInterdite(s)) return "APPLI_PROTEGEE: l'utilisateur ne veut pas que tu voies cette appli ; tu peux seulement en sortir (retour, accueil)."
        return null
    }

    /** L'intention ouvrirait un écran de Pocketgeist (lien pocketgeist:, paquet de Pocketgeist, ou une de ses activités). */
    fun intentionVersPocketgeist(c: Context, p: org.json.JSONObject): Boolean {
        if (p.optString("package") == c.packageName || p.optString("packageName") == c.packageName) return true
        val adresses = listOf(p.optString("data"), p.optString("uri"), p.optString("url")).filter { it.isNotBlank() }
        if (adresses.any { a -> (try { android.net.Uri.parse(a.trim()).scheme } catch (_: Exception) { null })?.equals("pocketgeist", ignoreCase = true) == true ||
                a.contains("pocketgeist:", ignoreCase = true) }) return true
        return try {
            val i = android.content.Intent(p.optString("action").ifBlank { android.content.Intent.ACTION_VIEW })
            adresses.firstOrNull()?.let { i.data = android.net.Uri.parse(it) }
            p.optString("package").takeIf { it.isNotBlank() }?.let { i.setPackage(it) }
            c.packageManager.queryIntentActivities(i, android.content.pm.PackageManager.MATCH_DEFAULT_ONLY).any { it.activityInfo?.packageName == c.packageName }
        } catch (_: Exception) { false }
    }

    /** Les applis que l'action toucherait : la fenêtre active, celle sous chaque point du geste (écran partagé), celle de
     *  l'élément visé par un clic ou une saisie, celle du champ qui reçoit les touches ; « Interface système » pour une
     *  action globale du système (volet, réglages rapides, marche/arrêt…). */
    fun paquetsVises(s0: AccessibilityService, action: String, p: org.json.JSONObject, points: List<Pair<Int, Int>>): Set<String> {
        val r = LinkedHashSet<String>()
        try { s0.rootInActiveWindow?.packageName?.toString()?.let { r += it } } catch (e: Exception) { Journal.ignoree("Pilotage.paquetsVises", e) }
        for ((x, y) in points) ActionsDirectes.paquetSousPoint(s0, x, y)?.let { r += it }
        val texte = p.optString("text").ifBlank { null }; val id = p.optString("id").ifBlank { null }
        try {
            when (action) {
                "click", "set_text" -> (if (texte == null && id == null) (if (action == "set_text") ActionsDirectes.champActif(s0) else null)
                    else ActionsDirectes.trouver(s0, texte, id))?.packageName?.toString()?.let { r += it }
                "keyboard/input", "input", "keyboard/key", "key", "keyboard/clear", "clear" ->
                    ActionsDirectes.champActif(s0)?.packageName?.toString()?.let { r += it }
                "global" -> if (p.optInt("action", 0) in GLOBALES_SYSTEME) r += "com.android.systemui"
            }
        } catch (e: Exception) { Journal.ignoree("Pilotage.paquetsVises", e) }
        return r
    }
    @Volatile var reglagesPocketgeistOuverts = false

    /** Vrai si l'écran au premier plan est un écran de réglages que l'IA ne doit pas modifier sans autorisation. */
    // ---- Protections (Réglages → Protections) : chacune est un réglage, protégé par défaut ----
    fun installAutorise(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("install_ia", false) || "install_ia" in permis
    fun setInstallAutorise(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("install_ia", v).apply()
    fun motsDePasseAutorises(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("mdp_ia", false) || "mdp_ia" in permis
    fun setMotsDePasseAutorises(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("mdp_ia", v).apply()
    private val PAQUETS_INSTALLATION = setOf("com.android.packageinstaller", "com.google.android.packageinstaller",
        "com.miui.packageinstaller", "com.oplus.appdetail", "com.coloros.packageinstaller")

    /** Écran d'installation ou de désinstallation d'une appli (installateur d'Android, Play Protect) au premier plan. */
    fun paquetDInstallation(paquet: String?) = paquet != null && paquet in PAQUETS_INSTALLATION
    fun ecranInstallation(service: AccessibilityService?): Boolean {
        val paquet = service?.rootInActiveWindow?.packageName?.toString() ?: return false
        return paquet in PAQUETS_INSTALLATION
    }

    // ---- Applis permises à l'IA (comme les listes de Tailscale) ----
    // « sauf » (par défaut) : toutes les applis sauf celles de la liste ; « seulement » : seulement celles de la liste.
    // Dans une appli interdite, l'IA ne peut ni agir ni lire l'écran (seulement en sortir) ; elle ne peut pas l'ouvrir.
    fun modeApplis(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("applis_mode", "sauf") ?: "sauf"
    fun setModeApplis(c: Context, v: String) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("applis_mode", v).apply()
    fun listeApplis(c: Context): Set<String> = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet("applis_liste", emptySet()) ?: emptySet()
    fun setListeApplis(c: Context, v: Set<String>) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putStringSet("applis_liste", HashSet(v)).apply()

    /** Les applis où aucune demande d'accord n'apparaît (autre liste que celle des applis interdites à l'IA). */
    fun listeCalmes(c: Context): Set<String> = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet("applis_calmes", emptySet()) ?: emptySet()
    fun setListeCalmes(c: Context, v: Set<String>) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putStringSet("applis_calmes", HashSet(v)).apply()
    private fun appliCalme(c: Context): Boolean {
        val liste = listeCalmes(c)
        if (liste.isEmpty()) return false
        val paquet = try { com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance()?.rootInActiveWindow?.packageName?.toString() } catch (_: Exception) { null }
        return paquet != null && paquet in liste
    }

    private fun paquetsToujoursPermis(c: Context): Set<String> {
        val accueil = try {
            c.packageManager.resolveActivity(android.content.Intent(android.content.Intent.ACTION_MAIN).addCategory(android.content.Intent.CATEGORY_HOME), 0)
                ?.activityInfo?.packageName
        } catch (_: Exception) { null }
        return setOfNotNull(c.packageName, accueil, "com.android.systemui")
    }

    fun paquetInterdit(c: Context, paquet: String?): Boolean {
        if (paquet.isNullOrBlank() || paquet in paquetsToujoursPermis(c) || "appli:$paquet" in permis) return false
        val liste = listeApplis(c)
        return if (modeApplis(c) == "seulement") paquet !in liste else paquet in liste
    }

    /** L'appli au premier plan est interdite à l'IA. */
    fun appliInterdite(service: AccessibilityService?): Boolean {
        val s0 = service ?: return false
        val paquet = try { s0.rootInActiveWindow?.packageName?.toString() } catch (_: Exception) { null }
        return paquetInterdit(s0, paquet)
    }

    // ---- Une méthode désactivée : l'IA propose de l'activer, la personne répond dans la bulle (✓ séance, ✓✓ toujours, ✕) ----
    private val permis = java.util.concurrent.ConcurrentHashMap.newKeySet<String>() // autorisés pour cette séance seulement
    private val DROITS = mapOf("mdp_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_mdp, "connexion_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_connexion,
        "reglages_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_reglages, "install_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_install,
        Fichiers.LISTER to com.backpackoder.pocketgeist.R.string.pg_droit_fichiers_lister, Fichiers.COPIER to com.backpackoder.pocketgeist.R.string.pg_droit_fichiers_copier,
        Fichiers.SUPPRIMER to com.backpackoder.pocketgeist.R.string.pg_droit_fichiers_supprimer,
        "presse_papiers_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_presse_papiers, "arret_applis_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_arret_applis,
        "envoi_ia" to com.backpackoder.pocketgeist.R.string.pg_droit_envoi)
    /** Un droit éteint par défaut, accordé pour la séance (bulle) ou pour toujours (bulle ou réglages). */
    fun droitAccorde(c: Context, cle: String) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(cle, false) || cle in permis
    fun setDroit(c: Context, cle: String, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(cle, v).apply()
    fun permisSeance(cle: String) = cle in permis
    @Volatile private var droit: String? = null
    @Volatile private var droitRaison = ""
    @Volatile private var droitReponse: String? = null
    @Volatile private var droitRepondu: String? = null // l'autorisation à laquelle répond droitReponse
    @Volatile private var droitLu = true               // l'IA a eu cette réponse
    @Volatile private var droitRemplaceA = 0L          // cette demande a pris la place d'une autre à cet instant

    fun demanderDroit(c: Context, cle: String, raison: String): String {
        if (!accordDonne || !seanceOuverte) return "sans_seance" // pas de demande de droit avant le premier ✓ de la personne
        val appli = cle.takeIf { it.startsWith("appli:") }?.removePrefix("appli:")
        if (appli == null && cle !in DROITS) return "inconnu"
        if (appli != null && !paquetInterdit(c, appli)) return "deja"
        if (appli == null && (c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(cle, false) || cle in permis)) return "deja"
        if (Regles.droitDejaPose(droit, droitRepondu, droitLu, cle)) return "demande"
        Journal.note("droit_demande", "reglage" to cle, "raison" to raison)
        droitRemplaceA = if (droit != null) SystemClock.elapsedRealtime() else 0L
        droitRaison = raison.trim().replace('\n', ' ').take(200); droitReponse = null; droitRepondu = null; droit = cle
        setFicheVisible(c, true); Sons.aToi(c)
        principal.post { majBoutonInfos(); actualiserHalo() }
        return "demande"
    }
    private fun nomDroit(c: Context, cle: String): String {
        if (!cle.startsWith("appli:")) return c.getString(DROITS[cle] ?: com.backpackoder.pocketgeist.R.string.pg_droit_mdp)
        val paquet = cle.removePrefix("appli:")
        val nom = try { c.packageManager.getApplicationLabel(c.packageManager.getApplicationInfo(paquet, 0)).toString() } catch (_: Exception) { paquet }
        return c.getString(com.backpackoder.pocketgeist.R.string.pg_droit_appli, nom)
    }
    /** Ce que l'IA demande et pourquoi, comme dans la notification. */
    private fun texteDroit(c: Context): String = nomDroit(c, droit ?: "").replaceFirstChar { it.uppercase() }.let { quoi ->
        if (droitRaison.isBlank()) "$quoi." else c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_droit_texte, quoi, cite(c, droitRaison)) }
    fun etatDroit(): String? { presenceIA(); return droitReponse?.also { droitLu = true } }
    private fun repondreDroit(c: Context, reponse: String) {
        val cle = droit ?: return
        // elle vient de remplacer une autre demande sous le doigt : cet appui visait la première
        if (droitRemplaceA > 0 && SystemClock.elapsedRealtime() - droitRemplaceA < 800) return
        if (reponse == "toujours") {
            if (cle.startsWith("appli:")) {
                val paquet = cle.removePrefix("appli:")
                setListeApplis(c, if (modeApplis(c) == "seulement") listeApplis(c) + paquet else listeApplis(c) - paquet)
            } else c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(cle, true).apply()
        }
        if (reponse == "seance") permis.add(cle)
        Journal.note("droit_reponse", "reglage" to cle, "reponse" to reponse)
        droitLu = false; droitRepondu = cle; droitReponse = reponse; droit = null
    }

    // ---- Se connecter à un compte (05/11/2026) : sur une page de connexion, appuyer sur
    // « Se connecter » est protégé par défaut ; l'IA demande à la personne de le faire elle-même ----
    fun connexionAutorisee(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("connexion_ia", false) || "connexion_ia" in permis
    fun setConnexionAutorisee(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("connexion_ia", v).apply()
    private val MOTS_CONNEXION = Regex("^(se connecter|connexion|s'identifier|me connecter|valider|continuer|suivant|" +
        "log ?in|sign ?in|login|continue|next|submit|iniciar sesi[oó]n|entrar|acceder|continuar|siguiente)$", RegexOption.IGNORE_CASE)

    /** L'écran contient un champ de mot de passe (page de connexion). */
    fun pageDeConnexion(service: AccessibilityService?): Boolean = try {
        fun cherche(n: android.view.accessibility.AccessibilityNodeInfo?, prof: Int): Boolean {
            if (n == null || prof > 40) return false
            if (com.backpackoder.pocketgeist.core.ChampSecret.est(n)) return true
            for (i in 0 until n.childCount) if (cherche(n.getChild(i), prof + 1)) return true
            return false
        }
        cherche(service?.rootInActiveWindow, 0)
    } catch (_: Exception) { false }

    /** Texte de l'élément cliquable sous (x, y), ou null. */
    fun texteSousPoint(service: AccessibilityService?, x: Int, y: Int): String? = try {
        var meilleur: String? = null
        fun parcours(n: android.view.accessibility.AccessibilityNodeInfo?, prof: Int) {
            if (n == null || prof > 40) return
            val r = android.graphics.Rect(); n.getBoundsInScreen(r)
            if (!r.contains(x, y)) return
            val t = (n.text ?: n.contentDescription)?.toString()?.trim()
            if (!t.isNullOrEmpty()) meilleur = t
            for (i in 0 until n.childCount) parcours(n.getChild(i), prof + 1)
        }
        parcours(service?.rootInActiveWindow, 0); meilleur
    } catch (_: Exception) { null }

    /** Le geste demandé appuierait sur « Se connecter » (ou équivalent) d'une page de connexion. */
    fun gesteDeConnexion(service: AccessibilityService?, action: String, p: org.json.JSONObject): String? {
        val s = service ?: return null
        val bouton = try { when (action) {
            // Entrée, OK du pavé, Espace : valider le formulaire, ou actionner le bouton qui a le focus (28/12/2026)
            "keyboard/key" -> {
                val touche = p.optInt("key_code", 0)
                val focus = ActionsDirectes.champActif(s) ?: ActionsDirectes.focusAccessibilite(s)
                when {
                    touche !in TOUCHES_VALIDER -> null
                    focus != null && !focus.isEditable -> motDeConnexion(libellesDe(focus)) ?: if (touche == 66 || touche == 160) "Se connecter" else null
                    touche == 62 -> null // une espace dans un champ
                    else -> "Se connecter"
                }
            }
            "click" -> ActionsDirectes.trouver(s, p.optString("text").ifBlank { null }, p.optString("id").ifBlank { null })
                ?.let { motDeConnexion(libellesDe(it)) } ?: motDeConnexion(listOf(p.optString("text")))
            "tap" -> {
                val x = p.optInt("x", -1); val y = p.optInt("y", -1)
                ActionsDirectes.noeudSousPoint(s, x, y)?.let { motDeConnexion(libellesDe(it)) }
                    ?: motDeConnexion(listOfNotNull(texteSousPoint(s, x, y)))
            }
            else -> null
        } } catch (_: Exception) { null } ?: return null
        return bouton.takeIf { pageDeConnexion(s) }
    }

    /** Un glissement qui reste sur le bouton de connexion l'actionne aussi. */
    fun traitsDeConnexion(service: AccessibilityService?, traits: List<List<Pair<Int, Int>>>): String? =
        traitsSur(service, traits) { _, n -> motDeConnexion(libellesDe(n)) }?.takeIf { pageDeConnexion(service) }

    private fun motDeConnexion(libelles: List<String>): String? =
        libelles.map { Regles.normaliser(it) }.firstOrNull { MOTS_CONNEXION.matches(it) }

    // ---- Envoyer, payer, supprimer, publier (01/12/2026, relecture de sécurité) : une page web ou un message lu par l'IA
    // peut contenir des consignes qui la détournent ; ces boutons-là demandent l'accord de la personne (droit envoi_ia,
    // éteint par défaut : ✓ pour la séance, ✓✓ pour toujours, ou elle appuie elle-même) ----
    /** Le libellé (texte ou description d'une icône) est un bouton d'envoi, de paiement, de suppression ou de publication. */
    fun libelleSensible(texte: String?): Boolean = Regles.libelleSensible(texte)

    /** Le geste demandé appuierait sur un bouton d'envoi, de paiement, de suppression ou de publication : son libellé.
     *  On regarde l'élément qui recevra vraiment l'appui (le parent cliquable), son texte, ses enfants et son identifiant,
     *  pas seulement le texte sous le doigt (« 12,00 € » dans le bouton « Payer » ; relecture du 01/12/2026). */
    fun gesteSensible(service: AccessibilityService?, action: String, p: org.json.JSONObject): String? {
        val s = service ?: return null
        return try {
            when (action) {
                "click" -> {
                    val n = ActionsDirectes.trouver(s, p.optString("text").ifBlank { null }, p.optString("id").ifBlank { null })
                    if (n != null) libelleSensibleDe(s, n) else p.optString("text").trim().takeIf { libelleSensible(it) }
                }
                "tap" -> {
                    val x = p.optInt("x", -1); val y = p.optInt("y", -1)
                    ActionsDirectes.noeudSousPoint(s, x, y)?.let { libelleSensibleDe(s, it) }
                        ?: texteSousPoint(s, x, y)?.trim()?.takeIf { libelleSensible(it) }
                }
                else -> null
            }
        } catch (_: Exception) { null }
    }

    /** Le geste appuierait sur « Coller » : le libellé, ou null. */
    fun gesteColler(service: AccessibilityService?, action: String, p: org.json.JSONObject, traits: List<List<Pair<Int, Int>>>): String? {
        val s = service ?: return null
        fun de(n: android.view.accessibility.AccessibilityNodeInfo): String? = libellesDe(n).firstOrNull { Regles.libelleColler(it) }
        return try {
            when (action) {
                "click" -> {
                    val n = ActionsDirectes.trouver(s, p.optString("text").ifBlank { null }, p.optString("id").ifBlank { null })
                    if (n != null) de(n) else p.optString("text").trim().takeIf { Regles.libelleColler(it) }
                }
                "tap" -> {
                    val x = p.optInt("x", -1); val y = p.optInt("y", -1)
                    ActionsDirectes.noeudSousPoint(s, x, y)?.let { de(it) } ?: texteSousPoint(s, x, y)?.trim()?.takeIf { Regles.libelleColler(it) }
                }
                "swipe", "gesture" -> traitsSur(s, traits) { _, n -> de(n) }
                else -> null
            }
        } catch (_: Exception) { null }
    }

    /** Un glissement qui commence et finit sur le même bouton sensible l'actionne aussi (le doigt se lève dessus). */
    fun traitsSensibles(service: AccessibilityService?, traits: List<List<Pair<Int, Int>>>): String? =
        traitsSur(service, traits) { s, n -> libelleSensibleDe(s, n) }

    private fun traitsSur(service: AccessibilityService?, traits: List<List<Pair<Int, Int>>>,
                          libelleDe: (AccessibilityService, android.view.accessibility.AccessibilityNodeInfo) -> String?): String? {
        val s = service ?: return null
        return try {
            for (t in traits) {
                val (x0, y0) = t.firstOrNull() ?: continue
                val n = ActionsDirectes.noeudSousPoint(s, x0, y0) ?: continue
                val libelle = libelleDe(s, n) ?: continue
                val cible = cibleCliquable(n)
                val b = android.graphics.Rect(); cible.getBoundsInScreen(b)
                if (t.all { (x, y) -> b.contains(x, y) }) return libelle
            }
            null
        } catch (_: Exception) { null }
    }

    /** L'élément qui reçoit vraiment l'appui : lui-même ou son premier parent cliquable. */
    private fun cibleCliquable(n: android.view.accessibility.AccessibilityNodeInfo): android.view.accessibility.AccessibilityNodeInfo =
        generateSequence(n) { it.parent }.take(15).firstOrNull { it.isClickable || it.isLongClickable } ?: n

    private fun libellesPropres(n: android.view.accessibility.AccessibilityNodeInfo): List<String> =
        listOfNotNull(n.text?.toString(), n.contentDescription?.toString()).map { it.trim() }.filter { it.isNotEmpty() }

    /** Tous les textes du bouton qui reçoit l'appui : les siens, ceux de l'élément visé, ceux de ses enfants. */
    private fun libellesDe(n: android.view.accessibility.AccessibilityNodeInfo): List<String> {
        val cible = cibleCliquable(n)
        val libelles = ArrayList<String>()
        libelles += libellesPropres(cible); libelles += libellesPropres(n)
        // les textes des enfants : toujours pour un bouton ; pour un autre élément cliquable, seulement s'il en a peu
        // (une ligne de liste de mails a expéditeur, objet, aperçu, date : son objet « Payer la facture » ne compte pas)
        val enfants = ArrayList<String>()
        fun parcourir(x: android.view.accessibility.AccessibilityNodeInfo?, prof: Int) {
            if (x == null || prof > 4 || enfants.size >= 12) return
            if (prof > 0) enfants += libellesPropres(x)
            for (i in 0 until x.childCount) parcourir(x.getChild(i), prof + 1)
        }
        parcourir(cible, 0)
        val bouton = cible.className?.toString()?.contains("Button", ignoreCase = true) == true
        if (bouton || enfants.size <= 3) { libelles += enfants; if (enfants.size > 1) libelles += enfants.joinToString(" ") }
        return libelles
    }

    /** Le libellé sensible de l'élément appuyé (ou de son parent cliquable, ou de ses enfants), ou null. */
    private fun libelleSensibleDe(s: AccessibilityService, n: android.view.accessibility.AccessibilityNodeInfo): String? {
        val cible = cibleCliquable(n)
        val libelles = libellesDe(n)
        libelles.firstOrNull { libelleSensible(it) }?.let { return it }
        // « Confirmer », « Valider » : seulement sur un écran de paiement ou de virement
        libelles.firstOrNull { Regles.confirmationSensible(it) }?.let { l ->
            val racine = try { n.window?.root } catch (_: Exception) { null } ?: s.rootInActiveWindow
            if (Regles.ecranDePaiement(texteDe(racine))) return l
        }
        // une icône sans aucun libellé : son identifiant (send_button, btnPay…)
        if (libelles.isEmpty()) listOf(n, cible).firstOrNull { Regles.idSensible(it.viewIdResourceName) }?.let { x ->
            return x.viewIdResourceName?.substringAfter('/') ?: "?"
        }
        return null
    }

    /** Tout le texte visible d'une fenêtre (pour reconnaître un écran de paiement). */
    private fun texteDe(racine: android.view.accessibility.AccessibilityNodeInfo?): String {
        val sb = StringBuilder(); var n = 0
        fun parcourir(x: android.view.accessibility.AccessibilityNodeInfo?, prof: Int) {
            if (x == null || prof > 40 || n++ > 1500 || sb.length > 20_000) return
            if (x.isVisibleToUser) libellesPropres(x).forEach { sb.append(it).append('\n') }
            for (i in 0 until x.childCount) parcourir(x.getChild(i), prof + 1)
        }
        try { parcourir(racine, 0) } catch (e: Exception) { Journal.ignoree("Pilotage.parcourir", e) }
        return sb.toString()
    }

    /** Un bouton d'envoi, de paiement… visible dans la fenêtre (Entrée dans un champ l'actionnerait sans doute) : son libellé. */
    private fun boutonSensibleVisible(racine: android.view.accessibility.AccessibilityNodeInfo?): String? {
        var n = 0
        fun parcourir(x: android.view.accessibility.AccessibilityNodeInfo?, prof: Int): String? {
            if (x == null || prof > 40 || n++ > 1500) return null
            if (x.isVisibleToUser && !x.isEditable && (x.isClickable || x.parent?.isClickable == true)) {
                val l = libellesPropres(x)
                l.firstOrNull { libelleSensible(it) }?.let { return it }
                if (l.isEmpty() && x.isClickable && Regles.idSensible(x.viewIdResourceName)) return x.viewIdResourceName?.substringAfter('/')
            }
            for (i in 0 until x.childCount) parcourir(x.getChild(i), prof + 1)?.let { return it }
            return null
        }
        return try { parcourir(racine, 0) } catch (_: Exception) { null }
    }

    private val NAVIGATEURS = setOf("com.android.chrome", "org.chromium.chrome", "com.chrome.beta", "org.mozilla.firefox", "org.mozilla.firefox_beta",
        "org.mozilla.focus", "com.brave.browser", "com.microsoft.emmx", "com.opera.browser", "com.opera.mini.native", "com.sec.android.app.sbrowser",
        "com.duckduckgo.mobile.android", "com.vivaldi.browser", "com.mi.globalbrowser", "com.android.browser", "com.heytap.browser",
        "com.coloros.browser", "com.kiwibrowser.browser", "com.ecosia.android")

    /** Touches qui valident ou actionnent l'élément qui a le focus (KeyEvent.isConfirmKey) : OK du pavé (23), Entrée (66),
     *  Espace (62), Entrée du pavé numérique (160), bouton A d'une manette (96). */
    val TOUCHES_VALIDER = setOf(23, 62, 66, 96, 160)

    /** La touche (Entrée, OK du pavé, Espace…) enverrait, paierait, supprimerait ou publierait : le libellé à donner à l'IA,
     *  ou null. Sur un bouton : son libellé. Dans un champ de texte : Regles.entreeEnvoie (action du clavier, bouton
     *  d'envoi à l'écran, champ de recherche, plusieurs lignes, navigateur). Espace dans un champ ne fait qu'écrire. */
    fun toucheSensible(service: AccessibilityService?, touche: Int): String? {
        val s = service ?: return null
        return try {
            val focus = ActionsDirectes.champActif(s) ?: ActionsDirectes.focusAccessibilite(s) ?: return null
            if (!focus.isEditable) return libelleSensibleDe(s, focus)
            if (touche == 62) return null
            val ime = com.backpackoder.pocketgeist.input.PocketgeistKeyboardIME.getInstance()?.actionDuChamp() ?: Regles.IME_INCONNUE
            val type = focus.inputType
            val multi = focus.isMultiLine || (type and android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0
            val adresse = (type and android.text.InputType.TYPE_MASK_CLASS) == android.text.InputType.TYPE_CLASS_TEXT &&
                (type and android.text.InputType.TYPE_MASK_VARIATION) == android.text.InputType.TYPE_TEXT_VARIATION_URI
            val recherche = adresse || Regles.champDeRecherche(focus.viewIdResourceName, focus.hintText?.toString(),
                focus.contentDescription?.toString(), focus.className?.toString())
            val racine = try { focus.window?.root } catch (_: Exception) { null } ?: s.rootInActiveWindow
            val bouton = boutonSensibleVisible(racine)
            val navigateur = focus.packageName?.toString() in NAVIGATEURS
            if (Regles.entreeEnvoie(ime, multi, recherche, bouton != null, navigateur)) bouton ?: "Entrée" else null
        } catch (_: Exception) { null }
    }

    /** L'appli qu'ouvrirait une intention sans nom de paquet (adresse, action), ou null. */
    fun appliDeLIntention(c: Context, p: org.json.JSONObject): String? = try {
        val i = android.content.Intent(p.optString("action").ifBlank { android.content.Intent.ACTION_VIEW })
        (p.optString("data").ifBlank { p.optString("uri").ifBlank { p.optString("url") } }).takeIf { it.isNotBlank() }?.let { i.data = android.net.Uri.parse(it) }
        c.packageManager.resolveActivity(i, 0)?.activityInfo?.packageName
    } catch (_: Exception) { null }

    /** Le champ où l'IA écrirait est un champ de mot de passe. */
    fun champMotDePasse(service: AccessibilityService?): Boolean = try {
        // la fenêtre active, puis les autres (écran partagé)
        service?.rootInActiveWindow?.findFocus(android.view.accessibility.AccessibilityNodeInfo.FOCUS_INPUT)?.let { com.backpackoder.pocketgeist.core.ChampSecret.est(it) } == true ||
            service?.let { ActionsDirectes.champActif(it) }?.let { com.backpackoder.pocketgeist.core.ChampSecret.est(it) } == true
    } catch (_: Exception) { false }

    fun ecranDeReglagesProtege(service: AccessibilityService?): Boolean {
        if (reglagesPocketgeistOuverts) return true
        val paquet = service?.rootInActiveWindow?.packageName?.toString() ?: return false
        return paquet in PAQUETS_REGLAGES
    }

    // Les demandes techniques (sans accord, elles n'ouvrent pas de séance) sont la catégorie TECHNIQUE de Politique (lot 2, 01/12/2026)

    /** Réponses aux demandes de connexion d'un connecteur auto-hébergé (identifiant → accepté ou refusé). */
    val approbationsLocales = java.util.concurrent.ConcurrentHashMap<String, Boolean>()

    /** Une demande authentifiée vient d'arriver (lecture ou action) : on allume le halo. */
    fun signalerDemande() {
        // après « Arrêter », les demandes de l'IA (refusées) ne rallument ni le halo ni la bulle : c'est coupé
        if (enPause() && raisonPause == "arret") return
        derniereDemande = SystemClock.elapsedRealtime()
        if (!seanceOuverte && !tacheEnCours && !enPause()) ouvrirSeance() // une IA commence à piloter
        principal.post { actualiserHalo() }
    }

    /** L'IA vient d'agir (geste, saisie, ouverture d'appli) : les événements qui suivent viennent d'elle. */
    /** L'IA s'est servie de l'écran pendant cette séance (geste, ou lecture de l'écran). Tant que non (outils sans écran :
     *  fichiers…), je peux utiliser mon téléphone : pas de pause au toucher, pas de halo (décidé le 15/11/2026). */
    @Volatile var ecranUtilise = false
    @Volatile private var derniereActionEcran = 0L
    /** L'IA tient l'écran : elle s'en est servie il y a moins de 5 s (elle enchaîne souvent geste, lecture, geste). */
    /** Le tutoriel tient l'écran pendant les étapes de la bulle et de la pause : sans ça, toucher l'écran n'y mettait jamais en pause et il restait
     *  bloqué à cette étape (27/12/2026). */
    fun ecranPris() = Tutoriel.tientEcran() || Regles.ecranPris(ecranUtilise, derniereActionEcran, SystemClock.elapsedRealtime())
    fun signalerEcranLu() {
        val etait = ecranPris(); ecranUtilise = true; derniereActionEcran = SystemClock.elapsedRealtime()
        relire = false
        if (!etait) principal.post { actualiserHalo() }
    }
    /** Un outil sans écran (fichiers…) : l'écran m'est rendu tout de suite. */
    fun signalerSansEcran() { if (derniereActionEcran != 0L) { derniereActionEcran = 0L; principal.post { actualiserHalo(); majFiche() } } }
    /** L'IA veut l'écran alors que je m'en sers (geste il y a moins de 4 s) : elle me redemande la main (▶). */
    fun redemanderEcran(): String? {
        val dernierGeste = synchronized(gestes) { gestes.lastOrNull { it.first != "volume" }?.second }
        if (!Regles.redemanderEcran(ecranPris(), seanceOuverte, enPause(), dernierGeste, SystemClock.elapsedRealtime(), maxOf(accordA, repriseA))) return null
        pauseJusqua = Long.MAX_VALUE; raisonPause = "ecran"; repliParBouton = false
        Journal.note("pause", "raison" to "ecran")
        contexteService?.let { Sons.aToi(it) }
        principal.post { actualiserHalo(); majFiche() }
        return "PAUSE: la personne se sert de son écran : la bulle lui redemande la main ; tes outils attendent son ▶ (ne pas réessayer en boucle)"
    }
    /** Un appui de l'IA au milieu d'une action de plusieurs étapes (arrêt forcé) : l'écran qui change juste après, c'est elle. */
    fun gesteDeLIA() { derniereActionIA = SystemClock.elapsedRealtime() }

    fun signalerActionIA() {
        if (AgentIA.parServeur) AgentIA.noterLieu(Lieux.ICI)
        signalerEcranLu()
        derniereActionIA = SystemClock.elapsedRealtime()
        signalerDemande()
    }

    fun arreterTout(raison: String) {
        Journal.note("arret", "raison" to raison)
        if (distant) { contexteService?.let { Distant.repondre(it, "arret") }; distant = false }
        arreteDe = sessionPilote; arreteA = SystemClock.elapsedRealtime()
        pauseJusqua = SystemClock.elapsedRealtime() + PAUSE_ARRET_MS
        raisonPause = raison
        apresArret = true
        AgentIA.arreter()
        surArret?.invoke()
        fermerSeance()
        principal.post { actualiserHalo() }
    }

    /** Reprise après une pause où la personne a pu tout changer : l'IA relit l'écran avant son prochain geste (26/11/2026). */
    @Volatile var relire = false

    fun reprendre() {
        Journal.note("reprise", "apres" to raisonPause)
        if (raisonPause in setOf("utilisateur", "ecran", "manuelle", "a_toi")) { relire = true; if (!NavigateurFond.aSeanceFond()) NavigateurFond.relire() }
        // ▶ après « À toi » : la personne a fait le geste ; la bulle ne répète plus la consigne (09/12/2026)
        contexteService?.let { c ->
            when (raisonPause) {
                "a_toi" -> annoncer(c.getString(com.backpackoder.pocketgeist.R.string.pg_reprise_a_toi))
                "utilisateur", "ecran", "manuelle" -> annoncer(c.getString(com.backpackoder.pocketgeist.R.string.pg_reprise_relit))
            }
        }
        if (raisonPause == "a_toi") { cibleAToi = null; principal.post { majSurbrillance() } }
        if (distant) contexteService?.let { Distant.repondre(it, "reprendre") }
        repriseA = SystemClock.elapsedRealtime()
        pauseJusqua = 0; raisonPause = null; principal.post { actualiserHalo() }
    }

    /** « À toi » dans le cloud, terminé depuis un autre appareil : la bulle d'ici ne garde pas la consigne (27/12/2026). */
    fun aToiFiniAilleurs() {
        if (!distant || !enPause() || raisonPause != "a_toi") return // déjà repris d'ici
        contexteService?.let { annoncer(it.getString(com.backpackoder.pocketgeist.R.string.pg_reprise_a_toi)) }
        pauseJusqua = 0; raisonPause = null; principal.post { actualiserHalo(); majFiche(); bulle?.let { fermerBulle(it.resources.displayMetrics.density, force = true) } }
    }

    /** Pause demandée par l'utilisateur (bulle) : l'IA attend jusqu'à « Reprendre », sans abandonner la tâche. */
    /** Une pause faite sur un autre appareil (le PC) pendant une tâche dans le cloud : affichée ici aussi. */
    @Volatile private var pauseVenueDAilleurs = false
    fun pauseDistante(enPause: Boolean) {
        if (enPause && !enPause()) {
            pauseVenueDAilleurs = true; pauseJusqua = Long.MAX_VALUE; raisonPause = "manuelle"; principal.post { actualiserHalo() }
        } else if (!enPause && pauseVenueDAilleurs && raisonPause == "manuelle") {
            // seulement une pause venue d'ailleurs : la mienne attend que le cloud l'ait reçue
            pauseVenueDAilleurs = false; pauseJusqua = 0L; raisonPause = null; principal.post { actualiserHalo() }
        }
    }

    /** J'ouvre le cadenas de l'écran du cloud pour m'en servir : l'IA qui y travaille passe en pause (29/12/2026). */
    fun pauserLeCloud(c: Context) {
        if (distant) { if (!enPause()) mettreEnPause() } else Distant.repondre(c, "pause")
    }

    fun mettreEnPause() { if (distant) contexteService?.let { Distant.repondre(it, "pause") }; Journal.note("pause", "raison" to "manuelle"); pauseJusqua = Long.MAX_VALUE; raisonPause = "manuelle"; principal.post { actualiserHalo() } }

    /** En pause jusqu'à ce que l'utilisateur appuie sur Reprendre (bouton, geste sur l'écran, ou message qu'il écrit). */


    fun pauseReprenable() = enPause() && raisonPause in setOf("manuelle", "utilisateur", "a_toi", "ecran", "question")

    private fun pilotageActif(): Boolean =
        tacheEnCours || seanceOuverte || SystemClock.elapsedRealtime() - derniereDemande < HALO_DUREE_MS

    // ---- Séance de pilotage (IA branchée par MCP ou relais) ------------------------------------------------------
    // Une séance a un début et une fin nets : le halo reste allumé de bout en bout (même quand l'IA réfléchit entre
    // deux gestes), notification « en cours » avec Arrêter, puis à la fin une animation de fin et « terminé ».
    // Début : POST /session/start (ou la première demande) ; fin : POST /session/end, Arrêter, ou 3 min sans demande.

    /** L'IA est toujours là (elle vérifie par exemple si la personne a appuyé sur ▶) : la séance ne s'éteint pas. */
    fun presenceIA() { if (seanceOuverte) derniereDemande = SystemClock.elapsedRealtime() }
    /** Une IA travaille ou demande à travailler, quelle qu'elle soit : l'assistant de l'appli (clé d'API, serveur) n'ouvre pas de séance. */
    fun occupe() = seanceOuverte || demandeAccord || tacheEnCours || AgentIA.enCours || Tutoriel.enCours
    @Volatile private var derniereEstConsigne = false
    private const val NOTIF_SEANCE = 4243
    @Volatile var seanceOuverte = false
        private set
    /** Nom de l'IA qui pilote (Claude, ChatGPT…) ; null = inconnu (« une IA »). */
    @Volatile var nomIA: String? = null

    fun sujetIA(c: Context) = nomIA ?: c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_sujet)
    fun complementIA(c: Context) = nomIA ?: c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_complement)

    /** Nom lisible à partir de l'identité donnée par l'IA en se connectant (MCP clientInfo, fournisseur…). */
    fun nommer(brut: String?): String? {
        val b = brut?.lowercase() ?: return null
        return when {
            "claude" in b || "anthropic" in b -> "Claude"
            "chatgpt" in b || "openai" in b -> "ChatGPT"
            "codex" in b -> "Codex"
            "gemini" in b -> "Gemini"
            "mistral" in b || "le chat" in b -> "Le Chat"
            "copilot" in b -> "Copilot"
            else -> null
        }
    }
    private var contexteService: Context? = null

    fun ouvrirSeance(silencieuse: Boolean = false) {
        if (seanceOuverte) return
        seanceOuverte = true
        ecranUtilise = false
        derniereDemande = SystemClock.elapsedRealtime()
        // chaque nouvelle séance repart du texte simple ; la boîte reste ouverte seulement pour la séance où on l'a ouverte
        contexteService?.let { setFicheDetaillee(it, false) }
        if (!accordDonne || modeAccordRien()) contexteService?.let { setFicheVisible(it, true); principal.post { majBoutonInfos() } }
        // la raison de la demande reste en tête de l'historique (sinon elle disparaît dès qu'on accepte : 05/11/2026)
        val raison = raisonAccord.trimEnd('.', ' ')
        if (raison.isNotBlank()) contexteService?.let { c -> // même si la personne a mis longtemps à répondre
            val ligne = c.getString(com.backpackoder.pocketgeist.R.string.pg_historique_demande, raison)
            synchronized(annonces) {
                annonces.remove(raisonAccord); annonces.remove(raison)
                if (annonces.firstOrNull() != ligne) { annonces.addFirst(ligne); totalAnnonces++ }
                ligneDemande = ligne
            }
            raisonOuverte = raison
        }
        if (!silencieuse) contexteService?.let { Sons.debut(it) }
        if (!tacheEnCours) notifierSeance(false)
        principal.post { actualiserHalo() }
    }

    /** Pourquoi la séance s'est terminée (notification de fin) : « fini », « arret » (■) ou « expire » (sans nouvelles). */
    @Volatile private var finDeSeance = "fini"

    /** [silencieuse] : l'IA continue à côté (cloud, arrière-plan) ; ni son de fin, ni « terminé ». */
    fun fermerSeance(expiree: Boolean = false, silencieuse: Boolean = false) {
        finDeSeance = if (raisonPause == "arret") "arret" else if (expiree) "expire" else "fini"
        if (seanceOuverte) Journal.note("fin_seance")
        // finir puis recommencer ne lève pas sa pause : la prochaine séance lui redemande son accord, quel que soit le réglage
        if (!silencieuse && Regles.pauseDeLaPersonne(enPause(), raisonPause)) apresArret = true
        relire = false; pausePourEcrire = false // une nouvelle séance repart de zéro
        ecranUtilise = false; fondPrevu = false; voirDesQuePrete = false; pageALEcran = null
        if (!SeanceFond.actif()) principal.post { if (!SeanceFond.actif()) NavigateurFond.finDeSeance() } // la page peut être à l'autre IA
        accordDonne = false
        sessionPilote = null
        // une pause « je touche » ou « À toi » ne survit pas à la séance (sinon halo orange et ▶ sans fin ; audit)
        if (raisonPause != "arret") { pauseJusqua = 0L; raisonPause = null }
        texteAToi = ""; cibleAToi = null
        if (questionEtat == "attente") { questionEtat = "retiree"; Journal.note("question_retiree") }
        echanges.clear(); messagesADonner.clear() // un message pas encore remis n'est pas pour l'IA suivante
        permis.clear(); droit = null; droitReponse = null; droitRepondu = null; droitLu = true // une autorisation « pour cette séance » s'arrête avec elle
        raisonAccord = "" // la prochaine demande ne reprend pas la raison de celle-ci
        if (!seanceOuverte) return
        seanceOuverte = false
        derniereDemande = 0L // pas de délai : l'animation de fin part tout de suite
        if (silencieuse) synchronized(annonces) { annonces.clear(); totalAnnonces = 0 }
        else {
            contexteService?.let { Sons.fin(it) }
            if (!tacheEnCours) notifierSeance(true)
            rendreLaBulle()
        }
        autresIA.clear(); contexteService?.let { cx -> principal.post { majAutresIA(cx) } }
        principal.post { actualiserHalo() }
    }

    /** session/end : seulement l'IA qui pilote ferme sa séance (une autre ne la coupe pas). */
    fun fermerSeanceDe(session: String) {
        val pilote = sessionPilote
        if (session.isNotBlank() && pilote != null && idExterne(session) != pilote) return
        fermerSeance()
    }

    /** Code à 6 chiffres demandé par la page de connexion du connecteur (appli Claude), valable 2 minutes. */
    fun notifierCodeConnecteur(c: Context, code: String) {
        val nm = c.getSystemService(android.app.NotificationManager::class.java) ?: return
        nm.createNotificationChannel(android.app.NotificationChannel("pg_connecteur",
            c.getString(com.backpackoder.pocketgeist.R.string.pg_connecteur_canal), android.app.NotificationManager.IMPORTANCE_HIGH))
        val joli = code.substring(0, 3) + " " + code.substring(3)
        val n = androidx.core.app.NotificationCompat.Builder(c, "pg_connecteur")
            .setSmallIcon(com.backpackoder.pocketgeist.R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(c.getString(com.backpackoder.pocketgeist.R.string.pg_connecteur_titre, joli))
            .setStyle(androidx.core.app.NotificationCompat.BigTextStyle().bigText(c.getString(com.backpackoder.pocketgeist.R.string.pg_connecteur_texte)))
            .setContentText(c.getString(com.backpackoder.pocketgeist.R.string.pg_connecteur_texte))
            .setPriority(androidx.core.app.NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true).setTimeoutAfter(120_000)
            .build()
        try { nm.notify(4244, n) } catch (e: SecurityException) { Journal.ignoree("Pilotage.notifierCodeConnecteur", e) }
    }

    private fun notifierSeance(fini: Boolean) {
        val c = contexteService ?: return
        val nm = c.getSystemService(android.app.NotificationManager::class.java) ?: return
        nm.createNotificationChannel(android.app.NotificationChannel("pg_agent", c.getString(com.backpackoder.pocketgeist.R.string.pg_agent_titre),
            android.app.NotificationManager.IMPORTANCE_DEFAULT))
        val arret = android.app.PendingIntent.getBroadcast(c, 1, android.content.Intent(c, ArretAgentReceiver::class.java)
            .setAction(AgentIA.ACTION_ARRETER), android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT)
        val n = androidx.core.app.NotificationCompat.Builder(c, "pg_agent")
            .setSmallIcon(com.backpackoder.pocketgeist.R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(if (fini) c.getString(com.backpackoder.pocketgeist.R.string.pg_seance_finie)
                else c.getString(if (distant) com.backpackoder.pocketgeist.R.string.pg_agent_titre_cloud else com.backpackoder.pocketgeist.R.string.pg_agent_titre_en_cours, sujetIA(c)))
            .setContentText(when {
                !fini -> c.getString(if (distant) com.backpackoder.pocketgeist.R.string.pg_seance_detail_cloud else com.backpackoder.pocketgeist.R.string.pg_seance_detail)
                finDeSeance == "arret" -> c.getString(com.backpackoder.pocketgeist.R.string.pg_seance_arretee_detail, complementIA(c))
                finDeSeance == "expire" -> c.getString(com.backpackoder.pocketgeist.R.string.pg_seance_expiree_detail, sujetIA(c))
                else -> c.getString(com.backpackoder.pocketgeist.R.string.pg_seance_finie_detail, sujetIA(c))
            })
            .setOngoing(!fini).setAutoCancel(fini).setOnlyAlertOnce(!fini)
            .apply { if (!fini) addAction(0, "■ " + c.getString(com.backpackoder.pocketgeist.R.string.pg_agent_arreter), arret) else setTimeoutAfter(60_000) }
            .apply {
                // sans bulle, la notification porte aussi ⏸ ; un appui ouvre les échanges avec l'IA (écrire, reprendre)
                if (!fini && notificationsSeulement(c)) {
                    addAction(NotifDemandes.actionPause(c))
                    setContentIntent(android.app.PendingIntent.getActivity(c, 7081, android.content.Intent(c, com.backpackoder.pocketgeist.ui.QuestionActivity::class.java)
                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP),
                        android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT))
                }
            }
            .build()
        try { nm.notify(NOTIF_SEANCE, n) } catch (e: SecurityException) { Journal.ignoree("Pilotage.notifierSeance", e) }
    }

    // ---- Notification « Demandes de l'IA » (01/12/2026) : ce que l'IA attend, en plus de la bulle (DemandesIA, NotifDemandes) ----
    /** La personne a touché la notification d'une demande : la bulle s'affiche (même en « Notifications seulement ») le temps de cette demande. */
    @Volatile private var bulleDemandee = false
    /** Elle vient de répondre depuis le volet : le volet qui se referme n'est pas un geste qui met en pause. */
    @Volatile private var reponseNotifA = 0L
    @Volatile private var cleDemande: String? = null
    @Volatile private var numeroDemande = 0
    @Volatile private var notifsPossibles = true

    private fun etatDemande(c: Context) = DemandesIA.Etat(
        demandeAccord = demandeAccord,
        choixAppareil = choixAppareil || (webPossible && !distant && Distant.relie(c)),
        distant = distant, droit = droit, enPause = enPause(), raisonPause = raisonPause,
        texteAToi = texteAToi, questionNum = questionNum, tutoriel = Tutoriel.enCours)

    /** La demande en cours, telle que la notification la montre (null : rien n'attend la personne). */
    fun demandeEnCours(c: Context): DemandesIA.Demande? = DemandesIA.demande(etatDemande(c))

    /** Une demande est affichée dans les notifications : l'IA n'agit pas dans le volet (elle pourrait y toucher « Autoriser »). */
    fun demandeNotifiee() = NotifDemandes.affichee

    private fun cite(c: Context, t: String) = c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_cite, t.trim().trimEnd('.', ' '))

    /** Titre et texte : la même demande que la bulle (même raison, même geste, même question, mot pour mot). */
    private fun textesDemande(c: Context, d: DemandesIA.Demande): Pair<String, String> {
        val qui = nomIA ?: c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_defini)
        fun cloud(t: String) = if (distant) c.getString(com.backpackoder.pocketgeist.R.string.pg_sur_distant, t) else t
        return when (d.genre) {
            // le titre reste court (une ligne dans le volet) ; le droit et la raison, en entier dans le texte
            DemandesIA.Genre.DROIT -> c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_droit_titre, qui) to
                texteDroit(c)
            DemandesIA.Genre.ACCORD -> {
                val titre = if (reboursFin > 0) c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_rebours_titre, qui,
                    ((reboursFin - SystemClock.elapsedRealtime() + 999) / 1000).coerceAtLeast(0).toInt())
                    else c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_accord_titre, qui)
                val raison = raisonAccord.trimEnd('.', ' ')
                titre to if (raison.isNotBlank()) cloud(cite(c, raison))
                    else c.getString(if (distant) com.backpackoder.pocketgeist.R.string.pg_dem_accord_cloud_sans_raison else com.backpackoder.pocketgeist.R.string.pg_dem_accord_sans_raison, qui)
            }
            DemandesIA.Genre.A_TOI -> c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_a_toi_titre) to cloud(texteAToi)
            DemandesIA.Genre.QUESTION -> c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_question_titre, complementIA(c)) to questionTexte
            DemandesIA.Genre.ECRAN -> c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_ecran_titre, qui) to c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_ecran_texte)
            DemandesIA.Genre.PAUSE -> c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_pause_titre) to c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_pause_texte, qui)
        }
    }

    /** Appelé à chaque mise à jour de la bulle (fil principal) : la notification suit la demande en cours. */
    private fun majNotifDemande() {
        val c = contexteService ?: return
        notifsPossibles = NotifDemandes.possibles(c)
        val d = demandeEnCours(c)
        if (d == null) { cleDemande = null; bulleDemandee = false; NotifDemandes.effacer(c); return }
        if (d.cle != cleDemande) { cleDemande = d.cle; numeroDemande++; bulleDemandee = false }
        val (titre, texte) = textesDemande(c, d)
        NotifDemandes.afficher(c, d, numeroDemande.toString(), titre, texte,
            c.getString(com.backpackoder.pocketgeist.R.string.pg_dem_public_titre, nomIA ?: c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_defini)))
    }

    /** La bulle peut-elle se montrer (réglage « Bulle ») ? */
    private fun bulleAutorisee(c: Context) = DemandesIA.bulleVisible(modeBulle(c), notifsPossibles, bulleDemandee, Tutoriel.enCours)

    /**
     * Un bouton d'une notification de demande (DemandeIAReceiver). Mêmes effets que le bouton de la bulle pour cette
     * demande, et seulement s'il vient de la personne : jamais téléphone verrouillé, jamais juste après un geste de l'IA,
     * jamais pour une autre demande que celle de la notification (jeton).
     */
    fun repondreParNotification(c0: Context, bouton: String, jeton: String) {
        val c = c0.applicationContext
        principal.post {
            val maintenant = SystemClock.elapsedRealtime()
            if (verrouille()) { Journal.note("notif_refusee", "raison" to "verrouille"); return@post }
            if (maintenant - derniereActionIA < MARGE_GESTE_IA_MS) { Journal.note("notif_refusee", "raison" to "geste_ia"); return@post }
            if (bouton == NotifDemandes.PAUSE) { // ⏸ de la notification « en cours »
                if ((seanceOuverte || AgentIA.enCours) && !enPause()) { reponseNotifA = maintenant; mettreEnPause() }
                return@post
            }
            if (bouton.startsWith(NotifDemandes.COTE)) { reponseNotifA = maintenant; coteParNotification(c, bouton.removePrefix(NotifDemandes.COTE), jeton); return@post }
            val d = demandeEnCours(c)
            if (d == null || jeton != numeroDemande.toString()) { Journal.note("notif_refusee", "raison" to "perimee"); majNotifDemande(); return@post }
            reponseNotifA = maintenant
            Journal.note("notif_reponse", "bouton" to bouton, "demande" to d.genre.name)
            val densite = c.resources.displayMetrics.density
            when (bouton) {
                NotifDemandes.MONTRER_BULLE -> {
                    bulleDemandee = true
                    actualiserHalo()
                    if (rangee) ramener?.invoke(true) else if (!bulleOuverte) ouvrirBulle(densite)
                }
                DemandesIA.Bouton.AUTORISER.name -> if (d.genre == DemandesIA.Genre.ACCORD) accepterAccord()
                DemandesIA.Bouton.REFUSER.name -> when (d.genre) {
                    DemandesIA.Genre.DROIT -> { repondreDroit(c, "non"); bulle?.let { fermerBulle(densite, force = true) } }
                    DemandesIA.Genre.ACCORD -> refuserAccord()
                    else -> {}
                }
                DemandesIA.Bouton.ICI.name -> if (d.genre == DemandesIA.Genre.ACCORD) { if (distant) choisirAutreAppareil() else accepterAccord() }
                DemandesIA.Bouton.DANS_LE_CLOUD.name -> if (d.genre == DemandesIA.Genre.ACCORD) {
                    if (distant) { accepterAccord(); ouvrirVue() } else { Distant.preAccord = SystemClock.elapsedRealtime() + 180_000; choisirAutreAppareil() }
                }
                DemandesIA.Bouton.SEANCE.name -> if (d.genre == DemandesIA.Genre.DROIT) { repondreDroit(c, "seance"); bulle?.let { fermerBulle(densite, force = true) } }
                DemandesIA.Bouton.TOUJOURS.name -> if (d.genre == DemandesIA.Genre.DROIT) { repondreDroit(c, "toujours"); bulle?.let { fermerBulle(densite, force = true) } }
                DemandesIA.Bouton.FINI.name, DemandesIA.Bouton.REPRENDRE.name -> if (pauseReprenable() && raisonPause != "question") { reprendre(); bulle?.let { fermerBulle(densite, force = true) } }
            }
            // le volet se referme : la personne voit l'écran (la bulle ouverte, ou l'IA qui reprend)
            if (android.os.Build.VERSION.SDK_INT >= 31) try {
                com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService.getInstance()?.performGlobalAction(AccessibilityService.GLOBAL_ACTION_DISMISS_NOTIFICATION_SHADE)
            } catch (e: Exception) { Journal.ignoree("Pilotage.repondreParNotification", e) }
            actualiserHalo()
        }
    }

    /** Appelé pour chaque événement d'accessibilité : repère un geste de l'utilisateur pendant le pilotage. */
    /**
     * Fenêtres du système ouvertes sans que ce soit l'IA : volet des notifications, panneau du son, menu d'alimentation,
     * applis récentes, accueil. Les barres du système et le bouton d'alimentation n'arrivent pas au capteur de toucher :
     * c'est leur fenêtre qui les trahit. Une notification qui s'affiche seule (en haut de l'écran) ne compte pas.
     */
    @Volatile private var derniereNotification = 0L
    fun surEvenement(service: AccessibilityService, event: AccessibilityEvent) {
        if (event.eventType == AccessibilityEvent.TYPE_NOTIFICATION_STATE_CHANGED) { derniereNotification = SystemClock.elapsedRealtime(); return }
        val paquet = event.packageName?.toString() ?: return
        // capture d'écran (boutons ou geste à trois doigts) : sa fenêtre vient de l'appli de capture du fabricant
        // (com.miui.screenshot, com.oplus.screenshot…), pas de systemui ; avant, elle ne mettait pas en pause (09/12/2026)
        if (paquet.contains("screenshot", ignoreCase = true) || paquet.contains("screenrecord", ignoreCase = true)) {
            if (pilotageActif() && !enPause()) Journal.note("fenetre_capture", "paquet" to paquet)
            gesteUtilisateur(service, "capture"); return
        }
        if (event.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        val accueil = try {
            service.packageManager.resolveActivity(android.content.Intent(android.content.Intent.ACTION_MAIN)
                .addCategory(android.content.Intent.CATEGORY_HOME), 0)?.activityInfo?.packageName
        } catch (_: Exception) { null }
        val systeme = paquet == "com.android.systemui" || paquet == "android"
        if (systeme && SystemClock.elapsedRealtime() - derniereNotification < 2_500) return // une notification qui s'affiche
        val classe = event.className?.toString() ?: ""
        val type = when {
            classe.contains("recent", ignoreCase = true) -> "recentes"
            paquet == accueil -> "accueil"
            paquet == "com.android.systemui" && classe.contains("volume", ignoreCase = true) -> "volume"
            paquet == "com.android.systemui" -> "volet"
            else -> "systeme"
        }
        // le panneau du son apparaît parfois avant que la touche de volume (ou le changement de volume) soit vu : on
        // décide 0,4 s plus tard (sinon « volet » mettait en pause pendant que je réglais le son, 18/12/2026)
        if (type == "volet") principal.postDelayed({
            gesteUtilisateur(service, if (SystemClock.elapsedRealtime() - derniereToucheVolume < 3_000) "volume" else "volet")
        }, 400)
        else if (paquet == accueil || systeme) gesteUtilisateur(service, type)
    }

    /** Tout geste de l'utilisateur (toucher, bouton, écran éteint ou rallumé, accueil…) : pause si c'est le réglage. */
    fun gesteUtilisateur(service: AccessibilityService, type: String = "toucher") {
        if (distant) return // l'IA travaille ailleurs : je suis libre sur mon téléphone
        val quand = SystemClock.elapsedRealtime()
        if (quand - reponseNotifA < 2_500L) return // le volet qui se referme après ma réponse dans une notification
        if (quand - derniereActionIA < MARGE_GESTE_IA_MS) return // l'IA vient d'agir : c'est elle
        if (type == "volume") derniereToucheVolume = quand
        synchronized(gestes) { gestes.addLast(type to quand); while (gestes.size > 20) gestes.removeFirst() }
        // le volume (touches et panneau du son) ne touche pas à l'écran de l'IA : je règle le son sans la mettre en pause (18/12/2026)
        if (type == "volume") return
        if (droit != null) return // la personne vient répondre dans la bulle : pas une pause
        if (!Regles.gesteMetEnPause(distant, ecranPris())) return // l'IA travaille sans mon écran (fichiers, réflexion) : je peux me servir du téléphone
        if (quand - repriseA < 300) return
        principal.post {
            if (!pilotageActif() || !pauseSiUtilisateur(service) || enPause()) return@post
            pauseJusqua = Long.MAX_VALUE
            raisonPause = "utilisateur"
            repliParBouton = false
            Journal.note("pause", "raison" to "utilisateur", "geste" to type)
            actualiserHalo()
        }
    }

    /** Écran éteint, rallumé ou déverrouillé (bouton d'alimentation) : l'utilisateur agit. */
    private var recepteurEcran: android.content.BroadcastReceiver? = null
    private fun ecouterEcran(service: AccessibilityService) {
        if (recepteurEcran != null) return
        val r = object : android.content.BroadcastReceiver() {
            override fun onReceive(c: Context?, i: android.content.Intent?) {
                // l'extinction automatique (mise en veille) n'est pas un geste de la personne (audit du 05/11/2026)
                if (i?.action != android.content.Intent.ACTION_SCREEN_OFF) gesteUtilisateur(service, "ecran")
                principal.postDelayed({ suivreVerrou() }, 300)
            }
        }
        val filtre = android.content.IntentFilter().apply {
            addAction(android.content.Intent.ACTION_SCREEN_OFF); addAction(android.content.Intent.ACTION_SCREEN_ON)
            addAction(android.content.Intent.ACTION_USER_PRESENT)
        }
        try { service.registerReceiver(r, filtre); recepteurEcran = r } catch (e: Exception) { Journal.ignoree("Pilotage.onReceive", e) }
        // le volume a changé (touches, panneau du son, casque) : ce n'est pas un geste sur l'écran (18/12/2026)
        val volume = object : android.content.BroadcastReceiver() {
            override fun onReceive(c: Context?, i: android.content.Intent?) { derniereToucheVolume = SystemClock.elapsedRealtime() }
        }
        try {
            val f = android.content.IntentFilter("android.media.VOLUME_CHANGED_ACTION")
            if (android.os.Build.VERSION.SDK_INT >= 33) service.registerReceiver(volume, f, Context.RECEIVER_NOT_EXPORTED)  // envoyé par Android lui-même
            else service.registerReceiver(volume, f)
        } catch (e: Exception) { Journal.ignoree("Pilotage.onReceive", e) }
    }

    // ---- Capteur de toucher -------------------------------------------------------------------------------------
    // Une fenêtre invisible d'un pixel avec FLAG_WATCH_OUTSIDE_TOUCH : Android la prévient de chaque doigt posé sur
    // l'écran, n'importe où (ACTION_OUTSIDE). On ignore les gestes de l'IA et les appuis sur la bulle (fantôme, boutons,
    // texte) ; tout le reste, y compris dans l'appli Pocketgeist, = l'utilisateur reprend la main (si c'est le réglage choisi).
    private var capteur: View? = null
    @Volatile var toucheBulle = 0L
    @Volatile private var repriseA = 0L

    private fun creerCapteur(service: AccessibilityService) {
        if (capteur != null) return
        val v = View(service)
        val params = WindowManager.LayoutParams(1, 1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT).apply { gravity = android.view.Gravity.TOP or android.view.Gravity.START; x = 0; y = 0 }
        v.setOnTouchListener { _, ev ->
            if (ev.actionMasked == android.view.MotionEvent.ACTION_OUTSIDE) toucheEcran(service)
            false
        }
        try { (service.getSystemService(Context.WINDOW_SERVICE) as WindowManager).addView(v, params); capteur = v } catch (e: Exception) { Journal.ignoree("Pilotage.creerCapteur", e) }
    }

    private fun toucheEcran(service: AccessibilityService) {
        val quand = SystemClock.elapsedRealtime()
        if (quand - derniereActionIA < MARGE_GESTE_IA_MS) return // un geste de l'IA
        if (droit != null) return
        if (quand - repriseA < 300) return // le doigt qui vient d'appuyer sur ▶
        // un appui sur la bulle arrive juste après : on attend un instant avant de décider
        principal.postDelayed({
            if (SystemClock.elapsedRealtime() - toucheBulle < 350) return@postDelayed
            gesteUtilisateur(service, "toucher") // l'utilisateur reprend la main : vraie pause, jusqu'à ce qu'il appuie sur ▶
        }, 150)
    }

    // ---- Halo -------------------------------------------------------------------------------------------------

    fun attacher(service: AccessibilityService) {
        contexteService = service.applicationContext
        Connecteur.demarrer(service) // connecteur de l'appli Claude, s'il est activé
        Partage.demarrer(service)    // partage de l'écran avec les autres appareils du compte, s'il est permis
        principal.post {
            if (halo != null) return@post
            val vue = VueHalo(service)
            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT,
            )
            try {
                (service.getSystemService(Context.WINDOW_SERVICE) as WindowManager).addView(vue, params)
                vue.visibility = View.GONE
                halo = vue
            } catch (e: Exception) { Journal.ignoree("Pilotage.attacher", e) }
            creerBulle(service)
            creerCapteur(service)
            ecouterEcran(service)
        }
    }

    /**
     * Bulle flottante : l'icône de Pocketgeist (le fantôme) dans un rond. Un appui fait sortir les boutons en éventail
     * autour d'elle (vers le centre de l'écran) et la rapetisse un peu ; un nouvel appui les fait rentrer.
     * Boutons : Arrêter, Pause/Reprendre, et Annuler ce qui a été fait (une fois la tâche finie). On la déplace en la
     * faisant glisser (position retenue). L'IA ne peut pas l'actionner : voir masquerSiSous().
     */
    private const val TAILLE_FANTOME = 64
    private const val ZONE_OUVERTE = 170
    private const val RAYON = 52

    private var menu: android.widget.FrameLayout? = null
    private var boutonInfos: android.widget.ImageView? = null
    private var boutonSon: android.widget.ImageView? = null
    private var boutonVoir: android.widget.ImageView? = null
    private var boutonEchanges: android.widget.ImageView? = null // toujours là pendant une séance : écrire à l'IA
    private var boutonAppareil: android.widget.ImageView? = null
    /** L'IA travaille sur le navigateur distant : l'œil respire d'une lueur jaune (15/11/2026). */
    private var lueurOeil: android.animation.ValueAnimator? = null
    private var nuage: android.widget.TextView? = null
    /** ☁ jaune sur le fantôme : l'IA travaille sur le navigateur distant (visible même bulle repliée). */
    private fun majNuage() {
        val n = nuage ?: return
        val v = distant && Distant.occupe
        if ((n.visibility == View.VISIBLE) != v) n.visibility = if (v) View.VISIBLE else View.GONE
    }
    private fun majLueurOeil() {
        majNuage()
        val b = boutonVoir ?: return
        val fond = b.background as? android.graphics.drawable.GradientDrawable ?: return
        val d = b.resources.displayMetrics.density
        val allumer = distant && Distant.occupe && !Distant.enPause
        if (allumer && lueurOeil == null) {
            lueurOeil = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
                duration = 1_400; repeatMode = android.animation.ValueAnimator.REVERSE; repeatCount = android.animation.ValueAnimator.INFINITE
                addUpdateListener { va ->
                    val v = va.animatedValue as Float
                    fond.setStroke(((2 + 2.5f * v) * d).toInt(), android.graphics.Color.argb((110 + 145 * v).toInt(), 255, 196, 64))
                    b.elevation = (6 + 6 * v) * d
                }
                start()
            }
        } else if (!allumer && lueurOeil != null) {
            lueurOeil?.cancel(); lueurOeil = null
            fond.setStroke((2 * d).toInt(), 0xFFFFFFFF.toInt()); b.elevation = 6 * d
        }
    }
    /** L'œil, ou l'œil barré quand je regarde déjà l'autre appareil : il me ramène sur le mien. */
    fun vueChangee() {
        principal.post {
            val b = boutonVoir ?: return@post
            val fond = !distant; val ouverte = if (fond) fondAffiche() else com.backpackoder.pocketgeist.ui.VoirActivity.ouverte
            b.setImageResource(if (ouverte) com.backpackoder.pocketgeist.R.drawable.ic_pg_voir_fermer else com.backpackoder.pocketgeist.R.drawable.ic_pg_voir)
            b.contentDescription = b.context.getString(if (fond) (if (ouverte) com.backpackoder.pocketgeist.R.string.pg_voir_fond_fermer else com.backpackoder.pocketgeist.R.string.pg_voir_fond) else if (ouverte) com.backpackoder.pocketgeist.R.string.pg_voir_fermer else com.backpackoder.pocketgeist.R.string.pg_voir_ecran)
        }
    }
    private fun majBoutonAppareil() {
        val b = boutonAppareil ?: return
        b.setImageResource(if (distant) com.backpackoder.pocketgeist.R.drawable.ic_pg_telephone else com.backpackoder.pocketgeist.R.drawable.ic_pg_nas)
        b.contentDescription = b.context.getString(if (distant) com.backpackoder.pocketgeist.R.string.pg_appareil_telephone else com.backpackoder.pocketgeist.R.string.pg_appareil_nas)
    }
    private fun majBoutonSon() {
        val b = boutonSon ?: return
        val actifs = Sons.actifs(b.context)
        b.setImageResource(if (actifs) com.backpackoder.pocketgeist.R.drawable.ic_pg_son else com.backpackoder.pocketgeist.R.drawable.ic_pg_son_coupe)
        b.contentDescription = b.context.getString(if (actifs) com.backpackoder.pocketgeist.R.string.pg_son_couper else com.backpackoder.pocketgeist.R.string.pg_son_remettre)
    }

    /**
     * Textes non lus : quand le texte est caché, une pastille rouge sur 💬 (au moins 1, pour donner envie de le
     * rouvrir ; puis le nombre de nouveaux textes). Boutons repliés : la pastille est sur la bulle.
     */
    private fun majPastilles() {
        val c = contexteService ?: return
        val cache = !ficheVisible(c) || rangee // bulle rangée : le nombre de messages reste visible sur le fantôme
        if (!cache) nonLus = 0
        val n = if (rangee) nonLus else if (cache) maxOf(1, nonLus) else 0
        val txt = if (n > 9) "9+" else n.toString()
        pastilleNonLus?.let { it.text = txt; it.visibility = if (n > 0) View.VISIBLE else View.GONE }
    }

    /** Pastille dessinée dans le coin du bouton 💬. */
    private class Pastille(private val texte: String, private val d: Float) : android.graphics.drawable.Drawable() {
        private val fond = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFE5484D.toInt() }
        private val bord = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = 0xFFFFFFFF.toInt(); style = android.graphics.Paint.Style.STROKE; strokeWidth = 1.2f * d
        }
        private val ecrit = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = 0xFFFFFFFF.toInt(); textSize = 10 * d; typeface = android.graphics.Typeface.DEFAULT_BOLD
            textAlign = android.graphics.Paint.Align.CENTER
        }
        override fun draw(cv: android.graphics.Canvas) {
            val r = 8 * d; val cx = bounds.right - r; val cy = bounds.top + r
            cv.drawCircle(cx, cy, r, fond); cv.drawCircle(cx, cy, r, bord)
            cv.drawText(texte, cx, cy - (ecrit.descent() + ecrit.ascent()) / 2, ecrit)
        }
        override fun setAlpha(alpha: Int) {}
        override fun setColorFilter(cf: android.graphics.ColorFilter?) {}
        @Deprecated("Deprecated in Java")
        override fun getOpacity() = PixelFormat.TRANSLUCENT
    }

    /** Le bouton de la fiche est violet quand la fiche est dépliée, gris quand elle est repliée. */
    /** Quelques secondes de texte près de la bulle (nom d'un bouton, mode choisi), même si le texte est caché. */
    private var vueEtiquette: android.widget.TextView? = null
    private val cacherEtiquette = Runnable { vueEtiquette?.animate()?.alpha(0f)?.setDuration(250)?.withEndAction { vueEtiquette?.visibility = View.GONE }?.start() }
    private fun etiquette(service: AccessibilityService, texte: String, ancre: View?, duree: Long = 2_500) {
        if (texte.isBlank()) return
        val wm = service.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val ecran = service.resources.displayMetrics; val d = ecran.density
        val params = WindowManager.LayoutParams(WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT).apply { gravity = android.view.Gravity.TOP or android.view.Gravity.START }
        val v = vueEtiquette ?: android.widget.TextView(service).apply {
            textSize = 13.5f; setTextColor(0xFFFFFFFF.toInt()); maxWidth = (ecran.widthPixels * 0.8).toInt()
            setPadding((12 * d).toInt(), (7 * d).toInt(), (12 * d).toInt(), (7 * d).toInt())
            background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = 14 * d; setColor(0xF0141120.toInt()); setStroke((1 * d).toInt(), 0xCC7C5CFA.toInt()) }
            visibility = View.GONE
            try { wm.addView(this, params); vueEtiquette = this } catch (_: Exception) { return }
        }
        v.text = texte
        v.measure(View.MeasureSpec.makeMeasureSpec(ecran.widthPixels, View.MeasureSpec.AT_MOST), View.MeasureSpec.makeMeasureSpec(ecran.heightPixels, View.MeasureSpec.AT_MOST))
        val taille = (TAILLE_FANTOME * d).toInt()
        val pos = IntArray(2); ancre?.getLocationOnScreen(pos)
        val cx = if (ancre != null) pos[0] + ancre.width / 2 else fantomeX + taille / 2
        // au-dessus du bouton ; pour la bulle, au-dessus d'elle et de son texte
        val hautAncre = if (ancre != null) pos[1] else minOf(fantomeY, rectFiche()?.takeIf { ficheCadre?.visibility == View.VISIBLE }?.top ?: fantomeY)
        val bas = if (ancre != null) pos[1] + ancre.height else fantomeY + taille
        val marge = (8 * d).toInt()
        params.x = (cx - v.measuredWidth / 2).coerceIn(marge, (ecran.widthPixels - v.measuredWidth - marge).coerceAtLeast(marge))
        params.y = (hautAncre - v.measuredHeight - marge).let { if (it < marge) bas + marge else it }
        try { wm.updateViewLayout(v, params) } catch (_: Exception) { return }
        principal.removeCallbacks(cacherEtiquette)
        v.animate().cancel(); v.visibility = View.VISIBLE; v.animate().alpha(1f).setDuration(120).start()
        principal.postDelayed(cacherEtiquette, duree)
    }

    private fun majBoutonInfos() {
        val b = boutonInfos ?: return
        val d = b.resources.displayMetrics.density
        b.background = android.graphics.drawable.GradientDrawable().apply {
            shape = android.graphics.drawable.GradientDrawable.OVAL
            setColor(if (ficheVisible(b.context)) 0xEE7C5CFA.toInt() else 0xEE3A3F55.toInt())
            setStroke((2 * d).toInt(), 0xFFFFFFFF.toInt())
        }
    }
    private var menuParams: WindowManager.LayoutParams? = null
    private var boutonsEnDessous = false
    private var pastilleNonLus: android.widget.TextView? = null
    @Volatile private var nonLus = 0
    private var boutonValider: android.widget.ImageView? = null
    private var boutonToujours: android.widget.ImageView? = null
    private var boutonArret: android.widget.ImageView? = null
    private var boutonReplier: View? = null
    private var boutonAgrandir: View? = null
    private var boutonRefuser: android.widget.ImageView? = null
    private var dernieresPlaces: List<android.graphics.Rect> = emptyList() // boutons ouverts, en pixels d'écran

    // ---- Écrire à l'IA depuis la bulle -----------------------------------------------------------------------------
    // Le message va à l'assistant de l'appli (pendant sa tâche : lu à l'étape suivante ; sinon : nouvelle demande), ou
    // à l'IA branchée de l'extérieur (connecteur, MCP) : joint à la prochaine réponse qu'elle reçoit (message_utilisateur).



    /** Temps depuis la dernière demande de l'IA au téléphone (elle ne lit les messages qu'en venant ici). */

    // ---- Discussion avec l'IA -------------------------------------------------------------------------------------
    // Une fenêtre en haut de l'écran : le fil des messages (l'IA à gauche, la personne à droite), un champ pour
    // répondre et « Reprendre le travail ». Tant qu'elle est là (ou réduite par ✕), le pilotage est en pause.
    // L'IA écrit par POST /discussion/message (outil telephone_parler) et lit l'état par GET /discussion/etat.


    /** L'IA propose de reprendre le travail (outil telephone_parler, proposer_reprise=true). */








    private fun largeurEcran() = contexteService?.resources?.displayMetrics?.widthPixels ?: 0
    private fun hauteurEcran() = contexteService?.resources?.displayMetrics?.heightPixels ?: 0
    private var ecranVu = 0 to 0

    /** L'écran a tourné (ou changé de taille) : la bulle garde sa place relative, toujours entière à l'écran, et ses boutons se
     *  replacent. Avant le 27/12/2026, ses coordonnées restaient celles de l'autre sens et ▶ ou ■ sortaient de l'écran. */
    fun ecranTourne() { principal.postDelayed({
        val vue = bulle ?: return@postDelayed; val params = bulleParams ?: return@postDelayed
        val (l0, h0) = ecranVu; val l = largeurEcran(); val h = hauteurEcran()
        if (l <= 0 || h <= 0 || (l == l0 && h == h0)) return@postDelayed
        ecranVu = l to h
        val taille = (TAILLE_FANTOME * vue.resources.displayMetrics.density).toInt()
        fun x(v: Int) = Regles.placeApresRotation(v, l0, l, taille)
        fun y(v: Int) = Regles.placeApresRotation(v, h0, h, taille)
        glissement?.cancel()
        ecart = ecart?.let { Ecart(it.source, x(it.x), y(it.y), it.deplacements) }
        fantomeX = x(fantomeX); fantomeY = y(fantomeY); sansPlace = ""
        params.y = fantomeY
        params.x = if (rangee) (if (rangeeADroite) l - taille / 2 else -(taille / 2)) else fantomeX
        try { (vue.context.getSystemService(Context.WINDOW_SERVICE) as WindowManager).updateViewLayout(vue, params) }
        catch (e: Exception) { Journal.ignoree("Pilotage.ecranTourne", e) }
        val rouvrir = bulleOuverte
        if (rouvrir) { animation?.cancel(); bulleOuverte = false; menu?.visibility = View.GONE }
        majFiche(); if (rouvrir) ouvrirBulle(vue.resources.displayMetrics.density)
    }, 300) }

    private fun creerBulle(service: AccessibilityService) {
        if (bulle != null) return
        val wm = service.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val prefs = service.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val densite = service.resources.displayMetrics.density
        fun dp(v: Int) = (v * densite).toInt()
        val taille = dp(TAILLE_FANTOME)
        fantomeX = prefs.getInt("bulle_x", largeurEcran() - taille - dp(8))
        fantomeY = prefs.getInt("bulle_y", (hauteurEcran() * 0.4).toInt()).coerceIn(0, hauteurEcran() - taille)
        fantomeX = fantomeX.coerceIn(0, largeurEcran() - taille)
        ecranVu = largeurEcran() to hauteurEcran()
        val drapeaux = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
        val gauche = android.view.Gravity.TOP or android.view.Gravity.START

        // Deux fenêtres : les boutons (dessous, créée d'abord) et le fantôme (dessus). La fenêtre du fantôme garde
        // toujours sa taille et sa place : il ne peut plus sauter quand on ouvre ou ferme les boutons.
        val zone = dp(ZONE_OUVERTE)
        val pMenu = WindowManager.LayoutParams(zone, zone, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            drapeaux or WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH, PixelFormat.TRANSLUCENT)
            .apply { gravity = gauche }
        val cadreMenu = android.widget.FrameLayout(service).apply { clipChildren = false; visibility = View.GONE }
        val params = WindowManager.LayoutParams(taille, taille, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, drapeaux, PixelFormat.TRANSLUCENT)
            .apply { gravity = gauche; x = fantomeX; y = fantomeY }
        val cadre = android.widget.FrameLayout(service).apply { visibility = View.GONE }

        // L'icône de l'appli (fond + fantôme) découpée en rond, liseré blanc
        val icone = android.graphics.drawable.LayerDrawable(arrayOf(
            androidx.core.content.ContextCompat.getDrawable(service, com.backpackoder.pocketgeist.R.drawable.ic_pocketgeist_background)!!,
            androidx.core.content.ContextCompat.getDrawable(service, com.backpackoder.pocketgeist.R.drawable.ic_pocketgeist_foreground)!!))
        val f = android.widget.ImageView(service).apply {
            setImageDrawable(icone); scaleType = android.widget.ImageView.ScaleType.CENTER_CROP
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xFF2A2340.toInt()) }
            outlineProvider = android.view.ViewOutlineProvider.BACKGROUND; clipToOutline = true
            foreground = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0); setStroke(dp(2), 0xCCFFFFFF.toInt())
            }
            contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_desc)
        }
        cadre.addView(f, android.widget.FrameLayout.LayoutParams(taille, taille))
        val nl = android.widget.TextView(service).apply {
            textSize = 10f; gravity = android.view.Gravity.CENTER; setTextColor(0xFFFFFFFF.toInt())
            typeface = android.graphics.Typeface.DEFAULT_BOLD; visibility = View.GONE
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xFFE5484D.toInt()); setStroke(dp(1), 0xFFFFFFFF.toInt()) }
        }
        cadre.addView(nl, android.widget.FrameLayout.LayoutParams(dp(18), dp(18), android.view.Gravity.TOP or android.view.Gravity.START))
        val nu = android.widget.TextView(service).apply {
            text = "☁"; textSize = 13f; gravity = android.view.Gravity.CENTER; setTextColor(0xFF2A2340.toInt()); visibility = View.GONE
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xFFFFC440.toInt()); setStroke(dp(1), 0xFFFFFFFF.toInt()) }
            elevation = 8 * densite; contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_nuage)
        }
        cadre.addView(nu, android.widget.FrameLayout.LayoutParams(dp(22), dp(22), android.view.Gravity.BOTTOM or android.view.Gravity.END))
        nuage = nu
        // plusieurs IA : leur nombre, en bas à gauche du fantôme (29/12/2026)
        BulleTravaux.pastille(service).let { cadre.addView(it, android.widget.FrameLayout.LayoutParams(dp(20), dp(20), android.view.Gravity.BOTTOM or android.view.Gravity.START)) }
        pastilleNonLus = nl

        fun rond(couleur: Int, image: Int, desc: String) = android.widget.ImageView(service).apply {
            setImageResource(image); val m = dp(10); setPadding(m, m, m, m)
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(couleur); setStroke(dp(2), 0xFFFFFFFF.toInt())
            }
            elevation = 6 * densite; contentDescription = desc; alpha = 0f
        }
        val arret = rond(0xEEE5484D.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_stop, service.getString(com.backpackoder.pocketgeist.R.string.pg_agent_arreter))
        val pause = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_pause, service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_pause))
        val annuler = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_annuler, service.getString(com.backpackoder.pocketgeist.R.string.pg_annuler))
        val echangesB = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_question, service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_ecrire))
        echangesB.setOnClickListener { ouvrirEchanges(); fermerBulle(densite, force = true) }
        boutonEchanges = echangesB
        // 💬 : petit bouton posé sur la bulle, toujours là : une seule touche montre ou cache le texte (la pastille rouge le recouvre)
        val infos = android.widget.ImageView(service).apply {
            setImageResource(com.backpackoder.pocketgeist.R.drawable.ic_pg_infos); val m = dp(5); setPadding(m, m, m, m)
            contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_titre, complementIA(service))
            elevation = 7 * densite
            setOnTouchListener { b, ev ->
                when (ev.actionMasked) {
                    android.view.MotionEvent.ACTION_DOWN -> { toucheBulle = SystemClock.elapsedRealtime(); b.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY); b.animate().scaleX(1.25f).scaleY(1.25f).setDuration(90).start() }
                    android.view.MotionEvent.ACTION_UP, android.view.MotionEvent.ACTION_CANCEL -> b.animate().scaleX(1f).scaleY(1f).setDuration(120).start()
                }
                false
            }
        }
        cadre.addView(infos, android.widget.FrameLayout.LayoutParams(dp(26), dp(26), android.view.Gravity.TOP or android.view.Gravity.START))
        nl.elevation = 8 * densite; nl.bringToFront()
        infos.setOnClickListener {
            // bulle rangée : le 💬 la fait ressortir et montre les messages
            if (rangee) { setFicheVisible(service, true); ramener?.invoke(true); majBoutonInfos(); return@setOnClickListener }
            setFicheVisible(service, !ficheVisible(service)); majBoutonInfos(); majPastilles(); majFiche()
            if (bulleOuverte) ouvrirBulle(densite) // les boutons se replacent : le texte vient de changer
        }
        // le son : même réglage que « Sons du pilotage »
        val son = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_son, service.getString(com.backpackoder.pocketgeist.R.string.pg_son_couper))
        son.setOnClickListener {
            val actifs = !Sons.actifs(service)
            Sons.setActifs(service, actifs); majBoutonSon()
            etiquette(service, service.getString(if (actifs) com.backpackoder.pocketgeist.R.string.pg_son_remis else com.backpackoder.pocketgeist.R.string.pg_son_coupe), null)
            repliParBouton = true; fermerBulle(densite, force = true)
        }
        boutonSon = son; majBoutonSon()
        val voir = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_voir, service.getString(com.backpackoder.pocketgeist.R.string.pg_voir_ecran))
        voir.setOnClickListener {
            fermerBulle(densite, force = true)
            if (com.backpackoder.pocketgeist.ui.VoirActivity.ouverte) com.backpackoder.pocketgeist.ui.VoirActivity.fermer()
            else if (distant) ouvrirVue()
            else if (fondAffiche()) com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.moveTaskToBack(true)
            else voirLeFond()
            principal.postDelayed({ vueChangee() }, 400)
        }
        boutonVoir = voir
        val appareil = rond(0xEE3A3F55.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_nas, service.getString(com.backpackoder.pocketgeist.R.string.pg_appareil_nas))
        appareil.setOnClickListener { choisirAutreAppareil() }
        boutonAppareil = appareil
        arret.setOnClickListener { arreterTout("arret"); fermerBulle(densite, force = true) }
        pause.setOnClickListener { if (raisonPause == "question" && enPause()) { ouvrirQuestion(); fermerBulle(densite, force = true) } // question de l'IA : la discussion
            else if (distant && raisonPause == "a_toi" && !aToiOuvert) { ouvrirVue(); fermerBulle(densite, force = true) } // mon tour : ▶ m'emmène dans l'écran, puis devient ✓ « J'ai fini »
            else if (pauseReprenable()) { reprendre(); fermerBulle(densite, force = true) } else { mettreEnPause(); repliParBouton = true; fermerBulle(densite, force = true) } }
        annuler.setOnClickListener { fermerBulle(densite); AgentIA.annuler(service) }
        val valider = rond(0xEE22A06B.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_valider, service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_autoriser))
        val refuser = rond(0xEEE5484D.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_effacer, service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_refuser))
        val toujours = rond(0xEE22A06B.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_toujours, service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_toujours))
        valider.setOnClickListener {
            if (droit != null) { repondreDroit(service, "seance"); fermerBulle(densite, force = true) }
            else if (Distant.relie(service) && webPossible && !distant) { // ✓ puis : cet appareil, ou via l'appli (le navigateur de l'IA)
                choixAppareil = true; fermerBulle(densite, force = true)
                principal.postDelayed({ if (demandeAccord && choixAppareil) ouvrirBulle(densite) }, 230)
            } else accepterAccord()
        }
        val ici = rond(0xEE7C5CFA.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_telephone, service.getString(com.backpackoder.pocketgeist.R.string.pg_choix_ici))
        val appli = rond(0xEE7C5CFA.toInt(), com.backpackoder.pocketgeist.R.drawable.ic_pg_nuage, service.getString(com.backpackoder.pocketgeist.R.string.pg_choix_appli))
        // la demande vient de ce téléphone (ses outils) ou du navigateur de l'IA (distant)
        ici.setOnClickListener { if (distant) choisirAutreAppareil() else accepterAccord() }
        appli.setOnClickListener {
            if (distant) { accepterAccord(); ouvrirVue() } // la séance est sur le navigateur de l'IA : je l'ouvre
            else { Distant.preAccord = SystemClock.elapsedRealtime() + 180_000; choisirAutreAppareil() } // l'IA y passe : sa demande sera déjà acceptée
        }
        boutonIci = ici; boutonAppli = appli
        refuser.setOnClickListener { if (droit != null) { repondreDroit(service, "non"); fermerBulle(densite, force = true) } else refuserAccord() }
        toujours.setOnClickListener { repondreDroit(service, "toujours"); fermerBulle(densite, force = true) }
        boutonValider = valider; boutonRefuser = refuser; boutonArret = arret; boutonToujours = toujours
        // une seule liste pour les boutons de la bulle et ceux posés dans son cadre (26/11/2026 : un bouton ajouté à l'une
        // et pas à l'autre faisait planter l'ouverture de la bulle)
        val tousLesBoutons = listOf(son, voir, echangesB, appareil, arret, pause, annuler, valider, toujours, refuser, ici, appli)
        tousLesBoutons.forEach { cadreMenu.addView(it, android.widget.FrameLayout.LayoutParams(dp(44), dp(44), gauche)) }
        boutonsBulle.clear(); boutonsBulle.addAll(tousLesBoutons)
        // le nom écrit sous les deux boutons du choix
        etiquettes.clear()
        listOf(ici, appli).forEach { bt ->
            val e = android.widget.TextView(service).apply {
                text = bt.contentDescription; textSize = 11f; setTextColor(0xFFFFFFFF.toInt()); gravity = android.view.Gravity.CENTER
                background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = dp(9).toFloat(); setColor(0xE613101E.toInt()) }
                setPadding(dp(6), dp(1), dp(6), dp(2)); visibility = View.GONE; maxLines = 1
            }
            cadreMenu.addView(e, android.widget.FrameLayout.LayoutParams(dp(92), android.widget.FrameLayout.LayoutParams.WRAP_CONTENT, gauche))
            etiquettes[bt] = e
        }
        boutonsBulle.forEach { it.setOnTouchListener { b, ev ->
            // on voit (et on sent) quel bouton est touché
            when (ev.actionMasked) {
                android.view.MotionEvent.ACTION_DOWN -> { Journal.note("bouton", "nom" to b.contentDescription, "pause" to raisonPause); b.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY); b.animate().scaleX(1.3f).scaleY(1.3f).setDuration(90).start() }
                android.view.MotionEvent.ACTION_UP, android.view.MotionEvent.ACTION_CANCEL -> b.animate().scaleX(1f).scaleY(1f).setDuration(120).start()
            }
            if (ev.actionMasked == android.view.MotionEvent.ACTION_DOWN) toucheBulle = SystemClock.elapsedRealtime(); false } }
        // appui long : le nom du bouton
        boutonsBulle.forEach { it.setOnLongClickListener { b -> etiquette(service, b.contentDescription?.toString().orEmpty(), b, 1_000); true } }
        // un appui dans le vide autour des boutons referme le menu
        cadreMenu.setOnClickListener { fermerBulle(densite) }
        // un appui n'importe où ailleurs sur l'écran les referme aussi (l'appui atteint quand même l'appli dessous),
        // sauf sur le fantôme lui-même, qui a son propre geste (ouvrir / fermer)
        cadreMenu.setOnTouchListener { _, ev ->
            if (ev.actionMasked == android.view.MotionEvent.ACTION_OUTSIDE && bulleOuverte) {
                val x = ev.rawX.toInt(); val y = ev.rawY.toInt()
                val surFantome = x in fantomeX..(fantomeX + taille) && y in fantomeY..(fantomeY + taille)
                if (!surFantome || (x == 0 && y == 0)) principal.post { if (bulleOuverte) fermerBulle(densite) }
            }
            false
        }

        var departX = 0f; var departY = 0f; var origX = 0; var origY = 0; var deplacee = false
        f.setOnTouchListener { v, ev ->
            when (ev.actionMasked) {
                android.view.MotionEvent.ACTION_DOWN -> {
                    toucheBulle = SystemClock.elapsedRealtime(); glissement?.cancel()
                    departX = ev.rawX; departY = ev.rawY; origX = fantomeX; origY = fantomeY; deplacee = false; true
                }
                android.view.MotionEvent.ACTION_MOVE -> {
                    val dx = ev.rawX - departX; val dy = ev.rawY - departY
                    if (!deplacee && (Math.abs(dx) > dp(12) || Math.abs(dy) > dp(12))) {
                        deplacee = true
                        rouvrirApresGlisser = bulleOuverte
                        BulleTravaux.fermer()
                        if (bulleOuverte) { animation?.cancel(); bulleOuverte = false; cadreMenu.visibility = View.GONE; fantome?.scaleX = 1f; fantome?.scaleY = 1f }
                    }
                    if (deplacee) {
                        fantomeX = (origX + dx).toInt().coerceIn(-taille / 2, largeurEcran() - taille / 2) // on peut la pousser contre le bord
                        fantomeY = (origY + dy).toInt().coerceIn(0, hauteurEcran() - taille)
                        params.x = fantomeX; params.y = fantomeY
                        try { wm.updateViewLayout(cadre, params) } catch (e: Exception) { Journal.ignoree("Pilotage.couleurMode", e) }
                        if (ficheCadre?.visibility == View.VISIBLE) placerFiche()
                    }
                    true
                }
                android.view.MotionEvent.ACTION_UP -> {
                    if (deplacee && (fantomeX < -taille / 4 || fantomeX > largeurEcran() - taille * 3 / 4)) { // toujours rangeable (16/11/2026)
                        ranger(fantomeX > 0) // poussée contre le bord : elle s'y range
                    } else if (deplacee) {
                        fantomeX = fantomeX.coerceIn(0, largeurEcran() - taille)
                        params.x = fantomeX; try { wm.updateViewLayout(cadre, params) } catch (e: Exception) { Journal.ignoree("Pilotage.couleurMode", e) }
                        prefs.edit().putInt("bulle_x", fantomeX).putInt("bulle_y", fantomeY).apply(); majFiche()
                        deplacements++
                        // en pause, ou s'ils étaient ouverts : les boutons reviennent, replacés autour de la bulle et du texte
                        if (pauseReprenable() || rouvrirApresGlisser) ouvrirBulle(densite)
                        rouvrirApresGlisser = false
                    }
                    else {
                        v.performClick()
                        // plusieurs IA : la liste d'abord ; une seule : ses boutons, comme toujours (29/12/2026)
                        if (BulleTravaux.ouverte) BulleTravaux.fermer()
                        else if (bulleOuverte) fermerBulle(densite)
                        else if (travaux(service).size > 1) BulleTravaux.ouvrir(service, travaux(service))
                        else ouvrirBulle(densite)
                    }
                    true
                }
                else -> false
            }
        }
        val vr = VueRangee(service).apply { visibility = View.GONE; contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_bulle_desc) }
        cadre.addView(vr, android.widget.FrameLayout.LayoutParams(taille, taille))
        vueRangee = vr
        fun glisserVers(x: Int, fin: () -> Unit = {}) {
            val depart = params.x
            android.animation.ValueAnimator.ofInt(depart, x).apply {
                duration = 280; interpolator = android.view.animation.OvershootInterpolator(1.1f)
                addUpdateListener { params.x = it.animatedValue as Int; try { wm.updateViewLayout(cadre, params) } catch (e: Exception) { Journal.ignoree("Pilotage.glisserVers", e) } }
                addListener(object : android.animation.AnimatorListenerAdapter() { override fun onAnimationEnd(a: android.animation.Animator) { fin() } })
                start()
            }
        }
        ranger = { aDroite ->
            rangee = true; rangeeADroite = aDroite
            if (bulleOuverte) fermerBulle(densite, force = true)
            vr.aDroite = aDroite; vr.invalidate()
            f.visibility = View.GONE; vr.visibility = View.VISIBLE
            val g = android.view.Gravity.TOP or (if (aDroite) android.view.Gravity.START else android.view.Gravity.END)
            for (v in listOfNotNull(boutonInfos, pastilleNonLus)) (v.layoutParams as? android.widget.FrameLayout.LayoutParams)?.let { it.gravity = g; v.layoutParams = it }
            majPastilles()
            val visible = (taille * 0.5f).toInt()
            glisserVers(if (aDroite) largeurEcran() - visible else -(taille - visible))
            // rangée par une question ou le verrouillage : elle revient seule, rien à retenir (l'appli coupée à ce moment la laissait sur le bord)
            if (!rangeeParQuestion && !rangeeParVerrou) prefs.edit().putBoolean("bulle_rangee", true).putBoolean("bulle_rangee_droite", aDroite).putInt("bulle_y", fantomeY).apply()
            Journal.note("bulle", "rangee" to if (aDroite) "droite" else "gauche")
            majFiche()
        }
        ramener = { parLaPersonne ->
            if (rangee && verrouille()) { // déverrouiller d'abord : rien de la séance ne se montre ni ne se touche sur l'écran de verrouillage
                principal.post { android.widget.Toast.makeText(service, service.getString(com.backpackoder.pocketgeist.R.string.pg_deverrouiller), android.widget.Toast.LENGTH_SHORT).show() }
            } else if (rangee) {
                rangee = false
                fantomeX = if (rangeeADroite) largeurEcran() - taille - dp(8) else dp(8)
                for (v in listOfNotNull(boutonInfos, pastilleNonLus)) (v.layoutParams as? android.widget.FrameLayout.LayoutParams)?.let { it.gravity = android.view.Gravity.TOP or android.view.Gravity.START; v.layoutParams = it }
                glisserVers(fantomeX) { vr.visibility = View.GONE; f.visibility = View.VISIBLE; majPastilles()
                    // ramenée par la personne pour s'en servir : ses boutons s'ouvrent (26/11/2026) ; ramenée toute seule
                    // (déverrouillage, fin de question) : non. Hors séance, la bulle est cachée : jamais de boutons seuls à
                    // l'écran (vu le 27/11/2026 au réveil : Stop, Pause, ?, son affichés toute la nuit sans bulle ni séance)
                    if (parLaPersonne) ouvrirBulle(densite); f.scaleX = 0.8f; f.scaleY = 0.8f; f.animate().scaleX(1f).scaleY(1f).setDuration(160).start(); majFiche() }
                prefs.edit().putBoolean("bulle_rangee", false).putInt("bulle_x", fantomeX).apply()
                Journal.note("bulle", "rangee" to "non")
            }
        }
        var departRX = 0f; var departRY = 0f; var origRY = 0; var sortie = false // un geste la sort une seule fois
        vr.setOnTouchListener { _, ev ->
            when (ev.actionMasked) {
                android.view.MotionEvent.ACTION_DOWN -> { toucheBulle = SystemClock.elapsedRealtime(); departRX = ev.rawX; departRY = ev.rawY; origRY = fantomeY; sortie = false; true } // la bulle rangée : la ramener n'est pas un geste qui met en pause
                android.view.MotionEvent.ACTION_MOVE -> {
                    // de haut en bas, il glisse le long du bord ; vers l'écran, il sort
                    if (sortie) return@setOnTouchListener true
                    val dx = ev.rawX - departRX; val dy = ev.rawY - departRY
                    if ((rangeeADroite && dx < -dp(18)) || (!rangeeADroite && dx > dp(18))) { sortie = true; ramener?.invoke(true); return@setOnTouchListener true }
                    fantomeY = (origRY + dy).toInt().coerceIn(0, hauteurEcran() - taille); params.y = fantomeY
                    try { wm.updateViewLayout(cadre, params) } catch (e: Exception) { Journal.ignoree("Pilotage.onAnimationEnd", e) }
                    true
                }
                android.view.MotionEvent.ACTION_UP -> {
                    if (sortie) return@setOnTouchListener true
                    if (Math.abs(ev.rawX - departRX) < dp(10) && Math.abs(ev.rawY - departRY) < dp(10)) { setFicheVisible(service, true); ramener?.invoke(true); majBoutonInfos() } // un toucher la ramène, messages ouverts
                    else prefs.edit().putInt("bulle_y", fantomeY).apply()
                    true
                }
                else -> false
            }
        }
        if (prefs.getBoolean("bulle_rangee", false)) principal.post { ranger(prefs.getBoolean("bulle_rangee_droite", true)) }
        try {
            wm.addView(cadreMenu, pMenu); menu = cadreMenu; menuParams = pMenu
            wm.addView(cadre, params); bulle = cadre; bulleParams = params; boutonPause = pause; boutonAnnuler = annuler; fantome = f
            boutonInfos = infos; majBoutonInfos()
        } catch (e: Exception) { Journal.ignoree("Pilotage.onAnimationEnd", e) }
        creerFiche(service, wm)
        Distant.demarrer(service)
    }

    private var animation: android.animation.ValueAnimator? = null
    private var rouvrirApresGlisser = false

    // ---- La bulle devant ce que la personne doit toucher (27/12/2026) : elle glisse à côté, puis revient à sa place ----
    private class Ecart(val source: String, val x: Int, val y: Int, val deplacements: Int)
    private var ecart: Ecart? = null
    private var glissement: android.animation.ValueAnimator? = null
    private var sansPlace = "" // zone pour laquelle aucune place n'a été trouvée : on ne recherche pas à chaque passage

    /** [zone] : ce que la personne doit toucher, en pixels d'écran. À appeler sur le fil de l'écran. */
    fun ecarterDe(zone: android.graphics.Rect, source: String) {
        val vue = bulle ?: return
        if (vue.visibility != View.VISIBLE || rangee || glissement != null) return
        val e = ecart ?: Ecart(source, fantomeX, fantomeY, deplacements).also { ecart = it }
        if (e.source != source || e.deplacements != deplacements) return // la personne l'a déplacée depuis : son choix reste
        val m = vue.resources.displayMetrics; val d = m.density
        val taille = (TAILLE_FANTOME * d).toInt(); val demi = (22 * d).toInt()
        val coin = IntArray(2); vue.getLocationOnScreen(coin)
        val z = android.graphics.Rect(zone).apply { offset(fantomeX - coin[0], fantomeY - coin[1]); inset(-(8 * d).toInt(), -(8 * d).toInt()) }
        val n = boutonsVisibles(vue.context).size
        fun libre(p: Pair<Int, Int>, tout: Boolean): Boolean {
            val x0 = fantomeX; val y0 = fantomeY
            fantomeX = p.first; fantomeY = p.second
            try {
                if (android.graphics.Rect.intersects(z, android.graphics.Rect(p.first, p.second, p.first + taille, p.second + taille))) return false
                rectFiche()?.let { if (android.graphics.Rect.intersects(z, it)) return false }
                return !tout || calculerPlaces(d, n).none { (x, y) ->
                    android.graphics.Rect.intersects(z, android.graphics.Rect(x.toInt() - demi, y.toInt() - demi, x.toInt() + demi, y.toInt() + demi)) }
            } finally { fantomeX = x0; fantomeY = y0 }
        }
        val ici = fantomeX to fantomeY
        if (libre(ici, true)) return
        val cle = "${z.toShortString()} $ici $n"
        if (cle == sansPlace) return
        val bord = (8 * d).toInt()
        val places = ArrayList<Pair<Int, Int>>()
        for (x in setOf(fantomeX, bord, m.widthPixels - taille - bord))
            for (y in (40 * d).toInt()..(m.heightPixels - taille - (48 * d).toInt()) step (20 * d).toInt()) places.add(x to y)
        // la bulle, son texte et ses boutons à côté ; sinon au moins la bulle et son texte
        val place = Regles.placeLaPlusProche(ici, places) { libre(it, true) } ?: Regles.placeLaPlusProche(ici, places) { libre(it, false) }
        if (place == null || place == ici) { sansPlace = cle; return }
        Journal.note("bulle_ecartee", "source" to source)
        glisserJusque(place.first, place.second)
    }

    /** Le geste est fait : la bulle revient où elle était, sauf si la personne l'a déplacée entre-temps. */
    fun finEcart(source: String) {
        val e = ecart ?: return
        if (e.source != source || glissement != null) return
        ecart = null; sansPlace = ""
        if (e.deplacements == deplacements && !rangee && (fantomeX != e.x || fantomeY != e.y)) glisserJusque(e.x, e.y)
    }

    private fun glisserJusque(x: Int, y: Int) {
        val vue = bulle ?: return; val params = bulleParams ?: return
        val wm = vue.context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val x0 = fantomeX; val y0 = fantomeY; val rouvrir = bulleOuverte
        if (bulleOuverte) { animation?.cancel(); bulleOuverte = false; menu?.visibility = View.GONE; fantome?.scaleX = 1f; fantome?.scaleY = 1f }
        glissement = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 280; interpolator = android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)
            addUpdateListener { va ->
                val p = va.animatedValue as Float
                fantomeX = (x0 + (x - x0) * p).toInt(); fantomeY = (y0 + (y - y0) * p).toInt()
                params.x = fantomeX; params.y = fantomeY
                try { wm.updateViewLayout(vue, params) } catch (e: Exception) { Journal.ignoree("Pilotage.glisserJusque", e) }
                if (ficheCadre?.visibility == View.VISIBLE) placerFiche()
            }
            addListener(object : android.animation.AnimatorListenerAdapter() {
                override fun onAnimationEnd(a: android.animation.Animator) {
                    glissement = null
                    majFiche(); if (rouvrir) ouvrirBulle(vue.resources.displayMetrics.density)
                }
            })
            start()
        }
    }

    /**
     * Ouverture : la fenêtre des boutons se place autour du fantôme (le fantôme ne bouge pas : sa fenêtre est à part),
     * puis une seule animation fait glisser les boutons hors du fantôme en arc de cercle, vers le centre de l'écran.
     */
    /** Centres des boutons ouverts (pixels d'écran), pour n boutons : utilisé à l'ouverture ET pour placer le texte. */
    private fun calculerPlaces(densite: Float, n: Int): List<Pair<Float, Float>> {
        val ecran = (bulle ?: return emptyList()).resources.displayMetrics
        val taille = (TAILLE_FANTOME * densite).toInt()
        val b = (44 * densite).toInt()
        // Place des boutons (centres, en pixels d'écran) : un éventail assez large pour qu'ils ne se touchent jamais,
        // tourné pour rester entier dans l'écran ; s'il ne rentre pas (coin), plus grand ; sinon en ligne.
        val cx = fantomeX + taille / 2f; val cy = fantomeY + taille / 2f
        val larg = ecran.widthPixels.toFloat(); val haut = ecran.heightPixels.toFloat()
        val marge = 8 * densite; val demi = b / 2f
        // jamais sur le texte, et toujours aux mêmes places : la place de la boîte est gardée, qu'il y ait du texte ou non
        val texte = zoneTexte(densite, taille, larg, haut)
        val ecartTexte = 6 * densite
        fun dansEcran(c: List<Pair<Float, Float>>) = c.all { (x, y) ->
            x - demi >= marge && x + demi <= larg - marge && y - demi >= marge && y + demi <= haut - marge &&
                (texte == null || x + demi + ecartTexte < texte.left || x - demi - ecartTexte > texte.right ||
                    y + demi + ecartTexte < texte.top || y - demi - ecartTexte > texte.bottom)
        }
        fun eventail(dir: Double, r: Float, ecart: Double) = (0 until n).map { k ->
            val a = dir + (k - (n - 1) / 2.0) * ecart
            Pair(cx + (Math.cos(a) * r).toFloat(), cy + (Math.sin(a) * r).toFloat())
        }
        val dir0 = Math.atan2((haut / 2f - cy).toDouble(), (larg / 2f - cx).toDouble())
        var centres: List<Pair<Float, Float>>? = null
        // rayon, puis écart minimal pour que deux boutons voisins ne se touchent pas (44 dp + 4 dp d'air)
        for (rDp in listOf(66f, 70f, 74f, 78f, 82f, 90f, 100f)) { // au plus près de la bulle
            val r = rDp * densite
            val ecart = if (n <= 1) 0.0 else maxOf(2 * Math.asin(minOf(1.0, (24.0 * densite) / r)), Math.toRadians(if (n <= 3) 50.0 else 0.0))
            for (pas in 0..36) {
                for (sens in intArrayOf(1, -1)) {
                    val c = eventail(dir0 + sens * Math.toRadians(5.0 * pas), r, ecart)
                    if (dansEcran(c)) { centres = c; break }
                }
                if (centres != null) break
            }
            if (centres != null) break
        }
        if (centres == null) {
            // en ligne, du fantôme vers le milieu de l'écran (verticalement, sinon horizontalement)
            val vy = if (cy < haut / 2) 1f else -1f; val vx = if (cx < larg / 2) 1f else -1f
            val pasDp = 50 * densite; val depart = 56 * densite
            val ligneV = (0 until n).map { k -> Pair(cx, cy + vy * (depart + k * pasDp)) }
            val ligneH = (0 until n).map { k -> Pair(cx + vx * (depart + k * pasDp), cy) }
            // bulle collée à un bord : la ligne sur le côté, ramenée dans l'écran, jamais sous le texte (06/11/2026)
            val yb = cy.coerceIn(marge + demi, haut - marge - demi); val xb = cx.coerceIn(marge + demi, larg - marge - demi)
            val cotes = listOf(vx, -vx).map { v -> (0 until n).map { k -> Pair(cx + v * (depart + k * pasDp), yb) } } +
                listOf(vy, -vy).map { v -> (0 until n).map { k -> Pair(xb, cy + v * (depart + k * pasDp)) } }
            val moitie = (n + 1) / 2
            val deuxRangs = listOf(vx, -vx).map { v -> (0 until n).map { k ->
                Pair(cx + v * (depart + (k % moitie) * pasDp), yb + (if (vy > 0) 1 else -1) * (k / moitie) * pasDp) } }
            centres = (listOf(ligneV, ligneH) + cotes + deuxRangs).firstOrNull { dansEcran(it) } ?: ligneV.map { (x, y) ->
                Pair(x.coerceIn(marge + demi, larg - marge - demi), y.coerceIn(marge + demi, haut - marge - demi)) }
        }
        return centres!!
    }

    /** La place gardée pour le texte, même caché : les boutons ne bougent pas quand on le montre ou le cache. */
    private fun zoneTexte(d: Float, taille: Int, larg: Float, haut: Float): android.graphics.Rect {
        val w = minOf((260 * d).toInt(), (larg * 0.7f).toInt()); val h = (230 * d).toInt(); val bord = (12 * d).toInt()
        val aDroite = fantomeX + taille / 2 > larg / 2; val enHaut = fantomeY + taille / 2 < haut / 2
        val x = (if (aDroite) fantomeX + taille - w else fantomeX).coerceIn(bord, (larg.toInt() - w - bord).coerceAtLeast(bord))
        val gap = (6 * d).toInt(); val dessous = fantomeY + taille + gap; val dessus = fantomeY - h - gap
        val y = if ((enHaut && dessous + h <= haut) || dessus < 0) dessous else dessus
        return android.graphics.Rect(x, y, x + w, y + h).apply {
            rectFiche()?.takeIf { ficheCadre?.visibility == View.VISIBLE }?.let { union(it) } // un très long texte dépasse
        }
    }

    /** Boutons qui sortent de la bulle en ce moment (accord : Autoriser et Refuser ; sinon les boutons habituels). */
    private fun boutonsVisibles(c: Context): List<android.widget.ImageView> =
        // mêmes places qu'en séance : seuls ■ et ▶ (et le mode pour un droit) cèdent la leur à ✕, ✓ et ✓✓
        // séance sur un autre appareil : « voir l'écran » prend la place du mode (mes gestes ici ne comptent pas) : même nombre de boutons
        if (droit != null) listOfNotNull(boutonSon, boutonToujours, boutonRefuser, boutonValider)
        // demande : le choix de l'appareil prend la place du mode (le NAS si la demande vient d'ici, ce téléphone si elle vient du NAS)
        else if (demandeAccord && choixAppareil) listOfNotNull(boutonRefuser, boutonIci, boutonAppli)
        else if (demandeAccord) listOfNotNull(boutonSon, boutonRefuser, boutonValider) else boutonsBulle.filter {
            it != boutonValider && it != boutonRefuser && it != boutonToujours && it != boutonAppareil && it != boutonIci && it != boutonAppli && (it != boutonAnnuler || AgentIA.enCours || annulationPossible(c)) &&
                (it != boutonVoir || distant || enFond())
        }

    private fun ouvrirBulle(densite: Float) {
        if (rangee) return // rangée contre le bord : les boutons attendent qu'elle revienne
        if (bulle?.visibility != View.VISIBLE) return // pas de bulle à l'écran : pas de boutons non plus
        val cadreMenu = menu ?: return
        val pMenu = menuParams ?: return
        val ecran = cadreMenu.resources.displayMetrics
        val wm = cadreMenu.context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val taille = (TAILLE_FANTOME * densite).toInt(); val zone = (ZONE_OUVERTE * densite).toInt()
        val b = (44 * densite).toInt()
        bulleOuverte = true
        animation?.cancel()
        majFiche() // le texte se cache : il ne doit jamais couvrir les boutons
        majPastilles(); majBoutonSon(); majBoutonAppareil()
        // demande d'accord : seulement Autoriser et Refuser ; sinon les boutons habituels
        val visibles = boutonsVisibles(cadreMenu.context)
        val cx = fantomeX + taille / 2f; val cy = fantomeY + taille / 2f
        val demi = b / 2f
        val places = calculerPlaces(densite, visibles.size)
        boutonsEnDessous = places.map { it.second }.average() > cy
        dernieresPlaces = places.map { (x, y) -> android.graphics.Rect((x - demi).toInt(), (y - demi).toInt(), (x + demi).toInt(), (y + demi).toInt()) }
        // la fenêtre des boutons couvre juste le fantôme et les boutons
        val avecNoms = visibles.any { it in etiquettes.keys } // place pour les noms écrits sous les boutons du choix
        val pad = (4 * densite).toInt(); val marge = if (avecNoms) (26 * densite).toInt() else 0
        val minX = (minOf(places.minOf { it.first }, cx) - demi).toInt() - pad - marge
        val minY = (minOf(places.minOf { it.second }, cy) - demi).toInt() - pad
        val maxX = (maxOf(places.maxOf { it.first }, cx) + demi).toInt() + pad + marge
        val maxY = (maxOf(places.maxOf { it.second }, cy) + demi).toInt() + pad + (if (avecNoms) (22 * densite).toInt() else 0)
        val fx = minX; val fy = minY
        val departX = (cx - fx - demi).toInt(); val departY = (cy - fy - demi).toInt()
        boutonsBulle.forEach { bouton ->
            (bouton.layoutParams as? android.widget.FrameLayout.LayoutParams ?: return@forEach).apply { leftMargin = departX; topMargin = departY }
            bouton.translationX = 0f; bouton.translationY = 0f; bouton.alpha = 0f; bouton.scaleX = 0.5f; bouton.scaleY = 0.5f
            bouton.visibility = if (bouton in visibles) View.VISIBLE else View.GONE
            etiquettes[bouton]?.let { e ->
                (e.layoutParams as android.widget.FrameLayout.LayoutParams).apply { leftMargin = departX + b / 2 - (46 * densite).toInt(); topMargin = departY + b + (2 * densite).toInt() }
                e.translationX = 0f; e.translationY = 0f; e.alpha = 0f; e.visibility = bouton.visibility
            }
        }
        pMenu.x = fx; pMenu.y = fy; pMenu.width = maxX - minX; pMenu.height = maxY - minY
        cadreMenu.visibility = View.VISIBLE
        try { wm.updateViewLayout(cadreMenu, pMenu) } catch (e: Exception) { Journal.ignoree("Pilotage.ouvrirBulle", e) }
        val cibles = places.map { (x, y) -> Pair(x - cx, y - cy) }
        animation = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 260
            interpolator = android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f) // décélération « Material »
            addUpdateListener { va ->
                val t = va.animatedValue as Float
                visibles.forEachIndexed { i, bouton ->
                    val ti = ((t - i * 0.08f) / (1f - (visibles.size - 1) * 0.08f)).coerceIn(0f, 1f)
                    bouton.translationX = cibles[i].first * ti; bouton.translationY = cibles[i].second * ti
                    bouton.alpha = ti; bouton.scaleX = 0.5f + 0.5f * ti; bouton.scaleY = bouton.scaleX
                    etiquettes[bouton]?.let { e -> e.translationX = bouton.translationX; e.translationY = bouton.translationY; e.alpha = ti }
                }
            }
            start()
        }
    }

    /** Fermeture : les boutons reviennent dans le fantôme, qui reprend sa taille ; puis la fenêtre des boutons se cache. */
    @Volatile private var repliParBouton = false // la personne vient de replier par un bouton : pas de réouverture automatique
    private fun fermerBulle(densite: Float, force: Boolean = false) {
        val cadreMenu = menu ?: return
        if (!bulleOuverte) return
        // en pause, les boutons restent ouverts : on voit qu'il faut appuyer sur Reprendre (ou Arrêter)
        if (!force && pauseReprenable() && bulle?.visibility == View.VISIBLE) return
        bulleOuverte = false
        animation?.cancel()
        val visibles = boutonsBulle.filter { it.visibility == View.VISIBLE }
        val depart = visibles.map { Triple(it.translationX, it.translationY, it.alpha) }
        animation = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 200
            interpolator = android.view.animation.PathInterpolator(0.4f, 0f, 1f, 1f) // accélération
            addUpdateListener { va ->
                val t = va.animatedValue as Float
                visibles.forEachIndexed { i, bouton ->
                    bouton.translationX = depart[i].first * (1 - t); bouton.translationY = depart[i].second * (1 - t)
                    bouton.alpha = depart[i].third * (1 - t); bouton.scaleX = 1f - 0.5f * t; bouton.scaleY = bouton.scaleX
                    etiquettes[bouton]?.let { e -> e.alpha = bouton.alpha; e.translationX = bouton.translationX; e.translationY = bouton.translationY }
                }
            }
            addListener(object : android.animation.AnimatorListenerAdapter() {
                override fun onAnimationEnd(a: android.animation.Animator) {
                    if (!bulleOuverte) { cadreMenu.visibility = View.GONE; majFiche(); majPastilles() }
                }
            })
            start()
        }
    }

    private fun annulationPossible(c: Context): Boolean =
        !AgentIA.enCours && !seanceOuverte && Sessions.courante(c)?.messages?.any { it.role == Sessions.IA } == true

    /** Garde la bulle quelques secondes après la fin d'une tâche, pour pouvoir annuler ce qui a été fait. */
    // ---- Fiche « ce que fait l'IA » -------------------------------------------------------------------------------
    // À côté du fantôme, une petite fiche (dépliée ou repliée par le bouton bulle de discussion) dit ce que l'IA fait
    // et pourquoi : assistant de l'appli, relais ou IA branchée par MCP (POST /session/annonce, paramètre « annonce »
    // des outils). Elle laisse passer les appuis (fenêtre non touchable).
    private val annonces = ArrayDeque<String>()
    /** Nombre de textes depuis le début de la séance : chaque texte garde son numéro dans la boîte (même au-delà de 30). */
    @Volatile private var totalAnnonces = 0
    @Volatile private var derniereAnnonce = 0L
    private var fiche: android.widget.TextView? = null
    private var ficheParams: WindowManager.LayoutParams? = null

    /** Mode détaillé de la fiche : les dernières étapes, celle en cours en surbrillance (flèche à côté du texte). */
    fun ficheDetaillee(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("fiche_detail", false)
    fun setFicheDetaillee(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("fiche_detail", v).apply()
    private var ficheListe: android.widget.LinearLayout? = null
    private var ficheDefile: android.widget.ScrollView? = null
    private var ficheBoite: android.widget.FrameLayout? = null
    private var cleListe = "" // contenu affiché dans la boîte : on ne la refait (et ne la redescend) que s'il change
    private var ligneCourante: android.widget.TextView? = null
    private var fleche: android.widget.TextView? = null
    private var flecheParams: WindowManager.LayoutParams? = null

    private fun modeAccordRien() = contexteService?.let { modeAccord(it) == "rien" } == true
    fun ficheVisible(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("fiche", true)
    fun setFicheVisible(c: Context, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("fiche", v).apply()

    /** Raison de la demande d'accord : l'annonce envoyée avant que la personne ait autorisé l'IA. */
    @Volatile private var raisonAccord = ""
    @Volatile private var raisonA = 0L
    @Volatile private var raisonOuverte = ""

    /** L'annonce d'une IA qui attend son tour : pas affichée tout de suite, mais gardée pour sa demande d'accord. */
    private val raisonsEnAttente = java.util.concurrent.ConcurrentHashMap<String, String>()
    /** Les autres IA qui ont demandé le téléphone pendant une séance (identifiant → dernière demande). */
    private val autresIA = java.util.concurrent.ConcurrentHashMap<String, Long>()

    /** Combien d'autres IA attendent (une demande il y a moins de 15 s) ; la notification suit. */
    fun majAutresIA(cx: Context) {
        val t = SystemClock.elapsedRealtime()
        autresIA.entries.removeIf { t - it.value > 15_000L || !seanceOuverte }
        NotifDemandes.autresEnAttente(cx, autresIA.size)
        if (autresIA.isNotEmpty()) principal.postDelayed({ majAutresIA(cx) }, 5_000L)
    }
    /** Le nom de chaque IA, par session : celle qui attend son tour ne change pas le nom de celle qui pilote. */
    private val nomsIA = java.util.concurrent.ConcurrentHashMap<String, String>()
    fun garderNom(session: String, brut: String?) {
        val nom = nommer(brut) ?: return
        if (nomsIA.size > 50) nomsIA.clear()
        nomsIA[idExterne(session)] = nom
        if (annonceDeLaSessionQuiPilote(session)) nomIA = nom
    }
    fun garderRaison(session: String, texte: String) {
        if (raisonsEnAttente.size > 20) raisonsEnAttente.clear()
        raisonsEnAttente[idExterne(session)] = texte.trim().replace('\n', ' ').take(220)
    }

    /** Pas d'annonce de l'IA : ce que fait l'action sert de raison à la demande d'accord. */
    fun raisonParDefaut(texte: String) {
        if (!accordDonne && !AgentIA.enCours && !tacheEnCours && raisonAccord.isBlank()) {
            raisonAccord = texte.trim().take(220); raisonA = SystemClock.elapsedRealtime()
        }
    }

    /** L'IA dit ce qu'elle fait (une phrase courte). */
    /** Trente lignes au plus ; la demande de séance reste toujours la première. */
    private fun limiterAnnonces() {
        val garde = if (ligneDemande != null && annonces.firstOrNull() == ligneDemande) 1 else 0
        while (annonces.size > 30) annonces.removeAt(garde)
    }
    @Volatile private var ligneDemande: String? = null

    fun annoncer(texte: String) {
        if (!seanceOuverte && !AgentIA.enCours && !tacheEnCours) { // pas « !accordDonne » : un vieil accord oublié perdait la raison
            raisonAccord = texte.trim().replace('\n', ' ').take(220); raisonA = SystemClock.elapsedRealtime()
            principal.post { majFiche() }
        }
        derniereEstConsigne = false
        val t = texte.trim().replace('\n', ' ').take(220)
        if (t.isEmpty()) return
        // l'annonce du premier outil est la raison déjà en tête (« Demande : … ») : pas deux fois
        if (accordDonne && raisonOuverte.isNotEmpty()) { val r = raisonOuverte; raisonOuverte = ""; if (t.trimEnd('.', ' ') == r) return }
        synchronized(annonces) {
            if (annonces.lastOrNull() == t) return
            annonces.addLast(t); totalAnnonces++; limiterAnnonces()
        }
        derniereAnnonce = SystemClock.elapsedRealtime()
        contexteService?.let { if (!ficheVisible(it) || rangee) nonLus++ }
        principal.post { majFiche() }
    }

    /** Remplace le texte affiché sans animation (compte à rebours). */
    fun annoncerSurPlace(texte: String) {
        synchronized(annonces) { if (annonces.isNotEmpty() && annonces.last() != ligneDemande) annonces.removeLast() else totalAnnonces++; annonces.addLast(texte) }
        dernierAffiche = texte; texteFiche = texte.trimEnd('.', '…', ' ')
        ficheTextes[ficheCourant]?.text = texteFiche
        principal.removeCallbacks(effacerFiche); ficheCadre?.alpha = 1f
    }

    /** Description automatique d'une action, seulement si l'IA n'a rien annoncé juste avant. */
    fun annoncerAuto(texte: String) {
        if (SystemClock.elapsedRealtime() - derniereAnnonce > 1_500) annoncer(texte)
    }

    /**
     * La fiche : seulement l'action en cours, en texte léger (sans boîte, un peu transparent, avec une ombre pour rester
     * lisible), juste sous le fantôme (au-dessus s'il est en bas de l'écran) : là où les boutons ne sortent jamais.
     * Une nouvelle action fait monter et s'effacer l'ancienne, la nouvelle arrive par en dessous. Le texte s'efface
     * après quelques secondes sans nouvelle action. Fenêtre non touchable : elle ne bloque rien.
     */
    private val effacerFiche = Runnable {
        ficheCadre?.animate()?.alpha(0f)?.setDuration(700)?.start()
        fleche?.animate()?.alpha(0f)?.setDuration(700)?.withEndAction { fleche?.visibility = View.GONE }?.start()
    }
    private var dernierAffiche = ""
    private var ficheCadre: android.widget.FrameLayout? = null
    private var ficheTextes = arrayOfNulls<android.widget.TextView>(2)
    private var ficheCourant = 0

    /** Reflet lilas qui ondule sur le texte, et « … » qui s'animent : on voit que c'est vivant. */
    private var vie: android.animation.ValueAnimator? = null
    private var texteFiche = ""
    private var baseLigne: CharSequence? = null

    /** Caractères invisibles mais qui gardent leur place (les points pas encore affichés). */
    private object Invisible : android.text.style.CharacterStyle() {
        override fun updateDrawState(tp: android.text.TextPaint) { tp.shader = null; tp.color = android.graphics.Color.TRANSPARENT }
    }
    /** Le texte affiché est un état (pause, accord, « à toi ») et non une action en cours : pas de points. */
    @Volatile private var ficheEtat = false

    /** Une demande : la phrase autour en petit, ce que l'IA veut faire sur sa propre ligne, en gras et plus grand. */
    private fun enRelief(t: String): CharSequence {
        if (!demandeAccord && droit == null) return t
        val debut = t.indexOfFirst { it == '«' || it == '“' }; val fin = t.indexOfLast { it == '»' || it == '”' }
        if (debut < 0 || fin <= debut) return t
        val avant = t.substring(0, debut).trimEnd(' ', '\u00A0', ':')
        val raison = t.substring(debut + 1, fin).trim(' ', '\u00A0')
        val apres = t.substring(fin + 1).trimStart('.', ' ')
        val b = android.text.SpannableStringBuilder()
        fun ajouter(x: String, vararg styles: Any) {
            val i = b.length; b.append(x)
            styles.forEach { b.setSpan(it, i, b.length, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
        }
        ajouter(avant, android.text.style.RelativeSizeSpan(0.85f))
        b.append("\n")
        ajouter(raison, android.text.style.StyleSpan(android.graphics.Typeface.BOLD), android.text.style.RelativeSizeSpan(1.1f))
        if (apres.isNotEmpty()) { b.append("\n"); ajouter(apres, android.text.style.RelativeSizeSpan(0.85f)) }
        return b
    }

    private fun animerFiche() {
        if (vie != null) return
        vie = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 1_800; repeatCount = android.animation.ValueAnimator.INFINITE
            interpolator = android.view.animation.LinearInterpolator()
            addUpdateListener { va ->
                val t = va.animatedValue as Float
                val tv = ligneCourante ?: ficheTextes[ficheCourant] ?: return@addUpdateListener
                if (texteFiche.isEmpty() && ligneCourante == null) return@addUpdateListener
                // les trois points seulement pendant une action ; leur place est toujours gardée (le texte ne bouge pas)
                val n = if (ficheEtat) -1 else (t * 4).toInt().coerceAtMost(3)
                val cle = "$texteFiche|$n"
                // dans la boîte, la ligne en cours a ses trois points elle aussi (leur place est gardée)
                ligneCourante?.takeIf { tv === it && it.tag != cle && n >= 0 }?.let { l0 ->
                    l0.tag = cle
                    val base = baseLigne ?: l0.text.also { baseLigne = it }
                    l0.text = android.text.SpannableStringBuilder(base).append("...").apply {
                        if (n < 3) setSpan(Invisible, base.length + n, base.length + 3, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    }
                }
                if (tv.tag != cle && tv !== ligneCourante) {
                    tv.tag = cle
                    tv.text = if (n < 0) enRelief(texteFiche) else android.text.SpannableString("$texteFiche...").apply {
                        if (n < 3) setSpan(Invisible, texteFiche.length + n, texteFiche.length + 3, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    }
                }
                val l = tv.width.toFloat().coerceAtLeast(1f)
                val x = (t * 2f - 0.5f) * l
                tv.paint.shader = android.graphics.LinearGradient(x - l * 0.35f, 0f, x + l * 0.35f, 0f,
                    // « À toi » : orange, pour voir d'un coup d'œil que c'est à la personne d'agir (05/11/2026)
                    if (enPause() && raisonPause == "a_toi") intArrayOf(0xFFFFA62B.toInt(), 0xFFFFE3B8.toInt(), 0xFFFFA62B.toInt())
                    else intArrayOf(0xFFB39DFF.toInt(), 0xFFFFFFFF.toInt(), 0xFFB39DFF.toInt()), null, android.graphics.Shader.TileMode.CLAMP)
                tv.invalidate()
            }
            start()
        }
    }

    private fun creerFiche(service: AccessibilityService, wm: WindowManager) {
        if (fiche != null) return
        val d = service.resources.displayMetrics.density
        val largeur = minOf((260 * d).toInt(), (service.resources.displayMetrics.widthPixels * 0.7).toInt())
        val cadre = android.widget.FrameLayout(service).apply { clipChildren = true; visibility = View.GONE }
        for (i in 0..1) {
            val tv = android.widget.TextView(service).apply {
                textSize = 13.5f; setTextColor(0xFFD8CCFF.toInt()); maxWidth = largeur // tout le texte, jamais coupé
                setPadding((12 * d).toInt(), (6 * d).toInt(), (38 * d).toInt(), (7 * d).toInt()) // à droite : la place du bouton
                minHeight = (36 * d).toInt()
                background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = 14 * d; setColor(0xE6141120.toInt()) }
                setShadowLayer(7 * d, 0f, 1 * d, 0xF0000000.toInt())
                typeface = android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL)
                alpha = 0f
            }
            cadre.addView(tv, android.widget.FrameLayout.LayoutParams(android.widget.FrameLayout.LayoutParams.WRAP_CONTENT, android.widget.FrameLayout.LayoutParams.WRAP_CONTENT))
            ficheTextes[i] = tv
        }
        val liste = android.widget.LinearLayout(service).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding((12 * d).toInt(), (8 * d).toInt(), (38 * d).toInt(), (10 * d).toInt()) // à droite : la place du bouton
        }
        // la boîte (fond et bord) ne bouge pas : seul son contenu défile, ses bords restent toujours visibles
        val defile = android.widget.ScrollView(service).apply {
            isVerticalScrollBarEnabled = true; isVerticalFadingEdgeEnabled = true; setFadingEdgeLength((14 * d).toInt())
        }
        defile.addView(liste)
        val boite = android.widget.FrameLayout(service).apply {
            visibility = View.GONE
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = 14 * d; setColor(0xE6141120.toInt()); setStroke((1 * d).toInt(), 0x997C5CFA.toInt())
            }
            val m = (1 * d).toInt(); setPadding(m, m, m, m)
            outlineProvider = android.view.ViewOutlineProvider.BACKGROUND; clipToOutline = true
        }
        boite.addView(defile, android.widget.FrameLayout.LayoutParams(android.widget.FrameLayout.LayoutParams.MATCH_PARENT, android.widget.FrameLayout.LayoutParams.WRAP_CONTENT))
        // en haut à droite : revenir au texte court
        val replier = android.widget.ImageView(service).apply {
            setImageResource(com.backpackoder.pocketgeist.R.drawable.ic_pg_replier)
            val m = (4 * d).toInt(); setPadding(m, m, m, m)
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xEE3A3F55.toInt()); setStroke((1 * d).toInt(), 0x997C5CFA.toInt())
            }
            contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_replier)
            setOnClickListener { basculerDetail(service, false) }
        }
        boite.addView(replier, android.widget.FrameLayout.LayoutParams((28 * d).toInt(), (28 * d).toInt(),
            android.view.Gravity.TOP or android.view.Gravity.END).apply { topMargin = (5 * d).toInt(); rightMargin = (5 * d).toInt() })
        cadre.addView(boite, android.widget.FrameLayout.LayoutParams(largeur, android.widget.FrameLayout.LayoutParams.WRAP_CONTENT))
        // en haut à droite du texte court : ouvrir la boîte (le bouton inverse de celui de la boîte)
        val agrandir = android.widget.ImageView(service).apply {
            setImageResource(com.backpackoder.pocketgeist.R.drawable.ic_pg_agrandir)
            val m = (6 * d).toInt(); setPadding(m, m, m, m)
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0xEE3A3F55.toInt()); setStroke((1 * d).toInt(), 0x997C5CFA.toInt())
            }
            contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_detail)
            setOnClickListener { basculerDetail(service, true) }
        }
        cadre.addView(agrandir, android.widget.FrameLayout.LayoutParams((28 * d).toInt(), (28 * d).toInt(), android.view.Gravity.TOP or android.view.Gravity.START))
        boutonAgrandir = agrandir
        ficheTextes.forEach { tv -> tv?.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> principal.post { placerAgrandir() } } }
        ficheListe = liste; ficheDefile = defile; ficheBoite = boite; boutonReplier = replier
        // un appui dans la boîte n'est pas un geste « ailleurs » (pas de pause)
        val marquer = View.OnTouchListener { _, ev -> if (ev.actionMasked == android.view.MotionEvent.ACTION_DOWN) toucheBulle = SystemClock.elapsedRealtime(); false }
        defile.setOnTouchListener(marquer); replier.setOnTouchListener(marquer); boite.setOnTouchListener(marquer); agrandir.setOnTouchListener(marquer)
        // la flèche (seule partie touchable de la fiche) : liste détaillée ou action en cours seulement
        val f = android.widget.TextView(service).apply {
            text = "▸"; textSize = 15f; gravity = android.view.Gravity.CENTER; setTextColor(0xFFD8CCFF.toInt())
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(0x99141120.toInt()); setStroke((1 * d).toInt(), 0x997C5CFA.toInt())
            }
            contentDescription = service.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_detail)
            visibility = View.GONE
            setOnClickListener {
                setFicheDetaillee(service, !ficheDetaillee(service))
                dernierAffiche = ""; majFiche()
            }
        }
        val fp = WindowManager.LayoutParams((28 * d).toInt(), (28 * d).toInt(), WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT)
            .apply { gravity = android.view.Gravity.TOP or android.view.Gravity.START }
        cadre.addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or2, ob -> if (r - l != or2 - ol || b - t != ob - ot) principal.post { placerFiche() } }
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = android.view.Gravity.TOP or android.view.Gravity.START }
        try { wm.addView(cadre, params); ficheCadre = cadre; fiche = ficheTextes[0]; ficheParams = params } catch (e: Exception) { Journal.ignoree("Pilotage.creerFiche", e) }
        // un appui sur le texte court ouvre la boîte ; le bouton en haut à droite de la boîte la referme
        cadre.setOnClickListener { if (!ficheDetaillee(service)) basculerDetail(service, true) }
        cadre.setOnTouchListener { _, ev -> if (ev.actionMasked == android.view.MotionEvent.ACTION_DOWN) toucheBulle = SystemClock.elapsedRealtime(); false }
    }

    /** Passe du texte court à la boîte (ou l'inverse), en fondu : ils ne se remplacent pas d'un coup. */
    private fun basculerDetail(c: Context, detail: Boolean) {
        val cadre = ficheCadre ?: return
        cadre.animate().cancel()
        cadre.animate().alpha(0f).setDuration(120).withEndAction {
            setFicheDetaillee(c, detail); dernierAffiche = ""; cleListe = ""; majFiche()
            cadre.alpha = 0f; cadre.animate().alpha(1f).setDuration(200).start()
        }.start()
    }

    /** Où va le texte : collé à la bulle, dessous (dessus si la bulle est en bas de l'écran), aligné sur elle. */
    private fun rectFiche(): android.graphics.Rect? {
        val cadre = ficheCadre ?: return null
        val c = cadre.context
        if (!ficheVisible(c)) return null
        val ecran = cadre.resources.displayMetrics
        val d = ecran.density
        val taille = (TAILLE_FANTOME * d).toInt()
        val bord = (12 * d).toInt()
        val w = cadre.width.takeIf { it > 0 } ?: (260 * d).toInt()
        // la hauteur qu'aura le texte, mesurée avant de le placer : avec l'ancienne, un texte qui s'agrandit au-dessus de la
        // bulle débordait vers le bas puis remontait (« ça rebondit », 24/11/2026)
        val mesure = try {
            cadre.measure(View.MeasureSpec.makeMeasureSpec((ecran.widthPixels - 2 * bord).coerceAtLeast(1), View.MeasureSpec.AT_MOST),
                View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED))
            cadre.measuredHeight.takeIf { it > 0 }
        } catch (_: Exception) { null }
        val fixe = ficheParams?.height ?: 0 // la boîte a une hauteur maximale et défile à l'intérieur
        val h = (if (mesure != null && fixe > 0) minOf(mesure, fixe) else mesure) ?: cadre.height.takeIf { it > 0 } ?: (56 * d).toInt()
        val aDroite = fantomeX + taille / 2 > ecran.widthPixels / 2
        val x = (if (aDroite) fantomeX + taille - w else fantomeX).coerceIn(bord, (ecran.widthPixels - w - bord).coerceAtLeast(bord))
        val gap = (6 * d).toInt()
        val dessous = fantomeY + taille + gap
        val dessus = fantomeY - h - gap
        val enHaut = fantomeY + taille / 2 < ecran.heightPixels / 2
        val y = if ((enHaut && dessous + h <= ecran.heightPixels) || dessus < 0) dessous else dessus
        return android.graphics.Rect(x, y, x + w, y + h)
    }

    /** Le bouton suit le coin haut droit du texte affiché : les deux textes se croisent et n'ont pas la même largeur. */
    private fun placerAgrandir() {
        val b = boutonAgrandir ?: return
        val tv = ficheTextes[ficheCourant] ?: return
        val m = 4 * b.resources.displayMetrics.density
        b.x = tv.right - b.width - m
        b.y = tv.top + m
    }

    /** Place la fiche sous le fantôme (ou au-dessus), alignée sur lui, sans sortir de l'écran. */
    private fun placerFiche() {
        val cadre = ficheCadre ?: return
        val params = ficheParams ?: return
        val ecran = cadre.resources.displayMetrics
        val d = ecran.density
        val taille = (TAILLE_FANTOME * d).toInt()
        val enHaut = fantomeY + taille / 2 < ecran.heightPixels / 2
        val aDroite = fantomeX + taille / 2 > ecran.widthPixels / 2
        val bord = (12 * d).toInt()
        val w = cadre.width.takeIf { it > 0 } ?: (260 * d).toInt() // la fenêtre a la taille du texte
        val ancienX = params.x; val ancienY = params.y
        params.x = (if (aDroite) fantomeX + taille - w else fantomeX).coerceIn(bord, (ecran.widthPixels - w - bord).coerceAtLeast(bord))
        // le texte est toujours collé à la bulle (dessous, ou dessus si elle est en bas) : ce sont les boutons qui
        // sortent ailleurs (calculerPlaces évite le texte)
        rectFiche()?.let { r -> params.x = r.left; params.y = r.top }
        val hauteur = if (params.height > 0) params.height else cadre.height.takeIf { it > 0 } ?: (56 * d).toInt()
        val demiB = 22 * d
        val places = calculerPlaces(d, boutonsVisibles(cadre.context).size)
        dernieresPlaces = places.map { (x, y) -> android.graphics.Rect((x - demiB).toInt(), (y - demiB).toInt(), (x + demiB).toInt(), (y + demiB).toInt()) }
        boutonsEnDessous = places.isNotEmpty() && places.map { it.second }.average() > fantomeY + taille / 2f
        val gravite = (if (enHaut) android.view.Gravity.TOP else android.view.Gravity.BOTTOM) or
            (if (aDroite) android.view.Gravity.END else android.view.Gravity.START)
        ficheTextes.forEach { tv -> tv?.gravity = gravite; (tv?.layoutParams as? android.widget.FrameLayout.LayoutParams)?.gravity = gravite }
        val wm = cadre.context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (params.x != ancienX || params.y != ancienY || !cadre.isAttachedToWindow) try { wm.updateViewLayout(cadre, params) } catch (e: Exception) { Journal.ignoree("Pilotage.placerFiche", e) }
        val fl = fleche; val fp = flecheParams
        if (fl != null && fp != null) {
            val texteVisible = ficheTextes[ficheCourant]?.let { tv -> tv.width.takeIf { it > 0 }?.let { minOf(it, params.width) } } ?: params.width
            // le texte est calé à droite quand le fantôme est à droite : la flèche se met juste à gauche de l'écriture
            val debutTexte = if (aDroite && !ficheDetaillee(cadre.context)) params.x + params.width - texteVisible else params.x
            fp.x = (debutTexte - fp.width - (4 * d).toInt()).let { if (it < 0) params.x + params.width + (4 * d).toInt() else it }
            fp.y = if (enHaut) params.y + (2 * d).toInt() else params.y + hauteur - fp.height - (2 * d).toInt()
            try { wm.updateViewLayout(fl, fp) } catch (e: Exception) { Journal.ignoree("Pilotage.placerFiche", e) }
        }
    }

    private fun majFiche() {
        val cadre = ficheCadre ?: return
        if (rangee) {
            // rangée : pas de texte, et elle ne ressort jamais seule (on peut jouer tranquille) ; le son prévient, et la tête du
            // fantôme s'entoure d'une lueur jaune tant qu'une demande, un « À toi » ou un droit m'attend (16/11/2026)
            vueRangee?.attention = demandeAccord || droit != null || pauseReprenable() || travaux(cadre.context).any { it.attend }
            cadre.visibility = View.GONE; return
        }
        vueRangee?.attention = false
        val b = bulle
        // toujours un texte : ce que fait l'IA, ou ce que la personne doit faire (accord, geste à faire, ▶ pour reprendre)
        val cx = cadre.context
        val qui = nomIA ?: cx.getString(com.backpackoder.pocketgeist.R.string.pg_ia_defini)
        ficheEtat = droit != null || demandeAccord || pauseReprenable() || derniereEstConsigne
        val derniere0: String? = when {
            droit != null -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_droit, qui, nomDroit(cx, droit ?: ""), droitRaison.trimEnd('.', ' '))
            demandeAccord && reboursFin > 0 -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_rebours, qui,
                ((reboursFin - SystemClock.elapsedRealtime() + 999) / 1000).coerceAtLeast(0).toInt())
            // la raison (l'annonce du premier outil) : la personne sait pourquoi l'IA demande et ce qu'elle va faire
            // la phrase dit où la tâche va se faire : dans le cloud, au choix (la question vient après ✓), ou sur ce téléphone
            demandeAccord && choixAppareil -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_ou)
            demandeAccord -> {
                val raison = raisonAccord.trimEnd('.', ' ')
                val (avec, sans) = when {
                    distant -> com.backpackoder.pocketgeist.R.string.pg_fiche_accord_cloud_raison to com.backpackoder.pocketgeist.R.string.pg_fiche_accord_cloud
                    webPossible && Distant.relie(cx) -> com.backpackoder.pocketgeist.R.string.pg_fiche_accord_choix_raison to com.backpackoder.pocketgeist.R.string.pg_fiche_accord_choix
                    else -> com.backpackoder.pocketgeist.R.string.pg_fiche_accord_raison to com.backpackoder.pocketgeist.R.string.pg_fiche_accord
                }
                if (raison.isNotBlank()) cx.getString(avec, qui, raison) else cx.getString(sans, qui)
            }
            enPause() && raisonPause == "a_toi" && distant -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_a_toi_cloud, texteAToi)
            enPause() && raisonPause == "a_toi" -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_a_toi, texteAToi, complementIA(cx))
            enPause() && raisonPause == "question" -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_question, qui, questionTexte)
            enPause() && raisonPause == "ecran" -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_ecran_demande, qui)
            seanceOuverte && !enPause() && SystemClock.elapsedRealtime() - derniereDemande > 60_000L ->
                cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_silence, qui, ((SystemClock.elapsedRealtime() - derniereDemande) / 60_000L).toInt())
            pauseReprenable() && !(Tutoriel.enCours && derniereEstConsigne) -> cx.getString(com.backpackoder.pocketgeist.R.string.pg_fiche_pause, qui)
            // la dernière consigne reste affichée ; sinon la dernière action, comme dans la boîte
            derniereEstConsigne -> synchronized(annonces) { annonces.lastOrNull() }
            else -> synchronized(annonces) { annonces.lastOrNull() } ?: cx.getString(
                if (seanceOuverte && !ecranPris() && !distant) com.backpackoder.pocketgeist.R.string.pg_fiche_sans_ecran else com.backpackoder.pocketgeist.R.string.pg_silence_reflechit, qui)
        }
        val ditDejaOu = demandeAccord || (enPause() && raisonPause == "a_toi")
        val derniere = if (derniere0 != null && distant && Distant.occupe && !ditDejaOu)
            (if (Distant.nom.isBlank()) cx.getString(com.backpackoder.pocketgeist.R.string.pg_sur_distant, derniere0) else cx.getString(com.backpackoder.pocketgeist.R.string.pg_sur_nas, Distant.nom, derniere0)) else derniere0
        val voir = b != null && b.visibility == View.VISIBLE && ficheVisible(cadre.context) && derniere != null
        if (!voir) { cadre.visibility = View.GONE; fleche?.visibility = View.GONE; dernierAffiche = ""; cleListe = ""; vie?.cancel(); vie = null; return }
        fleche?.let { it.visibility = View.VISIBLE; it.alpha = 1f; it.text = if (ficheDetaillee(cadre.context)) "▾" else "▸" }
        val params0 = ficheParams
        boutonAgrandir?.visibility = if (ficheDetaillee(cadre.context)) View.GONE else View.VISIBLE
        if (ficheDetaillee(cadre.context)) {
            // toutes les dernières étapes, la plus récente en surbrillance
            val (tous, premier) = synchronized(annonces) { annonces.toList() to (totalAnnonces - annonces.size + 1) }
            val etat = (demandeAccord || droit != null || pauseReprenable() || tous.isEmpty()) && derniere != tous.lastOrNull()
            val etapes = tous + (if (etat) listOf(derniere!!) else emptyList())
            val liste = ficheListe ?: return
            ficheTextes.forEach { it?.visibility = View.GONE }
            val d0 = cadre.resources.displayMetrics.density
            val cle = "$premier\u0001" + etapes.joinToString("\u0001")
            val sc0 = ficheDefile
            // la boîte n'est refaite que si son contenu change ; elle ne redescend que si on était déjà en bas
            // (ou à l'ouverture) : si on remonte relire, elle reste là où on l'a mise
            val refaire = cle != cleListe
            val suivre = cleListe.isEmpty() || sc0 == null || sc0.scrollY + sc0.height >= liste.height - (16 * d0).toInt()
            if (refaire) {
            cleListe = cle
            vie?.cancel(); vie = null
            liste.removeAllViews()
            etapes.forEachIndexed { i, e ->
                val derniere0 = i == etapes.size - 1
                liste.addView(android.widget.TextView(cadre.context).apply {
                    // le numéro du texte (dans la séance), en plus discret ; la ligne d'état (pause, accord) n'en a pas
                    text = if (i < tous.size) android.text.SpannableString("${premier + i}  $e").apply {
                        val fin = "${premier + i}".length
                        setSpan(android.text.style.ForegroundColorSpan(0xFF9D8FD0.toInt()), 0, fin, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                        setSpan(android.text.style.StyleSpan(android.graphics.Typeface.BOLD), 0, fin, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    } else e
                    textSize = if (derniere0) 13.5f else 12.5f
                    setTextColor(if (derniere0) 0xFFFFFFFF.toInt() else 0xFFE4DEFA.toInt()) // anciennes étapes bien lisibles
                    typeface = android.graphics.Typeface.create("sans-serif-medium", if (derniere0) android.graphics.Typeface.BOLD else android.graphics.Typeface.NORMAL)
                    setShadowLayer(4 * d0, 0f, 1 * d0, 0xC0000000.toInt())
                    if (i > 0) setPadding(0, (4 * d0).toInt(), 0, 0)
                })
            }
            ligneCourante = liste.getChildAt(liste.childCount - 1) as? android.widget.TextView
            baseLigne = null
            ficheDefile?.let { sc ->
                sc.post {
                    val max = (200 * cadre.resources.displayMetrics.density).toInt()
                    val lp = sc.layoutParams
                    val voulu = if (liste.height > max) max else android.widget.FrameLayout.LayoutParams.WRAP_CONTENT
                    if (lp.height != voulu) { lp.height = voulu; sc.layoutParams = lp }
                    if (suivre) sc.post { sc.scrollTo(0, liste.height) }
                }
            }
            }
            ficheBoite?.visibility = View.VISIBLE
            animerFiche()
            principal.removeCallbacks(effacerFiche)
            cadre.animate().cancel(); cadre.alpha = 1f; cadre.visibility = View.VISIBLE
            dernierAffiche = derniere!!
            placerFiche()
            cadre.post { placerFiche() } // hauteur réelle une fois la liste mesurée
            return
        }
        ficheBoite?.visibility = View.GONE; ligneCourante = null; cleListe = ""
        ficheTextes.forEach { it?.visibility = View.VISIBLE }
        placerFiche()
        if (derniere == dernierAffiche && cadre.visibility == View.VISIBLE) return
        if (derniere == dernierAffiche) { cadre.visibility = View.VISIBLE; return }
        if (demandeAccord && reboursFin > 0 && dernierAffiche.isNotEmpty() && ficheEtat) {
            dernierAffiche = derniere!!; texteFiche = derniere.trimEnd('.', '…', ' ')
            ficheTextes[ficheCourant]?.let { it.text = enRelief(texteFiche); it.tag = null }
            return
        }
        dernierAffiche = derniere!!
        principal.removeCallbacks(effacerFiche)
        cadre.animate().cancel(); cadre.alpha = 1f; cadre.visibility = View.VISIBLE
        val d = cadre.resources.displayMetrics.density
        val ancien = ficheTextes[ficheCourant]
        ficheCourant = 1 - ficheCourant
        val nouveau = ficheTextes[ficheCourant] ?: return
        texteFiche = derniere.trimEnd('.', '…', ' ')
        nouveau.text = enRelief(texteFiche)
        nouveau.post { placerAgrandir() }
        ancien?.paint?.shader = null
        animerFiche()
        // l'ancienne action monte et s'efface ; la nouvelle arrive par en dessous (légère transparence : 0,88)
        ancien?.animate()?.translationY(-18 * d)?.alpha(0f)?.setDuration(260)?.start()
        nouveau.translationY = 18 * d; nouveau.alpha = 0f
        nouveau.animate().translationY(0f).alpha(0.88f).setDuration(300).setStartDelay(60).start()
    }

    fun garderBulle(ms: Long) { bulleJusqua = SystemClock.elapsedRealtime() + ms; principal.post { actualiserHalo() } }

    // ---- L'IA ne doit ni actionner la bulle ni être gênée par elle -----------------------------------------------
    private val retablirBulle = Runnable { masque(false); bulle?.alpha = 1f; halo?.alpha = 1f; BulleTravaux.vue?.alpha = 1f }

    private fun masque(oui: Boolean) {
        val wm = (bulle ?: return).context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        listOf(bulle to bulleParams, menu to menuParams, ficheCadre to ficheParams, fleche to flecheParams, BulleTravaux.vue to BulleTravaux.params).forEach { (vue, params) ->
            if (vue == null || params == null) return@forEach
            params.flags = if (oui) params.flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                           else params.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE.inv()
            try { wm.updateViewLayout(vue, params) } catch (e: Exception) { Journal.ignoree("Pilotage.masque", e) }
        }
    }

    /** Fin du passage à travers la bulle en cours (0 : aucun) ; voir Regles.traverserBulle. */
    @Volatile private var traversableJusqua = 0L

    /**
     * Avant un geste de l'IA : si un point du geste tombe sur la bulle, elle devient « traversable » le temps du geste,
     * sans disparaître : le geste atteint ce qu'il y a dessous, la bulle ne réagit pas. Au plus 1,5 s, jamais prolongé,
     * puis au moins 3 s touchable, et jamais juste après que la personne l'a touchée : une IA qui gesticule sans cesse
     * près de la bulle ne peut plus la rendre intouchable (■ et ⏸ marchent toujours ; relecture du 01/12/2026).
     * Faux : le geste tomberait sur la bulle alors qu'elle doit rester touchable ; il est refusé. Appelé hors fil principal.
     */
    fun masquerSiSous(points: List<Pair<Int, Int>>): Boolean {
        val cadre = bulle ?: return true
        if (cadre.visibility != View.VISIBLE || points.isEmpty()) return true
        val verrou = java.util.concurrent.CountDownLatch(1)
        var permis = true
        principal.post {
            try {
                val marge = (12 * cadre.resources.displayMetrics.density).toInt()
                val touche = listOfNotNull(cadre, menu?.takeIf { it.visibility == View.VISIBLE }, ficheCadre?.takeIf { it.visibility == View.VISIBLE },
                        fleche?.takeIf { it.visibility == View.VISIBLE }, BulleTravaux.vue).any { vue ->
                    val pos = IntArray(2); vue.getLocationOnScreen(pos)
                    points.any { (x, y) -> x >= pos[0] - marge && x <= pos[0] + vue.width + marge && y >= pos[1] - marge && y <= pos[1] + vue.height + marge }
                }
                if (touche) {
                    val maintenant = SystemClock.elapsedRealtime()
                    val fin = Regles.traverserBulle(maintenant, traversableJusqua, toucheBulle)
                    if (fin == null) permis = false
                    else if (fin != traversableJusqua) {
                        traversableJusqua = fin
                        masque(true); principal.removeCallbacks(retablirBulle); principal.postDelayed(retablirBulle, fin - maintenant)
                        vientDeMasquer = true
                    }
                }
            } finally { verrou.countDown() }
        }
        verrou.await(300, java.util.concurrent.TimeUnit.MILLISECONDS)
        // Android applique « traversable » aux touchers un peu après : sans cette attente, le geste de l'IA arrivait encore
        // sur le texte de la bulle et l'agrandissait ou le repliait (15/12/2026)
        if (vientDeMasquer) { vientDeMasquer = false; Thread.sleep(150) }
        return permis
    }
    @Volatile private var vientDeMasquer = false

    /** Captures d'écran : bulle et halo restent visibles pour l'instant (mise au point de la bulle). */
    var cacherPendantCapture = false

    fun masquerPourCapture() {
        if (!cacherPendantCapture || (bulle == null && halo == null)) return
        val verrou = java.util.concurrent.CountDownLatch(1)
        principal.post {
            masque(true); bulle?.alpha = 0f; halo?.alpha = 0f; BulleTravaux.vue?.alpha = 0f
            principal.removeCallbacks(retablirBulle); principal.postDelayed(retablirBulle, 3_000)
            verrou.countDown()
        }
        verrou.await(300, java.util.concurrent.TimeUnit.MILLISECONDS)
        Thread.sleep(80) // laisse l'écran se redessiner sans elles
    }

    fun detacher(service: AccessibilityService) {
        principal.post {
            val wm = service.getSystemService(Context.WINDOW_SERVICE) as WindowManager
            halo?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            bulle?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            menu?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            menu = null
            ficheCadre?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            ficheCadre = null
            BulleTravaux.detacher()
            capteur?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            surbrillance?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            surbrillance = null
            capteur = null
            principal.removeCallbacks(cacherEtiquette)
            vueEtiquette?.let { try { wm.removeView(it) } catch (_: Exception) { } }
            vueEtiquette = null // sinon, l'accessibilité rallumée, les petits textes de la bulle ne s'affichaient plus
            lueurOeil?.cancel(); lueurOeil = null; pulsation?.cancel(); pulsation = null; vie?.cancel(); vie = null
            ramener = null; ranger = {}; rangee = false
            boutonInfos = null; pastilleNonLus = null; boutonPause = null; boutonVoir = null; nuage = null; fleche = null
            halo = null; bulle = null; fiche = null
            NotifDemandes.effacer(service) // plus de service : la demande ne peut plus être réglée
        }
    }

    private val verificateur = Runnable { actualiserHalo() }

    private fun actualiserHalo() {
        suivreVerrou() // verrouillé : la bulle se range avant de montrer quoi que ce soit
        // fin automatique si l'IA ne demande plus rien… mais jamais pendant une pause (elle attend la personne)
        val silence = SystemClock.elapsedRealtime() - derniereDemande
        if (Regles.seanceExpiree(seanceOuverte, tacheEnCours, silence, enPause(), raisonPause)) {
            Journal.note("expiration", "silence_s" to silence / 1000)
            fermerSeance(expiree = true) // l'IA est partie sans dire au revoir
        }
        val vue = halo ?: return
        val actif = pilotageActif()
        // pas de halo tant que l'accord n'est pas donné : l'IA n'agit pas encore
        if (demandeAccord && SystemClock.elapsedRealtime() - derniereDemandeAccord > 60_000) { demandeAccord = false; sessionPilote = null; raisonAccord = ""; nomIA = null; rendreLaBulle() } // l'IA est partie
        if (demandeAccord && reboursFin > 0 && SystemClock.elapsedRealtime() >= reboursFin) accepterAccord()
        majLueurOeil()
        // la page où l'IA travaille est affichée : le halo entier, comme quand elle se sert de l'écran ; il dit qui a la main sur cette page
        val suivie = fondAffiche(); val pause = if (suivie && NavigateurFond.aSeanceFond()) SeanceFond.enPause() else enPause()
        val montrer = actif && haloActive(vue.context) && !demandeAccord && !distant
        vue.leger = !ecranPris() && !pause && !suivie // sans l'écran : un liseré fin, pâle et immobile ; la bulle dit que ça travaille
        vue.montrer(montrer, pause)
        val garder = SystemClock.elapsedRealtime() < bulleJusqua
        majNotifDemande() // avant la bulle : en « Notifications seulement », elle dépend de la notification
        bulle?.let { b ->
            // quelque chose à montrer (séance, demande) ; la bulle elle-même suit le réglage « Bulle » (Notifications seulement : cachée)
            val aMontrer = ((actif || garder) && !(enPause() && raisonPause == "arret") || demandeAccord) && bulleActive(b.context)
            val remplacee = barreRemplaceBulle(b.context)
            if (bulleRemplacee && !remplacee) repliParBouton = false // de retour hors de la page, en pause : ▶ sort tout de suite
            bulleRemplacee = remplacee
            val voir = aMontrer && bulleAutorisee(b.context) && !bulleRemplacee
            if (!voir && bulleOuverte) fermerBulle(b.resources.displayMetrics.density, force = true) // même en pause : rien ne reste sans la bulle
            if (voir && b.visibility != View.VISIBLE) { b.alpha = 0f; b.animate().alpha(1f).setDuration(180).start() }
            b.visibility = if (voir) View.VISIBLE else View.GONE
            if (!voir && !bulleOuverte && menu?.visibility == View.VISIBLE) menu?.visibility = View.GONE
            val enPauseManuelle = pauseReprenable()
            val d0 = b.resources.displayMetrics.density
            if (voir && droit != null && !bulleOuverte) ouvrirBulle(d0)
            if (voir && enPauseManuelle && !bulleOuverte && !repliParBouton) ouvrirBulle(d0)
            if (!enPause()) repliParBouton = false
            clignoter(voir && enPauseManuelle)
            val fini = distant && raisonPause == "a_toi" && aToiOuvert
            val enQuestion = enPause() && raisonPause == "question"
            // le bouton des échanges devient jaune quand une question de l'IA m'attend
            ((boutonEchanges?.background) as? android.graphics.drawable.GradientDrawable)?.setColor(if (questionEtat == "attente") 0xEED9A528.toInt() else 0xEE3A3F55.toInt())
            boutonPause?.setImageResource(if (enQuestion) com.backpackoder.pocketgeist.R.drawable.ic_pg_question else if (fini) com.backpackoder.pocketgeist.R.drawable.ic_pg_valider else if (enPauseManuelle) com.backpackoder.pocketgeist.R.drawable.ic_pg_lecture else com.backpackoder.pocketgeist.R.drawable.ic_pg_pause)
            boutonPause?.contentDescription = b.context.getString(if (enQuestion) com.backpackoder.pocketgeist.R.string.pg_bulle_repondre else if (fini) com.backpackoder.pocketgeist.R.string.pg_bulle_fini
                else if (distant && raisonPause == "a_toi") com.backpackoder.pocketgeist.R.string.pg_bulle_aller_ecran
                else if (enPauseManuelle) com.backpackoder.pocketgeist.R.string.pg_bulle_reprendre else com.backpackoder.pocketgeist.R.string.pg_bulle_pause)
            if (!aMontrer) { synchronized(annonces) { annonces.clear(); totalAnnonces = 0 }; if (!tacheEnCours) nomIA = null } // séance finie
        }
        com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee?.majMain()
        majPastilles()
        majFiche()
        SeanceFond.tic(); travauxChanges(); VeilleurFil.veiller()
        principal.removeCallbacks(verificateur)
        if (actif || garder || demandeAccord || SeanceFond.actif()) principal.postDelayed(verificateur, 1_000)
    }

    /** Le bouton Reprendre pulse avec un halo violet tant que l'IA attend qu'on la relance. */
    private var pulsation: android.animation.ValueAnimator? = null
    private fun clignoter(oui: Boolean) {
        val bouton = boutonPause ?: return
        val d = bouton.resources.displayMetrics.density
        if (!oui) {
            if (pulsation != null) (bouton.background as? android.graphics.drawable.GradientDrawable)?.apply { setColor(0xEE3A3F55.toInt()); setStroke((2 * d).toInt(), 0xFFFFFFFF.toInt()) }
            pulsation?.cancel(); pulsation = null
            bouton.scaleX = 1f; bouton.scaleY = 1f; bouton.elevation = 6 * d
            return
        }
        if (pulsation != null) return
        (bouton.background as? android.graphics.drawable.GradientDrawable)?.setColor(0xFFF59E3B.toInt()) // orange, comme le halo en pause
        pulsation = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 900; repeatCount = android.animation.ValueAnimator.INFINITE; repeatMode = android.animation.ValueAnimator.REVERSE
            addUpdateListener { va ->
                val t = va.animatedValue as Float
                if (bouton.alpha < 0.9f) return@addUpdateListener // pendant l'animation d'ouverture
                bouton.scaleX = 1f + 0.2f * t; bouton.scaleY = bouton.scaleX
                bouton.elevation = (6 + 10 * t) * d
                (bouton.background as? android.graphics.drawable.GradientDrawable)?.setStroke((2 * d + 2 * d * t).toInt(),
                    android.graphics.Color.argb(255, 255 - (75 * t).toInt(), 255 - (120 * t).toInt(), 255))
            }
            start()
        }
    }

    private class VueHalo(contexte: Context) : View(contexte) {
        private val densite = resources.displayMetrics.density
        private val pinceau = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 5 * densite }
        private val cadre = RectF()
        private var phase = 0f
        private var pause = false
        var leger = false
            set(v) { if (field != v) { field = v; if (v && animation.isRunning) animation.pause() else if (!v && !pause && animation.isPaused) animation.resume(); invalidate() } }
        private val animation = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 2_400; repeatCount = ValueAnimator.INFINITE
            addUpdateListener { phase = it.animatedValue as Float; invalidate() }
        }

        private var fin = 0f           // 0 → 1 pendant l'animation de fin
        private var finAnim: ValueAnimator? = null


        fun montrer(oui: Boolean, enPause: Boolean) {
            pause = enPause
            // en pause, le halo s'arrête de bouger (on ne croit pas que l'IA travaille encore)
            if (enPause && animation.isRunning) animation.pause() else if (!enPause && animation.isPaused) animation.resume()
            if (oui) {
                finAnim?.cancel(); finAnim = null; fin = 0f
                if (visibility != VISIBLE) { visibility = VISIBLE; animation.start(); if (enPause) animation.pause() }
            } else if (visibility == VISIBLE && finAnim == null) {
                // Fin de séance : le liseré passe au vert, s'élargit et s'efface (on voit nettement que c'est fini)
                finAnim = ValueAnimator.ofFloat(0f, 1f).apply {
                    duration = 900
                    addUpdateListener { fin = it.animatedValue as Float; invalidate() }
                    addListener(object : android.animation.AnimatorListenerAdapter() {
                        override fun onAnimationEnd(a: android.animation.Animator) {
                            if (fin >= 1f) { animation.cancel(); visibility = GONE; fin = 0f }
                            finAnim = null
                        }
                    })
                    start()
                }
            }
            invalidate()
        }

        override fun onDraw(canvas: Canvas) {
            val e = pinceau.strokeWidth / 2
            cadre.set(e, e, width - e, height - e)
            if (fin > 0f) {
                // Animation de fin : vert, plus épais, qui s'efface
                pinceau.shader = null
                pinceau.color = 0xFF5EE3A1.toInt()
                pinceau.alpha = ((1f - fin) * 255).toInt().coerceIn(0, 255)
                pinceau.strokeWidth = 5 * densite * (1f + 1.6f * fin)
                val e2 = pinceau.strokeWidth / 2
                cadre.set(e2, e2, width - e2, height - e2)
                canvas.drawRoundRect(cadre, 28 * densite, 28 * densite, pinceau)
                pinceau.alpha = 255; pinceau.strokeWidth = 5 * densite
                return
            }
            if (leger && !pause) { // l'IA travaille sans l'écran : à peine visible, pas d'animation
                pinceau.shader = null; pinceau.color = 0x5590A4C8; pinceau.strokeWidth = 2 * densite
                val e2 = pinceau.strokeWidth / 2
                cadre.set(e2, e2, width - e2, height - e2)
                canvas.drawRoundRect(cadre, 28 * densite, 28 * densite, pinceau)
                pinceau.strokeWidth = 5 * densite; return
            }
            val couleurs = if (pause) intArrayOf(0xFFFFB45E.toInt(), 0x66FFB45E, 0xFFFFB45E.toInt())
                           else intArrayOf(0xFFB39DFF.toInt(), 0xFF7C5CFA.toInt(), 0x55B39DFF, 0xFFB39DFF.toInt())
            pinceau.alpha = 255 // le liseré pâle « sans l'écran » laissait sa transparence : le halo restait presque invisible (30/12/2026)
            val decalage = phase * (width + height)
            pinceau.shader = LinearGradient(-decalage, 0f, width + height - decalage, height.toFloat(), couleurs, null, Shader.TileMode.MIRROR)
            val rayon = 28 * densite
            canvas.drawRoundRect(cadre, rayon, rayon, pinceau)
        }
    }
}
