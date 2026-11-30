package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import java.util.concurrent.Executors
import kotlin.math.PI
import kotlin.math.sin

/**
 * Pocketgeist : petits sons fabriqués par l'appli (aucun fichier) : début de séance (deux notes qui montent), fin
 * (deux notes qui descendent), demande d'accord (une note). Ils passent par le volume des médias, pour s'entendre même
 * téléphone en silencieux ; volume des médias à zéro : une vibration à la place. Réglage « Sons du pilotage » (activé par
 * défaut). Chaque essai est écrit au journal.
 */
object Sons {
    private const val FREQ = 44_100
    private val fil = Executors.newSingleThreadExecutor()

    fun actifs(c: Context) = c.getSharedPreferences("pg_pilotage", Context.MODE_PRIVATE).getBoolean("sons", true)
    fun setActifs(c: Context, v: Boolean) = c.getSharedPreferences("pg_pilotage", Context.MODE_PRIVATE).edit().putBoolean("sons", v).apply()

    fun debut(c: Context) = jouer(c, listOf(659.25, 987.77))   // mi, si : ça commence
    fun fin(c: Context) = jouer(c, listOf(987.77, 659.25))     // si, mi : c'est fini
    fun demande(c: Context) = jouer(c, listOf(880.0))          // la : une question t'attend
    fun aToi(c: Context) = jouer(c, listOf(880.0, 1174.66, 880.0, 1174.66)) // la, ré, la, ré : c'est à toi

    private fun jouer(c: Context, notes: List<Double>) {
        if (!actifs(c)) return
        val audio = c.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return
        val volume = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
        Journal.note("son", "sonnerie" to audio.ringerMode, "volume_media" to volume)
        if (volume == 0) { vibrer(c, notes.size); return }
        fil.execute {
            try {
                val dureeNote = (FREQ * 0.14).toInt()
                val pcm = ShortArray(dureeNote * notes.size)
                notes.forEachIndexed { n, f ->
                    for (i in 0 until dureeNote) {
                        val t = i.toDouble() / FREQ
                        // attaque douce et extinction : un « ding » léger, pas un bip
                        val enveloppe = minOf(1.0, i / (FREQ * 0.01)) * kotlin.math.exp(-t * 9.0)
                        val v = (sin(2 * PI * f * t) + 0.3 * sin(4 * PI * f * t)) * enveloppe * 0.6
                        pcm[n * dureeNote + i] = (v * Short.MAX_VALUE).toInt().coerceIn(-32767, 32767).toShort()
                    }
                }
                val piste = AudioTrack.Builder()
                    .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                    .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(FREQ)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                    .setBufferSizeInBytes(pcm.size * 2).setTransferMode(AudioTrack.MODE_STATIC).build()
                piste.write(pcm, 0, pcm.size)
                piste.play()
                Thread.sleep((pcm.size * 1000L / FREQ) + 100)
                piste.release()
            } catch (e: Exception) { Journal.note("son_erreur", "erreur" to e.message) }
        }
    }

    private fun vibrer(c: Context, coups: Int) {
        try {
            val v = c.getSystemService(Context.VIBRATOR_SERVICE) as? android.os.Vibrator ?: return
            val motif = LongArray(coups * 2) { if (it % 2 == 0) 0L + (if (it == 0) 0 else 90) else 70L }
            v.vibrate(android.os.VibrationEffect.createWaveform(motif, -1))
        } catch (e: Exception) { Journal.note("son_erreur", "erreur" to e.message) }
    }
}
