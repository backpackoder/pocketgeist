package com.backpackoder.pocketgeist.pocketgeist

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONObject

/**
 * Pocketgeist : actions « de l'intérieur », plus rapides et plus fiables qu'un doigt simulé.
 * - cliquer : trouve l'élément par son texte, sa description ou son identifiant et l'actionne directement
 *   (ACTION_CLICK sur lui ou sur son premier parent cliquable), sans coordonnées ni geste ;
 * - ecrire : remplit directement un champ (ACTION_SET_TEXT), le champ actif ou celui désigné ;
 * - intention : lance un raccourci Android (alarme, minuteur, navigation, page web, page de réglages…) sans toucher l'écran.
 */
object ActionsDirectes {

    private fun racines(service: AccessibilityService): List<AccessibilityNodeInfo> =
        (service.windows?.filter { it.type != android.view.accessibility.AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY }
            ?.mapNotNull { it.root } ?: emptyList()).ifEmpty { listOfNotNull(service.rootInActiveWindow) }

    private fun libelle(n: AccessibilityNodeInfo): String =
        (n.text?.toString() ?: n.contentDescription?.toString() ?: "").trim()

    private fun parcourir(n: AccessibilityNodeInfo?, visite: (AccessibilityNodeInfo) -> Boolean): AccessibilityNodeInfo? {
        if (n == null) return null
        if (visite(n)) return n
        for (i in 0 until n.childCount) parcourir(n.getChild(i), visite)?.let { return it }
        return null
    }

    /** Cherche d'abord un libellé exact, puis un libellé qui contient le texte, puis l'identifiant. */
    fun trouver(service: AccessibilityService, texte: String?, id: String?): AccessibilityNodeInfo? {
        val roots = racines(service)
        fun chercher(test: (AccessibilityNodeInfo) -> Boolean) = roots.firstNotNullOfOrNull { parcourir(it) { n -> n.isVisibleToUser && test(n) } }
        if (!id.isNullOrBlank()) chercher { (it.viewIdResourceName ?: "").substringAfter('/') == id.substringAfter('/') }?.let { return it }
        if (!texte.isNullOrBlank()) {
            chercher { libelle(it) == texte }?.let { return it }
            chercher { libelle(it).equals(texte, ignoreCase = true) }?.let { return it }
            chercher { libelle(it).contains(texte, ignoreCase = true) }?.let { return it }
        }
        return null
    }

    fun cliquer(service: AccessibilityService, texte: String?, id: String?, long: Boolean): String {
        val noeud = trouver(service, texte, id) ?: return "introuvable"
        var cible: AccessibilityNodeInfo? = noeud
        while (cible != null && !(if (long) cible.isLongClickable else cible.isClickable)) cible = cible.parent
        val action = if (long) AccessibilityNodeInfo.ACTION_LONG_CLICK else AccessibilityNodeInfo.ACTION_CLICK
        return if (cible != null && cible.performAction(action)) "ok" else "non cliquable"
    }

    /**
     * Appui à une position (x, y), par l'accessibilité : l'élément cliquable sous ce point, dans la fenêtre du dessus,
     * est actionné directement (pas de doigt simulé : plus fiable, et rien ne se mélange si la personne touche
     * l'écran). Si ce n'est pas possible (zone de dessin, élément trop grand…), l'appelant simule le doigt.
     */
    fun cliquerA(service: AccessibilityService, x: Int, y: Int): String {
        val ecran = service.resources.displayMetrics
        val surfaceEcran = ecran.widthPixels.toLong() * ecran.heightPixels
        for (racine in racines(service)) {
            val r = android.graphics.Rect(); racine.getBoundsInScreen(r)
            if (!r.contains(x, y)) continue
            var noeud: AccessibilityNodeInfo? = racine
            while (true) { // l'élément visible le plus profond sous le point
                val n = noeud ?: break
                val enfant = (n.childCount - 1 downTo 0).asSequence().mapNotNull { n.getChild(it) }.firstOrNull { e ->
                    val b = android.graphics.Rect(); e.getBoundsInScreen(b); e.isVisibleToUser && b.contains(x, y)
                } ?: break
                noeud = enfant
            }
            var cible = noeud
            while (cible != null && !cible.isClickable) cible = cible.parent
            cible ?: return "non cliquable"
            val b = android.graphics.Rect(); cible.getBoundsInScreen(b)
            if (b.width().toLong() * b.height() > surfaceEcran / 2) return "trop grand" // tout un écran : un vrai appui
            return if (cible.performAction(AccessibilityNodeInfo.ACTION_CLICK)) "ok" else "échec"
        }
        return "introuvable"
    }

    fun ecrire(service: AccessibilityService, valeur: String, texte: String?, id: String?): String {
        val champ = if (texte.isNullOrBlank() && id.isNullOrBlank()) {
            racines(service).firstNotNullOfOrNull { it.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) }
        } else trouver(service, texte, id)
        champ ?: return "aucun champ"
        if (!champ.isEditable) return "pas un champ"
        champ.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        val args = Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, valeur) }
        return if (champ.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) "ok" else "échec"
    }

    /** params : action (ex. android.intent.action.SET_ALARM), data (URI), package, extras {clé: valeur}. */
    fun intention(service: AccessibilityService, params: JSONObject): String {
        val intent = Intent(params.optString("action").ifBlank { Intent.ACTION_VIEW })
        params.optString("data").takeIf { it.isNotBlank() }?.let { intent.data = Uri.parse(it) }
        params.optString("package").takeIf { it.isNotBlank() }?.let { intent.setPackage(it) }
        // en HTTP (formulaire), extras arrive en texte JSON ; en WebSocket, en objet
        val extras = params.optJSONObject("extras")
            ?: params.optString("extras").takeIf { it.trim().startsWith("{") }?.let { try { JSONObject(it) } catch (_: Exception) { null } }
        extras?.let { extras ->
            extras.keys().forEach { cle ->
                when (val v = extras.get(cle)) {
                    is Int -> intent.putExtra(cle, v)
                    is Long -> intent.putExtra(cle, v.toInt())
                    is Boolean -> intent.putExtra(cle, v)
                    is Double -> intent.putExtra(cle, v.toInt())
                    else -> intent.putExtra(cle, v.toString())
                }
            }
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try { service.startActivity(intent); "ok" } catch (e: Exception) { "échec : ${e.message}" }
    }
}
