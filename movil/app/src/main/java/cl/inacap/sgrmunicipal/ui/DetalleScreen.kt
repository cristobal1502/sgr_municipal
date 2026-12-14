package cl.inacap.sgrmunicipal.ui

import android.content.ActivityNotFoundException
import android.graphics.Bitmap
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import androidx.activity.result.contract.ActivityResultContracts.TakePicture
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import cl.inacap.sgrmunicipal.AppViewModel
import cl.inacap.sgrmunicipal.data.Actividad
import cl.inacap.sgrmunicipal.data.Decision
import cl.inacap.sgrmunicipal.data.Evidencia
import cl.inacap.sgrmunicipal.data.Fotos
import cl.inacap.sgrmunicipal.data.Situacion
import cl.inacap.sgrmunicipal.data.fechaCorta

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DetalleScreen(vm: AppViewModel, id: Int, volver: () -> Unit) {
    LaunchedEffect(id) { vm.abrir(id) }

    // La foto elegida se muestra antes de enviarla. Se guardan las direcciones, no las imágenes,
    // por si Android recrea la pantalla mientras la cámara está abierta.
    var destino by rememberSaveable { mutableStateOf<String?>(null) }
    var elegida by rememberSaveable { mutableStateOf<String?>(null) }
    val camara = rememberLauncherForActivityResult(TakePicture()) { ok -> if (ok) elegida = destino }
    val galeria = rememberLauncherForActivityResult(PickVisualMedia()) { uri -> if (uri != null) elegida = uri.toString() }
    val contexto = LocalContext.current
    val tomarFoto = {
        val uri = Fotos.nueva(contexto)
        destino = uri.toString()
        try { camara.launch(uri) } catch (_: ActivityNotFoundException) { vm.mensaje = "Este teléfono no tiene una app de cámara." }
    }
    var confirmando by remember { mutableStateOf(false) }

    val a = vm.actividad?.takeIf { it.id == id }
    Scaffold(
        containerColor = Fondo,
        snackbarHost = { SnackbarHost(avisos(vm)) },
        topBar = {
            TopAppBar(colors = coloresBarra(), title = { Text(a?.codigo ?: "Actividad") }, navigationIcon = {
                IconButton(volver) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Volver") }
            })
        },
    ) { margen ->
        val error = vm.errorDetalle
        Box(Modifier.padding(margen).fillMaxSize()) {
            when {
                a == null && error != null -> Aviso(error) { vm.abrir(id) }
                a == null -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                else -> Column(Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
                    Arrangement.spacedBy(16.dp)) {
                    Datos(a)
                    if (a.pendiente && vm.sesion?.puedeRegistrar == true) {
                        Button({ confirmando = true }, Modifier.fillMaxWidth().height(50.dp), enabled = !vm.ocupado) {
                            Text("Marcar como realizada")
                        }
                    }
                    val r = vm.revision
                    if (r != null) {
                        val ultima = r.historial.firstOrNull()
                        if (r.puedeReenviar && ultima != null) Observacion(ultima, a)
                        if (!a.pendiente) Seccion("Evidencias") {
                            if (r.evidencias.isEmpty()) Text(
                                if (r.puedeSubir) "Todavía no hay fotos. Sin evidencia, la actividad no se puede aprobar ni suma su punto."
                                else "Sin archivos.", color = TintaSuave)
                            r.evidencias.forEach { FilaEvidencia(it, vm.miniaturas[it.id]) }
                            if (r.puedeSubir) {
                                Button({ tomarFoto() }, Modifier.fillMaxWidth().height(50.dp), enabled = !vm.ocupado) { Text("Tomar foto") }
                                OutlinedButton({ galeria.launch(PickVisualMediaRequest(PickVisualMedia.ImageOnly)) },
                                    Modifier.fillMaxWidth().height(50.dp), enabled = !vm.ocupado) { Text("Elegir de la galería") }
                            }
                        }
                        if (r.puedeReenviar) Responder(vm, a)
                        if (r.historial.isNotEmpty()) Seccion("Historial de la revisión") { r.historial.forEach { Paso(it) } }
                    } else if (error != null) {
                        Text(error, color = RojoOscuro)
                        OutlinedButton({ vm.abrir(id) }) { Text("Reintentar") }
                    } else LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            }
        }
    }

    if (confirmando) AlertDialog(
        onDismissRequest = { confirmando = false },
        title = { Text("¿Ya la realizaste?") },
        text = { Text("Quedará como realizada hoy y pasará a validación. No se puede volver a dejar pendiente.") },
        confirmButton = { TextButton({ confirmando = false; vm.marcarRealizada(id) }) { Text("Sí, ya la realicé") } },
        dismissButton = { TextButton({ confirmando = false }) { Text("Cancelar") } },
    )
    elegida?.let { uri -> ConfirmarFoto(vm, id, uri, cerrar = { elegida = null }) }
}

@Composable
private fun Seccion(titulo: String, contenido: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(8.dp), color = Color.White, border = BorderStroke(1.dp, Borde)) {
        Column(Modifier.padding(16.dp), Arrangement.spacedBy(12.dp)) {
            Text(titulo, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            contenido()
        }
    }
}

@Composable
private fun Datos(a: Actividad) {
    Seccion(a.item.ifBlank { a.tipo }) {
        Etiqueta(a.situacion)
        Text(a.descripcion)
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Dato("Para", a.solicitante)
            Dato("Tipo", "${a.tipo} · ${a.sub}")
            Dato("Delegación", a.delegacion)
            Dato("Fecha", fechaCorta(a.fecha))
            if (a.pendiente) Dato("Plazo", fechaCorta(a.plazo))
            if (a.situacion == Situacion.APROBADA) Dato("Puntaje",
                if (a.puntaje > 0) "+${a.puntaje} punto" else if (a.topeAlcanzado) "0: el ítem ya llegó al 120 %" else "0")
        }
    }
}

