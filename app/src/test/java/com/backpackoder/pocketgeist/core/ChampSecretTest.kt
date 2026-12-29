package com.backpackoder.pocketgeist.core

import android.text.InputType
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ChampSecretTest {
    @Test fun unMotDePasseAfficheEnClairResteSecret() {
        val t = InputType.TYPE_CLASS_TEXT
        for (v in listOf(InputType.TYPE_TEXT_VARIATION_PASSWORD, InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD, InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD))
            assertTrue(ChampSecret.typeSecret(t or v))
        assertTrue(ChampSecret.typeSecret(InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD))
    }

    @Test fun unSiteQuiAfficheLeMotDePasseEstReconnuASonNom() {
        for (n in listOf("password", "user_passwd", "Mot de passe", "Contraseña", "new-password")) assertTrue(n, ChampSecret.nomSecret(null, n))
        for (n in listOf("email", "Rechercher", "Passager 1", "Passeport", "Code postal")) assertFalse(n, ChampSecret.nomSecret(n, null))
    }

    @Test fun lesAutresChampsRestentLisibles() {
        for (x in listOf(0, InputType.TYPE_CLASS_TEXT, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS,
                InputType.TYPE_CLASS_NUMBER, InputType.TYPE_CLASS_PHONE)) assertFalse(ChampSecret.typeSecret(x))
    }
}
