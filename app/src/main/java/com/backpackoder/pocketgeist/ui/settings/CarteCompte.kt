package com.backpackoder.pocketgeist.ui.settings

import android.app.Activity
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Réglages → Compte (16/12/2026) : un e-mail et un code reçu par mail relient les appareils Pocketgeist d'une même
 * personne ; ils se voient ici, et pourront se servir du navigateur ou du téléphone les uns des autres.
 * Sans compte : un bouton « Se connecter ». Avec : l'adresse masquée, les appareils du compte, « Se déconnecter ».
 */
class CarteCompte(private val a: Activity, private val e: Ecran) {
    private val travail = Executors.newSingleThreadExecutor()
    private val principal = Handler(Looper.getMainLooper())
    val carte: LinearLayout = e.carte(a.getString(R.string.pg_compte_titre), a.getString(R.string.pg_compte_detail))
    private val contenu = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }

    init {
        carte.addView(contenu)
        afficher()
    }

    private fun enFond(agir: () -> JSONObject, ensuite: (JSONObject) -> Unit) = travail.execute {
        val r = try { agir() } catch (_: Exception) { JSONObject().put("erreur", "reseau") }
        principal.post { if (!a.isFinishing) ensuite(r) }
    }

    private fun erreur(r: JSONObject) = a.getString(when (r.optString("erreur")) {
        "adresse" -> R.string.pg_compte_err_adresse
        "code" -> R.string.pg_compte_err_code
        "trop" -> R.string.pg_compte_err_trop
        "envoi" -> R.string.pg_compte_err_envoi
        else -> R.string.pg_compte_err_reseau
    })

    /** Sans compte : le bouton ; avec : l'adresse, puis les appareils (chargés sans attendre l'écran). */
    fun afficher() {
        contenu.removeAllViews()
        val compte = Connecteur.compte(a)
        if (compte.isBlank()) {
            e.bouton(contenu, "✉️  " + a.getString(R.string.pg_compte_connexion), plein = true) { demanderAdresse() }
            return
        }
        e.ligneEtat(contenu, a.getString(R.string.pg_compte_connecte))(Ecran.ETAT_OK, compte)
        val liste = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        contenu.addView(liste)
        val attente = e.note(liste, a.getString(R.string.pg_compte_chargement))
        reglagesPartage()
        e.bouton(contenu, "🚪  " + a.getString(R.string.pg_compte_deconnexion)) { confirmerDeconnexion() }
        enFond({ Connecteur.compteAppareils(a) }) { r ->
            liste.removeView(attente)
            if (r.has("erreur")) { e.note(liste, erreur(r)); return@enFond }
            if (Connecteur.compte(a).isBlank()) { afficher(); return@enFond } // retiré du compte depuis un autre appareil
            val appareils = r.optJSONArray("appareils") ?: return@enFond
            for (i in 0 until appareils.length()) ligneAppareil(liste, appareils.getJSONObject(i))
        }
    }

    /** Voir et piloter cet appareil depuis les autres appareils du compte : permis ou non, et avec ou sans demande. */
    private fun reglagesPartage() {
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        contenu.addView(boite)
        val permis = e.interrupteur(boite, "🖥  " + a.getString(R.string.pg_partage_reglage), a.getString(R.string.pg_partage_reglage_detail))
        val sousBoite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        boite.addView(sousBoite)
        val sans = e.interrupteur(sousBoite, "🔓  " + a.getString(R.string.pg_partage_sans_demander), a.getString(R.string.pg_partage_sans_demander_detail))
        permis.isChecked = com.backpackoder.pocketgeist.pocketgeist.Partage.actif(a)
        sans.isChecked = com.backpackoder.pocketgeist.pocketgeist.Partage.sansDemander(a)
        sousBoite.visibility = if (permis.isChecked) android.view.View.VISIBLE else android.view.View.GONE
        permis.setOnCheckedChangeListener { _, oui ->
            com.backpackoder.pocketgeist.pocketgeist.Partage.regler(a, actif = oui)
            if (oui) { sousBoite.alpha = 0f; sousBoite.visibility = android.view.View.VISIBLE; sousBoite.animate().alpha(1f).setDuration(180).start() }
            else sousBoite.animate().alpha(0f).setDuration(140).withEndAction { sousBoite.visibility = android.view.View.GONE }.start()
        }
        sans.setOnCheckedChangeListener { _, oui -> com.backpackoder.pocketgeist.pocketgeist.Partage.regler(a, sansDemander = oui) }
    }

    private fun ligneAppareil(dans: LinearLayout, x: JSONObject) {
        fun couleur(id: Int) = ContextCompat.getColor(a, id)
        val d = a.resources.displayMetrics.density
        val moi = x.optBoolean("moi"); val enLigne = x.optBoolean("en_ligne")
        val icone = when (x.optString("genre")) { "pc" -> "💻"; "cloud" -> "☁️"; else -> "📱" }
        val ligne = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(0, (8 * d).toInt(), 0, (8 * d).toInt())
        }
        ligne.addView(TextView(a).apply { text = icone; textSize = 20f }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT).apply { rightMargin = (12 * d).toInt() })
        val textes = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        textes.addView(TextView(a).apply {
            text = x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) } + if (moi) "  ·  " + a.getString(R.string.pg_compte_cet_appareil) else ""
            textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
        })
        textes.addView(TextView(a).apply {
            text = a.getString(if (enLigne) R.string.pg_compte_en_ligne else R.string.pg_compte_hors_ligne)
            textSize = 12.5f; setTextColor(couleur(if (enLigne) R.color.pg_ok else R.color.pg_texte_doux))
        })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val cloud = x.optString("genre") == "cloud"
        if (!moi && (if (cloud) enLigne else x.optBoolean("partage"))) {
            // un cloud du compte, en ligne : sa page ; un téléphone ou un PC qui partage son écran : le voir et le piloter.
            // De n'importe où, par le tunnel du connecteur.
            val ouvrir = com.google.android.material.button.MaterialButton(a).apply {
                text = if (cloud) "☁️ " + a.getString(R.string.pg_compte_ouvrir) else "👁 " + a.getString(R.string.pg_compte_voir); isAllCaps = false; textSize = 13.5f; cornerRadius = (12 * d).toInt()
                backgroundTintList = android.content.res.ColorStateList.valueOf(couleur(R.color.pg_accent)); setTextColor(couleur(R.color.pg_sur_bouton))
                setOnClickListener {
                    isEnabled = false
                    enFond({ Connecteur.compteOuvrir(a, x.optString("id")) }) { r ->
                        isEnabled = true
                        if (r.has("url")) a.startActivity(android.content.Intent(a, com.backpackoder.pocketgeist.ui.CloudCompteActivity::class.java)
                            .putExtra(com.backpackoder.pocketgeist.ui.CloudCompteActivity.EXTRA_ADRESSE, r.optString("url")))
                        else Feuille.expliquer(a, null, a.getString(if (r.optString("erreur") == "hors_ligne") R.string.pg_compte_hors_ligne_detail else R.string.pg_compte_err_reseau))
                    }
                }
            }
            ligne.addView(ouvrir, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, (44 * d).toInt()).apply { rightMargin = (6 * d).toInt() })
        }
        if (!moi) {
            // un autre appareil du compte : le retirer (il ne voit plus les autres ; il peut se reconnecter avec un code)
            val retirer = TextView(a).apply {
                text = "✕"; textSize = 18f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_texte_doux))
                contentDescription = a.getString(R.string.pg_compte_retirer_titre)
                setOnClickListener { confirmerRetrait(x) }
            }
            ligne.addView(retirer, LinearLayout.LayoutParams((44 * d).toInt(), (44 * d).toInt()))
        }
        dans.addView(ligne)
    }

    private fun demanderAdresse(erreurAvant: String? = null, valeur: String = "") {
        val champ = Feuille.champ(a, a.getString(R.string.pg_compte_adresse), valeur,
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, a.getString(R.string.pg_compte_connexion), erreurAvant ?: a.getString(R.string.pg_compte_adresse_detail), vue = champ,
            actions = listOf(Feuille.Action("✉️", a.getString(R.string.pg_compte_envoyer), fermer = false) {
                val email = champ.text.toString().trim()
                f.boutons.firstOrNull()?.isEnabled = false
                enFond({ Connecteur.compteCode(a, email) }) { r ->
                    f.fermer()
                    if (r.optBoolean("ok")) demanderCode(email, r.optString("compte")) else demanderAdresse(erreur(r), email)
                }
            }))
        champ.requestFocus()
    }

    private fun demanderCode(email: String, masque: String, erreurAvant: String? = null) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_compte_code), "", android.text.InputType.TYPE_CLASS_NUMBER)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, a.getString(R.string.pg_compte_code_titre), erreurAvant ?: a.getString(R.string.pg_compte_code_detail, masque), vue = champ,
            actions = listOf(Feuille.Action("✓", a.getString(R.string.pg_compte_valider), fermer = false) {
                f.boutons.firstOrNull()?.isEnabled = false
                enFond({ Connecteur.compteConnexion(a, email, champ.text.toString()) }) { r ->
                    f.fermer()
                    when {
                        r.optBoolean("ok") -> { com.backpackoder.pocketgeist.pocketgeist.Partage.demarrer(a); afficher() }
                        r.optString("erreur") == "code" -> demanderCode(email, masque, erreur(r))
                        else -> demanderAdresse(erreur(r), email)
                    }
                }
            }))
        champ.requestFocus()
    }

    private fun confirmerDeconnexion() {
        Feuille.ouvrir(a, a.getString(R.string.pg_compte_deconnexion), a.getString(R.string.pg_compte_deconnexion_detail),
            actions = listOf(Feuille.Action("🚪", a.getString(R.string.pg_compte_deconnexion), Feuille.Genre.DANGER) {
                enFond({ Connecteur.compteRetirer(a, null) }) { r ->
                    if (r.optBoolean("ok")) { com.backpackoder.pocketgeist.pocketgeist.Partage.arreter(); afficher() } else Feuille.expliquer(a, null, erreur(r))
                }
            }))
    }

    private fun confirmerRetrait(x: JSONObject) {
        val nom = x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) }
        Feuille.ouvrir(a, a.getString(R.string.pg_compte_retirer_titre), a.getString(R.string.pg_compte_retirer_detail, nom),
            actions = listOf(Feuille.Action("✕", a.getString(R.string.pg_compte_retirer_titre), Feuille.Genre.DANGER) {
                enFond({ Connecteur.compteRetirer(a, x.optString("id")) }) { r -> if (r.optBoolean("ok")) afficher() else Feuille.expliquer(a, null, erreur(r)) }
            }))
    }
}
