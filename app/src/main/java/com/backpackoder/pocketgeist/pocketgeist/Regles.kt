package com.backpackoder.pocketgeist.pocketgeist

/**
 * Les règles de la séance, sans Android (testées dans RèglesTest, lot 4 de l'évaluation du 14/11/2026).
 * Les temps sont en millisecondes (horloge du téléphone).
 */
object Regles {
    /** Les verbes (ou phrases) d'un bouton d'envoi, de paiement, de suppression ou de publication. Un libellé est sensible
     *  s'il COMMENCE par l'un d'eux, suivi de rien ou d'autres mots (« Payer 12,00 € », « Send message », « Supprimer le
     *  compte ») : ^(VERBE)( .*)?$ après avoir retiré la ponctuation finale. Mêmes phrases sur le PC et dans le cloud.
     *  Pas de mot nu « envoi » ni « order » (« Envoi gratuit », « Order history » : des liens, pas des envois). */
    val VERBES_SENSIBLES = listOf("envoyer", "send", "enviar", "répondre et envoyer", "payer", "pay", "pagar", "paiement", "payment", "pago",
        "payer maintenant", "pay now", "pagar ahora", "acheter", "buy", "buy now", "comprar", "acheter maintenant", "commander",
        "order now", "place order", "place your order",
        "passer (la )?commande", "confirmer (la )?commande", "confirmer (le )?paiement", "valider (le )?paiement", "confirm (order|payment|purchase)",
        "confirmar (pedido|pago|compra)", "réaliser la commande", "virement", "faire un virement", "transf[eé]rer", "transfer", "transferir", "envoyer l'argent",
        "send money", "enviar dinero", "supprimer", "delete", "eliminar", "borrar", "effacer", "supprimer définitivement", "delete forever", "delete permanently",
        "eliminar (definitivamente|para siempre)", "vider la corbeille", "empty trash", "vaciar papelera", "publier", "publish", "post", "publicar", "tweet",
        "poster", "partager maintenant", "share now", "compartir ahora", "s'abonner", "subscribe", "suscribirse", "souscrire",
        // 01/12/2026 : les confirmations qui paient ou virent de l'argent
        "confirmer et payer", "confirmer (le )?virement", "valider (le )?virement", "valider (la )?commande", "confirm (and pay|transfer)",
        "confirmar (y pagar|transferencia)")
    val MOTS_SENSIBLES = Regex("^(" + VERBES_SENSIBLES.joinToString("|") + ")( .*)?$", RegexOption.IGNORE_CASE)

    /** L'IA rappelle « autoriser » pour attendre encore : la même demande est toujours à l'écran, ou sa réponse n'a pas encore
     *  été lue. Rien n'est reposé (un « non » donné entre deux appels se perdait ; audit du 28/12/2026). */
    fun droitDejaPose(enCours: String?, repondu: String?, lu: Boolean, cle: String): Boolean =
        enCours == cle || (enCours == null && repondu == cle && !lu)

    /** Le libellé tel qu'on le compare : espaces resserrés, apostrophe droite, sans ponctuation finale. */
    fun normaliser(texte: String): String = texte.replace('\u2019', '\'').replace(Regex("[\\s\\u00a0\\u202f]+"), " ").trim()
        .trimEnd('.', '…', '!', '?', ':', ' ', '\u00a0').trim()

    /** Le libellé (texte ou description d'une icône) est un bouton d'envoi, de paiement, de suppression ou de publication
     *  (01/12/2026 : ces boutons demandent l'accord de la personne, droit envoi_ia). Mêmes mots sur le PC et dans le cloud. */
    fun libelleSensible(texte: String?): Boolean = texte != null && MOTS_SENSIBLES.matches(normaliser(texte))

    /** « Coller » : ce que la personne a copié (un mot de passe, un code…) arrive à l'écran, où l'IA le lirait (29/12/2026). */
    private val MOTS_COLLER = Regex("^(coller|paste|pegar)( .*)?$", RegexOption.IGNORE_CASE)
    fun libelleColler(texte: String?): Boolean = texte != null && MOTS_COLLER.matches(normaliser(texte))
    /** Couper, copier, coller au clavier (KEYCODE_CUT, COPY, PASTE) : le presse-papiers est lu ou remplacé. */
    val TOUCHES_PRESSE_PAPIERS: Set<Int> = setOf(277, 278, 279)

    /** « Confirmer », « Valider »… : sensibles seulement sur un écran de paiement ou de virement (voir ecranDePaiement). */
    private val MOTS_CONFIRMER = Regex("^(confirmer|valider|confirm|validate|confirmar|validar)( .*)?$", RegexOption.IGNORE_CASE)
    private val ECRAN_PAIEMENT = Regex("(\\d[\\s\\u00a0\\u202f]?(€|\\$|£))|((€|\\$|£)[\\s\\u00a0\\u202f]?\\d)|\\b(\\d+([.,]\\d{2})?[\\s\\u00a0\\u202f]?(eur|usd|gbp|chf))\\b|" +
        "\\b(paiement|payment|virement|transfer|pago|transferencia|iban|checkout)\\b", RegexOption.IGNORE_CASE)
    fun confirmationSensible(texte: String?): Boolean = texte != null && MOTS_CONFIRMER.matches(normaliser(texte))
    /** Le texte de l'écran parle d'argent : un montant (12,00 €, $5, 3 EUR) ou les mots paiement, virement, transfer… */
    fun ecranDePaiement(texteEcran: String): Boolean = ECRAN_PAIEMENT.containsMatchIn(texteEcran)

