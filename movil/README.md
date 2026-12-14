# App móvil SGR Municipal

App Android (Kotlin + Jetpack Compose) para el trabajo en terreno. El funcionario inicia sesión, ve sus actividades,
marca un compromiso como realizado, adjunta la foto y sigue la revisión; si le piden una corrección, la responde.
Registrar atenciones y validar evidencias se hace en la web.

Usa la API REST del sistema (`/api/v1/`) con token. No guarda la contraseña en el teléfono.

## Compilar

Requiere Android Studio (Android 9 o superior en el teléfono). Desde esta carpeta:

    ./gradlew installDebug                                          # contra el servidor en AWS
    ./gradlew installDebug -Psgr.servidor=http://10.0.2.2:8000      # emulador contra la copia local

Para la copia local, inicia Django con `ALLOWED_HOSTS=127.0.0.1,localhost,10.0.2.2`.

El APK queda en `app/build/outputs/apk/debug/`. Si cambia la dirección del servidor, hay que actualizarla en
`app/build.gradle.kts` y en `app/src/main/res/xml/network_security_config.xml`.
