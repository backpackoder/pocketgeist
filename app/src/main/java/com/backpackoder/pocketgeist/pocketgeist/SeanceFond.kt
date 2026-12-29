package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.os.SystemClock
import com.backpackoder.pocketgeist.R

/**
 * La séance d'une IA qui travaille dans le navigateur en arrière-plan pendant qu'une AUTRE se sert de l'écran de ce téléphone
 * (29/12/2026). Elle a son propre accord, sa pause et son arrêt ; elle ne fait rien d'autre que le navigateur. Seule sur le
 * téléphone, une IA passe toujours par Pilotage : cette séance n'existe que quand il y en a deux.
 */
object SeanceFond {
    class Etat(val id: String, val ia: String, val texte: String, val pause: String?, val aToi: String, val permis: Set<String>)

    @Volatile private var id: String? = null
    @Volatile private var ia = ""
    @Volatile private var texte = ""
    @Volatile private var texteAToi = ""
    @Volatile private var accord = false
    @Volatile private var pause: String? = null
    @Volatile private var derniere = 0L
    @Volatile private var permis: Set<String> = emptySet()
    @Volatile private var ferme: Pair<String, Pair<String, Long>>? = null   // la dernière IA renvoyée : (elle, (refus ou arret, quand))

    fun actif() = id != null
    /** La séance a l'accord de la personne (une simple demande ne compte pas). */
    fun ouverte() = id != null && accord
    fun est(session: String) = id != null && id == session
    fun enPause() = pause != null
    fun permet(cle: String) = cle in permis

    /** null : elle peut agir ; sinon le message à lui rendre. [raison] : ce qu'elle a dit vouloir faire. */
    @Synchronized
    fun porte(c: Context, session: String, nom: String, raison: String): String? {
        val t = SystemClock.elapsedRealtime()
        ferme?.let { (qui, quoi) -> if (qui == session && t - quoi.second < 5_000L) return if (quoi.first == "arret")
            "STOPPED: l'utilisateur a arrêté le pilotage. Ne réessaie pas tout seul : demande-lui dans la conversation."
            else "REFUSED: l'utilisateur a refusé que tu pilotes son téléphone. Ne réessaie pas : dis-le-lui dans la conversation et demande-lui ce qu'il préfère." }
        if (id != null && id != session) return "PAUSE: OCCUPE: deux autres IA travaillent déjà sur ce téléphone ; attends que l'une ait fini"
        if (NavigateurFond.occupeParUnAutre(session)) return NavigateurFond.OCCUPE
        if (id == null) {
            id = session; ia = nom; texte = raison; accord = Pilotage.modeAccord(c) == "rien" && !Pilotage.apresArret; pause = null; texteAToi = ""; permis = emptySet()
            Journal.note("fond", "demande" to !accord)
            derniere = t; Pilotage.travauxChanges()
        }
        derniere = t
        if (!accord) return Pilotage.ATTENTE_ACCORD + " (il doit toucher la bulle de Pocketgeist et autoriser) ; réessaie dans quelques secondes"
        return refusPause()
    }

    fun refusPause(): String? = when (pause) {
        null -> null
        "a_toi" -> "PAUSE: l'utilisateur fait le geste que tu lui as demandé ; attends qu'il appuie sur ▶"
        else -> "PAUSE: l'utilisateur a mis le pilotage en pause ; attends qu'il reprenne"
    }

    /** Qui a la main sur sa page, le nom de l'IA, et ce qu'elle dit. */
    fun mainSurPage() = Triple(Travaux.main(pause != null, pause, false), ia, if (pause == "a_toi") texteAToi else texte)

    fun presence() { if (id != null) derniere = SystemClock.elapsedRealtime() }
    fun annoncer(t: String) {
        val v = t.trim().replace('\n', ' ').take(220); if (v.isEmpty() || v == texte) return
        texte = v; presence(); Pilotage.travauxChanges()
    }
    fun aToi(t: String) { texteAToi = t.trim().trimEnd('.').take(200); pause = "a_toi"; presence(); Pilotage.travauxChanges() }

    // ---- ce que la personne fait dans la bulle ----
    fun accepter() { if (id == null || accord) return; accord = true; Pilotage.apresArret = false; Journal.note("fond", "accepte" to true); presence(); Pilotage.travauxChanges() }
    fun refuser() = renvoyer("refus")
    fun arreter() { Pilotage.apresArret = true; renvoyer("arret") }
    fun mettreEnPause() { if (accord && pause == null) { pause = "manuelle"; Journal.note("fond", "pause" to true); Pilotage.travauxChanges() } }
    fun reprendre() { if (pause != null) { pause = null; texteAToi = ""; NavigateurFond.relire(); presence(); Journal.note("fond", "pause" to false); Pilotage.travauxChanges() } }
    private fun renvoyer(quoi: String) { val i = id ?: return; ferme = i to (quoi to SystemClock.elapsedRealtime()); finir(quoi) }

    @Synchronized
    fun finir(pourquoi: String = "fini") {
        if (id == null) return
        Journal.note("fond", "fin" to pourquoi)
        if (pause != null) Pilotage.apresArret = true
        vider(); Pilotage.fermerPageFond(); Pilotage.travauxChanges()
    }
    private fun vider() { id = null; accord = false; pause = null; texte = ""; texteAToi = ""; permis = emptySet(); ia = "" }

    /** Une fois par seconde : l'IA partie sans rien dire. */
    fun tic() {
        if (id == null) return
        val silence = SystemClock.elapsedRealtime() - derniere
        if (!accord && silence > 60_000L || accord && Regles.seanceExpiree(true, false, silence, pause != null, pause)) finir("expire")
    }

    /** L'IA travaillait seule en arrière-plan, une autre vient demander l'écran : sa séance continue ici. */
    @Synchronized fun adopter(e: Etat) {
        id = e.id; ia = e.ia; texte = e.texte; pause = e.pause; texteAToi = e.aToi; permis = e.permis; accord = true
        derniere = SystemClock.elapsedRealtime()
    }
    /** L'écran est de nouveau libre : elle redevient la séance de la bulle. null : rien à reprendre (une demande se refait seule). */
    @Synchronized fun rendre(): Etat? {
        val e = id?.takeIf { accord }?.let { Etat(it, ia, texte, pause, texteAToi, permis) }
        vider(); return e
    }

    fun travail(c: Context): Travaux.Travail? = id?.let {
        Travaux.Travail(it, Travaux.Lieu.FOND, c.getString(R.string.pg_travail_fond), ia, if (pause == "a_toi") texteAToi else texte, when {
            !accord -> Travaux.Etat.DEMANDE
            pause == "a_toi" -> Travaux.Etat.A_TOI
            pause != null -> Travaux.Etat.PAUSE
            else -> Travaux.Etat.TRAVAILLE
        })
    }
}
