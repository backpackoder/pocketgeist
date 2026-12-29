package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.Partage
import com.backpackoder.pocketgeist.service.PartageService

/**
 * L'accord pour un partage d'écran demandé par un autre appareil du compte (16/12/2026) : une feuille (Accepter, Refuser),
 * puis la confirmation d'Android pour la capture de l'écran. « Accepter » de la notification arrive ici directement.
 */
class PartageAccordActivity : AppCompatActivity() {
    companion object {
        const val EXTRA_ACCEPTER = "accepter"
        const val EXTRA_REPRISE = "reprise"   // appareil déjà accepté : seulement la confirmation d'Android, pour l'image fluide
    }

    private var repondu = false
    private var confirme = false
    override fun onSaveInstanceState(b: Bundle) { super.onSaveInstanceState(b); b.putBoolean("confirme", confirme) }
    private val reprise get() = intent.getBooleanExtra(EXTRA_REPRISE, false)

    private val capture = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        repondu = true
        if (r.resultCode == Activity.RESULT_OK && r.data != null) {
            startForegroundService(Intent(this, PartageService::class.java).setAction(PartageService.PROJECTION)
                .putExtra(PartageService.EXTRA_CODE, r.resultCode).putExtra(PartageService.EXTRA_DONNEES, r.data)
                .putExtra(PartageService.EXTRA_REPRISE, reprise))
        } else if (!reprise) Partage.repondreAccord(false)   // la confirmation d'Android refusée : le partage aussi (reprise : l'image lente continue)
        finish()
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        if (reprise) {
            // écran recréé pendant la confirmation : elle est déjà ouverte, sa réponse arrivera
            if (b == null) { if (Partage.repriseUtile()) confirmer() else finish() }
            return
        }
        // écran recréé (téléphone tourné) pendant la confirmation d'Android : elle est déjà ouverte, sa réponse arrivera
        if (b?.getBoolean("confirme") == true) { confirme = true; return }
        val de = Partage.demandeEnCours()
        if (de == null) { finish(); return }
        if (intent.getBooleanExtra(EXTRA_ACCEPTER, false)) { accepter(); return }
        Feuille.ouvrir(this, getString(R.string.pg_partage_demande_titre, de),
            getString(if (Partage.fluide()) R.string.pg_partage_demande_feuille_en_cours else R.string.pg_partage_demande_feuille),
            actions = listOf(
                Feuille.Action("✓", getString(R.string.pg_partage_accepter), fermer = true) { accepter() },
                Feuille.Action("✕", getString(R.string.pg_partage_refuser), Feuille.Genre.SECONDAIRE) { repondu = true; Partage.repondreAccord(false); finish() },
            ), annuler = null, surAbandon = { finish() })
        surveiller()
    }

    /** La demande finie ailleurs (réponse par la notification, appareil parti, 90 s passées) : la feuille se ferme. */
    private val minuteur = android.os.Handler(android.os.Looper.getMainLooper())
    private fun surveiller() {
        minuteur.postDelayed({ if (!repondu && Partage.demandeEnCours() == null) finish() else if (!isFinishing) surveiller() }, 1000)
    }

    override fun onDestroy() { minuteur.removeCallbacksAndMessages(null); super.onDestroy() }

    private fun accepter() {
        // l'image fluide est déjà là (un autre appareil regarde) : rien de plus à confirmer
        if (Partage.fluide()) { repondu = true; Partage.repondreAccord(true); finish(); return }
        confirmer()
    }

    /** La confirmation d'Android, toujours pour tout l'écran : avec « une seule appli » (proposé depuis Android 14), les
     *  notifications, la bulle et les autres applis ne seraient pas dans l'image. */
    private fun confirmer() {
        confirme = true
        val mpm = getSystemService(MediaProjectionManager::class.java)
        capture.launch(if (Build.VERSION.SDK_INT >= 34) mpm.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
            else mpm.createScreenCaptureIntent())
    }
}
