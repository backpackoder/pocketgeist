package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Apparence
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Distant
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.MonCloud
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
import com.backpackoder.pocketgeist.pocketgeist.Partage
import com.backpackoder.pocketgeist.ui.settings.CompteFeuilles
import org.json.JSONObject

/**
 * L'onglet « Appareils » (redessiné le 27/12/2026) : « Cet appareil », puis « Autres appareils » ;
 * une carte de couleur par appareil, avec un bouton par chose qui s'ouvre, et rien d'autre autour (navigateur ou téléphone
 * d'un cloud, écran d'un téléphone ou d'un PC). Aucune phrase dans les cartes : ce qui manque se dit au toucher, les réglages sont sous « ⋯ ».
 * Le compte (adresse, noms, retirer, se déconnecter) se gère dans les Réglages.
 */
class AppareilsPage(private val a: Activity) {
    val vue = FrameLayout(a)
    private val e = Ecran(a)
    private val compte = CompteFeuilles(a)
    private var visible = false
    private var dessine = "" // ce qui est à l'écran : redessiné seulement quand quelque chose a changé
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)

    init {
        vue.setBackgroundColor(couleur(R.color.pg_fond))
        e.entete(a.getString(R.string.pg_onglet_appareils))
        val plein = { FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT) }
        vue.addView(e.racine, plein())
    }

    // ---- la liste ----

    /** La dernière liste connue s'affiche tout de suite ; la fraîche la remplace quand elle arrive. */
    private fun dessiner() {
        val email = Connecteur.compte(a)
        val connus = if (email.isBlank()) null else Connecteur.derniersAppareils(a)
        val autres = ArrayList<JSONObject>()
        var moi: JSONObject? = null
        if (connus != null) for (i in 0 until connus.length()) connus.getJSONObject(i).let { if (it.optBoolean("moi")) moi = it else autres += it }
        val nomIA = if (Distant.pret() && MonCloud.depuisVoir(Distant.adresseVoir()).isBlank()) Distant.nom.ifBlank { a.getString(R.string.pg_app_cloud_titre) } else ""
        val direct = MonCloud.relie(a)
        val signature = listOf(email, connus, nomIA, Distant.occupe, direct, MonCloud.nom(a), Partage.actif(a), Partage.sansDemander(a)).joinToString("|")
        if (signature == dessine) return
        dessine = signature
        while (e.colonne.childCount > 1) e.colonne.removeViewAt(e.colonne.childCount - 1)

        e.section(a.getString(R.string.pg_app_cet_appareil))
        val monNom = moi?.optString("nom").orEmpty().ifBlank { Connecteur.nomDeCetAppareil(a) }
        // la personne a déjà son téléphone en main : rien à ouvrir ici, seulement ses options (27/12/2026)
        carte("telephone", monNom, null, true, emptyList()) { optionsIci(monNom, moi) }

        e.section(a.getString(R.string.pg_app_autres_appareils))
        val avant = e.colonne.childCount
        val nuages = autres.filter { it.optString("genre") == "cloud" }
        val memeNom = { x: JSONObject, nom: String -> x.optString("nom").equals(nom, ignoreCase = true) }
        // le cloud relié par code et celui du compte sont souvent le même : une seule carte ; le navigateur de l'IA y va aussi
        val directSeul = direct && nuages.none { memeNom(it, MonCloud.nom(a)) }
        for (x in nuages) carteCloud(x.optString("nom"), x, direct && memeNom(x, MonCloud.nom(a)), nomIA.isNotBlank() && memeNom(x, nomIA))
        if (directSeul) carteCloud(MonCloud.nom(a), null, true, nomIA.isNotBlank() && nomIA.equals(MonCloud.nom(a), ignoreCase = true))
        val iaRangee = nuages.any { memeNom(it, nomIA) } || (directSeul && nomIA.equals(MonCloud.nom(a), ignoreCase = true))
        if (nomIA.isNotBlank() && !iaRangee) carteCloud(nomIA, null, false, true)
        for (x in autres.filter { it.optString("genre") != "cloud" }.sortedByDescending { it.optBoolean("en_ligne") }) carteAppareil(x)

        val aucun = e.colonne.childCount == avant
        if (email.isNotBlank() && connus == null) { e.explication(e.colonne, a.getString(R.string.pg_compte_chargement)); return }
        val m = e.menu()
        if (email.isBlank()) e.ligneMenu(m, R.drawable.ic_t_compte, a.getString(R.string.pg_app_connecter_titre)) { compte.connexion { rafraichir() } }
        else e.ligneMenu(m, R.drawable.ic_t_plus, a.getString(R.string.pg_app_ajouter)) {
            Feuille.expliquer(a, a.getString(R.string.pg_app_ajouter), a.getString(R.string.pg_app_ajouter_detail, email)) }
        // « Relier mon cloud » : seulement quand aucun n'est là
        if (nuages.isEmpty() && !direct && nomIA.isBlank() && !Distant.relie(a) && (aucun || email.isBlank()))
            e.ligneMenu(m, R.drawable.ic_t_nas, a.getString(R.string.pg_mc_relier)) { RelierCloud.ouvrir(a) { rafraichir() } }
    }

    /** Une couleur par genre d'appareil, la même partout ; gris quand il est hors ligne. */
    private fun carte(genre: String, nom: String, etat: String?, enLigne: Boolean, boutons: List<Ecran.BoutonAppareil>, options: (() -> Unit)?) {
        val (haut, bas) = when {
            !enLigne -> 0xFF8F87A8 to 0xFF766E90
            genre == "cloud" -> 0xFF3A5BD9 to 0xFF2B3FA8
            genre == "pc" -> 0xFF17806F to 0xFF0F5F5A
            else -> 0xFF7C5CFA to 0xFF5B3FD6
        }
        e.carteAppareil(when (genre) { "cloud" -> R.drawable.ic_t_nas; "pc" -> R.drawable.ic_t_pc; else -> R.drawable.ic_t_tel }, nom, etat, haut.toInt(), bas.toInt(), boutons, options)
    }

    /** Un cloud : par le tunnel du compte quand il est en ligne (de n'importe où), sinon par sa liaison directe. */
    private fun carteCloud(nom: String, duCompte: JSONObject?, direct: Boolean, navigateurIA: Boolean) {
        val enLigne = duCompte == null || duCompte.optBoolean("en_ligne")
        val boutons = ArrayList<Ecran.BoutonAppareil>()
        if (duCompte != null || direct) for ((icone, texte, quoi) in listOf(
                Triple(R.drawable.ic_t_globe, R.string.pg_app_navigateur, "navigateur"), Triple(R.drawable.ic_t_tel, R.string.pg_app_telephone, "telephone")))
            boutons += Ecran.BoutonAppareil(icone, a.getString(texte)) {
                if (direct && (duCompte == null || !enLigne)) ouvrirDirect(quoi) else ouvrirAppareil(duCompte!!, quoi)
            }
        if (navigateurIA) boutons += Ecran.BoutonAppareil(R.drawable.ic_t_ia, a.getString(R.string.pg_navigateur_titre)) {
            a.startActivity(Intent(a, VoirActivity::class.java).putExtra(VoirActivity.ADRESSE, Distant.voir(a)).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        }
        carte("cloud", nom.ifBlank { a.getString(R.string.pg_app_cloud_titre) }, if (enLigne) null else a.getString(R.string.pg_compte_hors_ligne), enLigne || direct, boutons,
            if (duCompte != null) ({ compte.options(duCompte) { rafraichir() } }) else if (direct) ({ RelierCloud.ouvrir(a) { rafraichir() } }) else null)
    }

    /** Un autre téléphone ou PC du compte : son écran ; ce qui manque pour l'ouvrir se dit au toucher. */
    private fun carteAppareil(x: JSONObject) {
        val pc = x.optString("genre") == "pc"; val enLigne = x.optBoolean("en_ligne")
        carte(x.optString("genre"), x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) }, if (enLigne) null else a.getString(R.string.pg_compte_hors_ligne), enLigne,
            listOf(Ecran.BoutonAppareil(R.drawable.ic_t_ecran, a.getString(R.string.pg_app_ecran)) {
                when {
                    x.optBoolean("partage") -> ouvrirAppareil(x, null)
                    !enLigne -> Feuille.expliquer(a, null, a.getString(R.string.pg_compte_appareil_hors_ligne))
                    else -> Feuille.expliquer(a, a.getString(R.string.pg_app_a_autoriser), a.getString(if (pc) R.string.pg_app_pas_partage_pc else R.string.pg_app_pas_partage_tel))
                }
            })) { compte.options(x) { rafraichir() } }
    }

    private var ouvertureEnCours = false

    /** La page d'un appareil du compte, par le tunnel du connecteur ; [quoi] : l'écran d'un cloud à montrer d'abord. */
    private fun ouvrirAppareil(x: JSONObject, quoi: String?) {
        if (ouvertureEnCours) return
        ouvertureEnCours = true
        compte.enFond({ Connecteur.compteOuvrir(a, x.optString("id")) }) { r ->
            ouvertureEnCours = false
            if (r.has("url")) a.startActivity(Intent(a, CloudCompteActivity::class.java).putExtra(CloudCompteActivity.EXTRA_ADRESSE,
                r.optString("url") + if (quoi != null) "&" + ecranSeul(quoi) else ""))
            else { Feuille.expliquer(a, null, if (r.optString("erreur") == "hors_ligne") a.getString(R.string.pg_compte_appareil_hors_ligne) else compte.erreur(r)); rafraichir() }
        }
    }

    /** Un seul écran du cloud, sans rien autour : le navigateur, ou le téléphone. */
    private fun ecranSeul(quoi: String) = "vue=$quoi&seul=1&theme=" + Apparence.choix(a)

    /** Un cloud relié par code, sans le compte (ou quand son tunnel est coupé) : par son adresse. */
    private fun ouvrirDirect(quoi: String) {
        if (ouvertureEnCours) return
        ouvertureEnCours = true
        val adresse = MonCloud.adresse(a)
        compte.enFond({ JSONObject().put("r", MonCloud.ouvrirSession(a, adresse).name) }) { r ->
            ouvertureEnCours = false
            when (r.optString("r")) {
                MonCloud.Resultat.OK.name -> a.startActivity(Intent(a, CloudCompteActivity::class.java).putExtra(CloudCompteActivity.EXTRA_ADRESSE, "$adresse/?" + ecranSeul(quoi)))
                MonCloud.Resultat.JETON_REFUSE.name -> Feuille.expliquer(a, a.getString(R.string.pg_mc_jeton_titre), a.getString(R.string.pg_mc_jeton_refuse),
                    listOf(Feuille.Action("🔗", a.getString(R.string.pg_mc_relier_encore)) { RelierCloud.ouvrir(a) { rafraichir() } }))
                else -> Feuille.expliquer(a, a.getString(R.string.pg_mc_erreur_titre), a.getString(R.string.pg_mc_erreur_texte))
            }
        }
    }

    /** « ⋯ » de cet appareil : qui peut le piloter, les séances de son navigateur, son nom. */
    private fun optionsIci(nom: String, moi: JSONObject?) {
        val vue = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        if (Connecteur.compte(a).isNotBlank()) reglagesPartage(vue)
        val actions = mutableListOf(Feuille.Action("🌐", a.getString(R.string.pg_app_seances), Feuille.Genre.SECONDAIRE) { feuilleSeances() })
        if (moi != null) actions += Feuille.Action("✏️", a.getString(R.string.pg_compte_renommer), Feuille.Genre.SECONDAIRE) { compte.renommer(moi) { rafraichir() } }
        Feuille.ouvrir(a, nom, null, vue = vue, actions = actions, annuler = a.getString(R.string.pg_feuille_fermer))
    }

    /** Le droit de piloter ce téléphone depuis les autres appareils du compte, avec ou sans demande à chaque fois. */
    private fun reglagesPartage(dans: LinearLayout) {
        val permis = e.interrupteur(dans, a.getString(R.string.pg_partage_reglage), a.getString(R.string.pg_partage_reglage_detail))
        val sousBoite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        dans.addView(sousBoite)
        val sans = e.interrupteur(sousBoite, a.getString(R.string.pg_partage_sans_demander), a.getString(R.string.pg_partage_sans_demander_detail))
        permis.isChecked = Partage.actif(a); sans.isChecked = Partage.sansDemander(a)
        sousBoite.visibility = if (permis.isChecked) View.VISIBLE else View.GONE
        permis.setOnCheckedChangeListener { _, oui ->
            Partage.regler(a, actif = oui)
            if (oui) { sousBoite.alpha = 0f; sousBoite.visibility = View.VISIBLE; sousBoite.animate().alpha(1f).setDuration(180).start() }
            else sousBoite.animate().alpha(0f).setDuration(140).withEndAction { sousBoite.visibility = View.GONE }.start()
        }
        // le risque se dit au moment de l'activer (comme les protections)
        var retour = false
        sans.setOnCheckedChangeListener { _, oui ->
            if (retour) { retour = false; return@setOnCheckedChangeListener }
            if (!oui) { Partage.regler(a, sansDemander = false); return@setOnCheckedChangeListener }
            Feuille.ouvrir(a, a.getString(R.string.pg_avert_titre), a.getString(R.string.pg_avert_partage_sans),
                actions = listOf(Feuille.Action("⚠", a.getString(R.string.pg_avert_activer), Feuille.Genre.DANGER) { Partage.regler(a, sansDemander = true) }),
                surAbandon = { retour = true; sans.isChecked = false })
        }
    }

    // ---- les séances du navigateur de ce téléphone ----

    /** [id] null : la dernière séance utilisée (créée si besoin), au même endroit qu'en la quittant. */
    private fun ouvrirSeance(id: String?) =
        a.startActivity(Intent(a, NavigateurActivity::class.java).apply { if (id != null) putExtra(NavigateurActivity.EXTRA_SEANCE, id) })

    private fun feuilleSeances() {
        val liste = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var feuille: Feuille.Ouverte
        val seances = NavigateurSeances.toutes(a)
        if (seances.isNotEmpty()) e.menu(liste).let { m ->
            for (s in seances) e.ligneMenu(m, R.drawable.ic_t_globe, s.nom, sous = s.titre.ifBlank { android.net.Uri.parse(s.adresse).host ?: s.adresse },
                fin = Triple(R.drawable.ic_t_points, a.getString(R.string.pg_app_nav_options, s.nom)) { feuille.fermer(); optionsSeance(s) }) { feuille.fermer(); ouvrirSeance(s.id) }
        }
        val defile = Feuille.defilant(a, liste, 0.4)
        feuille = Feuille.ouvrir(a, a.getString(R.string.pg_app_seances),
            a.getString(if (NavigateurActivity.profilsSepares()) R.string.pg_app_nav_detail else R.string.pg_app_nav_detail_commun), vue = defile,
            actions = listOf(Feuille.Action("➕", a.getString(R.string.pg_app_nav_nouvelle)) {
                ouvrirSeance(NavigateurSeances.creer(a, a.getString(R.string.pg_nav_seance)).id)
            }), annuler = a.getString(R.string.pg_feuille_fermer))
    }

    private fun optionsSeance(s: NavigateurSeances.Seance) {
        Feuille.ouvrir(a, s.nom, null, actions = listOf(
            Feuille.Action("✏️", a.getString(R.string.pg_app_nav_renommer), Feuille.Genre.SECONDAIRE) { renommer(s) },
            Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.SECONDAIRE) { confirmerSuppression(s) },
        ))
    }

    private fun renommer(s: NavigateurSeances.Seance) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_app_nav_nom), s.nom)
        Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_renommer), null, vue = champ, actions = listOf(
            Feuille.Action("💾", a.getString(R.string.pg_app_nav_enregistrer)) {
                champ.text.toString().trim().takeIf { it.isNotEmpty() }?.let { NavigateurSeances.renommer(a, s.id, it) }; feuilleSeances()
            }))
        champ.requestFocus()
    }

    private fun confirmerSuppression(s: NavigateurSeances.Seance) {
        Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_supprimer_titre, s.nom), a.getString(R.string.pg_app_nav_supprimer_detail), actions = listOf(
            Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.DANGER) { NavigateurSeances.supprimer(a, s.id); feuilleSeances() }))
    }

    // ---- la vie de l'onglet ----

    /** Relit la liste du compte (en fond), puis redessine ; tant que l'onglet est visible, toutes les 30 s. */
    private val relire = object : Runnable {
        override fun run() {
            if (!visible) return
            vue.removeCallbacks(this)
            if (Connecteur.compte(a).isNotBlank()) compte.enFond({ Connecteur.compteAppareils(a) }) { dessiner() }
            vue.postDelayed(this, 30_000L)
        }
    }

    private fun rafraichir() { dessiner(); relire.run() }

    fun montrer() {
        visible = true
        rafraichir()
    }

    fun cacher() { visible = false; vue.removeCallbacks(relire) }

    /** L'onglet touché de nouveau : en haut de la liste. */
    fun enHaut() = e.racine.smoothScrollTo(0, 0)

    fun detruire() = compte.fermer()
}
