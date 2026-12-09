package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import com.backpackoder.pocketgeist.R

/**
 * Pocketgeist : le tutoriel « Découvrir Pocketgeist ». Il fait vivre une vraie séance, sans IA : la bulle, le halo,
 * l'accord, le texte, la pause et l'arrêt. Chaque étape est VÉRIFIÉE par Pocketgeist lui-même (la bulle a bougé, la
 * boîte s'est ouverte, c'est bien le bouton du volume…) : si ce n'est pas le bon geste, il le dit et redemande.
 * Ce qu'il faut toucher est entouré en orange. Un seul geste de pause est essayé (toucher l'écran) : les boutons du
 * téléphone et le volet font pareil, c'est seulement dit. Proposé au premier lancement, rejouable depuis l'accueil. Les autres IA attendent pendant ce temps.
 * Si une fonction est ajoutée à la bulle, ajouter son étape ici.
 */
object Tutoriel {
    const val SESSION = "tutoriel"
    private val principal = Handler(Looper.getMainLooper())
    @Volatile var enCours = false
        private set

    /** Une étape : la consigne, et comment Pocketgeist sait qu'elle est faite. */
    private sealed class Etape(val texte: Int) {
        /** Un geste sur la bulle ou son texte (pas de pause) : vérifié par l'état de la bulle. */
        class Bulle(texte: Int, val cible: () -> Pilotage.Cible?, val fait: (Context) -> Boolean) : Etape(texte)
        /** Un geste qui met en pause : vérifié par sa nature (toucher, volume…), puis ▶. */
        class Geste(texte: Int, val types: Set<String>) : Etape(texte)
        /** Une consigne « À toi », comme celles des IA : le geste demandé est ▶. */
        class AToi(texte: Int) : Etape(texte)
        /** Une explication (dans Pocketgeist, ce qui est expliqué entouré) : ▶ quand c'est lu. */
        class Info(texte: Int, val element: Int) : Etape(texte)
        /** Ouvrir les réglages de Pocketgeist. */
        class Reglages(texte: Int) : Etape(texte)
    }

    private var deplacements0 = 0
    private var cacheVu = false
    private var mode0 = true
    private var modeChange = false

    private val ETAPES: List<Etape> = listOf(
        Etape.Bulle(R.string.pg_tuto_bouger, { Pilotage.Cible.BULLE }) { Pilotage.deplacements > deplacements0 },
        Etape.Bulle(R.string.pg_tuto_texte, { Pilotage.Cible.TEXTE }) { Pilotage.ficheDetaillee(it) },
        Etape.Bulle(R.string.pg_tuto_replier, { Pilotage.Cible.REPLIER }) { !Pilotage.ficheDetaillee(it) },
        Etape.Bulle(R.string.pg_tuto_cacher, { Pilotage.Cible.INFOS }) {
            if (!Pilotage.ficheVisible(it)) cacheVu = true
            cacheVu && Pilotage.ficheVisible(it)
        },
        // le bouton de mode : on l'essaie une fois, puis on revient au mode de départ
        Etape.Bulle(R.string.pg_tuto_mode, { if (Pilotage.bulleEstOuverte()) Pilotage.Cible.MODE else Pilotage.Cible.BULLE }) {
            val m = Pilotage.pauseSiUtilisateur(it)
            if (m != mode0) modeChange = true
            modeChange && m == mode0
        },
        // un seul essai (toucher) ; les boutons et le volet font pareil, c'est dit sans les faire essayer un par un
        Etape.Geste(R.string.pg_tuto_toucher, setOf("toucher")),
        Etape.AToi(R.string.pg_tuto_a_toi),
        Etape.Info(R.string.pg_tuto_assistant, R.string.pg_assistant_titre),
        Etape.Reglages(R.string.pg_tuto_reglages),
    )

