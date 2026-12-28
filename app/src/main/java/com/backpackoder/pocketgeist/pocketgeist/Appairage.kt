package com.backpackoder.pocketgeist.pocketgeist

import android.os.SystemClock
import java.net.InetAddress
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * Pocketgeist : appairage par code. L'utilisateur touche « Appairer un appareil » : un code à
 * 6 chiffres est valable 2 minutes. Pendant ce temps, n'importe quel appareil peut appeler
 * POST /pair avec ce code (et rien d'autre) ; s'il donne le bon code, son adresse est ajoutée
 * aux appareils autorisés et il reçoit le jeton. 5 essais au plus, puis le code est annulé.
 */
object Appairage {
    const val DUREE_MS = 120_000L
    private const val ESSAIS_MAX = 5

    @Volatile private var code: String? = null
    @Volatile private var finA: Long = 0
    @Volatile private var essais = 0
    @Volatile var dernierAppareil: String? = null
        private set

    @Synchronized
    fun demarrer(): String {
        val c = String.format(java.util.Locale.ROOT, "%06d", SecureRandom().nextInt(1_000_000))
        code = c; finA = SystemClock.elapsedRealtime() + DUREE_MS; essais = 0; dernierAppareil = null
        return c
    }

    @Synchronized
    fun arreter() { code = null }

    fun actif(): Boolean = code != null && SystemClock.elapsedRealtime() < finA

    fun msRestantes(): Long = if (actif()) finA - SystemClock.elapsedRealtime() else 0

    /** Renvoie vrai si le code est bon : l'adresse est alors ajoutée aux appareils autorisés. */
    @Synchronized
    fun tenter(recu: String?, adresse: InetAddress?): Boolean {
        val attendu = code ?: return false
        if (!actif() || adresse == null) { arreter(); return false }
        essais++
        val ok = recu != null && MessageDigest.isEqual(recu.trim().toByteArray(), attendu.toByteArray())
        if (ok) {
            val ip = adresse.hostAddress ?: return false
            AccesClient.ajouter(ip)
            dernierAppareil = ip
            arreter()
        } else if (essais >= ESSAIS_MAX) {
            arreter()
        }
        return ok
    }
}