    /** Une icône sans libellé : son identifiant dit-il ce qu'elle fait (send_button, btnPay, delete) ? */
    private val MOTS_ID = setOf("send", "envoyer", "pay", "payer", "payment", "buy", "purchase", "checkout", "delete", "supprimer",
        "trash", "publish", "publier", "tweet", "transfer")
    fun idSensible(id: String?): Boolean {
        val nom = id?.substringAfter('/')?.takeIf { it.isNotBlank() } ?: return false
        val mots = nom.replace(Regex("([a-z])([A-Z])"), "$1 $2").lowercase().split(Regex("[^a-z]+")).filter { it.isNotEmpty() }
        return mots.any { it in MOTS_ID }
    }

    // ---- La touche Entrée (01/12/2026) : dans un champ, elle peut envoyer le message ou valider le formulaire ----
    const val IME_INCONNUE = 0 // EditorInfo.IME_ACTION_UNSPECIFIED (ou clavier de Pocketgeist pas actif)
    const val IME_AUCUNE = 1
    const val IME_ALLER = 2
    const val IME_CHERCHER = 3
    const val IME_ENVOYER = 4
    const val IME_SUIVANT = 5
    const val IME_TERMINE = 6
    const val IME_PRECEDENT = 7

    /** Entrée dans un champ de texte enverrait-elle quelque chose ? Envoyer (action du clavier) : oui ; recherche ou adresse : non ;
     *  un bouton d'envoi, de paiement… à l'écran : oui ; champ de plusieurs lignes (notes) : non ; Aller ou Terminé : oui ;
     *  Suivant ou Précédent : non ; sinon oui dans une appli, non dans un navigateur. */
    fun entreeEnvoie(actionIme: Int, multiLigne: Boolean, rechercheOuAdresse: Boolean, boutonSensibleVisible: Boolean, navigateur: Boolean): Boolean = when {
        actionIme == IME_ENVOYER -> true
        actionIme == IME_CHERCHER || rechercheOuAdresse -> false
        boutonSensibleVisible -> true
        multiLigne -> false
        actionIme == IME_ALLER || actionIme == IME_TERMINE -> true
        actionIme == IME_SUIVANT || actionIme == IME_PRECEDENT -> false
        else -> !navigateur
    }

    private val CHAMP_RECHERCHE = Regex("search|recherch|buscar|busqueda|búsqueda|query|omnibox|url|address|adresse|location_bar", RegexOption.IGNORE_CASE)
    /** Le champ est une barre de recherche ou d'adresse (identifiant, indice ou description). */
    fun champDeRecherche(vararg indices: String?): Boolean = indices.any { !it.isNullOrBlank() && CHAMP_RECHERCHE.containsMatchIn(it) }

    // ---- La bulle traversable (01/12/2026) : un geste de l'IA sur la bulle la rend traversable au plus 1,5 s, jamais prolongé ;
    // ensuite elle reste touchable au moins 3 s, et jamais si la personne vient de la toucher : ■ et ⏸ marchent toujours ----
    const val BULLE_TRAVERSABLE_MS = 1_500L
    const val BULLE_TOUCHABLE_MS = 3_000L
    const val BULLE_TOUCHEE_MS = 2_000L
    /** La fin du passage à travers la bulle (déjà en cours ou nouveau), ou null : le geste de l'IA est refusé. */
    fun traverserBulle(maintenant: Long, traversableJusqua: Long, toucheBulle: Long): Long? = when {
        maintenant < traversableJusqua -> traversableJusqua
        toucheBulle > 0 && maintenant - toucheBulle < BULLE_TOUCHEE_MS -> null
        traversableJusqua > 0 && maintenant - traversableJusqua < BULLE_TOUCHABLE_MS -> null
        else -> maintenant + BULLE_TRAVERSABLE_MS
    }

    /** L'IA tient l'écran pendant 5 s après sa dernière action à l'écran (elle enchaîne souvent geste, lecture, geste). */
    const val ECRAN_TENU_MS = 5_000L
    /** Je me sers de mon écran si j'ai fait un geste il y a moins de 4 s : l'IA me redemande la main. */
    const val GESTE_RECENT_MS = 4_000L
    const val APRES_ACCORD_MS = 2_000L
    /** Sans aucun signe de vie de l'IA pendant 3 min, la séance se termine (conversation fermée sans finir). */
    const val SEANCE_EXPIRATION_MS = 180_000L
    /** Une pause qui attend la personne dure plus longtemps (10 min) avant d'abandonner. */
    const val SEANCE_EXPIRATION_PAUSE_MS = 600_000L

