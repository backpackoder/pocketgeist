package com.backpackoder.pocketgeist.pocketgeist

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import java.util.concurrent.atomic.AtomicBoolean

/**
 * « Pocketgeist ne répond plus » (30/12/2026) : pendant une séance, et une minute après, le fil principal est surveillé.
 * Figé plus de 2,5 s, l'endroit du code où il est resté va au journal (jamais ce qui est à l'écran). S'il attend le moteur d'une page
 * web que le téléphone a figé, ce moteur est arrêté avant qu'Android ne propose de fermer Pocketgeist (5 s).
 */
object VeilleurFil {
    private const val FIGE_MS = 2_500L
    private const val SECOURS_MS = 3_500L
    private const val APRES_MS = 60_000L
    private val principal = Handler(Looper.getMainLooper())
    @Volatile private var besoin = 0L
    private var fil: Thread? = null

    @Synchronized fun veiller() {
        besoin = SystemClock.uptimeMillis()
        if (fil?.isAlive != true) fil = Thread(::tourner, "pg-veilleur").apply { isDaemon = true; start() }
    }

    private fun tourner() {
        while (SystemClock.uptimeMillis() - besoin < APRES_MS || com.backpackoder.pocketgeist.ui.NavigateurActivity.affichee != null) {
            val vu = AtomicBoolean(false); val debut = SystemClock.uptimeMillis()
            principal.post { vu.set(true) }
            Thread.sleep(1_000)
            while (!vu.get() && SystemClock.uptimeMillis() - debut < FIGE_MS) Thread.sleep(100)
            if (vu.get()) continue
            Journal.note("fil_fige", "pile" to JSONArray(resume(Looper.getMainLooper().thread.stackTrace)))
            var secouru = false
            while (!vu.get()) {
                Thread.sleep(100)
                if (!secouru && !vu.get() && SystemClock.uptimeMillis() - debut > SECOURS_MS && attendUnePage(Looper.getMainLooper().thread.stackTrace)) {
                    secouru = true; Journal.note("moteur_coupe", "nombre" to PageNavigateur.couperMoteurs())
                }
            }
            Journal.note("fil_libre", "ms" to SystemClock.uptimeMillis() - debut)
        }
    }

    /** Le fil est arrêté dans le code des pages web : ses noms sont raccourcis (« J.N »), l'appel natif est tout en haut. */
    internal fun attendUnePage(pile: Array<StackTraceElement>) =
        pile.firstOrNull()?.isNativeMethod == true && pile.take(6).any { it.className == "J.N" || it.className.startsWith("org.chromium.") || it.className.startsWith("com.android.webview.") }

    internal fun resume(pile: Array<StackTraceElement>): List<String> =
        pile.take(30).map { it.className.substringAfterLast('.') + "." + it.methodName + ":" + it.lineNumber }
}
