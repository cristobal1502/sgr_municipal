package cl.inacap.sgrmunicipal.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import cl.inacap.sgrmunicipal.AppViewModel
import cl.inacap.sgrmunicipal.data.Situacion

// La misma paleta de la web (static/css/styles.css).
val Rojo = Color(0xFFC41230)
val RojoOscuro = Color(0xFF8B1D19)
val Tinta = Color(0xFF241615)
val TintaSuave = Color(0xFF6B5654)
val Borde = Color(0xFFE3DAD9)
val Fondo = Color(0xFFF5F3F2)

private val Colores = lightColorScheme(
    primary = Rojo, onPrimary = Color.White,
    primaryContainer = Color(0xFFFBE1DF), onPrimaryContainer = RojoOscuro,
    secondary = TintaSuave, secondaryContainer = Color(0xFFFBE1DF), onSecondaryContainer = RojoOscuro,
    background = Fondo, onBackground = Tinta,
    surface = Color.White, onSurface = Tinta, onSurfaceVariant = TintaSuave,
    surfaceContainerHigh = Color.White, surfaceContainerLow = Color.White,
    outline = Color(0xFFCBBDBB), outlineVariant = Borde,
)

/** Siempre claro: se usa en terreno, a plena luz. */
@Composable
fun Tema(content: @Composable () -> Unit) = MaterialTheme(colorScheme = Colores, content = content)

/** Barra de avisos conectada a vm.mensaje. */
@Composable
fun avisos(vm: AppViewModel): SnackbarHostState {
    val barra = remember { SnackbarHostState() }
    LaunchedEffect(vm.mensaje) {
        vm.mensaje?.let { barra.showSnackbar(it); vm.mensaje = null }
    }
    return barra
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun coloresBarra() = TopAppBarDefaults.topAppBarColors(
    containerColor = RojoOscuro, titleContentColor = Color.White,
    navigationIconContentColor = Color.White, actionIconContentColor = Color.White,
)

/** Fondo y texto de cada situación: ámbar = le toca al funcionario, gris = esperar, verde = listo, rojo = problema. */
private fun tonos(s: Situacion): Pair<Color, Color> = when (s) {
    Situacion.APROBADA -> Color(0xFFDDF0E0) to Color(0xFF1B5E20)
    Situacion.VENCIDA, Situacion.RECHAZADA -> Color(0xFFFBE1DF) to RojoOscuro
    Situacion.FALTA_EVIDENCIA, Situacion.CORREGIR -> Color(0xFFFFECCC) to Color(0xFF7A4100)
    else -> Color(0xFFEDE7E6) to Color(0xFF4D3E3C)
}

@Composable
fun Etiqueta(s: Situacion) {
    val (fondo, texto) = tonos(s)
    Text(s.texto, color = texto, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
        modifier = Modifier.background(fondo, RoundedCornerShape(4.dp)).padding(horizontal = 8.dp, vertical = 4.dp))
}

@Composable
fun Aviso(texto: String, reintentar: (() -> Unit)? = null) {
    Column(Modifier.fillMaxSize().padding(32.dp), Arrangement.Center, Alignment.CenterHorizontally) {
        Text(texto, color = TintaSuave, textAlign = TextAlign.Center)
        if (reintentar != null) OutlinedButton(reintentar, Modifier.padding(top = 16.dp)) { Text("Reintentar") }
    }
}
