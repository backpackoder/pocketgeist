package com.backpackoder.pocketgeist.ui

import android.graphics.Point
import android.view.DragEvent
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView

/**
 * Ranger des cartes par un appui long puis en glissant (27/12/2026). Les cartes de [preparer] se suivent dans [colonne] ; chacune
 * porte sa clé dans « tag ». La carte tenue reste à sa place, pâlie, pendant que ses voisines s'écartent ; [pose] reçoit les clés
 * dans leur nouvel ordre. Le doigt près du haut ou du bas fait défiler [racine].
 */
class GlisserCartes(private val racine: ScrollView, private val colonne: LinearLayout, private val pose: (List<String>) -> Unit) {
    private var cartes: MutableList<View> = ArrayList()
    private var tenue: View? = null
    private var defile = 0
    val enCours get() = tenue != null
    private fun dp(v: Int) = (v * colonne.resources.displayMetrics.density).toInt()

    init { colonne.setOnDragListener { _, ev -> suivre(ev) } }

    fun preparer(vues: List<View>) {
        cartes = vues.toMutableList()
        if (vues.size > 1) for (v in vues) tenir(v, v)
    }

    /** L'appui long marche partout sur la carte, ses boutons compris (ils gardent leur toucher simple). */
    @android.annotation.SuppressLint("ClickableViewAccessibility")
    private fun tenir(v: View, carte: View) {
        if (v === carte || v.isClickable) {
            // seulement noter où est le doigt : le toucher suit son cours
            v.setOnTouchListener { _, ev -> doigtX = ev.rawX; doigtY = ev.rawY; false }
            v.setOnLongClickListener { prendre(carte) }
        }
        if (v is ViewGroup) for (i in 0 until v.childCount) tenir(v.getChildAt(i), carte)
    }

    private var doigtX = 0f
    private var doigtY = 0f

    /** L'image de la carte, tenue par l'endroit touché : elle ne saute pas pour se centrer sous le doigt. */
    private inner class Ombre(private val carte: View) : View.DragShadowBuilder(carte) {
        override fun onProvideShadowMetrics(taille: Point, prise: Point) {
            val coin = IntArray(2).also { carte.getLocationOnScreen(it) }
            taille.set(carte.width, carte.height)
            prise.set((doigtX - coin[0]).toInt().coerceIn(0, carte.width), (doigtY - coin[1]).toInt().coerceIn(0, carte.height))
        }
    }

    private fun prendre(carte: View): Boolean {
        if (tenue != null || !carte.startDragAndDrop(null, Ombre(carte), carte, 0)) return false
        tenue = carte
        carte.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
        carte.animate().alpha(0.3f).setDuration(120).start()
        return true
    }

    private fun suivre(ev: DragEvent): Boolean {
        val t = tenue
        when (ev.action) {
            DragEvent.ACTION_DRAG_STARTED -> return ev.localState in cartes
            DragEvent.ACTION_DRAG_LOCATION -> if (t != null) { ecarter(t, ev.y); bord(ev.y - racine.scrollY) }
            DragEvent.ACTION_DRAG_EXITED -> defile = 0
            DragEvent.ACTION_DRAG_ENDED -> if (t != null) {
                defile = 0; tenue = null
                t.animate().alpha(1f).setDuration(150).start()
                pose(cartes.map { it.tag as String })
            }
        }
        return true
    }

    /** Passé le milieu d'une voisine, elle prend la place de la carte tenue. */
    private fun ecarter(t: View, y: Float) {
        if (colonne.isLayoutRequested) return // les places viennent de changer : les suivantes se jugent une fois posées
        val i = cartes.indexOf(t)
        val vers = when {
            i > 0 && y < cartes[i - 1].let { it.top + it.height / 2f } -> i - 1
            i < cartes.lastIndex && y > cartes[i + 1].let { it.top + it.height / 2f } -> i + 1
            else -> return
        }
        val voisine = cartes[vers]; val avant = voisine.top
        val place = colonne.indexOfChild(t)
        colonne.removeView(voisine)
        colonne.addView(voisine, place) // montée : elle passe après la carte tenue ; descente : avant
        cartes.removeAt(i); cartes.add(vers, t)
        t.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
        colonne.viewTreeObserver.addOnPreDrawListener(object : android.view.ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                colonne.viewTreeObserver.removeOnPreDrawListener(this)
                voisine.translationY = (avant - voisine.top).toFloat()
                voisine.animate().translationY(0f).setDuration(180).start()
                return true
            }
        })
    }

    private fun bord(y: Float) {
        val avant = defile
        defile = when { y < dp(90) -> -dp(7); y > racine.height - dp(90) -> dp(7); else -> 0 }
        if (avant == 0 && defile != 0) racine.postOnAnimation(defiler)
    }

    private val defiler = object : Runnable {
        override fun run() { if (defile != 0 && tenue != null) { racine.scrollBy(0, defile); racine.postOnAnimation(this) } }
    }
}
