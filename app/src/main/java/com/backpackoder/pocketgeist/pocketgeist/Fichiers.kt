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
 * morceaux ; supprimer des fichiers (définitif, 12/12/2026 : c'est l'appelant qui a vérifié sa copie ailleurs). Chacun a son
 * réglage, désactivé par défaut pour tout le monde (Réglages → Protections) ; rien ne bouge à l'écran. L'espace de stockage
 * (libre, total, et par appli avec l'accès aux statistiques d'utilisation) se lit avec l'accord de la séance seulement.
 */
object Fichiers {
    private const val PREFS = "pg_pilotage"
    const val LISTER = "fichiers_lister"
    const val COPIER = "fichiers_copier"
    const val SUPPRIMER = "fichiers_supprimer"
    /** Lire l'espace libre et total sans séance (ni accord, ni bulle, ni halo), pour une vérification automatique : réglage
     *  seulement (jamais accordé par la bulle), désactivé par défaut (14/12/2026). La taille par appli reste dans une séance. */
    const val ESPACE_SANS_SEANCE = "fichiers_espace_sans_seance"
    fun espaceSansSeance(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(ESPACE_SANS_SEANCE, false)
    private const val SUPPRESSIONS_MAX = 500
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

    /** Le stockage partagé ne distingue pas les majuscules : « android/media » est le même dossier que « Android/media ». */
    internal fun dossierDesApplis(racine: String, chemin: String) = chemin.startsWith("$racine/Android/", ignoreCase = true)
    internal fun dansDossier(relatif: String?, dossier: String) = relatif.orEmpty().startsWith(dossier.trim().trim('/') + "/", ignoreCase = true)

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
                if (dossier.isNotBlank() && !dansDossier(cur.getString(2), dossier)) continue // « _ » et « % » sont des jokers pour LIKE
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

    /** L'espace de stockage interne : libre et total ; par appli (les plus grosses d'abord) si Pocketgeist a l'accès aux
     *  statistiques d'utilisation, sinon « applis_acces » = false. */
    fun espace(c: Context, sansSeance: Boolean = false): JSONObject {
        val stat = android.os.StatFs(Environment.getDataDirectory().absolutePath)
        val r = JSONObject().put("libre", stat.availableBytes).put("total", stat.totalBytes)
        if (sansSeance) return r.put("sans_seance", true) // libre et total seulement : la liste des applis demande une séance
        val ops = c.getSystemService(android.app.AppOpsManager::class.java)
        @Suppress("DEPRECATION")
        val acces = ops?.checkOpNoThrow(android.app.AppOpsManager.OPSTR_GET_USAGE_STATS, android.os.Process.myUid(), c.packageName) ==
            android.app.AppOpsManager.MODE_ALLOWED
        r.put("applis_acces", acces)
        if (!acces) return r.put("applis_note", "Taille par appli : il faut l'accès aux statistiques d'utilisation pour Pocketgeist " +
            "(Paramètres → Applis → Accès spéciaux → Accès aux données d'utilisation ; raccourci intention android.settings.USAGE_ACCESS_SETTINGS).")
        val ssm = c.getSystemService(android.app.usage.StorageStatsManager::class.java) ?: return r
        val pm = c.packageManager
        val lanceur = android.content.Intent(android.content.Intent.ACTION_MAIN).addCategory(android.content.Intent.CATEGORY_LAUNCHER)
        val paquets = pm.queryIntentActivities(lanceur, 0).map { it.activityInfo.packageName }.distinct()
        val applis = paquets.mapNotNull { p ->
            try {
                val s = ssm.queryStatsForPackage(android.os.storage.StorageManager.UUID_DEFAULT, p, android.os.Process.myUserHandle())
                val nom = pm.getApplicationLabel(pm.getApplicationInfo(p, 0)).toString()
                JSONObject().put("paquet", p).put("nom", nom).put("appli", s.appBytes).put("donnees", s.dataBytes)
                    .put("cache", s.cacheBytes).put("total", s.appBytes + s.dataBytes)
            } catch (_: Exception) { null }
        }.sortedByDescending { it.getLong("total") }
        return r.put("applis", JSONArray(applis.take(40)))
    }

    /** Supprime des fichiers, définitivement : par id (de la liste) ou par chemin (« Download/Meta AI/x.mp4 » ou chemin
     *  complet), seulement des fichiers du stockage partagé ; la galerie (MediaStore) est mise à jour tout de suite. */
    fun supprimer(c: Context, ids: List<Long>, chemins: List<String>): JSONObject {
        val racine = Environment.getExternalStorageDirectory().canonicalFile
        val uriFichiers = MediaStore.Files.getContentUri("external")
        val faits = JSONArray(); val echecs = JSONArray(); var octets = 0L
        if (ids.size + chemins.size > SUPPRESSIONS_MAX) return JSONObject().put("erreur", "Au plus $SUPPRESSIONS_MAX fichiers par appel.")
        val argsCorbeille = Bundle().apply { if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE) }
        // chaque cible : (ce qui a été demandé, fichier sur le disque, id dans la galerie s'il est connu)
        val cibles = ArrayList<Triple<String, java.io.File?, Long?>>()
        for (id in ids) {
            @Suppress("DEPRECATION")
            val chemin = c.contentResolver.query(ContentUris.withAppendedId(uriFichiers, id), arrayOf(MediaStore.MediaColumns.DATA), argsCorbeille, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null }
            cibles += Triple("id $id", chemin?.let { java.io.File(it) }, id)
        }
        for (ch in chemins) {
            val f = if (ch.startsWith("/")) java.io.File(ch) else java.io.File(racine, ch.trimStart('/'))
            cibles += Triple(ch, f, null)
        }
        for ((demande, f0, id0) in cibles) {
            val f = try { f0?.canonicalFile } catch (_: Exception) { null }
            when {
                f == null -> { echecs.put(JSONObject().put("demande", demande).put("raison", "introuvable")); continue }
                !f.path.startsWith(racine.path + "/") -> { echecs.put(JSONObject().put("demande", demande).put("raison", "hors du stockage partagé")); continue }
                dossierDesApplis(racine.path, f.path) -> { echecs.put(JSONObject().put("demande", demande).put("raison", "dossier des applis (Android/)")); continue }
                f.isDirectory -> { echecs.put(JSONObject().put("demande", demande).put("raison", "dossier : seulement des fichiers")); continue }
                !f.exists() -> { echecs.put(JSONObject().put("demande", demande).put("raison", "introuvable")); continue }
            }
            val taille = f!!.length()
            if (!f.delete() && f.exists()) { echecs.put(JSONObject().put("demande", demande).put("raison", "Android a refusé la suppression")); continue }
            // la galerie : la ligne du fichier disparaît tout de suite (pas de fichier fantôme)
            @Suppress("DEPRECATION")
            val id = id0 ?: c.contentResolver.query(uriFichiers, arrayOf(MediaStore.MediaColumns._ID), Bundle().apply {
                putString(android.content.ContentResolver.QUERY_ARG_SQL_SELECTION, "${MediaStore.MediaColumns.DATA}=?")
                putStringArray(android.content.ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS, arrayOf(f.path))
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE)
            }, null)?.use { if (it.moveToFirst()) it.getLong(0) else null }
            if (id != null) try { c.contentResolver.delete(ContentUris.withAppendedId(uriFichiers, id), null, null) } catch (e: Exception) { Journal.ignoree("Fichiers.supprimer", e) }
            android.media.MediaScannerConnection.scanFile(c, arrayOf(f.path), null, null)
            octets += taille
            faits.put(JSONObject().put("chemin", f.path.removePrefix(racine.path + "/")).put("taille", taille).apply { if (id != null) put("id", id) })
        }
        Journal.note("fichiers_supprimer", "nombre" to faits.length(), "octets" to octets, "echecs" to echecs.length())
        val stat = android.os.StatFs(Environment.getDataDirectory().absolutePath)
        return JSONObject().put("supprimes", faits).put("echecs", echecs).put("octets", octets)
            .put("libre", stat.availableBytes).put("total", stat.totalBytes)
    }
}