    private enum class Phase { CONSIGNE, REUSSI, ERREUR, TRANSITION, FIN }
    private var index = -1
    private var phase = Phase.CONSIGNE
    private var debut = 0L      // début de l'étape (les gestes d'avant ne comptent pas)
    private var pauseVue = 0L   // quand la pause est arrivée (on laisse 2 s au bon geste pour être reconnu)
    private var erreurs = 0

    fun demarrer(c: Context) {
        if (enCours) return
        enCours = true; index = -1; phase = Phase.CONSIGNE; erreurs = 0
        // 1) l'accord, comme pour une vraie IA : la bulle le demande (sans halo)
        Pilotage.nomIA = c.getString(R.string.pg_tuto_nom)
        Pilotage.demarrerTutoriel(c)
        principal.postDelayed(::suivre, 800)
    }

    fun arreter() {
        if (!enCours) return
        enCours = false
        principal.removeCallbacksAndMessages(null)
        Pilotage.cibleTuto = null
        Pilotage.finirTutoriel()
    }

    private fun suivre() {
        if (!enCours) return
        val c = Pilotage.contexte() ?: return arreter()
        if (Pilotage.tutorielArrete()) return arreter() // ■ Arrêter, ou ✕ Refuser
        if (Pilotage.tutorielAccepte()) etape(c) // sinon : la personne n'a pas encore autorisé
        principal.postDelayed(::suivre, 300)
    }

    private fun etape(c: Context) {
        if (index < 0) { Pilotage.preparerTutoriel(c); montrer(c, 0); return }
        val e = ETAPES.getOrNull(index) ?: return
        val pause = Pilotage.enPause()
        val pauseUtilisateur = pause && Pilotage.raisonPause == "utilisateur"
        when (phase) {
            Phase.TRANSITION, Phase.FIN -> {}
            Phase.REUSSI -> if (!pause) transition(c, index + 1, null) // ▶ : étape suivante
            Phase.ERREUR -> if (!pause) montrer(c, index)              // ▶ : on réessaie
            Phase.CONSIGNE -> when (e) {
                is Etape.Bulle -> when {
                    e.fait(c) -> reussi(c, R.string.pg_tuto_bravo)
                    pauseUtilisateur -> erreur(c, e)
                }
                is Etape.Geste -> if (pauseUtilisateur) {
                    val maintenant = SystemClock.elapsedRealtime()
                    if (pauseVue == 0L) pauseVue = maintenant
                    when {
                        Pilotage.gesteVu(e.types, debut) -> reussi(c, R.string.pg_tuto_bien_vu)
                        maintenant - pauseVue > 2_000 -> erreur(c, e)
                    }
                }
                is Etape.AToi -> if (!pause) transition(c, index + 1, R.string.pg_tuto_bravo)
                is Etape.Info -> if (!pause) transition(c, index + 1, null)
                is Etape.Reglages -> if (Pilotage.reglagesPocketgeistOuverts) reussi(c, R.string.pg_tuto_bravo)
            }
        }
    }

    /** Étape réussie : « Bravo », puis la suivante ; en pause, on attend d'abord ▶ (entouré). */
    private fun reussi(c: Context, texte: Int) {
        erreurs = 0
        if (Pilotage.enPause()) {
            phase = Phase.REUSSI
            Pilotage.consigneTuto(c.getString(if (texte == R.string.pg_tuto_bien_vu) texte else R.string.pg_tuto_bravo_pause))
            Pilotage.cibleTuto = { Pilotage.rectCible(Pilotage.Cible.REPRENDRE) }
        } else transition(c, index + 1, texte)
    }

    /** Pas le bon geste : on le dit, ▶ puis on réessaie. Un geste que ce téléphone ne laisse pas voir : on passe. */
    private fun erreur(c: Context, e: Etape) {
        erreurs++
        Pilotage.cibleTuto = { Pilotage.rectCible(Pilotage.Cible.REPRENDRE) }
        if (e is Etape.Geste && erreurs >= 2) {
            phase = Phase.REUSSI; erreurs = 0
            Pilotage.consigneTuto(c.getString(R.string.pg_tuto_pas_reconnu))
            return
        }
        phase = Phase.ERREUR
        Pilotage.consigneTuto(c.getString(R.string.pg_tuto_pas_ca, nomGeste(c, Pilotage.dernierGeste(debut))))
    }

