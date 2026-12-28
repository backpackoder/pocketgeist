package com.backpackoder.pocketgeist.service

import android.util.Log
import com.backpackoder.pocketgeist.api.ApiHandler
import com.backpackoder.pocketgeist.api.ApiResponse
import org.json.JSONObject
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.pocketgeist.Politique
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
                try { clientSocket.soTimeout = CLIENT_SOCKET_TIMEOUT_MS } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("SocketServer.acceptConnections", e) }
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
                    } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("SocketServer.acceptConnections", e) } finally {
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
                var lignes = 0
                
                while (!line.isNullOrEmpty()) {
                    if (++lignes > LectureHttp.LIGNES_MAX) return sendErrorResponse(outputStream, HTTP_STATUS_BAD_REQUEST, "Too many headers")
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
                // l'accord de la séance, la lecture de l'écran et les protections : une seule porte pour toutes les liaisons
                // (ActionDispatcher.dispatch et la table Politique, lot 2 du 01/12/2026) ; ici, plus aucun contrôle à part
                when (method) {
                    "GET" -> {
                        // un corps envoyé avec un GET est lu (sinon le système coupe la connexion), puis ignoré
                        if (contentLength > 0) try { LectureHttp.corps(entree, contentLength, maxPostBodyBytes) } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("SocketServer.handleClient", e) }
                        handleGetRequest(path, outputStream)
                    }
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

    /** Une demande GET : seulement les lectures de Politique.ROUTES_GET, et toutes par le dispatcher (même porte que le reste). */
    private fun handleGetRequest(path: String, outputStream: OutputStream) {
        try {
            val nom = Politique.ROUTES_GET[Politique.normaliser(path)]
            val response = if (nom == null) ApiResponse.Error(Politique.refusInconnue("GET " + path.substringBefore('?')))
                else actionDispatcher.dispatch(nom, parametresGet(path), ActionDispatcher.Origin.HTTP)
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

    /** Les paramètres d'un GET : filter (vrai sauf filter=false), et pour la capture hideOverlay (vrai sauf hideOverlay=false),
     *  format=jpeg, qualite=70, largeur=720 pour une capture légère. */
    private fun parametresGet(path: String): JSONObject {
        val params = JSONObject().put("filter", parseFilterParam(path))
            .put("hideOverlay", !path.contains("?") || !path.contains("hideOverlay=false"))
        if (path.contains("?")) path.substringAfter("?", "").split("&").forEach { couple ->
            val cle = couple.substringBefore("=")
            val valeur = java.net.URLDecoder.decode(couple.substringAfter("=", ""), "UTF-8")
            when (cle) {
                "format" -> params.put("format", valeur)
                "qualite", "quality" -> valeur.toIntOrNull()?.let { params.put("qualite", it) }
                "largeur", "maxWidth" -> valeur.toIntOrNull()?.let { params.put("largeur", it) }
            }
        }
        return params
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
