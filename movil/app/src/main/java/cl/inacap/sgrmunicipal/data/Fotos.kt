package cl.inacap.sgrmunicipal.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File

/** Prepara las fotos antes de enviarlas: las achica para que suban rápido con datos móviles. */
object Fotos {
    private const val LADO_MAXIMO = 1920
    private const val CALIDAD = 85

    private fun carpeta(c: Context) = File(c.cacheDir, "fotos").apply { mkdirs() }

    /** Dirección donde la cámara dejará la foto. Solo la cámara recibe permiso para escribir en ella. */
    fun nueva(c: Context): Uri =
        FileProvider.getUriForFile(c, "${c.packageName}.fotos", File(carpeta(c), "foto_${System.currentTimeMillis()}.jpg"))

    fun limpiar(c: Context) { carpeta(c).listFiles()?.forEach { it.delete() } }

    /** Lee la foto derecha (respeta la orientación) y reducida. La copia no lleva la ubicación GPS del original. */
    suspend fun leer(c: Context, uri: Uri): Bitmap = withContext(Dispatchers.IO) {
        ImageDecoder.decodeBitmap(ImageDecoder.createSource(c.contentResolver, uri)) { d, info, _ ->
            d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            val mayor = maxOf(info.size.width, info.size.height)
            if (mayor > LADO_MAXIMO) {
                val k = LADO_MAXIMO.toFloat() / mayor
                d.setTargetSize((info.size.width * k).toInt().coerceAtLeast(1), (info.size.height * k).toInt().coerceAtLeast(1))
            }
        }
    }

    suspend fun aJpg(b: Bitmap): ByteArray = withContext(Dispatchers.Default) {
        ByteArrayOutputStream().also { b.compress(Bitmap.CompressFormat.JPEG, CALIDAD, it) }.toByteArray()
    }

    /** Miniatura de una evidencia descargada; null si no es una imagen. */
    suspend fun miniatura(datos: ByteArray, lado: Int = 900): Bitmap? = withContext(Dispatchers.Default) {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(datos, 0, datos.size, o)
        var escala = 1
        while (maxOf(o.outWidth, o.outHeight) / (escala * 2) >= lado) escala *= 2
        BitmapFactory.decodeByteArray(datos, 0, datos.size, BitmapFactory.Options().apply { inSampleSize = escala })
    }
}
