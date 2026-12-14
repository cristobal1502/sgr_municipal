package cl.inacap.sgrmunicipal.data

import android.content.Context
import androidx.core.content.edit

/** Guarda la sesión (nunca la contraseña) en el espacio privado de la app, para no pedirla cada vez. */
class Preferencias(context: Context) {
    private val prefs = context.getSharedPreferences("sgr", Context.MODE_PRIVATE)

    var acceso: String?
        get() = prefs.getString("acceso", null)
        set(v) = prefs.edit { putString("acceso", v) }
    var renovacion: String?
        get() = prefs.getString("renovacion", null)
        set(v) = prefs.edit { putString("renovacion", v) }

    fun guardarSesion(s: Sesion) = prefs.edit {
        putString("usuario", s.usuario); putString("nombre", s.nombre)
        putString("rol", s.rol); putBoolean("registra", s.puedeRegistrar)
    }

    fun leerSesion(): Sesion? {
        val usuario = prefs.getString("usuario", null) ?: return null
        return Sesion(usuario, prefs.getString("nombre", "")!!, prefs.getString("rol", "")!!,
            prefs.getBoolean("registra", false))
    }

    fun borrar() = prefs.edit { clear() }
}
