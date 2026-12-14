package cl.inacap.sgrmunicipal

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import cl.inacap.sgrmunicipal.data.Actividad
import cl.inacap.sgrmunicipal.data.Api
import cl.inacap.sgrmunicipal.data.ApiException
import cl.inacap.sgrmunicipal.data.Evidencia
import cl.inacap.sgrmunicipal.data.Filtro
import cl.inacap.sgrmunicipal.data.Fotos
import cl.inacap.sgrmunicipal.data.Preferencias
import cl.inacap.sgrmunicipal.data.Revision
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import java.io.IOException

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = Preferencias(app)
    private val api = Api(prefs)

    var sesion by mutableStateOf(prefs.leerSesion()); private set
    var mensaje by mutableStateOf<String?>(null)                        // se muestra en un Snackbar
    var ocupado by mutableStateOf(false); private set                   // enviando algo: los botones esperan

    var filtro by mutableStateOf(Filtro.TODAS); private set
    var lista by mutableStateOf<List<Actividad>?>(null); private set    // null = todavía no carga
    var errorLista by mutableStateOf<String?>(null); private set
    var actualizando by mutableStateOf(false); private set

    var actividad by mutableStateOf<Actividad?>(null); private set
    var revision by mutableStateOf<Revision?>(null); private set
    var errorDetalle by mutableStateOf<String?>(null); private set
    val miniaturas = mutableStateMapOf<Int, Bitmap>()

    private var cargaLista: Job? = null
    private var cargaDetalle: Job? = null

    private fun fallo(e: ApiException, mostrar: (String) -> Unit) {
        if (e.codigo == 401 && sesion != null) cerrarLocal("Tu sesión expiró. Ingresa de nuevo.")
        else mostrar(e.message.orEmpty())
    }

    /** Acción que envía algo: una a la vez, para que un doble toque no la repita. */
    private fun enviar(bloque: suspend () -> Unit) {
        if (ocupado) return
        ocupado = true
        viewModelScope.launch {
            try { bloque() } catch (e: ApiException) { fallo(e) { mensaje = it } } finally { ocupado = false }
        }
    }

    // ---------- Sesión ----------
    fun entrar(usuario: String, clave: String) = enviar {
        val s = api.entrar(usuario.trim(), clave)
        prefs.guardarSesion(s)
        sesion = s
    }

    fun salir() {
        val renovacion = prefs.renovacion
        if (renovacion != null) viewModelScope.launch { try { api.salir(renovacion) } catch (_: ApiException) { } }
        cerrarLocal(null)
    }

    private fun cerrarLocal(aviso: String?) {
        cargaLista?.cancel(); cargaDetalle?.cancel()
        prefs.borrar()
        Fotos.limpiar(getApplication())
        sesion = null; lista = null; actividad = null; revision = null; filtro = Filtro.TODAS
        errorLista = null; errorDetalle = null; actualizando = false
        miniaturas.clear()
        mensaje = aviso
    }

    // ---------- Lista ----------
    fun filtrar(f: Filtro) {
        if (f != filtro) { filtro = f; lista = null }
        cargarLista()
    }

    fun cargarLista() {
        cargaLista?.cancel()
        actualizando = true
        errorLista = null
        cargaLista = viewModelScope.launch {
            try {
                lista = api.actividades(filtro)
            } catch (e: ApiException) {
                fallo(e) { if (lista == null) errorLista = it else mensaje = it }
            }
            actualizando = false
        }
    }

    // ---------- Detalle ----------
    fun abrir(id: Int) {
        if (actividad?.id != id) {
            actividad = lista?.firstOrNull { it.id == id }   // se ve al instante lo que ya se sabía
            revision = null
            miniaturas.clear()
        }
        errorDetalle = null
        cargaDetalle?.cancel()
        cargaDetalle = viewModelScope.launch {
            try { refrescar(id) } catch (e: ApiException) { fallo(e) { errorDetalle = it } }
        }
    }

    private suspend fun refrescar(id: Int) {
        actividad = api.actividad(id)
        val r = api.revision(id)
        revision = r
        for (e in r.evidencias) if (e.tipo != "pdf" && e.id !in miniaturas) cargarMiniatura(id, e)
    }

    private suspend fun cargarMiniatura(id: Int, e: Evidencia) {
        try {
            Fotos.miniatura(api.archivo(id, e.id))?.let { miniaturas[e.id] = it }
        } catch (ex: ApiException) {
            if (ex.codigo == 401) throw ex   // sin miniatura, la evidencia igual aparece en la lista
        }
    }

    fun marcarRealizada(id: Int) = enviar {
        api.marcarRealizada(id)
        mensaje = "Quedó como realizada. Ahora adjunta la foto."
        refrescar(id)
    }

    fun reenviar(id: Int, respuesta: String, listo: () -> Unit) = enviar {
        api.reenviar(id, respuesta.trim())
        listo()
        mensaje = "Reenviada a revisión."
        refrescar(id)
    }

    // ---------- Foto ----------
    /** Abre la foto elegida para mostrarla antes de enviarla. null si no se pudo leer. */
    suspend fun leerFoto(uri: Uri): Bitmap? = try {
        Fotos.leer(getApplication(), uri)
    } catch (_: IOException) {
        mensaje = "No se pudo abrir esa imagen. Prueba con otra."
        null
    } catch (_: SecurityException) {   // el permiso de la galería venció al recrearse la app
        mensaje = "No se pudo abrir esa imagen. Elígela de nuevo."
        null
    }

    fun enviarFoto(id: Int, foto: Bitmap, listo: () -> Unit) = enviar {
        api.subirFoto(id, "evidencia_${System.currentTimeMillis()}.jpg", Fotos.aJpg(foto))
        Fotos.limpiar(getApplication())
        listo()
        mensaje = "Evidencia enviada."
        refrescar(id)
    }
}
