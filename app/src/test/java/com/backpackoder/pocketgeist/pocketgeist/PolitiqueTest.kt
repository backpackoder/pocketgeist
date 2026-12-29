package com.backpackoder.pocketgeist.pocketgeist

import com.backpackoder.pocketgeist.pocketgeist.Politique.Categorie
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** La table des actions de Pocketgeist et son refus par défaut (lot 2 de la relecture de sécurité, 01/12/2026). */
class PolitiqueTest {

    /** Tous les noms que le code accepte (dispatcher, autres noms, préfixes des liaisons, chemins du serveur local). */
    private val NOMS_ACCEPTES = listOf(
        "version", "ping", "journal", "packages", "time",
        "session/start", "session/end", "session/etat", "session/messages", "session/annonce", "session/a_toi",
        "session/autoriser", "session/droit_etat", "session/question", "session/question_etat", "session/question_retirer",
        "connecteur/code", "connecteur/resultat", "connecteur/demander",
        "reglages/websocket", "reglages/connecteur", "reglages/distant",
        "click", "set_text", "intent", "tap", "swipe", "gesture", "global", "app", "app/stop",
        "keyboard/input", "input", "keyboard/clear", "clear", "keyboard/key", "key",
        "clipboard/get", "clipboard/set",
        "overlay_offset", "overlay/offset", "overlay/set-visible", "overlay/visible", "overlay/is-visible", "socket_port",
        "screenshot", "state", "state_full", "state/liste", "a11y_tree", "a11y_tree_full", "phone_state",
        "fichiers/lister", "fichiers/copier", "fichiers/supprimer", "fichiers/espace", "navigateur/liste", "navigateur/ouvrir", "navigateur/fond", "navigateur/montrer", "files/list", "files/download",
        "files/upload", "files/delete", "files/fetch", "files/push",
        "files/upload-desactive", "files/delete-desactive", "files/fetch-desactive", "files/push-desactive",
        "install", "distant/etat", "distant/appel", "liaison/confirmer",
        // les formes des différentes liaisons
        "/tap", "action.tap", "/action/tap", "/state_full?filter=true", "/screenshot?hideOverlay=true&format=jpeg",
        "/keyboard/input", "/session/question", "/fichiers/lister",
    )

    @Test fun supprimerDesFichiersPasseParLeReglageDesFichiers() {
        assertEquals(Politique.Categorie.FICHIERS, Politique.categorie("fichiers/supprimer"))
        assertEquals(Politique.Categorie.DONNEES, Politique.categorie("fichiers/espace"))
        // les anciennes routes d'effacement restent fermées
        assertEquals(Politique.Categorie.REFUSE, Politique.categorie("files/delete"))
    }

    @Test fun rienDeLaPersonneSansAccordNiEnPause() {
        // la liste des applis, des sessions et la place : données de la personne (29/12/2026)
        for (n in listOf("packages", "fichiers/espace", "navigateur/liste")) {
            assertEquals(n, Politique.Categorie.DONNEES, Politique.categorie(n))
        }
        for (n in listOf("packages", "fichiers/espace", "navigateur/liste", "state", "screenshot", "phone_state"))
            assertTrue(n, Politique.rendDesDonnees(Politique.regle(n)!!))
        for (n in listOf("tap", "version", "session/etat")) assertTrue(n, !Politique.rendDesDonnees(Politique.regle(n)!!))
    }

    @Test fun chaqueNomAccepteAUneCategorie() {
        for (nom in NOMS_ACCEPTES) assertNotNull("« $nom » n'a pas de catégorie", Politique.categorie(nom))
    }

    @Test fun unNomInconnuEstRefuse() {
        for (nom in listOf("", "/", "/action/", "foo", "tap2", "Tap", "TAP", "files/write", "files/upload2", "reglages/autre",
                "stream/start", "webrtc/offer", "webrtc/requestFrame", "action/tap", "keyboard", "session", "session/", "fichiers/effacer",
                "state_fullx", "../tap", "tap ", " tap"))
            assertNull("« $nom » devrait être inconnu", Politique.categorie(nom))
        assertTrue(Politique.refusInconnue("foo").startsWith("INCONNU: action inconnue de Pocketgeist"))
    }

