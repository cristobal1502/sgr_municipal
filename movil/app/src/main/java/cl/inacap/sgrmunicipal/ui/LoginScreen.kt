package cl.inacap.sgrmunicipal.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import cl.inacap.sgrmunicipal.AppViewModel

@Composable
fun LoginScreen(vm: AppViewModel) {
    var usuario by rememberSaveable { mutableStateOf("") }
    var clave by remember { mutableStateOf("") }   // la clave no se guarda en el estado de la pantalla
    val listo = !vm.ocupado && usuario.isNotBlank() && clave.isNotEmpty()
    val entrar = { if (listo) vm.entrar(usuario, clave) }

    Scaffold(snackbarHost = { SnackbarHost(avisos(vm), Modifier.imePadding()) }) { margen ->
        Column(Modifier.fillMaxSize().padding(bottom = margen.calculateBottomPadding()).imePadding()
            .verticalScroll(rememberScrollState())) {
            Column(Modifier.fillMaxWidth().background(RojoOscuro).statusBarsPadding()
                .padding(start = 24.dp, top = 48.dp, end = 24.dp, bottom = 32.dp)) {
                Text("SGR Municipal", color = Color.White, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                Text("Municipalidad de La Serena", color = Color(0xFFF1DAD8), style = MaterialTheme.typography.bodyLarge)
            }
            Column(Modifier.padding(24.dp), Arrangement.spacedBy(16.dp)) {
                Text("Ingresa con tu cuenta del SGR", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(usuario, { usuario = it }, Modifier.fillMaxWidth(), label = { Text("Usuario") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Email, imeAction = ImeAction.Next))
                OutlinedTextField(clave, { clave = it }, Modifier.fillMaxWidth(), label = { Text("Contraseña") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions(onDone = { entrar() }))
                Button({ entrar() }, Modifier.fillMaxWidth().height(50.dp), enabled = listo) {
                    if (vm.ocupado) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp) else Text("Iniciar sesión")
                }
                Text("¿Olvidaste tu contraseña? Recupérala desde la página web.", color = TintaSuave,
                    style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}
