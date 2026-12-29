package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.content.SharedPreferences
import io.mockk.every
import io.mockk.just
import io.mockk.mockk
import io.mockk.mockkStatic
import io.mockk.runs
import io.mockk.unmockkAll
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.net.ServerSocket
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.concurrent.thread

/** Relier un autre cloud : la clé du nouveau ne part jamais chez l'ancien, et la bulle ne suit plus l'ancien (28/12/2026). */
class ChangerDeCloudTest {
    /** Un cloud réduit à « suivre » (attente longue) : note chemin et clé reçus. */
    private class Cloud(val nom: String) {
        val recus = CopyOnWriteArrayList<Pair<String, String>>()
        private val s = ServerSocket(0, 50, java.net.InetAddress.getByName("127.0.0.1"))
        val url = "http://127.0.0.1:${s.localPort}"
        fun cles() = recus.map { it.second }.toSet()
        fun fermer() = s.close()
        init {
            thread(isDaemon = true) {
                while (!s.isClosed) {
                    val c = try { s.accept() } catch (_: Exception) { break }
                    thread(isDaemon = true) { try { c.use { servir(it) } } catch (_: Exception) { } }
                }
            }
        }
        private fun servir(c: java.net.Socket) {
            val l = c.getInputStream().bufferedReader()
            val chemin = (l.readLine() ?: return).split(" ")[1]
            var cle = ""; var taille = 0
            while (true) {
                val e = l.readLine() ?: return
                if (e.isEmpty()) break
                if (e.startsWith("Authorization:", true)) cle = e.substringAfter("Bearer ").trim()
                if (e.startsWith("Content-Length:", true)) taille = e.substringAfter(":").trim().toInt()
            }
            repeat(taille) { l.read() }
            recus.add(chemin to cle)
            if (recus.size > 1) Thread.sleep(2_000)
            val b = JSONObject().put("version", 40).put("etat", "accepte").put("par", "pc").put("nom", nom).put("voir", "$url/ecran/").toString().toByteArray()
            c.getOutputStream().apply { write("HTTP/1.1 200 OK\r\nContent-Length: ${b.size}\r\nConnection: close\r\n\r\n".toByteArray()); write(b); flush() }
        }
    }

    private fun prefs(): SharedPreferences {
        val m = java.util.concurrent.ConcurrentHashMap<String, Any>()
        val e = mockk<SharedPreferences.Editor>()
        every { e.putString(any(), any()) } answers { m[firstArg()] = secondArg<String>(); e }
        every { e.remove(any()) } answers { m.remove(firstArg<String>()); e }
        every { e.clear() } answers { m.clear(); e }
        every { e.apply() } just runs
        return mockk {
            every { getString(any(), any()) } answers { m[firstArg()] as String? ?: secondArg() }
            every { edit() } returns e
        }
    }

    private val un = Cloud("Un")
    private val deux = Cloud("Deux")
    private val ancienne = "a".repeat(32)
    private val nouvelle = "n".repeat(32)
    private val c = mockk<Context>()

    @Before fun avant() {
        val tout = java.util.concurrent.ConcurrentHashMap<String, SharedPreferences>()
        every { c.applicationContext } returns c
        every { c.getSharedPreferences(any(), any()) } answers { tout.getOrPut(firstArg()) { prefs() } }
        mockkStatic(android.os.SystemClock::class)
        every { android.os.SystemClock.elapsedRealtime() } answers { System.nanoTime() / 1_000_000 }
    }

    @After fun apres() { Distant.oublier(c); un.fermer(); deux.fermer(); unmockkAll() }

    private fun attendre(ms: Long, cond: () -> Boolean): Boolean {
        val fin = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < fin) { if (cond()) return true; Thread.sleep(20) }
        return cond()
    }

    @Test fun laCleDuNouveauCloudNePartJamaisChezLAncien() {
        Distant.regler(c, un.url, ancienne)
        assertTrue(attendre(5_000) { Distant.nom == "Un" })
        c.getSharedPreferences("pg_moncloud", 0).edit().putString("adresse", un.url).apply()   // relié par code
        // l'IA se servait d'un navigateur en plus de l'ancien cloud
        Distant::class.java.getDeclaredMethod("suivreCible", String::class.java, Boolean::class.java).apply { isAccessible = true }
            .invoke(Distant, un.url + "/distant-navigateur-2", false)
        assertTrue(attendre(5_000) { un.recus.any { it.first.startsWith("/distant-navigateur-2") } })

        changer()
        assertTrue(MonCloud.adresse(c) in setOf("", deux.url))
        assertTrue("suivi sans attendre", attendre(4_000) { Distant.nom == "Deux" })
        Thread.sleep(2_500)
        assertEquals(setOf(ancienne), un.cles())
        assertEquals(setOf(nouvelle), deux.cles())

        // plusieurs IA dans le cloud (29/12/2026) : la bulle ne quitte pas celle qui travaille, l'autre s'ajoute à côté
        every { c.getString(any()) } returns "Cloud"
        Distant::class.java.getDeclaredMethod("viser", Context::class.java, String::class.java).apply { isAccessible = true }
            .invoke(Distant, c, deux.url + "/distant-navigateur-2")
        assertTrue(attendre(6_000) { Distant.travaux(c).any { it.cle == "cloud:" + deux.url + "/distant-navigateur-2" } })
        Distant.oublier(c)
        assertTrue(Distant.travaux(c).none { it.cle.startsWith("cloud:") })
    }

    private fun changer() = MonCloud.reglerALaMain(c, deux.url, nouvelle)
}