    @Test fun normaliserRetireLesPrefixesLesParametresEtLesAutresNoms() {
        assertEquals("tap", Politique.normaliser("/action/tap"))
        assertEquals("tap", Politique.normaliser("action.tap"))
        assertEquals("tap", Politique.normaliser("/tap?x=1"))
        assertEquals("keyboard/input", Politique.normaliser("input"))
        assertEquals("keyboard/key", Politique.normaliser("/action/key"))
        assertEquals("keyboard/clear", Politique.normaliser("clear"))
        assertEquals("overlay/offset", Politique.normaliser("overlay_offset"))
        assertEquals("overlay/visible", Politique.normaliser("overlay/is-visible"))
    }

    @Test fun lesAutresNomsOntLaRegleDuNomPrincipal() {
        for ((autre, principal) in Politique.AUTRES_NOMS) {
            assertNotNull(principal, Politique.POLITIQUE[principal])
            assertEquals(autre, Politique.POLITIQUE[principal], Politique.regle(autre))
            assertFalse("un autre nom n'a pas de règle à lui : $autre", autre in Politique.POLITIQUE)
        }
        for (nom in Politique.POLITIQUE.keys) assertEquals("nom principal déjà normalisé : $nom", nom, Politique.normaliser(nom))
    }

    /** Chaque branche du dispatcher a sa catégorie, et chaque nom exécutable de la table a sa branche (lu dans le code source). */
    @Test fun lesBranchesDuDispatcherEtLaTableCorrespondent() {
        val source = listOf("src/main/java/com/backpackoder/pocketgeist/service/ActionDispatcher.kt",
            "app/src/main/java/com/backpackoder/pocketgeist/service/ActionDispatcher.kt").map(::File).firstOrNull { it.exists() }
        assertNotNull("ActionDispatcher.kt introuvable", source)
        val texte = source!!.readText()
        val debut = texte.indexOf("// POLITIQUE:DEBUT"); val fin = texte.indexOf("// POLITIQUE:FIN")
        assertTrue("repères POLITIQUE:DEBUT / POLITIQUE:FIN absents de ActionDispatcher.kt", debut in 0 until fin)
        val etiquette = Regex("^\\s*(\"[^\"]+\"(?:\\s*,\\s*\"[^\"]+\")*)\\s*->", RegexOption.MULTILINE)
        val branches = etiquette.findAll(texte.substring(debut, fin))
            .flatMap { m -> Regex("\"([^\"]+)\"").findAll(m.groupValues[1]).map { it.groupValues[1] } }.toSet()
        assertTrue("trop peu de branches lues : $branches", branches.size > 40)
        for (b in branches) {
            assertNotNull("branche « $b » sans catégorie dans Politique", Politique.POLITIQUE[b])
            assertFalse("branche « $b » d'une action toujours refusée : inutile", Politique.toujoursRefusee(Politique.POLITIQUE[b]!!.categorie))
        }
        for ((nom, r) in Politique.POLITIQUE)
            if (!Politique.toujoursRefusee(r.categorie)) assertTrue("« $nom » est dans la table sans branche du dispatcher", nom in branches)
    }

    @Test fun lesActionsTechniquesNeDemandentPasLAccord() {
        // l'ancienne liste Pilotage.TECHNIQUES (jusqu'au 01/12/2026)
        for (nom in listOf("session/a_toi", "reglages/distant", "ping", "session/annonce", "session/end", "version",
                "reglages/websocket", "reglages/connecteur", "connecteur/code", "connecteur/resultat", "session/etat", "session/messages",
                "session/start", "journal", "session/autoriser", "session/droit_etat", "session/question_etat", "session/question_retirer"))
            assertTrue(nom, Politique.sansAccord(Politique.categorie(nom)!!))
        // tout le reste passe par l'accord (session/question peut être la première demande d'une séance)
        for (nom in listOf("session/question", "connecteur/demander", "time", "clipboard/get", "screenshot", "state", "phone_state",
                "tap", "app", "intent", "install", "fichiers/lister", "files/download", "overlay/set-visible"))
            assertFalse(nom, Politique.sansAccord(Politique.categorie(nom)!!))
    }

    @Test fun ceQuiAgitPasseParToutesLesProtections() {
        // l'ancienne liste ACTIONS_QUI_AGISSENT (sauf files/*, désormais toujours refusées sans même demander l'accord)
        for (nom in listOf("tap", "swipe", "gesture", "global", "app", "app/stop", "keyboard/input", "keyboard/clear", "keyboard/key",
                "clipboard/set", "click", "set_text", "intent", "install", "input", "clear", "key"))
            assertTrue(nom, Politique.agit(Politique.categorie(nom)!!))
        for (nom in listOf("files/upload", "files/delete", "files/fetch", "files/push", "files/upload-desactive", "reglages/connecteur", "reglages/distant"))
            assertTrue(nom, Politique.toujoursRefusee(Politique.categorie(nom)!!))
        for (nom in listOf("screenshot", "state", "packages", "version", "session/start", "fichiers/copier", "clipboard/get", "time"))
            assertFalse(nom, Politique.agit(Politique.categorie(nom)!!))
    }

