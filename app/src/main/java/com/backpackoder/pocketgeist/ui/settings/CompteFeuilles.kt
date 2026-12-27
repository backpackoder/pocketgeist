package com.backpackoder.pocketgeist.ui.settings

import android.app.Activity
import android.os.Handler
import android.os.Looper
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.Partage
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Les feuilles du compte Pocketgeist, les mêmes partout (onglet Appareils sans compte, Réglages) : e-mail puis code reçu
 * par mail, renommer un appareil, le retirer, se déconnecter. [enFond] : un appel au connecteur, jamais sur le fil de l'écran.
 */
class CompteFeuilles(private val a: Activity) {
    private val travail = Executors.newSingleThreadExecutor()
    private val principal = Handler(Looper.getMainLooper())

    fun enFond(agir: () -> JSONObject, ensuite: (JSONObject) -> Unit) {
        if (travail.isShutdown) return
        travail.execute {
            val r = try { agir() } catch (_: Exception) { JSONObject().put("erreur", "reseau") }
            principal.post { if (!a.isFinishing && !a.isDestroyed) ensuite(r) }
        }
    }

    fun fermer() = travail.shutdown()

    fun erreur(r: JSONObject) = a.getString(when (r.optString("erreur")) {
        "adresse" -> R.string.pg_compte_err_adresse
        "code" -> R.string.pg_compte_err_code
        "trop" -> R.string.pg_compte_err_trop
        "envoi" -> R.string.pg_compte_err_envoi
        else -> R.string.pg_compte_err_reseau
    })

    fun connexion(erreurAvant: String? = null, valeur: String = "", apres: () -> Unit) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_compte_adresse), valeur,
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, a.getString(R.string.pg_compte_connexion), erreurAvant ?: a.getString(R.string.pg_compte_adresse_detail), vue = champ,
            actions = listOf(Feuille.Action("✉️", a.getString(R.string.pg_compte_envoyer), fermer = false) {
                val email = champ.text.toString().trim()
                f.boutons.firstOrNull()?.isEnabled = false
                enFond({ Connecteur.compteCode(a, email) }) { r ->
                    f.fermer()
                    if (r.optBoolean("ok")) code(email, r.optString("compte"), null, apres) else connexion(erreur(r), email, apres)
                }
            }))
        champ.requestFocus()
    }

    private fun code(email: String, masque: String, erreurAvant: String?, apres: () -> Unit) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_compte_code), "", android.text.InputType.TYPE_CLASS_NUMBER)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, a.getString(R.string.pg_compte_code_titre), erreurAvant ?: a.getString(R.string.pg_compte_code_detail, masque), vue = champ,
            actions = listOf(Feuille.Action("✓", a.getString(R.string.pg_compte_valider), fermer = false) {
                f.boutons.firstOrNull()?.isEnabled = false
                enFond({ Connecteur.compteConnexion(a, email, champ.text.toString()) }) { r ->
                    f.fermer()
                    when {
                        r.optBoolean("ok") -> { Partage.demarrer(a); apres() }
                        r.optString("erreur") == "code" -> code(email, masque, erreur(r), apres)
                        else -> connexion(erreur(r), email, apres)
                    }
                }
            }))
        champ.requestFocus()
    }

    private fun nomDe(x: JSONObject) = x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) }

    /** « ⋯ » d'un appareil du compte : le renommer, et le retirer si ce n'est pas celui-ci. */
    fun options(x: JSONObject, plus: List<Feuille.Ligne> = emptyList(), haut: android.view.View? = null, apres: () -> Unit) {
        val lignes = arrayListOf(Feuille.Ligne(R.drawable.ic_t_crayon, a.getString(R.string.pg_compte_renommer)) { renommer(x, apres) })
        lignes += plus
        if (!x.optBoolean("moi")) lignes += Feuille.Ligne(R.drawable.ic_t_moins, a.getString(R.string.pg_compte_retirer_titre)) { retirer(x, apres) }
        Feuille.menu(a, nomDe(x), lignes, haut)
    }

    fun renommer(x: JSONObject, apres: () -> Unit) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_compte_renommer_nom), x.optString("nom"))
        champ.filters = arrayOf(android.text.InputFilter.LengthFilter(40))
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, a.getString(R.string.pg_compte_renommer), a.getString(R.string.pg_compte_renommer_detail), vue = champ,
            actions = listOf(Feuille.Action("💾", a.getString(R.string.pg_enregistrer), fermer = false) {
                val nom = champ.text.toString().trim()
                if (nom.isEmpty()) return@Action
                f.boutons.firstOrNull()?.isEnabled = false
                enFond({ Connecteur.compteRenommer(a, x.optString("id"), nom) }) { r ->
                    if (r.optBoolean("ok")) { f.fermer(); apres() }
                    else { f.boutons.firstOrNull()?.isEnabled = true; f.texte.text = erreur(r) }
                }
            }))
        champ.requestFocus(); champ.setSelection(champ.text.length)
    }

    private fun retirer(x: JSONObject, apres: () -> Unit) {
        Feuille.ouvrir(a, a.getString(R.string.pg_compte_retirer_titre), a.getString(R.string.pg_compte_retirer_detail, nomDe(x)),
            actions = listOf(Feuille.Action("✕", a.getString(R.string.pg_compte_retirer_titre), Feuille.Genre.DANGER) {
                enFond({ Connecteur.compteRetirer(a, x.optString("id")) }) { r -> if (r.optBoolean("ok")) apres() else Feuille.expliquer(a, null, erreur(r)) }
            }))
    }

    fun deconnexion(apres: () -> Unit) {
        Feuille.ouvrir(a, a.getString(R.string.pg_compte_deconnexion), a.getString(R.string.pg_compte_deconnexion_detail),
            actions = listOf(Feuille.Action("🚪", a.getString(R.string.pg_compte_deconnexion), Feuille.Genre.DANGER) {
                enFond({ Connecteur.compteRetirer(a, null) }) { r ->
                    if (r.optBoolean("ok")) { Partage.arreter(); apres() } else Feuille.expliquer(a, null, erreur(r))
                }
            }))
    }
}
