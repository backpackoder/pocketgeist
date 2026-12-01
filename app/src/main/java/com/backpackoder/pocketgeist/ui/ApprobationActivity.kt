package com.backpackoder.pocketgeist.ui

import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur

/**
 * Pocketgeist : « Autoriser Claude à piloter ce téléphone ? ». S'ouvre depuis le bouton de la page de connexion du
 * connecteur (lien pocketgeist://approuver?d=<demande>&n=<nom de l'IA>) : plus de code à taper. Aussi après un code tapé
 * sur cette page (01/12/2026) : le connecteur l'ouvre par la liaison, le code seul ne relie rien. Oui = le connecteur
 * est activé s'il ne l'était pas, et la demande est validée ; la page repart toute seule vers l'appli de l'IA.
 */
class ApprobationActivity : AppCompatActivity() {

    // écran de Pocketgeist : protégé comme ses réglages (l'IA ne le modifie pas sans « Laisser l'IA modifier les réglages » ; audit)
    override fun onResume() { super.onResume(); com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = true }
    override fun onPause() { com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = false; super.onPause() }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val lien = intent?.data
        val demande = lien?.getQueryParameter("d")?.takeIf { it.matches(Regex("^[A-Za-z0-9_-]{8,64}$")) }
        if (demande == null) { finish(); return }
        // local=1 : demande d'un connecteur auto-hébergé, qui lit la réponse lui-même (rien à envoyer)
        val local = lien.getQueryParameter("local") == "1"
        // le nom affiché vient du connecteur, pas du lien : un lien piégé ne peut pas se faire passer pour Claude (audit).
        // En local, rien ne vérifie le nom du lien : on affiche « Une IA », jamais le nom qu'il donne (01/12/2026)
        if (local) { demander(demande, true, getString(R.string.pg_ia_sujet)); return }
        Thread {
            val vrai = try { Connecteur.nomDemande(this, demande) } catch (_: Exception) { null }
            runOnUiThread { demander(demande, false, vrai?.trim()?.take(40)?.ifBlank { null } ?: getString(R.string.pg_ia_sujet)) }
        }.start()
    }

    private fun demander(demande: String, local: Boolean, nom: String) {
        // refuser, retour ou toucher à côté : refusé (rien n'est relié sans un « Autoriser » explicite)
        com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_approuver_titre, nom), getString(R.string.pg_approuver_detail, nom) + "\n\n" + getString(R.string.pg_approuver_attention),
            actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("✓", getString(R.string.pg_approuver_oui)) {
                if (local) { com.backpackoder.pocketgeist.pocketgeist.Pilotage.approbationsLocales[demande] = true; finish() } else approuver(demande, nom)
            }),
            annuler = getString(R.string.pg_approuver_non),
            surAbandon = {
                if (local) com.backpackoder.pocketgeist.pocketgeist.Pilotage.approbationsLocales[demande] = false
                else Thread { Connecteur.refuser(applicationContext, demande) }.start()
                finish()
            })
    }

    private fun approuver(demande: String, nom: String) {
        Thread {
            val message = try {
                if (!Connecteur.actif(this)) Connecteur.regler(this, true, Connecteur.adresse(this))
                Connecteur.approuver(this, demande)
                getString(R.string.pg_approuver_ok, nom)
            } catch (e: Exception) { getString(R.string.pg_approuver_echec, e.message ?: "?") }
            runOnUiThread {
                Toast.makeText(this, message, Toast.LENGTH_LONG).show()
                finish() // retour à la page de connexion, qui repart vers l'appli de l'IA
            }
        }.start()
    }
}