    @Test fun apresUnePauseSeulsLesGestesALEcranDemandentDeRelire() {
        for (nom in listOf("tap", "swipe", "gesture", "global", "keyboard/input", "keyboard/clear", "keyboard/key", "click", "set_text", "input", "clear", "key"))
            assertTrue(nom, Politique.relireApresPause(Politique.categorie(nom)!!))
        for (nom in listOf("app", "app/stop", "intent", "install", "clipboard/set"))
            assertFalse(nom, Politique.relireApresPause(Politique.categorie(nom)!!))
    }

    @Test fun lesLecturesDeLEcranPassentParRefusLecture() {
        for (nom in listOf("screenshot", "state", "state_full", "state/liste", "a11y_tree", "a11y_tree_full", "phone_state"))
            assertTrue(nom, Politique.lit(Politique.categorie(nom)!!))
        assertFalse(Politique.lit(Categorie.TECHNIQUE))
    }

    @Test fun lesLiaisons() {
        val r = { nom: String -> Politique.regle(nom)!! }
        assertFalse("install jamais par HTTP", Politique.liaisonPermise(r("install"), http = true))
        assertTrue(Politique.liaisonPermise(r("install"), http = false))
        assertTrue(Politique.liaisonPermise(r("reglages/websocket"), http = true))
        assertFalse("la liaison locale ne se change pas par le connecteur", Politique.liaisonPermise(r("reglages/websocket"), http = false))
        for (nom in listOf("state_full", "state/liste", "a11y_tree", "a11y_tree_full", "phone_state"))
            assertFalse("$nom : forme GET du serveur local seulement", Politique.liaisonPermise(r(nom), http = false))
        for (nom in listOf("tap", "state", "screenshot", "session/start"))
            assertTrue(Politique.liaisonPermise(r(nom), true) && Politique.liaisonPermise(r(nom), false))
    }

    @Test fun lesDroitsPropresAUneAction() {
        assertEquals(Politique.DROIT_PRESSE_PAPIERS, Politique.regle("clipboard/get")!!.droit)
        assertEquals(Politique.DROIT_PRESSE_PAPIERS, Politique.regle("clipboard/set")!!.droit)
        assertEquals(Politique.DROIT_ARRET_APPLIS, Politique.regle("app/stop")!!.droit)
        assertNull(Politique.regle("tap")!!.droit)
    }

    @Test fun lesRoutesGetNeFontQueLire() {
        for ((chemin, nom) in Politique.ROUTES_GET) {
            val c = Politique.categorie(nom)
            assertNotNull("GET /$chemin → $nom sans catégorie", c)
            assertFalse("GET /$chemin ne doit pas agir", Politique.agit(c!!))
            assertFalse(Politique.toujoursRefusee(c))
            assertTrue("GET /$chemin passe par HTTP", Politique.liaisonPermise(Politique.regle(nom)!!, http = true))
        }
        assertEquals("state/liste", Politique.ROUTES_GET[Politique.normaliser("/state")])
        assertEquals("state_full", Politique.ROUTES_GET[Politique.normaliser("/state_full?filter=true")])
        assertNull("un geste ne passe pas par GET", Politique.ROUTES_GET[Politique.normaliser("/tap")])
    }

    @Test fun lesListesDesProtectionsNeContiennentQueDesNomsPrincipauxQuiAgissent() {
        for (nom in Politique.SAISIES + Politique.GESTES_CONNEXION + Politique.GESTES_ENVOI) {
            val r = Politique.POLITIQUE[nom]
            assertNotNull("« $nom » : pas un nom principal de la table", r)
            assertTrue("« $nom » n'agit pas", Politique.agit(r!!.categorie))
        }
    }

    @Test fun chaqueCategorieAUneRegleDeLaPorte() {
        // la porte (ActionDispatcher.controler) traite chaque catégorie ; une nouvelle catégorie doit y être ajoutée
        for (c in Categorie.values()) assertTrue(c.name,
            Politique.agit(c) || Politique.lit(c) || Politique.toujoursRefusee(c) ||
                c in setOf(Categorie.TECHNIQUE, Categorie.ACCORD, Categorie.DONNEES, Categorie.FICHIERS, Categorie.PAGE_CACHEE, Categorie.REGLAGE_POCKETGEIST))
    }
}
