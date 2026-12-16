package com.backpackoder.pocketgeist.pocketgeist

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Les boutons des notifications du partage d'écran : « Refuser » une demande, « Arrêter » un partage en cours. */
class PartageRecepteur : BroadcastReceiver() {
    companion object {
        const val REFUSER = "com.backpackoder.pocketgeist.partage.REFUSER"
        const val ARRETER = "com.backpackoder.pocketgeist.partage.ARRETER"
    }

    override fun onReceive(c: Context, i: Intent) {
        when (i.action) {
            REFUSER -> Partage.repondreAccord(false)
            ARRETER -> Partage.arreterTout()
        }
    }
}
