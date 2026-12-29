package com.backpackoder.pocketgeist.pocketgeist

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.R

/**
 * La notification « Demandes de l'IA » (01/12/2026) : en plus de la bulle, ce que l'IA attend de la personne (accord,
 * droit, « À toi », question, écran, pause), avec les mêmes boutons que la bulle quand c'est simple. Une seule à la fois
 * (même numéro), mise à jour sur place, effacée dès que la demande n'attend plus.
 *
 * Protections : les boutons passent par DemandeIAReceiver (non exporté, intention explicite et immuable) ; chaque bouton
 * porte le jeton de SA demande (un bouton d'une ancienne demande ne répond jamais à la suivante) ; Pilotage refuse la
 * réponse si le téléphone est verrouillé ou si l'IA vient de faire un geste, et l'IA ne peut pas agir dans le volet tant
 * qu'une demande y est affichée (ActionDispatcher). Écran verrouillé : seulement « L'IA attend ta réponse », boutons
 * après déverrouillage.
 */
object NotifDemandes {
    const val CANAL = "pg_demandes"
    private const val NOTIF = 4245
    const val ACTION = "com.backpackoder.pocketgeist.DEMANDE_IA"
    const val EXTRA_BOUTON = "bouton"
    const val EXTRA_JETON = "jeton"
    /** Toucher la notification d'une demande qui se règle dans la bulle : la bulle s'ouvre. */
    const val MONTRER_BULLE = "MONTRER_BULLE"
    /** ⏸ de la notification « en cours » (mode « Notifications seulement ») */
    const val PAUSE = "PAUSE"

    @Volatile private var signature: String? = null
    @Volatile private var cleAffichee: String? = null
    /** Une demande est affichée dans les notifications en ce moment. */
    val affichee get() = signature != null

    fun creerCanal(c: Context) {
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        if (nm.getNotificationChannel(CANAL) != null) return
        nm.createNotificationChannel(NotificationChannel(CANAL, c.getString(R.string.pg_dem_canal), NotificationManager.IMPORTANCE_HIGH)
            .apply { description = c.getString(R.string.pg_dem_canal_detail) })
    }

    /** Les notifications de demande peuvent-elles s'afficher (autorisées, canal pas coupé) ? Sinon la bulle reste. */
    fun possibles(c: Context): Boolean = try {
        val nm = c.getSystemService(NotificationManager::class.java)
        creerCanal(c)
        nm != null && nm.areNotificationsEnabled() && (nm.getNotificationChannel(CANAL)?.importance ?: NotificationManager.IMPORTANCE_HIGH) != NotificationManager.IMPORTANCE_NONE
    } catch (_: Exception) { true }