    fun ecranPris(utilise: Boolean, derniereActionEcran: Long, maintenant: Long) =
        utilise && maintenant - derniereActionEcran < ECRAN_TENU_MS

    /** L'IA veut l'écran : faut-il me redemander la main (je m'en sers en ce moment) ? Ce qui suit l'accord ou ▶ de moins de
     *  2 s ne compte pas : le toucher lui-même, puis la bulle qui se replie et l'écran d'accueil qui revient (le téléphone les
     *  signale comme des gestes). Avec 300 ms, la pause revenait trois fois d'affilée sur un téléphone (19/11 puis 17/12/2026). */
    fun redemanderEcran(pris: Boolean, seanceOuverte: Boolean, enPause: Boolean, dernierGeste: Long?, maintenant: Long, depuis: Long = 0L) =
        !pris && seanceOuverte && !enPause && dernierGeste != null && maintenant - dernierGeste <= GESTE_RECENT_MS &&
            dernierGeste > depuis + APRES_ACCORD_MS

    /** Mes gestes mettent-ils en pause ? Seulement si l'IA tient l'écran, et jamais pour une séance sur un autre appareil. */
    fun gesteMetEnPause(distant: Boolean, pris: Boolean) = !distant && pris

    /** La personne a mis l'IA en pause (⏸, un toucher, « À toi ») : seul son ▶ y met fin. */
    fun pauseDeLaPersonne(enPause: Boolean, raison: String?) = enPause && raison in setOf("manuelle", "utilisateur", "ecran", "a_toi")

    /** Une question ne prend pas la place d'une pause : l'IA la posait, la retirait, et la pause avait disparu (29/12/2026). */
    fun questionPermise(enPause: Boolean, raison: String?) = !enPause || raison == "question"

    /** La séance s'est-elle terminée d'elle-même ? Jamais pendant une pause d'arrêt (■ est déjà une fin). */
    fun seanceExpiree(ouverte: Boolean, tacheEnCours: Boolean, silence: Long, enPause: Boolean, raisonPause: String?) =
        ouverte && !tacheEnCours && ((!enPause && silence > SEANCE_EXPIRATION_MS) ||
            (enPause && raisonPause != "arret" && silence > SEANCE_EXPIRATION_PAUSE_MS))

    /** Coordonnée d'une vue de [taille] pixels quand l'écran passe de [avant] à [apres] pixels : même place relative, entière à l'écran. */
    fun placeApresRotation(v: Int, avant: Int, apres: Int, taille: Int): Int {
        val course = (avant - taille).coerceAtLeast(1)
        return (v.toLong() * (apres - taille).coerceAtLeast(0) / course).toInt().coerceIn(0, (apres - taille).coerceAtLeast(0))
    }

    /** La place la plus proche de [actuelle] parmi [places] où rien ne gêne ; null : il n'y en a pas. */
    fun placeLaPlusProche(actuelle: Pair<Int, Int>, places: List<Pair<Int, Int>>, libre: (Pair<Int, Int>) -> Boolean): Pair<Int, Int>? =
        places.sortedBy { (x, y) -> Math.hypot((x - actuelle.first).toDouble(), (y - actuelle.second).toDouble()) }.firstOrNull(libre)

    /** L'IA [id] est-elle vraiment celle qui pilote ? Pendant une tâche de l'assistant, seule la session du relais ; sinon, celle
     *  qui a (ou demande) l'accord. Les autres ne lisent ni les messages ni les réponses de la personne (28/12/2026). */
    fun pilote(id: String, tache: Boolean, parServeur: Boolean, sessionTache: String?, sessionPilote: String?): Boolean =
        if (tache) parServeur && sessionTache == id else sessionPilote == id

    /** Ce que l'assistant vient de décider devant cet écran ; null : attendre ne compte pas (28/12/2026 : trois défilements ou
     *  trois appuis à des endroits différents passaient pour un blocage). */
    fun empreinteAction(ecran: String, nom: String, action: String): String? = if (nom == "wait") null else "$nom|$action|$ecran"

    /** Bloqué : trois fois de suite la même action, devant un écran qui n'a pas changé. */
    fun bloque(empreintes: List<String>): Boolean = empreintes.size >= 3 && empreintes.takeLast(3).toSet().size == 1

    /** Un nombre reçu en JSON pour une intention : jamais tronqué (une date en millisecondes dépasse un Int). */
    fun nombreDIntention(v: Number): Number = when {
        v is Double && v % 1.0 != 0.0 -> v
        v.toLong() in Int.MIN_VALUE.toLong()..Int.MAX_VALUE.toLong() -> v.toInt()
        else -> v.toLong()
    }

    /** Délai avant de réessayer la liaison avec l'appareil distant : double à chaque échec, de 15 s à 5 min. */
    fun prochaineAttente(attente: Long) = minOf(attente * 2, 300_000L).coerceAtLeast(15_000L)
}
