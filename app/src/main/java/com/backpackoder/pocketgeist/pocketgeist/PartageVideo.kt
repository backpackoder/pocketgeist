package com.backpackoder.pocketgeist.pocketgeist

import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.os.Bundle
import android.view.Surface

/**
 * L'écran partagé en vidéo H.264 (27/12/2026) : seuls les changements voyagent, au lieu d'une photo entière à chaque
 * image. Une image reçue commence par un octet : [CLE] (elle se suffit à elle-même) ou [SUITE] (elle dépend des
 * précédentes). Une photo JPEG commence toujours par 0xFF : la page distingue les deux.
 */
internal class EncodeurVideo(largeur: Int, hauteur: Int, private var debit: Int) {
    private val codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
    private var entete = ByteArray(0)   // SPS et PPS : remis devant chaque image clé
    private val infos = MediaCodec.BufferInfo()
    val surface: Surface

    init {
        val f = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, largeur, hauteur).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
            setInteger(MediaFormat.KEY_BIT_RATE, debit)
            setInteger(MediaFormat.KEY_FRAME_RATE, IMAGES_S)
            setFloat(MediaFormat.KEY_MAX_FPS_TO_ENCODER, IMAGES_S.toFloat())
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 10)
            setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 500_000)   // écran immobile : l'image finit de s'affiner
            setInteger(MediaFormat.KEY_PRIORITY, 0)
            setInteger(MediaFormat.KEY_LATENCY, 1)
        }
        try {
            codec.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            surface = codec.createInputSurface()
            codec.start()
        } catch (e: Exception) { codec.release(); throw e }
    }

    /** La prochaine image prête, ou null après [attenteMs]. */
    fun prochaine(attenteMs: Long): ByteArray? {
        val i = codec.dequeueOutputBuffer(infos, attenteMs * 1000)
        if (i < 0) return null
        try {
            if (infos.size <= 0) return null
            val b = codec.getOutputBuffer(i) ?: return null
            b.position(infos.offset); b.limit(infos.offset + infos.size)
            val donnees = ByteArray(infos.size).also { b.get(it) }
            if (infos.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0) { entete = donnees; return null }
            val cle = infos.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0
            return if (cle) byteArrayOf(CLE) + entete + donnees else byteArrayOf(SUITE) + donnees
        } finally { codec.releaseOutputBuffer(i, false) }
    }

    fun demanderCle() = codec.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0) })

    fun regler(nouveau: Int) {
        if (nouveau == debit) return
        debit = nouveau
        codec.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_VIDEO_BITRATE, nouveau) })
    }

    fun fermer() {
        try { codec.stop() } catch (_: Exception) { }
        codec.release(); surface.release()
    }

    companion object {
        const val SUITE: Byte = 1
        const val CLE: Byte = 2
        const val IMAGES_S = 30
    }
}

/** Le débit de la vidéo suit la liaison : il baisse dès que les images s'accumulent, et remonte doucement ensuite. */
internal class Debit(var valeur: Int = 3_000_000) {
    private var depuis = 0L
    fun encombre(maintenant: Long): Int { depuis = maintenant; valeur = (valeur * 6 / 10).coerceAtLeast(MIN); return valeur }
    fun calme(maintenant: Long): Int {
        if (depuis == 0L) depuis = maintenant
        if (maintenant - depuis >= 3_000) { depuis = maintenant; valeur = (valeur * 12 / 10).coerceAtMost(MAX) }
        return valeur
    }
    companion object { const val MIN = 500_000; const val MAX = 6_000_000 }
}
