package com.backpackoder.pocketgeist.api

import com.backpackoder.pocketgeist.api.ArretForce.Ligne
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ArretForceTest {
    private val reglages = setOf("com.android.settings", "com.miui.securitycenter")
    private val noms = ArretForce.libelles("Forcer l’arrêt")

    @Test
    fun `la question d'une autre appli ne recoit jamais de oui`() {
        val autre = listOf(
            Ligne("com.exemple.photos", "android:id/message", "Supprimer 200 photos ?"),
            Ligne("com.exemple.photos", "android:id/button1", "OK"),
        )
        assertNull(ArretForce.confirmation(autre, reglages))
        assertNull(ArretForce.bouton(autre + Ligne("com.exemple.photos", "", "Force stop"), reglages, noms))
    }

    @Test
    fun `sans le bon nom, aucun bouton n'est choisi a sa place`() {
        val fiche = listOf(
            Ligne("com.miui.securitycenter", "com.miui.securitycenter:id/action1", "Désinstaller"),
            Ligne("com.miui.securitycenter", "com.miui.securitycenter:id/action2", "Autre"),
            Ligne("com.miui.securitycenter", "com.miui.securitycenter:id/action3", "Effacer les données"),
        )
        assertNull(ArretForce.bouton(fiche, reglages, noms))
        assertEquals(3, ArretForce.bouton(fiche + Ligne("com.miui.securitycenter", "", "Forcer l'arrêt"), reglages, noms))
    }

    @Test
    fun `le nom du telephone, dans une autre langue, est reconnu`() {
        val fiche = listOf(Ligne("com.android.settings", "com.android.settings:id/button3", "Beenden erzwingen"))
        assertNull(ArretForce.bouton(fiche, reglages, ArretForce.libelles(null)))
        assertEquals(0, ArretForce.bouton(fiche, reglages, ArretForce.libelles("Beenden erzwingen")))
    }

    @Test
    fun `la confirmation demande une question des reglages`() {
        // sur la fiche elle-même, « button1 » est « Ouvrir » ou « Désinstaller » : jamais pris pour un oui
        assertNull(ArretForce.confirmation(listOf(Ligne("com.android.settings", "com.android.settings:id/button1", "Désinstaller")), reglages))
        val question = listOf(Ligne("com.android.settings", "android:id/message", "…"), Ligne("com.android.settings", "android:id/button2", "Annuler"),
            Ligne("com.android.settings", "android:id/button1", "OK"))
        assertEquals(2, ArretForce.confirmation(question, reglages))
    }

    @Test
    fun `depuis Android 14, la confirmation sans identifiants est reconnue a sa question`() {
        fun l(t: String, p: String = "com.android.settings") = Ligne(p, "", t)
        val question = listOf(l("Forcer l'arrêt\u202f?"), l("L'arrêt forcé d'une application peut…"), l(""), l("Annuler"), l(""), l("OK"))
        assertEquals(5, ArretForce.confirmation(question, reglages, noms))
        // la fiche seule, une autre question des réglages, ou la même question dans une autre appli : jamais de oui
        assertNull(ArretForce.confirmation(listOf(l("Forcer l'arrêt"), l("OK")), reglages, noms))
        assertNull(ArretForce.confirmation(listOf(l("Effacer les données ?"), l("Annuler"), l("OK")), reglages, noms))
        assertNull(ArretForce.confirmation(question.map { it.copy(paquet = "com.exemple") }, reglages, noms))
    }
}
