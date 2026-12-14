package cl.inacap.sgrmunicipal

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import cl.inacap.sgrmunicipal.ui.DetalleScreen
import cl.inacap.sgrmunicipal.ui.ListaScreen
import cl.inacap.sgrmunicipal.ui.LoginScreen
import cl.inacap.sgrmunicipal.ui.Tema

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT))  // íconos claros sobre la barra roja
        setContent {
            Tema {
                // Se guarda el id: al volver de la cámara, Android puede haber recreado la pantalla.
                var abierta by rememberSaveable { mutableStateOf<Int?>(null) }
                LaunchedEffect(vm.sesion) { if (vm.sesion == null) abierta = null }
                val id = abierta
                when {
                    vm.sesion == null -> LoginScreen(vm)
                    id != null -> {
                        BackHandler { abierta = null }
                        DetalleScreen(vm, id, volver = { abierta = null })
                    }
                    else -> ListaScreen(vm, abrir = { abierta = it })
                }
            }
        }
    }
}
