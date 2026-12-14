package cl.inacap.sgrmunicipal.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ExitToApp
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import cl.inacap.sgrmunicipal.AppViewModel
import cl.inacap.sgrmunicipal.data.Actividad
import cl.inacap.sgrmunicipal.data.Filtro
import cl.inacap.sgrmunicipal.data.fechaCorta

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ListaScreen(vm: AppViewModel, abrir: (Int) -> Unit) {
    var saliendo by remember { mutableStateOf(false) }
    LifecycleResumeEffect(Unit) { vm.cargarLista(); onPauseOrDispose { } }   // al volver, muestra lo último

    Scaffold(
        containerColor = Fondo,
        snackbarHost = { SnackbarHost(avisos(vm)) },
        topBar = {
            TopAppBar(colors = coloresBarra(), title = {
                Column {
                    Text("Mis actividades", style = MaterialTheme.typography.titleLarge)
                    Text(vm.sesion?.let { "${it.nombre} · ${it.rol}" }.orEmpty(), style = MaterialTheme.typography.bodySmall,
                        color = Color(0xFFF1DAD8), maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }, actions = {
                IconButton({ vm.cargarLista() }) { Icon(Icons.Default.Refresh, "Actualizar") }
                IconButton({ saliendo = true }) { Icon(Icons.AutoMirrored.Filled.ExitToApp, "Cerrar sesión") }
            })
        },
    ) { margen ->
        Column(Modifier.padding(margen).fillMaxSize()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
                Arrangement.spacedBy(8.dp)) {
                Filtro.entries.forEach { f ->
                    FilterChip(selected = f == vm.filtro, onClick = { vm.filtrar(f) }, label = { Text(f.texto) })
                }
            }
            Box(Modifier.fillMaxWidth().height(4.dp)) {
                if (vm.actualizando && vm.lista != null) LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            val lista = vm.lista
            val error = vm.errorLista
            when {
                error != null -> Aviso(error) { vm.cargarLista() }
                lista == null -> Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }
                lista.isEmpty() -> Aviso(
                    if (vm.filtro == Filtro.TODAS) "Aún no tienes actividades a tu cargo. Se registran desde la página web."
                    else "No tienes actividades en «${vm.filtro.texto}».")
                else -> LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp, 8.dp, 16.dp, 24.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(lista, key = { it.id }) { Tarjeta(it) { abrir(it.id) } }
                }
            }
        }
    }

    if (saliendo) AlertDialog(
        onDismissRequest = { saliendo = false },
        title = { Text("¿Cerrar sesión?") },
        text = { Text("Tendrás que ingresar tu contraseña para volver a entrar.") },
        confirmButton = { TextButton({ saliendo = false; vm.salir() }) { Text("Cerrar sesión") } },
        dismissButton = { TextButton({ saliendo = false }) { Text("Cancelar") } },
    )
}

@Composable
private fun Tarjeta(a: Actividad, abrir: () -> Unit) {
    Card(abrir, Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp), border = BorderStroke(1.dp, Borde),
        colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(Modifier.padding(16.dp), Arrangement.spacedBy(6.dp)) {
            Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                Text(a.codigo, color = TintaSuave, style = MaterialTheme.typography.labelLarge)
                Etiqueta(a.situacion)
            }
            Text(a.descripcion, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(listOf(a.item, when {
                a.pendiente -> "Plazo: ${fechaCorta(a.plazo)}"
                a.plazoRespuesta != null -> "Plazo para responder: ${fechaCorta(a.plazoRespuesta)}"
                else -> fechaCorta(a.fecha)
            }).filter { it.isNotBlank() }.joinToString(" · "), color = TintaSuave, style = MaterialTheme.typography.bodySmall)
        }
    }
}
