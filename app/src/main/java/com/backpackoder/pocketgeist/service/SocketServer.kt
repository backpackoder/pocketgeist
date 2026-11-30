package com.backpackoder.pocketgeist.service

import android.util.Log
import com.backpackoder.pocketgeist.api.ApiHandler
import com.backpackoder.pocketgeist.api.ApiResponse
import org.json.JSONObject
import com.backpackoder.pocketgeist.config.ConfigManager
import java.io.OutputStream
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketException
import java.util.concurrent.ExecutorService
import java.util.concurrent.atomic.AtomicBoolean

class SocketServer(
    private val apiHandler: ApiHandler,
    private val configManager: ConfigManager,
    private val actionDispatcher: ActionDispatcher,
) {
    companion object {
        private const val TAG = "PocketgeistSocketServer"
        private const val DEFAULT_PORT = 8080
        // Request handlers run on a bounded pool that is SEPARATE from the
        // acceptor thread, so a few slow/wedged handlers can't starve accept()
        // (which would otherwise let /ping die along with /state).
        private const val HANDLER_POOL_SIZE = 8
        private const val HANDLER_QUEUE_CAPACITY = 32
        private const val CLIENT_SOCKET_TIMEOUT_MS = 15_000
        private const val ACCEPT_TIMEOUT_MS = 1_000
        private const val HTTP_STATUS_OK = 200
        private const val HTTP_REASON_OK = "OK"
        private const val HTTP_STATUS_SERVICE_UNAVAILABLE = 503
        private const val HTTP_STATUS_BAD_REQUEST = 400
        private const val HTTP_STATUS_UNAUTHORIZED = 401
        private const val AUTHORIZATION_HEADER_PREFIX = "Authorization:"
        private const val BEARER_PREFIX = "Bearer "
        private const val UNAUTHORIZED = "Unauthorized"
    }

    private var serverSocket: ServerSocket? = null
    private var isRunning = AtomicBoolean(false)
    private var executorService: ExecutorService? = null
    private var acceptorThread: Thread? = null
    private var port: Int = DEFAULT_PORT

    fun start(port: Int = DEFAULT_PORT): Boolean {
        if (isRunning.get()) {
            Log.w(TAG, "Server already running on port ${this.port}")
            return true
        }

        this.port = port
        Log.i(TAG, "Starting socket server on port $port...")

        return try {
            // Bounded handler pool: bounded queue + a CallerRuns-free reject so a
            // request burst surfaces a 503 instead of growing an unbounded queue.
            executorService = java.util.concurrent.ThreadPoolExecutor(
                HANDLER_POOL_SIZE,
                HANDLER_POOL_SIZE,
                0L,
                java.util.concurrent.TimeUnit.MILLISECONDS,
                java.util.concurrent.ArrayBlockingQueue(HANDLER_QUEUE_CAPACITY),
                java.util.concurrent.ThreadPoolExecutor.AbortPolicy(),
            )
            serverSocket = ServerSocket(port).apply { soTimeout = ACCEPT_TIMEOUT_MS }
            isRunning.set(true)

            // Accept on a DEDICATED thread, never on the handler pool, so handlers
            // can never starve the acceptor.
            acceptorThread = Thread({ acceptConnections() }, "socket-acceptor").apply {
                isDaemon = true
                start()
            }

            Log.i(TAG, "Socket server started successfully on port $port")
            true
        } catch (e: Exception) {
            Log.e(TAG, "Failed to start socket server on port $port", e)
            isRunning.set(false)
            executorService?.shutdownNow()
            executorService = null
            false
        }
    }

    fun stop() {
        if (!isRunning.get()) return

        isRunning.set(false)

        try {
            serverSocket?.close()
            acceptorThread?.interrupt()
            acceptorThread = null
            executorService?.shutdownNow()
            executorService = null
            Log.i(TAG, "Socket server stopped")
        } catch (e: Exception) {
            Log.e(TAG, "Error stopping socket server", e)
        }
    }

    fun isRunning(): Boolean = isRunning.get()
    fun getPort(): Int = port

    private fun acceptConnections() {
        while (isRunning.get()) {
            try {
                val clientSocket = try {
                    serverSocket?.accept() ?: break
                } catch (e: java.net.SocketTimeoutException) {
                    continue // periodic wake to re-check isRunning
                }
                // Pocketgeist : on raccroche tout de suite si l'appelant n'est pas autorisé,
                // sauf pendant un appairage, où il ne peut appeler que POST /pair.
                val autorise = com.backpackoder.pocketgeist.pocketgeist.AccesClient.estAutorise(clientSocket.inetAddress)
                val appairageSeul = !autorise && com.backpackoder.pocketgeist.pocketgeist.Appairage.actif()
                if (!autorise && !appairageSeul) {
                    try { clientSocket.close() } catch (_: Exception) {}
                    continue
                }
                // Bound per-request reads so a stuck client/handler can't own a
                // worker forever.
                try { clientSocket.soTimeout = CLIENT_SOCKET_TIMEOUT_MS } catch (_: Exception) {}
                try {
                    executorService?.submit { handleClient(clientSocket, appairageSeul) }
                } catch (e: java.util.concurrent.RejectedExecutionException) {
                    // Pool + queue full: fail fast with 503 instead of blocking.
                    Log.w(TAG, "handler pool saturated; rejecting request with 503")
                    try {
                        sendErrorResponse(
                            clientSocket.getOutputStream(),
                            HTTP_STATUS_SERVICE_UNAVAILABLE,
                            "Server busy",
                        )
                    } catch (_: Exception) {} finally {
                        try { clientSocket.close() } catch (_: Exception) {}
                    }
                }
            } catch (e: SocketException) {
                if (isRunning.get()) {
                    Log.e(TAG, "Socket exception while accepting connections", e)
                }
                break
            } catch (e: Exception) {
                Log.e(TAG, "Error accepting connection", e)
            }
        }
    }

    private fun handleClient(clientSocket: Socket, appairageSeul: Boolean = false) {
        try {
            clientSocket.use { socket ->
                val entree = socket.getInputStream() // la demande, lue ligne par ligne puis le corps
                val outputStream = socket.getOutputStream()

                val requestLine = LectureHttp.ligne(entree)
                if (requestLine == null) return

                val parts = requestLine.split(" ")
                if (parts.size < 2) {
                    sendErrorResponse(outputStream, HTTP_STATUS_BAD_REQUEST, "Bad Request")
                    return
                }

                val method = parts[0]
                val path = parts[1]
                val maxPostBodyBytes = LectureHttp.limitePour(path)

                var authToken: String? = null
                var sessionIA = "" // Pocketgeist : quelle session d'IA envoie la demande (une seule pilote à la fois)

                // Consume headers
                var line = LectureHttp.ligne(entree)
                var contentLength = 0
                
                while (!line.isNullOrEmpty()) {
                    if (line.startsWith("X-Pocketgeist-Session:", ignoreCase = true)) {
                        sessionIA = line.substringAfter(':').trim().take(64)
                    } else if (line.startsWith(AUTHORIZATION_HEADER_PREFIX, ignoreCase = true)) {
                        authToken = line.substring(14).trim().removePrefix(BEARER_PREFIX).trim()
                    } else if (line.startsWith("Content-Length:", ignoreCase = true)) {
                        // longueur annoncée : trop grande (413) ou illisible (400), la demande s'arrête là
                        val valeur = line.substring(15)
                        contentLength = runCatching { LectureHttp.longueurAnnoncee(valeur, maxPostBodyBytes) }
                            .getOrElse { e ->
                                if (e is CorpsTropGros) sendErrorResponse(outputStream, 413, "Payload Too Large")
                                else sendErrorResponse(outputStream, HTTP_STATUS_BAD_REQUEST, "Invalid Content-Length")
                                return
                            }
                    }
                    line = LectureHttp.ligne(entree)
                }

                // Pocketgeist : appairage (POST /pair, corps « code=123456 »), seule demande sans jeton.
                if (method == "POST" && path.substringBefore('?') == "/pair") {
                    val corps = try {
                        LectureHttp.corps(entree, contentLength.coerceAtMost(256), 256)
                    } catch (_: Exception) { "" }
                    val code = corps.substringAfter("code=", "").substringBefore('&').trim()
                        .ifEmpty { corps.substringAfter("\"code\"", "").filter { it.isDigit() } }
                    if (com.backpackoder.pocketgeist.pocketgeist.Appairage.tenter(code, socket.inetAddress)) {
                        sendHttpResponse(outputStream, ApiResponse.Text(configManager.authToken).toJson())
                    } else {
                        sendErrorResponse(outputStream, HTTP_STATUS_UNAUTHORIZED, UNAUTHORIZED)
                    }
                    return
                }
                if (appairageSeul) {
                    sendErrorResponse(outputStream, HTTP_STATUS_UNAUTHORIZED, UNAUTHORIZED)
                    return
                }

                // Pocketgeist : jeton exigé partout, /ping compris (comparaison en temps constant).
                if (!com.backpackoder.pocketgeist.pocketgeist.AccesClient.jetonValide(authToken, configManager.authToken)) {
                    sendErrorResponse(outputStream, HTTP_STATUS_UNAUTHORIZED, UNAUTHORIZED)
                    return
                }
                com.backpackoder.pocketgeist.pocketgeist.Pilotage.sessionRequete.set(sessionIA) // pour les annonces (une IA à la fois)
                if (!com.backpackoder.pocketgeist.pocketgeist.Pilotage.demandeTechnique(path)) {
                    // Pocketgeist : l'utilisateur accepte d'abord que l'IA pilote (réglage « Avant que l'IA commence »)
                    val s0 = PocketgeistAccessibilityService.getInstance()
                    // sans annonce de l'IA, la demande dit quand même quelque chose, et elle reste dans l'historique
                    if (sessionIA.isBlank()) com.backpackoder.pocketgeist.pocketgeist.Journal.note("appel_sans_session", "chemin" to path.take(60))
                    if (s0 != null) com.backpackoder.pocketgeist.pocketgeist.Pilotage.raisonParDefaut(s0.getString(com.backpackoder.pocketgeist.R.string.pg_annonce_regarde))
                    val refus = if (s0 != null) com.backpackoder.pocketgeist.pocketgeist.Pilotage.accord(s0, sessionIA) else null
                    if (refus != null) {
                        // lire le corps avant de répondre : sinon le système coupe la connexion (« connection reset »)
                        if (contentLength > 0) try { LectureHttp.corps(entree, contentLength, maxPostBodyBytes) } catch (_: Exception) { }
                        sendHttpResponse(outputStream, ApiResponse.Error(refus).toJson()); return
                    }
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerDemande()
                    // appli interdite à l'IA : elle ne lit pas l'écran (arbre, capture)
                    val chemin0 = path.substringBefore('?')
                    if (method == "GET" && (chemin0.startsWith("/state") || chemin0.startsWith("/a11y") || chemin0.startsWith("/screenshot")))
                        com.backpackoder.pocketgeist.pocketgeist.Pilotage.signalerEcranLu() // l'IA lit l'écran : à partir de là, mes touchers comptent
                    if (method == "GET" && (chemin0.startsWith("/state") || chemin0.startsWith("/a11y") || chemin0.startsWith("/screenshot")))
                        com.backpackoder.pocketgeist.pocketgeist.Pilotage.refusVerrou()?.let { sendHttpResponse(outputStream, ApiResponse.Error(it).toJson()); return }
                    if (method == "GET" && (chemin0.startsWith("/state") || chemin0.startsWith("/a11y") || chemin0.startsWith("/screenshot")) &&
                        s0 != null && com.backpackoder.pocketgeist.pocketgeist.Pilotage.ecranDePocketgeist(s0)) {
                        // ses écrans montrent des codes et des réglages : l'IA ne les lit pas (lot 2 de l'évaluation du 14/11/2026)
                        sendHttpResponse(outputStream, ApiResponse.Error("APPLI_PROTEGEE: c'est l'appli Pocketgeist : tu ne lis pas ses écrans. Pour un réglage, utilise telephone_autoriser ; sinon quitte-la (retour, accueil).").toJson()); return
                    }
                    if (method == "GET" && (chemin0.startsWith("/state") || chemin0.startsWith("/a11y") || chemin0.startsWith("/screenshot")) &&
                        com.backpackoder.pocketgeist.pocketgeist.Pilotage.appliInterdite(s0)) {
                        sendHttpResponse(outputStream, ApiResponse.Error("APPLI_PROTEGEE: l'utilisateur ne veut pas que tu voies cette appli ; tu peux seulement en sortir (retour, accueil).").toJson()); return
                    }
                }

                when (method) {
                    "GET" -> handleGetRequest(path, outputStream)
                    "POST" -> traiterEnvoi(path, entree, outputStream, contentLength, maxPostBodyBytes)
                    else -> sendHttpResponse(
                        outputStream,
                        ApiResponse.Error("Method not allowed: $method").toJson(),
                    )
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error handling client", e)
        }
    }

    private fun handleGetRequest(path: String, outputStream: OutputStream) {
        try {
            // Special handling for legacy endpoints that map to dispatcher
            // This project reuses dispatcher for everything now
            // Dispatcher expects "method" name, we have path.
            // Dispatcher handles /action/ prefix or raw names.
            // Legacy GETs like /state need to be mapped.

            // TODO test it because Dispatcher is designed for RPC (method + params).
            // Legacy GETs don't fit perfectly. 
            // I need Binary only for handling for /screenshot.
            val response = when {
                path.startsWith("/screenshot") -> {
                    val hideOverlay = if (path.contains("?")) {
                        !path.contains("hideOverlay=false")
                    } else true
                    val params = JSONObject()
                    params.put("hideOverlay", hideOverlay)
                    // Pocketgeist : format=jpeg&qualite=70&largeur=720 pour une capture légère
                    path.substringAfter("?", "").split("&").forEach { couple ->
                        val cle = couple.substringBefore("=")
                        val valeur = java.net.URLDecoder.decode(couple.substringAfter("=", ""), "UTF-8")
                        when (cle) {
                            "format" -> params.put("format", valeur)
                            "qualite", "quality" -> valeur.toIntOrNull()?.let { params.put("qualite", it) }
                            "largeur", "maxWidth" -> valeur.toIntOrNull()?.let { params.put("largeur", it) }
                        }
                    }
                    actionDispatcher.dispatch("screenshot", params, ActionDispatcher.Origin.HTTP)
                }
                path.startsWith("/clipboard/get") -> {
                    actionDispatcher.dispatch("clipboard/get", JSONObject(), ActionDispatcher.Origin.HTTP)
                }
                // Fallback to legacy logic for other endpoints for now
                // or map them to dispatcher if possible

                // The legacy logic
                path.startsWith("/ping") -> apiHandler.ping()
                path.startsWith("/a11y_tree_full") -> apiHandler.getTreeFull(parseFilterParam(path))
                path.startsWith("/a11y_tree") -> apiHandler.getTree()
                path.startsWith("/state_full") -> apiHandler.getStateFull(parseFilterParam(path))
                path.startsWith("/state") -> apiHandler.getState()
                path.startsWith("/phone_state") -> apiHandler.getPhoneState()
                path.startsWith("/version") -> apiHandler.getVersion()
                path.startsWith("/packages") -> apiHandler.getPackages()
                else -> ApiResponse.Error("Unknown endpoint: $path")
            }

            if (response is ApiResponse.Binary) {
                sendBinaryResponse(outputStream, response.data, "image/png")
            } else {
                sendHttpResponse(outputStream, response.toJson())
            }
        } catch (e: Exception) {
            sendHttpResponse(
                outputStream,
                ApiResponse.Error("Internal server error: ${e.message}").toJson(),
            )
        }
    }

    /** Une demande POST : son corps devient les paramètres de l'action (JSON ou formulaire). */
    private fun traiterEnvoi(chemin: String, entree: java.io.InputStream, sortie: OutputStream, longueur: Int, limite: Int) {
        val params = try {
            parametres(LectureHttp.corps(entree, longueur, limite))
        } catch (e: CorpsTropGros) {
            return sendErrorResponse(sortie, 413, "Payload Too Large")
        } catch (e: org.json.JSONException) {
            return sendErrorResponse(sortie, HTTP_STATUS_BAD_REQUEST, "Invalid POST body")
        } catch (e: Exception) {
            return sendErrorResponse(sortie, HTTP_STATUS_BAD_REQUEST, e.message ?: "Bad Request")
        }
        try {
            val r = actionDispatcher.dispatch(chemin, params, ActionDispatcher.Origin.HTTP)
            if (r is ApiResponse.Binary) sendBinaryResponse(sortie, r.data, "application/octet-stream")
            else sendHttpResponse(sortie, r.toJson())
        } catch (e: Exception) {
            sendHttpResponse(sortie, ApiResponse.Error("Internal server error: ${e.message}").toJson())
        }
    }

    // TODO put in consts
    private fun sendBinaryResponse(
        outputStream: OutputStream,
        data: ByteArray,
        contentType: String,
    ) {
        try {
            val headers = "HTTP/1.1 $HTTP_STATUS_OK $HTTP_REASON_OK\r\n" +
                    "Content-Type: $contentType\r\n" +
                    "Content-Length: ${data.size}\r\n" +
                    "Access-Control-Allow-Origin: *\r\n" +
                    "Connection: close\r\n" +
                    "\r\n"
            outputStream.write(headers.toByteArray(Charsets.UTF_8))
            outputStream.write(data)
            outputStream.flush()
        } catch (e: Exception) {
            Log.e(TAG, "Error sending Binary response", e)
        }
    }

    /**
     * Le corps d'une demande en paramètres. JSON : nombres, textes et booléens gardés tels quels, une liste ou un objet
     * passé en texte (les actions le relisent) ; null refusé. Sinon : formulaire « a=1&b=2 », tout en texte.
     */
    private fun parametres(corps: String): JSONObject {
        val p = JSONObject()
        if (corps.isBlank()) return p
        if (corps.trimStart().startsWith("{")) {
            val json = JSONObject(corps)
            for (cle in json.keys()) {
                when (val v = LectureHttp.valeurJson(cle, json.get(cle))) {
                    is String, is Number, is Boolean -> p.put(cle, v)
                    else -> p.put(cle, v.toString())
                }
            }
        } else {
            LectureHttp.formulaire(corps).forEach { (cle, v) -> p.put(cle, v) }
        }
        return p
    }

    private fun parseFilterParam(path: String): Boolean {
        if (!path.contains("?")) return true
        val queryString = path.substringAfter("?")
        return !queryString.contains("filter=false")
    }

    private fun sendHttpResponse(outputStream: OutputStream, response: String) {
        try {
            val responseBytes = response.toByteArray(Charsets.UTF_8)
            val headers = "HTTP/1.1 $HTTP_STATUS_OK $HTTP_REASON_OK\r\n" +
                    "Content-Type: application/json\r\n" +
                    "Content-Length: ${responseBytes.size}\r\n" +
                    "Access-Control-Allow-Origin: *\r\n" +
                    "Connection: close\r\n" +
                    "\r\n"
            outputStream.write(headers.toByteArray(Charsets.UTF_8))
            outputStream.write(responseBytes)
            outputStream.flush()
        } catch (e: Exception) {
            Log.e(TAG, "Error sending HTTP response", e)
        }
    }

    private fun sendErrorResponse(outputStream: OutputStream, code: Int, message: String) {
        // Implementation similar to previous, but maybe using ApiResponse if possible, 
        // though this is for protocol-level errors (400, 500)
        try {
            val errorResponse = ApiResponse.Error(message).toJson()
            val responseBytes = errorResponse.toByteArray(Charsets.UTF_8)
            val headers = "HTTP/1.1 $code ${LectureHttp.motDuCode(code)}\r\n" +
                    "Content-Type: application/json\r\n" +
                    "Content-Length: ${responseBytes.size}\r\n" +
                    "Connection: close\r\n" +
                    "\r\n"
            outputStream.write(headers.toByteArray(Charsets.UTF_8))
            outputStream.write(responseBytes)
            outputStream.flush()
        } catch (e: Exception) {
            Log.e(TAG, "Error sending error response", e)
        }
    }
}