    private fun diffusion(c: Context, bouton: String, jeton: String, code: Int): PendingIntent =
        PendingIntent.getBroadcast(c, code, Intent(c, DemandeIAReceiver::class.java).setAction(ACTION)
            .putExtra(EXTRA_BOUTON, bouton).putExtra(EXTRA_JETON, jeton),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun pageQuestion(c: Context, code: Int): PendingIntent =
        PendingIntent.getActivity(c, code, Intent(c, com.backpackoder.pocketgeist.ui.QuestionActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun pageVue(c: Context, code: Int): PendingIntent =
        PendingIntent.getActivity(c, code, Intent(c, com.backpackoder.pocketgeist.ui.VoirActivity::class.java)
            .putExtra(com.backpackoder.pocketgeist.ui.VoirActivity.ADRESSE, Distant.voir(c))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun libelle(c: Context, b: DemandesIA.Bouton): String = when (b) {
        DemandesIA.Bouton.AUTORISER -> "✓ " + c.getString(R.string.pg_bulle_autoriser)
        DemandesIA.Bouton.REFUSER -> "✕ " + c.getString(R.string.pg_bulle_refuser)
        DemandesIA.Bouton.ICI -> "📱 " + c.getString(R.string.pg_choix_ici)
        DemandesIA.Bouton.DANS_LE_CLOUD -> "☁ " + c.getString(R.string.pg_choix_appli)
        DemandesIA.Bouton.SEANCE -> "✓ " + c.getString(R.string.pg_dem_seance)
        DemandesIA.Bouton.TOUJOURS -> "✓✓ " + c.getString(R.string.pg_dem_toujours)
        DemandesIA.Bouton.FINI -> "✓ " + c.getString(R.string.pg_bulle_fini)
        DemandesIA.Bouton.ALLER_ECRAN -> "☁ " + c.getString(R.string.pg_bulle_aller_ecran)
        DemandesIA.Bouton.REPONDRE -> "💬 " + c.getString(R.string.pg_bulle_repondre)
        DemandesIA.Bouton.REPRENDRE -> "▶ " + c.getString(R.string.pg_bulle_reprendre)
    }

    /** Affiche (ou met à jour) la demande ; rien si rien n'a changé. [jeton] : propre à cette demande. */
    fun afficher(c: Context, d: DemandesIA.Demande, jeton: String, titre: String, texte: String, titrePublic: String) {
        val sig = listOf(d.cle, jeton, titre, texte, d.boutons.joinToString(",")).joinToString("\u0001")
        if (sig == signature) return
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        creerCanal(c)
        val nouvelle = cleAffichee != d.cle + "#" + jeton // une nouvelle demande sonne ; un texte qui change (compte à rebours) non
        val contenu = when (d.ouvrir) {
            DemandesIA.Ouvrir.QUESTION -> pageQuestion(c, 7090)
            DemandesIA.Ouvrir.VUE -> pageVue(c, 7091)
            DemandesIA.Ouvrir.BULLE -> diffusion(c, MONTRER_BULLE, jeton, 7092)
        }
        val public = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(titrePublic)
            .setContentText(c.getString(R.string.pg_dem_public_texte))
            .build()
        val n = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(titre)
            .setContentText(texte)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texte))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setGroup(CANAL) // son propre groupe : jamais rangée sous les autres notifications de Pocketgeist
            .setOngoing(true) // disparaît quand la demande est réglée, pas d'un glissé (sinon plus moyen de répondre sans bulle)
            .setOnlyAlertOnce(!nouvelle)
            .setSilent(!d.alerte)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setPublicVersion(public)
            .setContentIntent(contenu)
            // depuis Android 14, elle se glisse quand même : la bulle prend le relais, pour pouvoir toujours répondre
            .setDeleteIntent(diffusion(c, MONTRER_BULLE, jeton, 7094))
            .apply {
                d.boutons.forEach { b ->
                    val pi = when (b) {
                        DemandesIA.Bouton.REPONDRE -> pageQuestion(c, 7000 + b.ordinal)
                        DemandesIA.Bouton.ALLER_ECRAN -> pageVue(c, 7000 + b.ordinal)
                        else -> diffusion(c, b.name, jeton, 7000 + b.ordinal)
                    }
                    // verrouillé : Android demande de déverrouiller avant d'envoyer la réponse (et Pilotage revérifie)
                    addAction(NotificationCompat.Action.Builder(0, libelle(c, b), pi).setAuthenticationRequired(true).build())
                }
            }
            .build()
        try { nm.notify(NOTIF, n); signature = sig; cleAffichee = d.cle + "#" + jeton } catch (e: SecurityException) { Journal.ignoree("NotifDemandes.afficher", e) }
    }

    // ---- une IA qui n'est pas celle de la bulle attend la personne (29/12/2026) ----
    const val COTE = "COTE_"
    private const val NOTIF_COTE = 4247
    private var coteAffichee = ""
    fun jeton(t: Travaux.Travail) = Integer.toHexString((t.cle + t.etat + t.texte).hashCode())

    fun aCote(c: Context, t: Travaux.Travail?) {
        val j = t?.let { jeton(it) }.orEmpty(); if (j == coteAffichee) return
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        coteAffichee = j
        if (t == null) { try { nm.cancel(NOTIF_COTE) } catch (_: Exception) { }; return }
        creerCanal(c)
        val titre = t.nomLieu + " · " + c.getString(when (t.etat) { Travaux.Etat.DEMANDE -> R.string.pg_travail_demande; Travaux.Etat.QUESTION -> R.string.pg_travail_question; else -> R.string.pg_travail_a_toi })
        val b = NotificationCompat.Builder(c, CANAL).setSmallIcon(R.drawable.ic_pocketgeist_monochrome).setContentTitle(titre).setContentText(t.texte)
            .setStyle(NotificationCompat.BigTextStyle().bigText(t.texte)).setPriority(NotificationCompat.PRIORITY_HIGH).setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setGroup(CANAL + "_cote").setSilent(true) // la bulle a déjà son petit son
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).setPublicVersion(NotificationCompat.Builder(c, CANAL).setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
                .setContentTitle(t.nomLieu).setContentText(c.getString(R.string.pg_dem_public_texte)).build())
        Travaux.gestes(t).filter { it != Travaux.Geste.PAUSE && it != Travaux.Geste.VOIR }.sortedBy { if (it == Travaux.Geste.ACCEPTER) 0 else 1 }.forEach { g ->
            val nom = c.getString(when (g) { Travaux.Geste.ACCEPTER -> R.string.pg_bulle_autoriser; Travaux.Geste.REFUSER -> R.string.pg_bulle_refuser; Travaux.Geste.REPONDRE -> R.string.pg_bulle_repondre
                Travaux.Geste.REPRENDRE -> R.string.pg_bulle_fini; else -> R.string.pg_travail_arreter })
            b.addAction(NotificationCompat.Action.Builder(0, nom, diffusion(c, COTE + g.name, j, 7200 + g.ordinal)).setAuthenticationRequired(true).build())
        }
        try { nm.notify(NOTIF_COTE, b.build()) } catch (e: SecurityException) { Journal.ignoree("NotifDemandes.aCote", e) }
    }

    private const val NOTIF_ATTENTE = 4246
    @Volatile private var attenteAffichee = -1

    /** Les autres IA qui attendent leur tour (09/12/2026) : une petite notification à part, silencieuse, avec leur
     *  nombre, au lieu de remplacer le texte de la bulle ; elle part dès que plus personne n'attend. */
    fun autresEnAttente(c: Context, n: Int) {
        if (n == attenteAffichee) return
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        attenteAffichee = n
        if (n <= 0) { try { nm.cancel(NOTIF_ATTENTE) } catch (_: Exception) { }; return }
        creerCanal(c)
        val texte = c.resources.getQuantityString(R.plurals.pg_autres_ia_attente, n, n)
        val note = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(texte)
            .setContentText(c.getString(R.string.pg_autres_ia_attente_detail))
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setSilent(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(diffusion(c, MONTRER_BULLE, "", 7093))
            .build()
        try { nm.notify(NOTIF_ATTENTE, note) } catch (e: SecurityException) { Journal.ignoree("NotifDemandes.autresEnAttente", e) }
    }

    fun effacer(c: Context) {
        if (signature == null && cleAffichee == null) return
        signature = null; cleAffichee = null
        try { c.getSystemService(NotificationManager::class.java)?.cancel(NOTIF) } catch (_: Exception) { }
    }

    /** ⏸ de la notification « en cours » (séance ou assistant), en mode « Notifications seulement ». */
    fun actionPause(c: Context): NotificationCompat.Action =
        NotificationCompat.Action.Builder(0, "❚❚ " + c.getString(R.string.pg_bulle_pause), diffusion(c, PAUSE, "", 7080))
            .setAuthenticationRequired(true).build()
}

/** Les boutons des notifications de demande : seulement un toucher de la personne (Pilotage vérifie). */
class DemandeIAReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != NotifDemandes.ACTION) return
        Pilotage.repondreParNotification(context, intent.getStringExtra(NotifDemandes.EXTRA_BOUTON).orEmpty(),
            intent.getStringExtra(NotifDemandes.EXTRA_JETON).orEmpty())
    }
}
