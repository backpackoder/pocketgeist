package com.backpackoder.pocketgeist.ui.settings

import android.os.Bundle
import androidx.appcompat.app.AppCompatActivity
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran

/** Pocketgeist : réglages de l'assistant (Ton IA, limites et dépenses, consommation), ouverts depuis la page Assistant. */
class AssistantReglagesActivity : AppCompatActivity() {

    // écran de Pocketgeist : protégé comme ses réglages (l'IA ne le modifie pas sans « Laisser l'IA modifier les réglages » ; audit)
    override fun onResume() { super.onResume(); com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = true }
    override fun onPause() { com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val e = Ecran(this)
        e.entete(getString(R.string.pg_assistant_reglages), null)
        ReglagesIA(this, e).construire()
        setContentView(e.racine)
    }
}
