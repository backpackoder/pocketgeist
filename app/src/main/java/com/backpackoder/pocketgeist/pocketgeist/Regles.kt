package com.backpackoder.pocketgeist.pocketgeist

/**
 * Les règles de la séance, sans Android (testées dans RèglesTest, lot 4 de l'évaluation du 14/11/2026).
 * Les temps sont en millisecondes (horloge du téléphone).
 */
object Regles {
    val MOTS_SENSIBLES = Regex("^(envoyer|envoi|send|enviar|répondre et envoyer|payer|pay|pagar|paiement|payment|pago|" +
        "payer maintenant|pay now|pagar ahora|acheter|buy|buy now|comprar|acheter maintenant|commander|order|place order|" +
        "passer (la )?commande|confirmer (la )?commande|confirmer (le )?paiement|valider (le )?paiement|confirm (order|payment|purchase)|" +
        "confirmar (pedido|pago|compra)|réaliser la commande|virement|faire un virement|transf[eé]rer|transfer|transferir|envoyer l'argent|" +
        "send money|enviar dinero|supprimer|delete|eliminar|borrar|effacer|supprimer définitivement|delete forever|delete permanently|" +
        "eliminar (definitivamente|para siempre)|vider la corbeille|empty trash|vaciar papelera|publier|publish|post|publicar|tweet|" +
        "poster|partager maintenant|share now|compartir ahora|s'abonner|subscribe|suscribirse|souscrire)$", RegexOption.IGNORE_CASE)

    /** Le libellé (texte ou description d'une icône) est un bouton d'envoi, de paiement, de suppression ou de publication
     *  (01/12/2026 : ces boutons demandent l'accord de la personne, droit envoi_ia). Mêmes mots sur le PC et dans le cloud. */
    fun libelleSensible(texte: String?): Boolean = texte != null && MOTS_SENSIBLES.matches(texte.trim().trimEnd('.', '…', '!', ' ').trim())


    /** L'IA tient l'écran pendant 5 s après sa dernière action à l'écran (elle enchaîne souvent geste, lecture, geste). */
    const val ECRAN_TENU_MS = 5_000L
    /** Je me sers de mon écran si j'ai fait un geste il y a moins de 4 s : l'IA me redemande la main. */
    const val GESTE_RECENT_MS = 4_000L
    /** Sans aucun signe de vie de l'IA pendant 3 min, la séance se termine (conversation fermée sans finir). */
    const val SEANCE_EXPIRATION_MS = 180_000L
    /** Une pause qui attend la personne dure plus longtemps (10 min) avant d'abandonner. */
    const val SEANCE_EXPIRATION_PAUSE_MS = 600_000L

    fun ecranPris(utilise: Boolean, derniereActionEcran: Long, maintenant: Long) =
        utilise && maintenant - derniereActionEcran < ECRAN_TENU_MS

    /** L'IA veut l'écran : faut-il me redemander la main (je m'en sers en ce moment) ? Le toucher qui vient de donner l'accord ou
     *  d'appuyer sur ▶ (avant « depuis », + 300 ms) ne compte pas : il remettait en pause aussitôt, plusieurs fois d'affilée (19/11/2026). */
    fun redemanderEcran(pris: Boolean, seanceOuverte: Boolean, enPause: Boolean, dernierGeste: Long?, maintenant: Long, depuis: Long = 0L) =
        !pris && seanceOuverte && !enPause && dernierGeste != null && maintenant - dernierGeste <= GESTE_RECENT_MS &&
            dernierGeste > depuis + 300

    /** Mes gestes mettent-ils en pause ? Seulement si l'IA tient l'écran, et jamais pour une séance sur un autre appareil. */
    fun gesteMetEnPause(distant: Boolean, pris: Boolean) = !distant && pris

    /** La séance s'est-elle terminée d'elle-même ? Jamais pendant une pause d'arrêt (■ est déjà une fin). */
    fun seanceExpiree(ouverte: Boolean, tacheEnCours: Boolean, silence: Long, enPause: Boolean, raisonPause: String?) =
        ouverte && !tacheEnCours && ((!enPause && silence > SEANCE_EXPIRATION_MS) ||
            (enPause && raisonPause != "arret" && silence > SEANCE_EXPIRATION_PAUSE_MS))

    /** Délai avant de réessayer la liaison avec l'appareil distant : double à chaque échec, de 15 s à 5 min. */
    fun prochaineAttente(attente: Long) = minOf(attente * 2, 300_000L).coerceAtLeast(15_000L)
}
