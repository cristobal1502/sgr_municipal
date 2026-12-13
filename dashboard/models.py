from uuid import uuid4

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Delegacion(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    direccion = models.CharField(max_length=200)
    comuna = models.CharField(max_length=80)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'delegación'
        verbose_name_plural = 'delegaciones'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class Rol(models.Model):
    ALCANCES = [
        ('Propio', 'Propio'),
        ('Delegación', 'Delegación'),
        ('Todas las delegaciones', 'Todas las delegaciones'),
    ]
    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.TextField()
    permisos = models.JSONField(default=list)  # lista de textos, ver permisos.PERMISOS
    alcance = models.CharField(max_length=30, choices=ALCANCES)

    class Meta:
        ordering = ['id']
        verbose_name_plural = 'roles'

    def __str__(self):
        return self.nombre


class Perfil(models.Model):
    """Datos del sistema para cada usuario de Django (rol, delegaciones, preferencias).
    Comparte la clave primaria con auth.User, así Perfil.pk == User.pk."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                primary_key=True, related_name='perfil')
    rol = models.ForeignKey(Rol, on_delete=models.PROTECT, related_name='perfiles')
    delegaciones = models.ManyToManyField(Delegacion, related_name='perfiles', blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    pref_vencidos = models.BooleanField(default=True)
    pref_evidencias = models.BooleanField(default=True)
    pref_resumen = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = 'perfiles'

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} ({self.rol})'


class ItemMeta(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField()
    meta_trimestral = models.PositiveSmallIntegerField(default=30)  # puntos esperados por funcionario en el trimestre
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'ítem / meta'
        verbose_name_plural = 'ítems y metas'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class Trimestre(models.Model):
    """Trimestre de medición, común a todas las delegaciones. Sus fechas salen del año y el número
    (matriz.rango_trimestre), así dos trimestres no se pueden cruzar."""
    anio = models.PositiveSmallIntegerField()
    numero = models.PositiveSmallIntegerField()  # 1 a 4
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='trimestres_creados')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-anio', '-numero']
        constraints = [
            models.UniqueConstraint(fields=['anio', 'numero'], name='trimestre_unico'),
            models.CheckConstraint(condition=models.Q(numero__gte=1, numero__lte=4), name='trimestre_entre_1_y_4'),
        ]

    def __str__(self):
        return f'Q{self.numero} {self.anio}'


class TipoAtencion(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField()
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'tipo de atención'
        verbose_name_plural = 'tipos de atención'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class SubAtencion(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    tipo = models.ForeignKey(TipoAtencion, on_delete=models.PROTECT, related_name='subatenciones')
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'sub atención'
        verbose_name_plural = 'sub atenciones'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class Atencion(models.Model):
    CIUDADANA = 'Atención ciudadana'
    OTRA_GESTION = 'Otra gestión'   # el solicitante es el propio Delegado: no cuenta como atención ciudadana
    CLASIFICACIONES = [(CIUDADANA, CIUDADANA), (OTRA_GESTION, OTRA_GESTION)]
    MAX_POR_DIA = 7                 # actividades por funcionario en un mismo día
    PREPARACION = 'Preparación'     # tareas previas (correos, coordinar, invitar): se anotan, no suman
    EJECUTADA = 'Ejecutada'         # acción realizada: suma puntaje cuando se aprueba su evidencia
    ESTADOS = [(PREPARACION, PREPARACION), (EJECUTADA, EJECUTADA)]
    PERSONA = 'Persona natural'
    ORGANIZACION = 'Organización'
    BENEFICIARIOS = [(PERSONA, PERSONA), (ORGANIZACION, ORGANIZACION)]
    # Etapas del tubo de trabajo. «Realizado» equivale a Ejecutada.
    # «Vencido» no se guarda: es una etapa no realizada cuyo plazo ya pasó.
    INGRESADO, PENDIENTE, EN_PROCESO, REALIZADO = 'Ingresado', 'Pendiente', 'En proceso', 'Realizado'
    ETAPAS = [(e, e) for e in (INGRESADO, PENDIENTE, EN_PROCESO, REALIZADO)]
    # Validación de la evidencia. No es una etapa del tubo: la actividad ya está realizada y un verificador
    # confirma que se hizo. Vacío = no requiere validación (en preparación, otra gestión o datos sin ítem).
    POR_VALIDAR, APROBADA = 'Por validar', 'Aprobada'
    CORRECCION, RECHAZADA = 'Corrección solicitada', 'Rechazada'
    VALIDACIONES = [(v, v) for v in (POR_VALIDAR, APROBADA, CORRECCION, RECHAZADA)]
    PLAZO_DIAS = 7  # plazo por defecto del compromiso, desde la fecha de la actividad

    codigo = models.CharField(max_length=20, unique=True)
    solicitante = models.CharField(max_length=150)
    telefono = models.CharField(max_length=30, blank=True, default='')  # teléfono del vecino
    rut = models.CharField(max_length=12, blank=True, default='')       # RUT del vecino (opcional), formato 12.345.678-9
    clasificacion = models.CharField(max_length=30, choices=CLASIFICACIONES, default=CIUDADANA)
    item = models.ForeignKey(ItemMeta, on_delete=models.PROTECT, related_name='atenciones', null=True, blank=True)
    estado = models.CharField(max_length=20, choices=ESTADOS, default=EJECUTADA)
    ejecutada_el = models.DateField(null=True, blank=True)  # fecha en que se realizó (define el mes del puntaje)
    puntaje = models.PositiveSmallIntegerField(default=0)    # 1 si sumó a la matriz, 0 si no
    tope_alcanzado = models.BooleanField(default=False)      # no sumó porque el ítem ya estaba en 120%
    validacion = models.CharField(max_length=25, choices=VALIDACIONES, blank=True, default='')
    beneficiario = models.CharField(max_length=20, choices=BENEFICIARIOS, default=PERSONA)
    organizacion = models.ForeignKey('OrganizacionComunitaria', on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='atenciones')
    etapa = models.CharField(max_length=20, choices=ETAPAS, default=INGRESADO)  # columna del tubo
    fecha_compromiso = models.DateField(null=True, blank=True)  # plazo para cerrar el compromiso
    tipo = models.ForeignKey(TipoAtencion, on_delete=models.PROTECT, related_name='atenciones')
    subatencion = models.ForeignKey(SubAtencion, on_delete=models.PROTECT, related_name='atenciones')
    descripcion = models.TextField()
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='atenciones')
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name='atenciones_a_cargo')
    fecha = models.DateField()
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='atenciones_creadas')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        verbose_name = 'atención'
        verbose_name_plural = 'atenciones'

    def __str__(self):
        return f'{self.codigo} · {self.solicitante}'


def ruta_evidencia(evidencia, nombre):
    """Nombre al azar: el original se guarda aparte y no llega al disco."""
    return f'evidencias/{evidencia.atencion.codigo}/{uuid4().hex}.{evidencia.tipo}'


class Evidencia(models.Model):
    """Foto o documento que respalda una actividad realizada. El código se genera una sola vez."""
    JPG, PNG, PDF = 'jpg', 'png', 'pdf'
    TIPOS = [(JPG, 'Imagen JPG'), (PNG, 'Imagen PNG'), (PDF, 'Documento PDF')]

    codigo = models.CharField(max_length=20, unique=True, null=True, editable=False)
    atencion = models.ForeignKey(Atencion, on_delete=models.CASCADE, related_name='evidencias')
    archivo = models.FileField(upload_to=ruta_evidencia)
    nombre_original = models.CharField(max_length=150)
    tipo = models.CharField(max_length=5, choices=TIPOS)
    tamano = models.PositiveIntegerField()  # bytes
    subida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                   related_name='evidencias_subidas')
    subida_el = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.codigo:  # sale del id: único, y no se reutiliza aunque la evidencia se quite
            self.codigo = f'EV-{self.pk:05d}'
            type(self).objects.filter(pk=self.pk).update(codigo=self.codigo)

    def __str__(self):
        return f'{self.codigo} · {self.atencion.codigo}'


@receiver(post_delete, sender=Evidencia)
def borrar_archivo(sender, instance, **kwargs):
    transaction.on_commit(lambda: instance.archivo.delete(save=False))


class Validacion(models.Model):
    """Historial de decisiones del verificador sobre una actividad. La decisión no se edita ni se borra.
    Si no fue aprobada, aquí mismo queda la respuesta del funcionario al reenviarla (una por decisión)."""
    DIAS_RESPUESTA = 5  # días hábiles para corregir o apelar, sin contar el día de la decisión
    RESULTADOS = [(v, v) for v in (Atencion.APROBADA, Atencion.CORRECCION, Atencion.RECHAZADA)]

    atencion = models.ForeignKey(Atencion, on_delete=models.CASCADE, related_name='validaciones')
    # Nulo solo en las actividades que ya tenían su punto antes de que existiera la validación.
    verificador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                                    related_name='validaciones_hechas')
    resultado = models.CharField(max_length=25, choices=RESULTADOS)
    observacion = models.CharField(max_length=500, blank=True, default='')
    fecha = models.DateTimeField(auto_now_add=True)
    respuesta = models.CharField(max_length=500, blank=True, default='')
    respondida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                       related_name='apelaciones')
    respondida_el = models.DateTimeField(null=True, blank=True)
    descripcion_anterior = models.TextField(blank=True, default='')  # si al corregir cambió la descripción

    class Meta:
        ordering = ['-id']
        verbose_name = 'validación'
        verbose_name_plural = 'validaciones'

    def __str__(self):
        return f'{self.atencion.codigo} · {self.resultado}'


class CasoSocial(models.Model):
    """Persona usuaria con su historial de gestiones (máximo 3, RF-015)."""
    MAX_GESTIONES = 3

    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=150)
    rut = models.CharField(max_length=12, unique=True)  # guardado con formato 12.345.678-9
    telefono = models.CharField(max_length=30, blank=True)
    sector = models.CharField(max_length=120)
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='casos')
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='casos_creados')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        verbose_name = 'caso social'
        verbose_name_plural = 'casos sociales'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class GestionSocial(models.Model):
    """Una gestión (atención) dentro de un caso social. Se numera 1, 2 y 3."""
    caso = models.ForeignKey(CasoSocial, on_delete=models.CASCADE, related_name='gestiones')
    numero = models.PositiveSmallIntegerField()
    tipo = models.ForeignKey(TipoAtencion, on_delete=models.PROTECT, related_name='gestiones')
    detalle = models.TextField()
    fecha = models.DateField()
    atendido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name='gestiones_atendidas')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['caso', 'numero']
        verbose_name = 'gestión social'
        verbose_name_plural = 'gestiones sociales'
        constraints = [
            models.UniqueConstraint(fields=['caso', 'numero'], name='gestion_numero_unico_por_caso'),
            models.CheckConstraint(condition=models.Q(numero__gte=1, numero__lte=3),
                                   name='gestion_numero_entre_1_y_3'),
        ]

    def __str__(self):
        return f'{self.caso.codigo} · gestión {self.numero}'


class OrganizacionComunitaria(models.Model):
    """Juntas de vecinos (territoriales) y organizaciones funcionales del sector."""
    TERRITORIAL = 'Territorial (Junta de Vecinos)'
    FUNCIONAL = 'Funcional'
    TIPOS = [(TERRITORIAL, TERRITORIAL), (FUNCIONAL, FUNCIONAL)]
    # Subfamilias de las organizaciones funcionales (grupos unidos por un interés común)
    SUBCATEGORIAS = [
        'Club de Adulto Mayor',
        'Organización Deportiva',
        'Centro de Madres, Cultural o Agrupación Juvenil',
        'Comité de Vecinos, Allegados o Seguridad',
    ]
    VERIFICADO = 'Verificado'
    PENDIENTE = 'Pendiente de revisión'
    VERIFICACIONES = [(VERIFICADO, VERIFICADO), (PENDIENTE, PENDIENTE)]

    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=150)
    tipo = models.CharField(max_length=40, choices=TIPOS)
    subcategoria = models.CharField(max_length=60, blank=True, choices=[(s, s) for s in SUBCATEGORIAS])
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='organizaciones')
    sector = models.CharField(max_length=120)
    # Directiva: el presidente(a) es obligatorio, con nombre, RUT (12.345.678-9) y teléfono.
    # Los demás cargos son opcionales y de nombre libre (modelo Dirigente).
    # Los RUT no se repiten dentro de la organización; una persona sí puede
    # ser dirigente de dos organizaciones distintas.
    presidente_nombre = models.CharField(max_length=150, blank=True)
    presidente_rut = models.CharField(max_length=12, blank=True, db_index=True)
    presidente_telefono = models.CharField(max_length=30, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    verificacion = models.CharField(max_length=30, choices=VERIFICACIONES, default=PENDIENTE)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'organización comunitaria'
        verbose_name_plural = 'organizaciones comunitarias'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'


class Dirigente(models.Model):
    """Cargo adicional de la directiva (tesorero, secretario, director, ...). El nombre del cargo
    es libre; el RUT y el teléfono son opcionales."""
    MAXIMO = 4  # por organización, sin contar al presidente(a)

    organizacion = models.ForeignKey(OrganizacionComunitaria, on_delete=models.CASCADE, related_name='dirigentes')
    cargo = models.CharField(max_length=60)
    nombre = models.CharField(max_length=150)
    rut = models.CharField(max_length=12, blank=True, db_index=True)
    telefono = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f'{self.cargo}: {self.nombre}'


class Ausencia(models.Model):
    """Vacaciones, licencias o días libres de un funcionario. Las ingresa el Delegado y
    rebajan la meta del mes en proporción a los días hábiles ausentes."""
    TIPOS = ['Vacaciones', 'Licencia médica', 'Día libre / administrativo']

    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ausencias')
    tipo = models.CharField(max_length=40, choices=[(t, t) for t in TIPOS])
    desde = models.DateField()
    hasta = models.DateField()
    observacion = models.CharField(max_length=200, blank=True)
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       related_name='ausencias_registradas')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-desde', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(hasta__gte=models.F('desde')),
                                              name='ausencia_rango_valido')]

    def __str__(self):
        return f'{self.funcionario} · {self.tipo} {self.desde}–{self.hasta}'


class Felicitacion(models.Model):
    """Felicitación a un funcionario. Solo la ingresa el Delegado y exige un respaldo formal."""
    RESPALDOS = ['Carta firmada', 'Correo electrónico formal', 'Oficio o memorándum',
                 'Libro de reclamos y felicitaciones']

    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='felicitaciones')
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='felicitaciones')
    fecha = models.DateField()
    emisor = models.CharField(max_length=150)          # quién felicita (vecino, junta de vecinos, institución)
    motivo = models.TextField()
    respaldo_tipo = models.CharField(max_length=40, choices=[(r, r) for r in RESPALDOS])
    respaldo_referencia = models.CharField(max_length=120)  # folio, N° de oficio, asunto y fecha del correo...
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       related_name='felicitaciones_registradas')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha', '-id']
        verbose_name = 'felicitación'
        verbose_name_plural = 'felicitaciones'

    def __str__(self):
        return f'{self.funcionario} · {self.fecha}'


class Reclamo(models.Model):
    """Reclamo de un vecino contra un funcionario. Solo lo ingresa el Delegado, con respaldo formal,
    y descuenta puntos del ítem indicado en el trimestre de su fecha."""
    MAX_DESCUENTO = 5

    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reclamos')
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='reclamos')
    item = models.ForeignKey(ItemMeta, on_delete=models.PROTECT, related_name='reclamos')
    fecha = models.DateField()
    reclamante = models.CharField(max_length=150)       # quién reclama (vecino, junta de vecinos, institución)
    motivo = models.TextField()
    respaldo_tipo = models.CharField(max_length=40)     # mismos tipos de respaldo formal que las felicitaciones
    respaldo_referencia = models.CharField(max_length=120)
    puntos = models.PositiveSmallIntegerField(default=1)  # puntos que descuenta (1 a 5)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       related_name='reclamos_registrados')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(puntos__gte=1, puntos__lte=5),
                                              name='reclamo_descuento_entre_1_y_5')]

    def __str__(self):
        return f'{self.funcionario} · {self.fecha} · −{self.puntos}'