@Composable
private fun Dato(nombre: String, valor: String) {
    Row {
        Text(nombre, Modifier.weight(0.32f), color = TintaSuave, style = MaterialTheme.typography.bodyMedium)
        Text(valor, Modifier.weight(0.68f), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun Observacion(d: Decision, a: Actividad) {
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(8.dp), color = Color(0xFFFFF4E0), border = BorderStroke(1.dp, Color(0xFFF0CF96))) {
        Column(Modifier.padding(16.dp), Arrangement.spacedBy(6.dp)) {
            Text(if (a.situacion == Situacion.RECHAZADA) "La rechazaron" else "Te pidieron una corrección", fontWeight = FontWeight.SemiBold)
            Text(d.observacion)
            Text("${d.verificador}, ${d.fecha}. Puedes responder hasta el ${fechaCorta(a.plazoRespuesta)}.",
                style = MaterialTheme.typography.bodySmall, color = Color(0xFF6B4A14))
        }
    }
}

@Composable
private fun FilaEvidencia(e: Evidencia, miniatura: Bitmap?) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (miniatura != null) Image(miniatura.asImageBitmap(), "Evidencia ${e.codigo}", contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxWidth().height(180.dp).clip(RoundedCornerShape(6.dp)))
        else Box(Modifier.fillMaxWidth().height(64.dp).background(Fondo, RoundedCornerShape(6.dp)), Alignment.Center) {
            Text(if (e.tipo == "pdf") "Documento PDF" else "Foto", color = TintaSuave)
        }
        Text("${e.codigo} · ${e.subida}", style = MaterialTheme.typography.bodySmall, color = TintaSuave)
    }
}

@Composable
private fun Responder(vm: AppViewModel, a: Actividad) {
    var respuesta by rememberSaveable(a.id) { mutableStateOf("") }
    val apela = a.situacion == Situacion.RECHAZADA
    Seccion(if (apela) "Corregir o apelar" else "Corregir y reenviar") {
        OutlinedTextField(respuesta, { if (it.length <= 500) respuesta = it }, Modifier.fillMaxWidth(), minLines = 3,
            label = { Text(if (apela) "Qué corregiste, o por qué apelas" else "Qué corregiste") },
            supportingText = { Text("Si falta una foto, adjúntala antes de reenviar.") })
        Button({ vm.reenviar(a.id, respuesta) { respuesta = "" } }, Modifier.fillMaxWidth().height(50.dp),
            enabled = !vm.ocupado && respuesta.isNotBlank()) { Text("Reenviar a revisión") }
    }
}

@Composable
private fun Paso(d: Decision) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(d.resultado, fontWeight = FontWeight.Medium)
        Text("${d.verificador}, ${d.fecha}", style = MaterialTheme.typography.bodySmall, color = TintaSuave)
        if (d.observacion.isNotBlank()) Text(d.observacion, style = MaterialTheme.typography.bodyMedium)
        if (d.respuesta.isNotBlank()) Text("Respuesta (${d.respondidaEl}): ${d.respuesta}", style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun ConfirmarFoto(vm: AppViewModel, id: Int, uri: String, cerrar: () -> Unit) {
    var foto by remember(uri) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(uri) { foto = vm.leerFoto(Uri.parse(uri)); if (foto == null) cerrar() }
    AlertDialog(
        onDismissRequest = { },   // solo se cierra con los botones: un toque afuera no pierde la foto
        title = { Text("¿Enviar esta foto?") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                val f = foto
                if (f == null) Box(Modifier.fillMaxWidth().height(120.dp), Alignment.Center) { CircularProgressIndicator() }
                else Image(f.asImageBitmap(), "Foto elegida", Modifier.fillMaxWidth().heightIn(max = 360.dp), contentScale = ContentScale.Fit)
                vm.mensaje?.let { Text(it, color = RojoOscuro) }   // el aviso normal queda tapado por esta ventana
            }
        },
        confirmButton = {
            Button({ foto?.let { vm.enviarFoto(id, it, cerrar) } }, enabled = foto != null && !vm.ocupado) {
                if (vm.ocupado) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp) else Text("Enviar")
            }
        },
        dismissButton = { TextButton(cerrar, enabled = !vm.ocupado) { Text("Cancelar") } },
    )
}
