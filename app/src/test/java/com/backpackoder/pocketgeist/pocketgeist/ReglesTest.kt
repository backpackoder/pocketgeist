package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Les règles de la séance de Pocketgeist (lot 4 de l'évaluation du 14/11/2026). */
class ReglesTest {
    private val t0 = 1_000_000L

    @Test fun ecranTenuCinqSecondesApresUneActionAEcran() {
        assertFalse("rien fait à l'écran : il reste à moi", Regles.ecranPris(false, t0, t0))
        assertTrue(Regles.ecranPris(true, t0, t0 + 4_000))
        assertFalse(Regles.ecranPris(true, t0, t0 + 5_000))
    }

    @Test fun mesGestesNeMettentEnPauseQueSiLIaTientLEcran() {
        assertFalse(Regles.gesteMetEnPause(distant = false, pris = false))
        assertTrue(Regles.gesteMetEnPause(distant = false, pris = true))
        assertFalse("séance sur le NAS : mon téléphone est libre", Regles.gesteMetEnPause(distant = true, pris = true))
    }

    @Test fun lIaMeRedemandeLaMainSiJeMeSersDeLEcran() {
        assertTrue(Regles.redemanderEcran(pris = false, seanceOuverte = true, enPause = false, dernierGeste = t0, maintenant = t0 + 2_000))
        assertFalse("geste trop ancien", Regles.redemanderEcran(false, true, false, t0, t0 + 6_000))
        assertFalse("elle tient déjà l'écran", Regles.redemanderEcran(true, true, false, t0, t0 + 1_000))
        assertFalse("pas de séance", Regles.redemanderEcran(false, false, false, t0, t0 + 1_000))
        assertFalse("aucun geste", Regles.redemanderEcran(false, true, false, null, t0))
    }

    @Test fun seanceFinieApresTroisMinutesSansSigneDeVie() {
        assertFalse(Regles.seanceExpiree(true, false, 170_000, false, null))
        assertTrue(Regles.seanceExpiree(true, false, 181_000, false, null))
        assertFalse("une tâche de l'assistant tourne", Regles.seanceExpiree(true, true, 999_000, false, null))
    }

    @Test fun unePauseQuiAttendLaPersonneDurePlusLongtemps() {
        assertFalse(Regles.seanceExpiree(true, false, 300_000, true, "a_toi"))
        assertTrue(Regles.seanceExpiree(true, false, 601_000, true, "a_toi"))
        assertFalse("■ est déjà une fin", Regles.seanceExpiree(true, false, 999_000, true, "arret"))
    }

    @Test fun reconnexionsEspaceesDeQuinzeSecondesACinqMinutes() {
        assertEquals(30_000L, Regles.prochaineAttente(15_000))
        assertEquals(300_000L, Regles.prochaineAttente(200_000))
        assertEquals(300_000L, Regles.prochaineAttente(300_000))
        assertEquals(15_000L, Regles.prochaineAttente(1_000))
    }

    @Test fun leToucherQuiDonneLAccordOuReprendNeRedemandePasLEcran() {
        // j'appuie sur « Autoriser » ou ▶ à 10 000 ms, l'accord est donné à 10 050 ms : l'IA agit à 11 000 ms, pas de pause
        assertFalse(Regles.redemanderEcran(false, true, false, 10_000L, 11_000L, 10_050L))
        // la bulle qui se replie et l'accueil qui revient 1,5 s après : toujours pas (triple pause du 17/12/2026)
        assertFalse(Regles.redemanderEcran(false, true, false, 11_550L, 12_000L, 10_050L))
        // un vrai geste ensuite (plus de 2 s après) : la main m'est redemandée
        assertTrue(Regles.redemanderEcran(false, true, false, 12_200L, 12_500L, 10_050L))
    }

    @Test
    fun boutonsSensibles() {
        for (x in listOf("Envoyer", "Send", "Enviar", "Payer", "Pay now", "Comprar", "Commander", "Supprimer", "Delete forever",
                "Publier.", "Post", "Transférer", "Confirmer le paiement", "Vider la corbeille"))
            org.junit.Assert.assertTrue(x, Regles.libelleSensible(x))
        for (x in listOf("", "Lire la suite", "Order history", "Paramètres", "Rechercher"))
            org.junit.Assert.assertFalse(x, Regles.libelleSensible(x))
        org.junit.Assert.assertFalse(Regles.libelleSensible(null))
    }

    /** 29/12/2026 : coller à l'écran revient à lire ce que la personne a copié. */
    @Test
    fun boutonColler() {
        for (x in listOf("Coller", "coller", "Paste", "Pegar", "Coller en texte brut", "Paste as plain text")) assertTrue(x, Regles.libelleColler(x))
        for (x in listOf("", null, "Copier", "Collection", "Collerette", "Pasteur", "Tout sélectionner")) assertFalse("$x", Regles.libelleColler(x))
        assertTrue(279 in Regles.TOUCHES_PRESSE_PAPIERS)
        assertFalse(66 in Regles.TOUCHES_PRESSE_PAPIERS)
    }

    /** 01/12/2026 : un libellé qui COMMENCE par un verbe sensible compte (montant, complément), comme sur le PC. */
    @Test
    fun boutonsSensiblesSuivisDAutresMots() {
        for (x in listOf("Payer 12,00 €", "Payer 12,00\u202f€", "Pay $12.00", "Send message", "Envoyer le message", "Supprimer le compte",
                "Delete account", "Place your order", "Order now", "Confirmer et payer", "Confirmer le virement", "Valider la commande",
                "Envoyer un message à Paul", "Acheter pour 9,99 €", "  Publier   maintenant ! ", "S\u2019abonner", "Confirm and pay"))
            assertTrue(x, Regles.libelleSensible(x))
        for (x in listOf("Envoi gratuit", "Order history", "Sending options", "Posts récents", "PayPal", "Supprimés récemment",
                "Paramètres", "Rechercher", "Lire la suite", "Confirmer", "Valider", "Envoyés", "Commandes"))
            assertFalse(x, Regles.libelleSensible(x))
    }

    @Test
    fun confirmerSeulementSurUnEcranDePaiement() {
        assertTrue(Regles.confirmationSensible("Confirmer"))
        assertTrue(Regles.confirmationSensible("Valider."))
        assertTrue(Regles.confirmationSensible("Confirm"))
        assertFalse(Regles.confirmationSensible("Continuer"))
        assertFalse(Regles.confirmationSensible("Confirmation reçue"))
        for (t in listOf("Total : 12,00 €", "Montant 12,00\u00a0€", "Pay $5", "Votre virement", "Payment details", "Total 30 EUR", "IBAN FR76"))
            assertTrue(t, Regles.ecranDePaiement(t))
        for (t in listOf("Voulez-vous enregistrer la note ?", "Paramètres de l'appli", "Valider l'adresse e-mail", "Version 3.2"))
            assertFalse(t, Regles.ecranDePaiement(t))
    }

    @Test
    fun iconeSansLibelleReconnueParSonIdentifiant() {
        for (x in listOf("com.whatsapp:id/send", "btn_send", "btnPay", "com.app:id/delete_button", "checkoutButton", "ic_trash"))
            assertTrue(x, Regles.idSensible(x))
        for (x in listOf(null, "", "com.app:id/post_container", "order_history", "search_button", "sender_name", "payload", "menu"))
            assertFalse(x.toString(), Regles.idSensible(x))
    }

    @Test
    fun laToucheEntreeEnvoieOuPas() {
        // Envoyer : toujours ; recherche ou adresse : jamais
        assertTrue(Regles.entreeEnvoie(Regles.IME_ENVOYER, true, false, false, true))
        assertFalse(Regles.entreeEnvoie(Regles.IME_CHERCHER, false, false, true, false))
        assertFalse(Regles.entreeEnvoie(Regles.IME_INCONNUE, false, true, true, false))
        // un bouton Envoyer à l'écran : Entrée l'actionnerait sans doute, même dans un champ de plusieurs lignes
        assertTrue(Regles.entreeEnvoie(Regles.IME_INCONNUE, true, false, true, false))
        // une note de plusieurs lignes, sans bouton d'envoi : retour à la ligne permis
        assertFalse(Regles.entreeEnvoie(Regles.IME_TERMINE, true, false, false, false))
        // une ligne : Aller, Terminé : valide ; Suivant : non ; inconnu : oui dans une appli, non dans un navigateur
        assertTrue(Regles.entreeEnvoie(Regles.IME_ALLER, false, false, false, true))
        assertTrue(Regles.entreeEnvoie(Regles.IME_TERMINE, false, false, false, false))
        assertFalse(Regles.entreeEnvoie(Regles.IME_SUIVANT, false, false, false, false))
        assertTrue(Regles.entreeEnvoie(Regles.IME_INCONNUE, false, false, false, false))
        assertFalse(Regles.entreeEnvoie(Regles.IME_INCONNUE, false, false, false, true))
        assertTrue(Regles.champDeRecherche(null, "com.android.chrome:id/url_bar"))
        assertTrue(Regles.champDeRecherche("Rechercher dans les mails"))
        assertFalse(Regles.champDeRecherche("Message", "com.whatsapp:id/entry", null))
    }

    /** L'IA ne peut pas garder la bulle intouchable en gesticulant dessus : 1,5 s au plus, puis 3 s touchable. */
    @Test
    fun laBulleResteTouchable() {
        val t = 100_000L
        assertEquals(t + 1_500L, Regles.traverserBulle(t, 0L, 0L))
        // déjà traversable : pas prolongé
        assertEquals(t + 1_500L, Regles.traverserBulle(t + 1_000L, t + 1_500L, 0L))
        // juste après : refusé pendant 3 s
        assertNull(Regles.traverserBulle(t + 1_600L, t + 1_500L, 0L))
        assertNull(Regles.traverserBulle(t + 4_400L, t + 1_500L, 0L))
        assertEquals(t + 4_600L + 1_500L, Regles.traverserBulle(t + 4_600L, t + 1_500L, 0L))
        // la personne vient de toucher la bulle : jamais traversable
        assertNull(Regles.traverserBulle(t + 10_000L, t + 1_500L, t + 9_000L))
    }

    @Test fun `la bulle va a la place libre la plus proche`() {
        val places = listOf(0 to 0, 0 to 40, 0 to 80, 0 to 200)
        assertEquals(0 to 80, Regles.placeLaPlusProche(0 to 50, places) { it.second != 40 })
        assertEquals(null, Regles.placeLaPlusProche(0 to 50, places) { false })
    }

    @Test fun `les etapes de l accessibilite suivent ce que la personne vient de faire`() {
        assertEquals(listOf("a"), Etapes.ordreAccessibilite(0, true, "a", "d"))
        assertEquals(listOf("d", "a"), Etapes.ordreAccessibilite(1, true, "a", "d"))
        assertEquals(listOf("a", "d"), Etapes.ordreAccessibilite(2, true, "a", "d"))
        assertEquals(listOf("a"), Etapes.ordreAccessibilite(1, false, "a", "d"))
    }

    @Test fun `seule l IA qui pilote lit les messages de la personne`() {
        assertTrue(Regles.pilote("a", tache = false, parServeur = false, sessionTache = null, sessionPilote = "a"))
        assertFalse(Regles.pilote("b", false, false, null, "a"))
        assertFalse("personne ne pilote", Regles.pilote("b", false, false, null, null))
        assertTrue("le relais", Regles.pilote("r", true, true, "r", "a"))
        assertFalse("celle d'avant attend la fin de la tâche", Regles.pilote("a", true, true, "r", "a"))
        assertFalse("tâche faite avec une clé : aucune IA extérieure", Regles.pilote("a", true, false, null, "a"))
    }

    @Test fun `trois defilements ou trois attentes ne sont pas un blocage`() {
        fun e(ecran: String, nom: String, action: String) = Regles.empreinteAction(ecran, nom, action)
        assertFalse(Regles.bloque(listOf("1", "2", "3").mapNotNull { e("liste $it", "swipe", "haut") }))
        assertFalse(Regles.bloque(listOf("10", "20", "30").mapNotNull { e("carte", "tap", "x=$it") }))
        assertFalse(Regles.bloque(List(4) { "" }.mapNotNull { e("chargement", "wait", "2") }))
        assertTrue(Regles.bloque(List(3) { "" }.mapNotNull { e("fin", "swipe", "haut") }))
    }

    @Test fun `une date en millisecondes n est pas tronquee`() {
        assertEquals(1_798_675_200_000L, Regles.nombreDIntention(1_798_675_200_000L))
        assertEquals(7, Regles.nombreDIntention(7L)); assertEquals(7, Regles.nombreDIntention(7.0)); assertEquals(2.5, Regles.nombreDIntention(2.5))
    }

    @Test fun `la bulle reste entiere quand l ecran tourne`() {
        assertEquals(2232, Regles.placeApresRotation(912, 1080, 2400, 168)) // collée à droite : toujours à droite
        assertEquals(0, Regles.placeApresRotation(0, 1080, 2400, 168))
        val y = Regles.placeApresRotation(1500, 2400, 1080, 168)
        assertEquals(612, y); assertEquals(912, Regles.placeApresRotation(9999, 2400, 1080, 168))
    }

    @Test
    fun uneQuestionNeRemplacePasUnePause() {
        for (p in listOf("manuelle", "utilisateur", "ecran", "a_toi")) {
            assertFalse(p, Regles.questionPermise(true, p))
            assertTrue(p, Regles.pauseDeLaPersonne(true, p))
        }
        assertTrue(Regles.questionPermise(false, null)); assertTrue(Regles.questionPermise(true, "question"))
        assertFalse(Regles.pauseDeLaPersonne(true, "question")); assertFalse(Regles.pauseDeLaPersonne(false, "manuelle"))
    }

    /** « main » rend la main à la place de la personne et lève sa pause ; « suivre » et « repondre » sont ceux de la bulle. */
    @Test
    fun lesGestesDeLaPersonneSontRefusesALIA() {
        val c = io.mockk.mockk<android.content.Context>()
        val p = io.mockk.mockk<android.content.SharedPreferences>()
        io.mockk.every { c.getSharedPreferences(any(), any()) } returns p
        io.mockk.every { p.getString(any(), any()) } returns "http://127.0.0.1:9"
        for (a in listOf("main", "suivre", "vue/defiler"))
            assertTrue(a, Distant.appelIA(c, a, org.json.JSONObject()).optString("erreur").startsWith("Action refusée"))
    }
}
