package cl.inacap.sgrmunicipal.data

import cl.inacap.sgrmunicipal.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

/** Error de la API ya explicado en español. codigo 0 = no hubo conexión; caso = código que envía el servidor. */
class ApiException(val codigo: Int, val caso: String, mensaje: String) : Exception(mensaje)

/**
 * Cliente de la API REST del SGR (/api/v1/), la misma que documenta Swagger.
 * El token de acceso dura 15 minutos: si vence, se renueva solo y se repite la llamada.
 */
class Api(private val prefs: Preferencias) {
    private val base = BuildConfig.SERVIDOR.trimEnd('/') + "/api/v1/"
    private val renovando = Mutex()

    private class Cuerpo(val tipo: String, val bytes: ByteArray)

    private fun json(o: JSONObject) = Cuerpo("application/json; charset=utf-8", o.toString().toByteArray())

    private suspend fun pedir(metodo: String, ruta: String, cuerpo: Cuerpo? = null, token: String? = null): ByteArray =
        withContext(Dispatchers.IO) {
            val conn = URL(base + ruta).openConnection() as HttpURLConnection
            try {
                conn.requestMethod = metodo
                conn.connectTimeout = 10_000
                conn.readTimeout = 30_000
                conn.setRequestProperty("Accept", "application/json, */*")
                token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
                if (cuerpo != null) {
                    conn.doOutput = true
                    conn.setFixedLengthStreamingMode(cuerpo.bytes.size)
                    conn.setRequestProperty("Content-Type", cuerpo.tipo)
                    conn.outputStream.use { it.write(cuerpo.bytes) }
                }
                val codigo = conn.responseCode
                val datos = (if (codigo in 200..299) conn.inputStream else conn.errorStream)?.use { it.readBytes() }
                    ?: ByteArray(0)
                if (codigo !in 200..299) throw explicar(codigo, String(datos))
                datos
            } catch (e: IOException) {
                throw ApiException(0, "sin_conexion", "Sin conexión con el servidor. Revisa tu internet e inténtalo de nuevo.")
            } finally {
                conn.disconnect()
            }
        }

    /** Llamada con sesión. Con un 401 renueva el token una vez y repite. */
    private suspend fun conSesion(metodo: String, ruta: String, cuerpo: Cuerpo? = null): ByteArray {
        val usado = prefs.acceso
        try {
            return pedir(metodo, ruta, cuerpo, usado)
        } catch (e: ApiException) {
            if (e.codigo != 401) throw e
        }
        renovando.withLock {
            // otra llamada pudo renovarlo mientras esta esperaba
            if (prefs.acceso == usado) {
                val r = JSONObject(String(pedir("POST", "token/refresh/", json(JSONObject().put("refresh", prefs.renovacion ?: "")))))
                prefs.acceso = r.getString("access")
                if (r.has("refresh")) prefs.renovacion = r.getString("refresh")
            }
        }
        return pedir(metodo, ruta, cuerpo, prefs.acceso)
    }

    private suspend fun objeto(metodo: String, ruta: String, cuerpo: Cuerpo? = null) =
        JSONObject(String(conSesion(metodo, ruta, cuerpo)))

    // ---------- Sesión ----------
    suspend fun entrar(usuario: String, clave: String): Sesion {
        val t = try {
            JSONObject(String(pedir("POST", "token/", json(JSONObject().put("username", usuario).put("password", clave)))))
        } catch (e: ApiException) {
            throw if (e.codigo == 401) ApiException(400, e.caso, "Usuario o contraseña incorrectos.") else e
        }
        prefs.acceso = t.getString("access")
        prefs.renovacion = t.getString("refresh")
        val yo = objeto("GET", "yo/")
        val permisos = yo.getJSONArray("permisos").let { p -> List(p.length()) { p.getString(it) } }
        return Sesion(yo.getString("usuario"), yo.getString("nombre"), if (yo.isNull("rol")) "" else yo.getString("rol"),
            "Registrar actividades" in permisos)
    }

    suspend fun salir(renovacion: String) {
        pedir("POST", "logout/", json(JSONObject().put("refresh", renovacion)))
    }

    // ---------- Actividades ----------
    /** Las mías, de la más reciente a la más antigua. El servidor entrega 100 como máximo por página. */
    suspend fun actividades(filtro: Filtro): List<Actividad> =
        objeto("GET", "atenciones/?mias=1&tamano=100&filtro=${filtro.clave}").getJSONArray("results").mapear { it.aActividad() }

    suspend fun actividad(id: Int) = objeto("GET", "atenciones/$id/").aActividad()
    suspend fun revision(id: Int) = objeto("GET", "atenciones/$id/revision/").aRevision()
    suspend fun marcarRealizada(id: Int) { conSesion("POST", "atenciones/$id/ejecutar/", json(JSONObject())) }

    suspend fun reenviar(id: Int, respuesta: String) {
        conSesion("POST", "atenciones/$id/reenviar/", json(JSONObject().put("respuesta", respuesta)))
    }

    // ---------- Evidencias ----------
    suspend fun subirFoto(id: Int, nombre: String, jpg: ByteArray) {
        val limite = "sgr-" + UUID.randomUUID()
        val inicio = "--$limite\r\nContent-Disposition: form-data; name=\"archivo\"; filename=\"$nombre\"\r\n" +
            "Content-Type: image/jpeg\r\n\r\n"
        conSesion("POST", "atenciones/$id/evidencias/",
            Cuerpo("multipart/form-data; boundary=$limite", inicio.toByteArray() + jpg + "\r\n--$limite--\r\n".toByteArray()))
    }

    suspend fun archivo(actividad: Int, evidencia: Int): ByteArray =
        conSesion("GET", "atenciones/$actividad/evidencias/$evidencia/")

    private fun explicar(codigo: Int, texto: String): ApiException {
        val o = runCatching { JSONObject(texto) }.getOrNull()
        val caso = o?.optString("error").orEmpty()
        val detalle = o?.optString("detalle").orEmpty()
        val mensaje = when (caso) {
            "archivo_formato" -> "Ese archivo no sirve como evidencia: usa una foto JPG o PNG."
            "archivo_grande" -> "La foto supera los $detalle MB."
            "archivo_maximo" -> "Esta actividad ya tiene el máximo de $detalle archivos."
            "plazo_vencido" -> "El plazo para corregir o apelar venció el ${fechaCorta(detalle)}."
            "nada_que_corregir" -> "Esta actividad ya no está esperando una corrección."
            "sin_evidencia" -> "Adjunta al menos una foto antes de reenviarla."
            "ya_validada" -> "Otra persona ya tomó una decisión sobre esta actividad."
            "ya_ejecutada" -> "Esta actividad ya estaba marcada como realizada."
            "trimestre_no_creado" -> "El trimestre $detalle no está creado. Pide a un administrador que lo cree."
            "ejecucion_anterior" -> "Esta actividad está programada para el ${fechaCorta(detalle)}: todavía no se puede marcar."
            "no_encontrado" -> "Esta actividad ya no existe o no tienes acceso a ella."
            "prohibido" -> "Tu rol no tiene permiso para esta acción."
            else -> when (codigo) {
                413 -> "La foto supera el tamaño que acepta el servidor."
                429 -> "Demasiados intentos seguidos. Espera un minuto."
                in 500..599 -> "El servidor tuvo un problema. Inténtalo en unos minutos."
                else -> detalle.ifBlank { "No se pudo completar la acción (error $codigo)." }
            }
        }
        return ApiException(codigo, caso, mensaje)
    }
}
