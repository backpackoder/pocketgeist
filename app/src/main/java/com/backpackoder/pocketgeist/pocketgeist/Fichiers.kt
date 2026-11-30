package com.backpackoder.pocketgeist.pocketgeist

import android.content.ContentUris
import android.content.Context
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import org.json.JSONArray
import org.json.JSONObject

/**
 * Les fichiers du téléphone, sans écran (décidé le 15/11/2026) : l'équivalent de l'outil Commande du PC.
 * Lister (par type ou par dossier, corbeille comprise) et copier un fichier vers le serveur de la personne, par
 * morceaux. Chacun a son réglage, désactivé par défaut pour tout le monde (Réglages → Protections) ; rien ne bouge à l'écran.
 * Plus tard : mettre à la corbeille, toujours avec ▶.
 */
object Fichiers {
    private const val PREFS = "pg_pilotage"
    const val LISTER = "fichiers_lister"
    const val COPIER = "fichiers_copier"
    private const val MORCEAU_MAX = 8 * 1024 * 1024
    private const val LIGNES_MAX = 20_000

    fun permis(c: Context, cle: String) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(cle, false) || Pilotage.permisSeance(cle)
    fun regler(c: Context, cle: String, v: Boolean) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(cle, v).apply()

    /** Sans « Accès à tous les fichiers », Android ne montre à Pocketgeist que ses propres fichiers. */
    fun acces(): String? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && !Environment.isExternalStorageManager())
            "FICHIERS_ACCES: Pocketgeist n'a pas l'accès à tous les fichiers du téléphone. Demande à la personne de l'activer " +
                "(Paramètres → Applis → Accès spéciaux → Accès à tous les fichiers → Pocketgeist), ou ouvre-lui la page " +
                "(raccourci intention, action android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, data package:<paquet>)."
        else null

    private val EXT_DOCS = listOf("pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp", "epub", "pages", "numbers", "key")
    private val ARCHIVES = listOf("application/zip", "application/x-zip-compressed", "application/x-rar-compressed",
        "application/vnd.rar", "application/x-7z-compressed", "application/x-tar", "application/gzip", "application/x-gzip")
    private val EXT_ARCHIVES = listOf("zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz")

    /** type : photos, videos, audio, documents, archives, telechargements, tout ; dossier : début du chemin (« DCIM/Camera »). */
    fun lister(c: Context, type: String, dossier: String, corbeille: Boolean, debut: Int): JSONObject {
        val cond = ArrayList<String>(); val args = ArrayList<String>()
        when (type.lowercase()) {
            "photos", "images" -> { cond += "${MediaStore.Files.FileColumns.MEDIA_TYPE}=?"; args += MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE.toString() }
            "videos", "vidéos" -> { cond += "${MediaStore.Files.FileColumns.MEDIA_TYPE}=?"; args += MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO.toString() }
            "audio", "musique" -> { cond += "${MediaStore.Files.FileColumns.MEDIA_TYPE}=?"; args += MediaStore.Files.FileColumns.MEDIA_TYPE_AUDIO.toString() }
            "documents" -> {
                cond += "(" + EXT_DOCS.joinToString(" OR ") { "${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ?" } + ")"; args += EXT_DOCS.map { "%.$it" }
                cond += "${MediaStore.MediaColumns.RELATIVE_PATH} NOT LIKE ?"; args += "%/.%" // pas les dossiers cachés (.stfolder, .stversions…)
            }
            "archives" -> {
                cond += "(" + (ARCHIVES.map { "${MediaStore.MediaColumns.MIME_TYPE}=?" } + EXT_ARCHIVES.map { "${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ?" }).joinToString(" OR ") + ")"
                args += ARCHIVES; args += EXT_ARCHIVES.map { "%.$it" }
            }
            "telechargements", "téléchargements", "downloads" -> { cond += "${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?"; args += "${Environment.DIRECTORY_DOWNLOADS}/%" }
            "tout", "", "all" -> {}
            else -> return JSONObject().put("erreur", "Type inconnu : $type (photos, videos, audio, documents, archives, telechargements, tout).")
        }
        if (dossier.isNotBlank()) { cond += "${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?"; args += dossier.trim().trim('/') + "/%" }
        val colonnes = mutableListOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.RELATIVE_PATH,
            MediaStore.MediaColumns.SIZE, MediaStore.MediaColumns.DATE_MODIFIED, MediaStore.MediaColumns.MIME_TYPE)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) colonnes += MediaStore.MediaColumns.IS_TRASHED
        val requete = Bundle().apply {
            if (cond.isNotEmpty()) {
                putString(android.content.ContentResolver.QUERY_ARG_SQL_SELECTION, cond.joinToString(" AND "))
                putStringArray(android.content.ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, args.toTypedArray())
            }
            putString(android.content.ContentResolver.QUERY_ARG_SQL_SORT_ORDER, "${MediaStore.MediaColumns.RELATIVE_PATH}, ${MediaStore.MediaColumns.DISPLAY_NAME}")
            if (corbeille && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE)
        }
        val liste = JSONArray(); var total = 0; var octets = 0L; var aLaCorbeille = 0
        c.contentResolver.query(MediaStore.Files.getContentUri("external"), colonnes.toTypedArray(), requete, null)?.use { cur ->
            val iT = cur.getColumnIndex(MediaStore.MediaColumns.IS_TRASHED)
            while (cur.moveToNext()) {
                val taille = cur.getLong(3); val jete = iT >= 0 && cur.getInt(iT) == 1
                total++; octets += taille; if (jete) aLaCorbeille++
                if (total > debut && liste.length() < LIGNES_MAX) liste.put(JSONObject()
                    .put("id", cur.getLong(0)).put("nom", cur.getString(1) ?: "").put("dossier", (cur.getString(2) ?: "").trimEnd('/'))
                    .put("taille", taille).put("date", cur.getLong(4)).put("type", cur.getString(5) ?: "").put("corbeille", jete))
            }
        }
        Journal.note("fichiers_lister", "genre" to type, "dossier" to dossier, "total" to total)
        return JSONObject().put("total", total).put("octets", octets).put("corbeille", aLaCorbeille).put("debut", debut)
            .put("suite", total > debut + liste.length()).put("fichiers", liste)
    }

    /** Un morceau d'un fichier (par son id de la liste) : le serveur de la personne recolle les morceaux et vérifie l'empreinte. */
    fun morceau(c: Context, id: Long, debut: Long, longueur: Int): Pair<ByteArray, Long>? {
        val uri = ContentUris.withAppendedId(MediaStore.Files.getContentUri("external"), id)
        val taille = c.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.SIZE), Bundle().apply {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE)
        }, null)?.use { if (it.moveToFirst()) it.getLong(0) else null } ?: return null
        val n = longueur.coerceIn(1, MORCEAU_MAX)
        c.contentResolver.openInputStream(uri)?.use { flux ->
            var saute = 0L
            while (saute < debut) { val s = flux.skip(debut - saute); if (s <= 0) break; saute += s }
            val tampon = ByteArray(n); var lu = 0
            while (lu < n) { val r = flux.read(tampon, lu, n - lu); if (r < 0) break; lu += r }
            if (debut == 0L) Journal.note("fichiers_copier", "id" to id, "taille" to taille)
            return Pair(tampon.copyOf(lu), taille)
        }
        return null
    }
}
