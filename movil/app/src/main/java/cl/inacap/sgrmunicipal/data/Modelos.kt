package cl.inacap.sgrmunicipal.data

import org.json.JSONArray
import org.json.JSONObject

data class Sesion(val usuario: String, val nombre: String, val rol: String, val puedeRegistrar: Boolean)

data class Actividad(
    val id: Int,
    val codigo: String,
    val item: String,
    val tipo: String,
    val sub: String,
    val descripcion: String,
    val solicitante: String,
    val delegacion: String,
    val estado: String,
    val validacion: String,
    val fecha: String,
    val plazo: String?,
    val vencido: Boolean,
    val puntaje: Int,
    val evidencias: Int,
    val plazoRespuesta: String?,
    val topeAlcanzado: Boolean,
) {
    val pendiente get() = estado == "Preparación"

    /** Lo que se muestra en la etiqueta: el estado dicho desde el punto de vista del funcionario. */
    val situacion: Situacion get() = when {
        pendiente && vencido -> Situacion.VENCIDA
        pendiente -> Situacion.PENDIENTE
        validacion == "Por validar" && evidencias == 0 -> Situacion.FALTA_EVIDENCIA
        validacion == "Por validar" -> Situacion.POR_VALIDAR
        validacion == "Corrección solicitada" -> Situacion.CORREGIR
        validacion == "Rechazada" -> Situacion.RECHAZADA
        validacion == "Aprobada" -> Situacion.APROBADA
        else -> Situacion.REALIZADA
    }
}

enum class Situacion(val texto: String) {
    VENCIDA("Vencida"),
    PENDIENTE("Pendiente"),
    FALTA_EVIDENCIA("Falta evidencia"),
    POR_VALIDAR("Por validar"),
    CORREGIR("Corrección solicitada"),
    RECHAZADA("Rechazada"),
    APROBADA("Aprobada"),
    REALIZADA("Realizada"),
}

/** Mismos filtros que la pestaña «Historial de atenciones» de la web. */
enum class Filtro(val clave: String, val texto: String) {
    TODAS("todas", "Todas"),
    PENDIENTES("pendientes", "Pendientes"),
    SIN_EVIDENCIA("sin_evidencia", "Falta evidencia"),
    POR_CORREGIR("por_corregir", "Por corregir"),
    POR_VALIDAR("por_validar", "Por validar"),
    APROBADAS("aprobadas", "Aprobadas"),
}

data class Evidencia(val id: Int, val codigo: String, val nombre: String, val tipo: String, val subida: String)

data class Decision(
    val resultado: String, val observacion: String, val verificador: String, val fecha: String,
    val respuesta: String, val respondidaEl: String,
)

data class Revision(
    val evidencias: List<Evidencia>, val historial: List<Decision>,
    val puedeSubir: Boolean, val puedeReenviar: Boolean,
)

fun <T> JSONArray.mapear(f: (JSONObject) -> T): List<T> = List(length()) { f(getJSONObject(it)) }

/** optString devuelve "null" cuando el valor es nulo: aquí se trata como ausente. */
private fun JSONObject.texto(clave: String): String? = if (isNull(clave)) null else optString(clave)

fun JSONObject.aActividad() = Actividad(
    id = getInt("id"), codigo = getString("codigo"), item = texto("itemNombre").orEmpty(),
    tipo = getString("tipoNombre"), sub = getString("subNombre"), descripcion = getString("descripcion"),
    solicitante = getString("solicitante"), delegacion = getString("delegacionNombre"),
    estado = getString("estado"), validacion = texto("validacion").orEmpty(), fecha = getString("fecha"),
    plazo = texto("fechaCompromiso"), vencido = optBoolean("vencido"), puntaje = optInt("puntaje"),
    evidencias = optInt("evidencias"), plazoRespuesta = texto("plazoRespuesta"),
    topeAlcanzado = optBoolean("topeAlcanzado"),
)

fun JSONObject.aRevision() = Revision(
    evidencias = getJSONArray("evidencias").mapear {
        Evidencia(it.getInt("id"), it.getString("codigo"), it.getString("nombre"), it.getString("tipo"),
            "${it.getString("subidaPor")}, ${it.getString("subidaEl")}")
    },
    historial = getJSONArray("historial").mapear {
        Decision(it.getString("resultado"), it.getString("observacion"), it.getString("verificador"),
            it.getString("fecha"), it.getString("respuesta"), it.getString("respondidaEl"))
    },
    puedeSubir = getBoolean("puedeSubir"), puedeReenviar = getBoolean("puedeReenviar"),
)

/** 2026-12-18 → 18/12/2026 */
fun fechaCorta(iso: String?): String =
    iso?.split("-")?.takeIf { it.size == 3 }?.let { (a, m, d) -> "$d/$m/$a" } ?: iso.orEmpty()