    /** Un temps entre deux étapes : la consigne suivante n'arrive pas d'un coup. */
    private fun transition(c: Context, suivante: Int, texte: Int?) {
        phase = Phase.TRANSITION
        Pilotage.cibleTuto = null
        if (texte != null) Pilotage.consigneTuto(c.getString(texte))
        principal.postDelayed({ if (enCours) montrer(c, suivante) }, if (texte != null) 1_400L else 500L)
    }

    private fun montrer(c: Context, i: Int) {
        var k = i
        // « On travaille à deux » : toucher ne met pas en pause, ces étapes sont sautées
        while (k < ETAPES.size && ETAPES[k] is Etape.Geste && !Pilotage.pauseSiUtilisateur(c)) k++
        if (k != index) erreurs = 0
        index = k; phase = Phase.CONSIGNE; debut = SystemClock.elapsedRealtime(); pauseVue = 0L
        if (k >= ETAPES.size) return fin(c)
        when (val e = ETAPES[k]) {
            is Etape.Bulle -> {
                deplacements0 = Pilotage.deplacements; cacheVu = false; mode0 = Pilotage.pauseSiUtilisateur(c); modeChange = false
                Pilotage.consigneTuto(c.getString(e.texte))
                Pilotage.cibleTuto = { e.cible()?.let { Pilotage.rectCible(it) } }
            }
            is Etape.Geste -> { Pilotage.cibleTuto = null; Pilotage.consigneTuto(c.getString(e.texte)) }
            is Etape.AToi -> { Pilotage.cibleTuto = { Pilotage.rectCible(Pilotage.Cible.REPRENDRE) }; Pilotage.aToi(c.getString(e.texte)) }
            is Etape.Info -> {
                if (!Pilotage.pocketgeistDevant()) Pilotage.ouvrirPocketgeist()
                Pilotage.consigneTuto(c.getString(e.texte))
                Pilotage.mettreEnPause() // ▶ dans la bulle : « j'ai lu »
                val nom = c.getString(e.element)
                Pilotage.cibleTuto = { Pilotage.rectElement(nom) }
            }
            is Etape.Reglages -> {
                if (!Pilotage.pocketgeistDevant()) Pilotage.ouvrirPocketgeist()
                Pilotage.consigneTuto(c.getString(e.texte))
                val roue = c.getString(R.string.pg_reglages)
                Pilotage.cibleTuto = { if (Pilotage.reglagesPocketgeistOuverts) null else Pilotage.rectElement(roue) }
            }
        }
    }

    /** Dernière étape : arrêter avec ■ (son de fin) ; sans ■ dans la minute, le tutoriel se termine seul. */
    private fun fin(c: Context) {
        phase = Phase.FIN; index = ETAPES.size
        Pilotage.consigneTuto(c.getString(R.string.pg_tuto_fin))
        Pilotage.cibleTuto = { Pilotage.rectCible(Pilotage.Cible.ARRET) }
        principal.postDelayed({ if (enCours) { Pilotage.fermerSeance(); arreter() } }, 60_000)
    }

    private fun nomGeste(c: Context, type: String?) = c.getString(when (type) {
        "toucher" -> R.string.pg_geste_toucher
        "volume" -> R.string.pg_geste_volume
        "volet" -> R.string.pg_geste_volet
        "accueil" -> R.string.pg_geste_accueil
        "recentes" -> R.string.pg_geste_recentes
        "retour" -> R.string.pg_geste_retour
        "ecran" -> R.string.pg_geste_ecran
        "capture" -> R.string.pg_geste_capture
        "systeme" -> R.string.pg_geste_systeme
        "touche" -> R.string.pg_geste_touche
        else -> R.string.pg_geste_inconnu
    })
}
