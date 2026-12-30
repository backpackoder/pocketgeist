package com.backpackoder.pocketgeist.pocketgeist

import com.backpackoder.pocketgeist.pocketgeist.DemandesIA.Bouton
import com.backpackoder.pocketgeist.pocketgeist.DemandesIA.Etat
import com.backpackoder.pocketgeist.pocketgeist.DemandesIA.Genre
import com.backpackoder.pocketgeist.pocketgeist.DemandesIA.Ouvrir
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Quelle notification pour quel état (DemandesIA) ; et quand la bulle se montre (réglage « Bulle »). */
class DemandesIATest {
    private fun d(e: Etat) = DemandesIA.demande(e)

    @Test fun rienQuiAttend() {
        assertNull(d(Etat()))
        assertNull(d(Etat(enPause = true, raisonPause = "arret"))) // après ■ : rien à demander
        assertNull(d(Etat(raisonPause = "a_toi"))) // pause finie (enPause faux) : plus de notification
    }

    @Test fun accordSimple() {
        val r = d(Etat(demandeAccord = true))!!
        assertEquals(Genre.ACCORD, r.genre)
        assertEquals(listOf(Bouton.AUTORISER, Bouton.REFUSER), r.boutons)
        assertEquals(Ouvrir.BULLE, r.ouvrir)
        assertTrue(r.alerte)
    }

    @Test fun accordAvecChoixDeLAppareil() {
        val r = d(Etat(demandeAccord = true, choixAppareil = true))!!
        assertEquals(listOf(Bouton.ICI, Bouton.DANS_LE_CLOUD, Bouton.REFUSER), r.boutons)
    }

    @Test fun droitPasseAvantLeReste() {
        val r = d(Etat(droit = "envoi_ia", demandeAccord = true, enPause = true, raisonPause = "manuelle"))!!
        assertEquals(Genre.DROIT, r.genre)
        assertEquals(listOf(Bouton.SEANCE, Bouton.TOUJOURS, Bouton.REFUSER), r.boutons)
        assertNotEquals(r.cle, d(Etat(droit = "mdp_ia"))!!.cle) // un autre droit = une autre demande (elle sonne)
    }

    @Test fun aToiIciEtDansLeCloud() {
        val ici = d(Etat(enPause = true, raisonPause = "a_toi", texteAToi = "Appuie sur Installer"))!!
        assertEquals(Genre.A_TOI, ici.genre); assertEquals(listOf(Bouton.FINI), ici.boutons); assertEquals(Ouvrir.BULLE, ici.ouvrir)
        val cloud = d(Etat(enPause = true, raisonPause = "a_toi", texteAToi = "Valide le captcha", distant = true))!!
        assertEquals(listOf(Bouton.ALLER_ECRAN, Bouton.FINI), cloud.boutons); assertEquals(Ouvrir.VUE, cloud.ouvrir)
        assertNotEquals(ici.cle, d(Etat(enPause = true, raisonPause = "a_toi", texteAToi = "Tape ton code"))!!.cle)
    }

    @Test fun questionOuvreLaPageDeReponse() {
        val r = d(Etat(enPause = true, raisonPause = "question", questionNum = 3))!!
        assertEquals(Genre.QUESTION, r.genre); assertEquals(listOf(Bouton.REPONDRE), r.boutons); assertEquals(Ouvrir.QUESTION, r.ouvrir)
        assertNotEquals(r.cle, d(Etat(enPause = true, raisonPause = "question", questionNum = 4))!!.cle)
    }

    @Test fun pausesAReprendre() {
        val ecran = d(Etat(enPause = true, raisonPause = "ecran"))!!
        assertEquals(Genre.ECRAN, ecran.genre); assertTrue(ecran.alerte)
        for (raison in listOf("manuelle", "utilisateur")) {
            val p = d(Etat(enPause = true, raisonPause = raison))!!
            assertEquals(Genre.PAUSE, p.genre); assertEquals(listOf(Bouton.REPRENDRE), p.boutons)
            assertFalse(p.alerte) // pause faite par la personne : la notification ne sonne pas
        }
    }

    @Test fun pasDeNotificationPendantLeTutoriel() {
        assertNull(d(Etat(demandeAccord = true, tutoriel = true)))
        assertNull(d(Etat(enPause = true, raisonPause = "a_toi", tutoriel = true)))
    }

    @Test fun laMemeDemandeGardeSaCle() {
        // le texte du compte à rebours change chaque seconde : même clé, la notification se met à jour sans sonner
        assertEquals(d(Etat(demandeAccord = true))!!.cle, d(Etat(demandeAccord = true, choixAppareil = true))!!.cle)
    }

    @Test fun aucunBoutonNeRepondAUneAutreDemande() {
        // chaque genre n'a que ses boutons : jamais « Autoriser » sur un droit, jamais « Pour toujours » sur un accord
        val accord = d(Etat(demandeAccord = true))!!.boutons
        val droit = d(Etat(droit = "install_ia"))!!.boutons
        assertFalse(Bouton.TOUJOURS in accord); assertFalse(Bouton.AUTORISER in droit)
        for (raison in listOf("a_toi", "question", "ecran", "manuelle", "utilisateur"))
            assertTrue(d(Etat(enPause = true, raisonPause = raison))!!.boutons.none { it in setOf(Bouton.AUTORISER, Bouton.SEANCE, Bouton.TOUJOURS, Bouton.ICI, Bouton.DANS_LE_CLOUD) })
    }

    @Test fun bulleSelonLeReglage() {
        assertTrue(DemandesIA.bulleVisible(DemandesIA.MODE_BULLE, notifsPossibles = true, bulleDemandee = false, tutoriel = false))
        assertFalse(DemandesIA.bulleVisible(DemandesIA.MODE_NOTIFS, notifsPossibles = true, bulleDemandee = false, tutoriel = false))
        // notifications bloquées : la bulle reste le seul moyen de répondre
        assertTrue(DemandesIA.bulleVisible(DemandesIA.MODE_NOTIFS, notifsPossibles = false, bulleDemandee = false, tutoriel = false))
        // la personne a touché la notification : la bulle s'ouvre pour cette demande
        assertTrue(DemandesIA.bulleVisible(DemandesIA.MODE_NOTIFS, notifsPossibles = true, bulleDemandee = true, tutoriel = false))
        assertTrue(DemandesIA.bulleVisible(DemandesIA.MODE_NOTIFS, notifsPossibles = true, bulleDemandee = false, tutoriel = true))
        assertTrue(DemandesIA.bulleVisible("autre", notifsPossibles = true, bulleDemandee = false, tutoriel = false)) // valeur inconnue : la bulle
    }

    @Test fun laBarreDeLaPageRemplaceLaBulleSeulementPourUneIA() {
        assertTrue(DemandesIA.barreRemplaceBulle(barre = true, demandeAccord = false, tutoriel = false, nombreIA = 1))
        assertFalse(DemandesIA.barreRemplaceBulle(barre = false, demandeAccord = false, tutoriel = false, nombreIA = 1)) // j'ai quitté la page
        assertFalse(DemandesIA.barreRemplaceBulle(barre = true, demandeAccord = false, tutoriel = false, nombreIA = 2)) // la bulle seule les montre toutes
        assertFalse(DemandesIA.barreRemplaceBulle(barre = true, demandeAccord = true, tutoriel = false, nombreIA = 1)) // ✓ se donne dans la bulle
    }
}
