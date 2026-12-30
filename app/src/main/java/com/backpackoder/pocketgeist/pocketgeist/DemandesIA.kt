package com.backpackoder.pocketgeist.pocketgeist

/**
 * Ce que l'IA attend de la personne en ce moment, et la notification qui va avec (01/12/2026) : accord, droit, « À toi »,
 * question, écran redemandé, pause à reprendre. Logique pure (sans Android) : Pilotage donne l'état, la notification
 * (NotifDemandes) et la bulle suivent. Une seule demande à la fois, donc une seule notification : elle se met à jour
 * sur place et disparaît dès que plus rien n'attend.
 */
object DemandesIA {
    enum class Genre { ACCORD, DROIT, A_TOI, QUESTION, ECRAN, PAUSE }

    /** Les boutons d'une notification. Ils ne font que ce que font les boutons de la bulle pour la même demande. */
    enum class Bouton { AUTORISER, REFUSER, ICI, DANS_LE_CLOUD, SEANCE, TOUJOURS, FINI, ALLER_ECRAN, REPONDRE, REPRENDRE }

    /** Ce qu'ouvre un appui sur la notification elle-même. */
    enum class Ouvrir { BULLE, QUESTION, VUE }

    data class Etat(
        val demandeAccord: Boolean = false,
        /** La demande propose où faire la tâche (ce téléphone ou le cloud) : mêmes choix que la bulle après ✓. */
        val choixAppareil: Boolean = false,
        /** La séance est sur un autre appareil (navigateur cloud relayé par ce téléphone). */
        val distant: Boolean = false,
        val droit: String? = null,
        val enPause: Boolean = false,
        val raisonPause: String? = null,
        val texteAToi: String = "",
        val questionNum: Int = 0,
        /** Le tutoriel mène sa propre séance avec la bulle : pas de notification. */
        val tutoriel: Boolean = false,
    )

    /**
     * [cle] : la même tant que c'est la même demande (le texte peut changer, ex. le compte à rebours : mise à jour sans
     * nouveau son) ; une autre clé = une nouvelle demande (elle sonne). [alerte] : faux pour une pause que la personne a
     * faite elle-même (toucher l'écran, ⏸) : la notification est là pour reprendre, sans sonner.
     */
    data class Demande(val genre: Genre, val cle: String, val boutons: List<Bouton>, val ouvrir: Ouvrir, val alerte: Boolean = true)

    /** La barre de la page de l'IA remplace la bulle : une seule IA, celle de la page, et rien d'autre à me demander. */
    fun barreRemplaceBulle(barre: Boolean, demandeAccord: Boolean, tutoriel: Boolean, nombreIA: Int) = barre && !demandeAccord && !tutoriel && nombreIA < 2

    /** Même ordre que le texte de la bulle (Pilotage.majFiche) : droit, accord, puis les pauses. */
    fun demande(e: Etat): Demande? {
        if (e.tutoriel) return null
        e.droit?.let { return Demande(Genre.DROIT, "droit:$it", listOf(Bouton.SEANCE, Bouton.TOUJOURS, Bouton.REFUSER), Ouvrir.BULLE) }
        if (e.demandeAccord) return Demande(Genre.ACCORD, "accord",
            if (e.choixAppareil) listOf(Bouton.ICI, Bouton.DANS_LE_CLOUD, Bouton.REFUSER) else listOf(Bouton.AUTORISER, Bouton.REFUSER), Ouvrir.BULLE)
        if (!e.enPause) return null
        return when (e.raisonPause) {
            // sur l'autre appareil, le geste se fait dans sa page : on peut y aller, puis dire « J'ai fini »
            "a_toi" -> if (e.distant) Demande(Genre.A_TOI, "a_toi:${e.texteAToi}", listOf(Bouton.ALLER_ECRAN, Bouton.FINI), Ouvrir.VUE)
                else Demande(Genre.A_TOI, "a_toi:${e.texteAToi}", listOf(Bouton.FINI), Ouvrir.BULLE)
            "question" -> Demande(Genre.QUESTION, "question:${e.questionNum}", listOf(Bouton.REPONDRE), Ouvrir.QUESTION)
            "ecran" -> Demande(Genre.ECRAN, "ecran", listOf(Bouton.REPRENDRE), Ouvrir.BULLE)
            "manuelle", "utilisateur" -> Demande(Genre.PAUSE, "pause:${e.raisonPause}", listOf(Bouton.REPRENDRE), Ouvrir.BULLE, alerte = false)
            else -> null // « arret » : rien à demander
        }
    }

    const val MODE_BULLE = "bulle"
    const val MODE_NOTIFS = "notifs"

    /**
     * La bulle s'affiche-t-elle (quand il y a quelque chose à montrer) ? Toujours en mode « Bulle et notifications ».
     * En « Notifications seulement » : non, sauf si les notifications ne peuvent pas s'afficher (bloquées : la bulle reste
     * le seul moyen de répondre), si la personne a touché la notification d'une demande (la bulle s'ouvre pour elle le
     * temps de cette demande) ou pendant le tutoriel (il montre la bulle).
     */
    fun bulleVisible(mode: String, notifsPossibles: Boolean, bulleDemandee: Boolean, tutoriel: Boolean): Boolean =
        mode != MODE_NOTIFS || !notifsPossibles || bulleDemandee || tutoriel
}
