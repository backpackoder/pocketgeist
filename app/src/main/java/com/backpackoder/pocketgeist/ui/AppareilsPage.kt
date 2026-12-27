package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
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
 * L'onglet « Appareils » (rangé le 27/12/2026) : une seule liste de tout ce que la personne peut utiliser d'ici, une carte
 * par appareil, et des boutons qui disent ce qu'ils font.
 *  - Ce téléphone : son navigateur (il s'ouvre tout de suite ; les autres séances sous « ⋯ ») et le droit de le piloter.
 *  - Chaque cloud : son navigateur et son téléphone virtuel, chacun avec « Ouvrir ».
 *  - Chaque autre téléphone ou PC du compte : « Piloter l'écran ».
 * Le compte lui-même (adresse, noms, retirer, se déconnecter) est dans les Réglages, et nulle part ailleurs.
 */
class AppareilsPage(private val a: Activity) {
    val vue = FrameLayout(a)
    private val e = Ecran(a)
    private val nuage = MonCloudPage(a)
    private val compte = CompteFeuilles(a)
    private var dansLeNuage = false
    private var visible = false
    private var dessine = "" // ce qui est à l'écran : redessiné seulement quand quelque chose a changé
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)

    init {
        vue.setBackgroundColor(couleur(R.color.pg_fond))
        e.entete(a.getString(R.string.pg_onglet_appareils), a.getString(R.string.pg_app_sous_titre))
        val plein = { FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT) }
        vue.addView(e.racine, plein())
        vue.addView(nuage.vue.apply { visibility = View.GONE }, plein())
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

        ceTelephone(moi?.optString("nom").orEmpty().ifBlank { Connecteur.nomDeCetAppareil(a) }, avecCompte = email.isNotBlank())

        val nuages = autres.filter { it.optString("genre") == "cloud" }
        val memeNom = { x: JSONObject, nom: String -> x.optString("nom").equals(nom, ignoreCase = true) }
        // le cloud relié par code et celui du compte sont souvent le même : une seule carte ; le navigateur de l'IA y va aussi
        val directSeul = direct && nuages.none { memeNom(it, MonCloud.nom(a)) }
        for (x in nuages) carteCloud(x.optString("nom"), x, direct && memeNom(x, MonCloud.nom(a)), nomIA.isNotBlank() && memeNom(x, nomIA))
        if (directSeul) carteCloud(MonCloud.nom(a), null, true, nomIA.isNotBlank() && nomIA.equals(MonCloud.nom(a), ignoreCase = true))
        val iaRangee = nuages.any { memeNom(it, nomIA) } || (directSeul && nomIA.equals(MonCloud.nom(a), ignoreCase = true))
        if (nomIA.isNotBlank() && !iaRangee) carteCloud(nomIA, null, false, true)

        for (x in autres) if (x.optString("genre") != "cloud") carteAppareil(x)

        if (email.isBlank()) {
            val c = e.carte(a.getString(R.string.pg_app_connecter_titre), a.getString(R.string.pg_app_connecter_detail))
            e.bouton(c, "✉️  " + a.getString(R.string.pg_compte_connexion), plein = true) { compte.connexion { rafraichir() } }
        }
        // « Relier mon cloud » : seulement quand aucun n'est là, et une fois la liste du compte connue
        if (nuages.isEmpty() && !direct && nomIA.isBlank() && !Distant.relie(a) && (email.isBlank() || connus != null)) {
            val c = e.carte(a.getString(R.string.pg_app_cloud_titre), a.getString(R.string.pg_app_cloud_detail))
            e.bouton(c, "🔗  " + a.getString(R.string.pg_mc_relier)) { RelierCloud.ouvrir(a) { rafraichir() } }
        }
    }

    private fun ceTelephone(nom: String, avecCompte: Boolean) {
        val c = e.carte()
        e.titreAppareil(c, "📱", nom, a.getString(R.string.pg_app_ce_telephone), Ecran.ETAT_ETEINT)
        e.ligneAction(c, "🌐", a.getString(R.string.pg_app_navigateur), a.getString(R.string.pg_app_navigateur_detail), a.getString(R.string.pg_compte_ouvrir),
            options = a.getString(R.string.pg_app_seances) to { feuilleSeances() }) { ouvrirSeance(null) }
        if (avecCompte) reglagesPartage(c)
    }

    /** Un cloud : par le tunnel du compte quand il est en ligne (de n'importe où), sinon par sa liaison directe. */
    private fun carteCloud(nom: String, duCompte: JSONObject?, direct: Boolean, navigateurIA: Boolean) {
        val enLigne = duCompte?.optBoolean("en_ligne") == true
        val c = e.carte()
        e.titreAppareil(c, "☁️", nom.ifBlank { a.getString(R.string.pg_app_cloud_titre) },
            if (duCompte != null) a.getString(if (enLigne) R.string.pg_compte_en_ligne else R.string.pg_compte_hors_ligne) else null,
            if (enLigne) Ecran.ETAT_OK else Ecran.ETAT_ETEINT)
        if (duCompte != null || direct) for ((icone, texte, quoi) in listOf(
                Triple("🌐", R.string.pg_app_navigateur, "navigateur"), Triple("📱", R.string.pg_app_telephone_virtuel, "telephone")))
            e.ligneAction(c, icone, a.getString(texte), null, a.getString(R.string.pg_compte_ouvrir)) {
                if (direct && !enLigne) versLeNuage(true, quoi) else ouvrirAppareil(duCompte!!, quoi)
            }
        if (navigateurIA) e.ligneAction(c, "🤖", a.getString(R.string.pg_navigateur_titre),
            a.getString(if (Distant.occupe) R.string.pg_navigateur_occupe else R.string.pg_app_nav_ia_detail), a.getString(R.string.pg_compte_ouvrir)) {
            a.startActivity(Intent(a, VoirActivity::class.java).putExtra(VoirActivity.ADRESSE, Distant.voir(a)).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        }
    }

    /** Un autre téléphone ou PC du compte : piloter son écran, ou ce qu'il manque pour pouvoir le faire. */
    private fun carteAppareil(x: JSONObject) {
        val pc = x.optString("genre") == "pc"; val enLigne = x.optBoolean("en_ligne")
        val c = e.carte()
        e.titreAppareil(c, if (pc) "💻" else "📱", x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) },
            a.getString(if (enLigne) R.string.pg_compte_en_ligne else R.string.pg_compte_hors_ligne), if (enLigne) Ecran.ETAT_OK else Ecran.ETAT_ETEINT)
        if (x.optBoolean("partage")) e.bouton(c, "🖱️  " + a.getString(R.string.pg_app_piloter), plein = true) { ouvrirAppareil(x, null) }
        else if (enLigne) e.explication(c, a.getString(if (pc) R.string.pg_app_pas_partage_pc else R.string.pg_app_pas_partage_tel))
    }

    private var ouvertureEnCours = false

    /** La page d'un appareil du compte, par le tunnel du connecteur ; [quoi] : l'écran d'un cloud à montrer d'abord. */
    private fun ouvrirAppareil(x: JSONObject, quoi: String?) {
        if (ouvertureEnCours) return
        ouvertureEnCours = true
        compte.enFond({ Connecteur.compteOuvrir(a, x.optString("id")) }) { r ->
            ouvertureEnCours = false
            if (r.has("url")) a.startActivity(Intent(a, CloudCompteActivity::class.java).putExtra(CloudCompteActivity.EXTRA_ADRESSE,
                r.optString("url") + if (quoi != null) "&vue=$quoi&theme=" + Apparence.choix(a) else ""))
            else { Feuille.expliquer(a, null, if (r.optString("erreur") == "hors_ligne") a.getString(R.string.pg_compte_appareil_hors_ligne) else compte.erreur(r)); rafraichir() }
        }
    }

    /** Le droit de piloter ce téléphone depuis les autres appareils du compte, avec ou sans demande à chaque fois. */
    private fun reglagesPartage(dans: LinearLayout) {
        val permis = e.interrupteur(dans, "🖱️  " + a.getString(R.string.pg_partage_reglage), a.getString(R.string.pg_partage_reglage_detail))
        val sousBoite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        dans.addView(sousBoite)
        val sans = e.interrupteur(sousBoite, "🔓  " + a.getString(R.string.pg_partage_sans_demander), a.getString(R.string.pg_partage_sans_demander_detail))
        permis.isChecked = Partage.actif(a); sans.isChecked = Partage.sansDemander(a)
        sousBoite.visibility = if (permis.isChecked) View.VISIBLE else View.GONE
        permis.setOnCheckedChangeListener { _, oui ->
            Partage.regler(a, actif = oui)
            if (oui) { sousBoite.alpha = 0f; sousBoite.visibility = View.VISIBLE; sousBoite.animate().alpha(1f).setDuration(180).start() }
            else sousBoite.animate().alpha(0f).setDuration(140).withEndAction { sousBoite.visibility = View.GONE }.start()
        }
        sans.setOnCheckedChangeListener { _, oui -> Partage.regler(a, sansDemander = oui) }
    }

    // ---- les séances du navigateur de ce téléphone ----

    /** [id] null : la dernière séance utilisée (créée si besoin), au même endroit qu'en la quittant. */
    private fun ouvrirSeance(id: String?) =
        a.startActivity(Intent(a, NavigateurActivity::class.java).apply { if (id != null) putExtra(NavigateurActivity.EXTRA_SEANCE, id) })

    private fun feuilleSeances() {
        val liste = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var feuille: Feuille.Ouverte
        for (s in NavigateurSeances.toutes(a))
            e.ligneAction(liste, "🌐", s.nom, s.titre.ifBlank { android.net.Uri.parse(s.adresse).host ?: s.adresse }, a.getString(R.string.pg_app_nav_ouvrir),
                options = a.getString(R.string.pg_app_nav_options, s.nom) to { feuille.fermer(); optionsSeance(s) }) { feuille.fermer(); ouvrirSeance(s.id) }
        val haut = (a.resources.displayMetrics.heightPixels * 0.4).toInt()
        val defile = object : ScrollView(a) {
            override fun onMeasure(w: Int, h: Int) = super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(haut, View.MeasureSpec.AT_MOST))
        }.apply { addView(liste) }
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

    // ---- la page d'un cloud relié directement, dans l'onglet ----

    private fun versLeNuage(oui: Boolean, quoi: String? = null) {
        dansLeNuage = oui
        val entre = if (oui) nuage.vue else e.racine
        val sort = if (oui) e.racine else nuage.vue
        if (oui) { nuage.demander(quoi); nuage.montrer() } else nuage.cacher()
        entre.animate().cancel(); sort.animate().cancel()
        entre.alpha = 0f; entre.visibility = View.VISIBLE
        entre.animate().alpha(1f).setDuration(180).start()
        sort.animate().alpha(0f).setDuration(140).withEndAction { sort.visibility = View.GONE; sort.alpha = 1f }.start()
    }

    // ---- la vie de l'onglet ----

    /** Relit la liste du compte (en fond), puis redessine ; tant que l'onglet est visible, toutes les 30 s. */
    private val relire = object : Runnable {
        override fun run() {
            if (!visible || dansLeNuage) return
            vue.removeCallbacks(this)
            if (Connecteur.compte(a).isNotBlank()) compte.enFond({ Connecteur.compteAppareils(a) }) { dessiner() }
            vue.postDelayed(this, 30_000L)
        }
    }

    private fun rafraichir() { dessiner(); relire.run() }

    fun montrer() {
        visible = true
        if (dansLeNuage) { nuage.montrer(); return }
        rafraichir()
    }

    fun cacher() { visible = false; vue.removeCallbacks(relire); nuage.cacher() }

    /** Retour d'Android : dans la page du cloud d'abord, puis du cloud à la liste. */
    fun retour(): Boolean {
        if (!dansLeNuage) return false
        if (!nuage.retour()) { versLeNuage(false); montrer() }
        return true
    }

    /** L'onglet touché de nouveau : retour à la liste, en haut. */
    fun enHaut() { if (dansLeNuage) { versLeNuage(false); montrer() } else e.racine.smoothScrollTo(0, 0) }

    fun detruire() { compte.fermer(); nuage.detruire() }
}
