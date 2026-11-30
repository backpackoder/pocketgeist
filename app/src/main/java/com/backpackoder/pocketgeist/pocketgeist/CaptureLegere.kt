package com.backpackoder.pocketgeist.pocketgeist

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import java.io.ByteArrayOutputStream

/**
 * Pocketgeist : capture d'écran allégée (JPEG, largeur réduite) pour qu'elle passe vite
 * en données mobiles. Sans paramètre, la capture reste en PNG pleine taille comme l'original.
 */
object CaptureLegere {
    fun convertir(pngBase64: String, format: String, qualite: Int, largeur: Int): String {
        val jpeg = format.equals("jpeg", true) || format.equals("jpg", true)
        if (!jpeg && largeur <= 0) return pngBase64
        val octets = Base64.decode(pngBase64, Base64.DEFAULT)
        var image = BitmapFactory.decodeByteArray(octets, 0, octets.size) ?: return pngBase64
        if (largeur in 1 until image.width) {
            val hauteur = (image.height.toLong() * largeur / image.width).toInt().coerceAtLeast(1)
            val reduite = Bitmap.createScaledBitmap(image, largeur, hauteur, true)
            if (reduite !== image) image.recycle()
            image = reduite
        }
        val sortie = ByteArrayOutputStream()
        if (jpeg) {
            image.compress(Bitmap.CompressFormat.JPEG, qualite.coerceIn(10, 100), sortie)
        } else {
            image.compress(Bitmap.CompressFormat.PNG, 100, sortie)
        }
        image.recycle()
        return Base64.encodeToString(sortie.toByteArray(), Base64.NO_WRAP)
    }
}
