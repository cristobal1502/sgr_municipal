"""Evidencias y validación de las actividades realizadas.

  1. El funcionario marca la actividad como realizada y adjunta su respaldo (foto o PDF).
  2. Un verificador —que no sea parte de esa actividad— la aprueba, pide corrección o la rechaza.
  3. El punto se suma al aprobar.
  4. Si no la aprueba, el funcionario tiene 5 días hábiles para corregir o apelar: explica qué cambió (o por qué
     no está de acuerdo), adjunta lo que falte y la reenvía. Vuelve a quedar por validar.

Las reglas están en funciones sin 'request' para que las use también la API REST (sgrApi).
"""
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import matriz as M
from . import permisos as P
from .api import (
    ErrorApi, api_login_requerido, atenciones_visibles, con_errores, es_a_cargo, exigir, leer_json, limite_respuesta,
    plazo_respuesta, puede_mover_tubo, serializar_atencion,
)
from .models import Atencion, Evidencia, Validacion

MAX_MB = 10
MAX_ARCHIVOS = 10
MAX_OBSERVACION = 500
# El tipo se decide por los primeros bytes del archivo, no por su nombre ni por lo que diga el navegador.
FIRMAS = [(b'\xff\xd8\xff', Evidencia.JPG), (b'\x89PNG\r\n\x1a\n', Evidencia.PNG), (b'%PDF-', Evidencia.PDF)]
CONTENIDO = {Evidencia.JPG: 'image/jpeg', Evidencia.PNG: 'image/png', Evidencia.PDF: 'application/pdf'}

# Filtros de la pantalla de validación. «Por validar» se separa según si ya hay algo que revisar.
SIN_EVIDENCIA = 'Sin evidencia'


# ------------------------------------------------------------------ reglas
def obtener_visible(user, pk):
    atencion = atenciones_visibles(user).filter(pk=pk).first()
    if atencion is None:
        raise ErrorApi('no_encontrado', status=404)
    return atencion


def motivo_no_valida(user, atencion):
    """Por qué este usuario no puede decidir sobre la actividad ('' si puede). Nadie valida su propio trabajo."""
    if not P.tiene_permiso(user, P.PERM_VALIDAR):
        return 'prohibido'
    if (user.pk in (atencion.responsable_id, atencion.creado_por_id)
            or atencion.evidencias.filter(subida_por=user).exists()):
        return 'validacion_propia'
    return ''


POR_CORREGIR = (Atencion.CORRECCION, Atencion.RECHAZADA)


def plazo_vencido(atencion):
    plazo = plazo_respuesta(atencion)
    return plazo is not None and plazo < timezone.localdate()


def recibe_evidencia(atencion):
    return atencion.validacion == Atencion.POR_VALIDAR or (
        atencion.validacion in POR_CORREGIR and not plazo_vencido(atencion))


def puede_reenviar(user, atencion):
    """Corrige o apela quien hizo la actividad o quien la registró, dentro del plazo."""
    return atencion.validacion in POR_CORREGIR and es_a_cargo(user, atencion) and not plazo_vencido(atencion)


def tipo_de_archivo(archivo):
    archivo.seek(0)
    inicio = archivo.read(16)
    archivo.seek(0)
    for firma, tipo in FIRMAS:
        if inicio.startswith(firma):
            return tipo
    raise ErrorApi('archivo_formato', 'archivo', 'JPG, PNG o PDF')


def agregar_evidencia(pk, archivo, user):
    """Adjunta un archivo. Si la actividad está en corrección o rechazada, además hay que reenviarla."""
    if not archivo or not archivo.size:
        raise ErrorApi('campo_vacio', 'archivo')
    if archivo.size > MAX_MB * 1024 * 1024:
        raise ErrorApi('archivo_grande', 'archivo', str(MAX_MB))
    tipo = tipo_de_archivo(archivo)
    with transaction.atomic():
        atencion = Atencion.objects.select_for_update().get(pk=pk)
        if atencion.estado != Atencion.EJECUTADA:
            raise ErrorApi('no_realizada', status=409)
        if plazo_vencido(atencion):
            raise ErrorApi('plazo_vencido', detalle=plazo_respuesta(atencion).isoformat(), status=409)
        if not recibe_evidencia(atencion):
            raise ErrorApi('ya_validada' if atencion.validacion else 'no_requiere_validacion', status=409)
        if atencion.evidencias.count() >= MAX_ARCHIVOS:
            raise ErrorApi('archivo_maximo', 'archivo', str(MAX_ARCHIVOS), status=409)
        return Evidencia.objects.create(
            atencion=atencion, archivo=archivo, nombre_original=archivo.name[-150:], tipo=tipo,
            tamano=archivo.size, subida_por=user)


def puede_quitar(user, evidencia, atencion, ultima):
    """Solo quien la subió, y mientras ningún verificador haya decidido con ella a la vista."""
    return (evidencia.subida_por_id == user.pk and recibe_evidencia(atencion)
            and (ultima is None or evidencia.subida_el > ultima.fecha))


def quitar_evidencia(evidencia_pk, user):
    with transaction.atomic():
        evidencia = Evidencia.objects.get(pk=evidencia_pk)
        atencion = Atencion.objects.select_for_update().get(pk=evidencia.atencion_id)
        if not puede_quitar(user, evidencia, atencion, atencion.validaciones.first()):
            raise ErrorApi('evidencia_revisada', status=409)
        evidencia.delete()


def _texto(valor, campo, maximo=MAX_OBSERVACION):
    valor = valor.strip() if isinstance(valor, str) else ''
    if len(valor) > maximo:
        raise ErrorApi('texto_largo', campo, str(maximo))
    return valor


def reenviar(pk, user, respuesta, descripcion=None):
    """El funcionario corrige lo observado o apela el rechazo, y la actividad vuelve a la bandeja.
    'respuesta' explica qué cambió; 'descripcion' es opcional y corrige la de la actividad."""
    respuesta = _texto(respuesta, 'respuesta')
    if not respuesta:
        raise ErrorApi('campo_vacio', 'respuesta')
    descripcion = _texto(descripcion, 'descripcion', 5000) if descripcion is not None else None
    if descripcion is not None and len(descripcion) < 10:
        raise ErrorApi('texto_corto', 'descripcion')
    with transaction.atomic():
        atencion = Atencion.objects.select_for_update().get(pk=pk)
        if atencion.validacion not in POR_CORREGIR:
            raise ErrorApi('nada_que_corregir', status=409)
        if plazo_vencido(atencion):
            raise ErrorApi('plazo_vencido', detalle=plazo_respuesta(atencion).isoformat(), status=409)
        if not puede_reenviar(user, atencion):
            raise ErrorApi('prohibido', status=403)
        if not atencion.evidencias.exists():
            raise ErrorApi('sin_evidencia', status=409)
        decision = atencion.validaciones.first()
        decision.respuesta, decision.respondida_por, decision.respondida_el = respuesta, user, timezone.now()
        if descripcion is not None and descripcion != atencion.descripcion:
            decision.descripcion_anterior, atencion.descripcion = atencion.descripcion, descripcion
        decision.save(update_fields=['respuesta', 'respondida_por', 'respondida_el', 'descripcion_anterior'])
        atencion.validacion = Atencion.POR_VALIDAR
        atencion.save(update_fields=['validacion', 'descripcion'])


def resolver(pk, user, resultado, observacion=''):
    """Decisión del verificador: queda en el historial y, al aprobar, se suma el punto.
    Una actividad ya aprobada solo se puede rechazar (se anula el punto). Devuelve la alerta del 120%."""
    if resultado not in dict(Validacion.RESULTADOS):
        raise ErrorApi('referencia_invalida', 'resultado')
    observacion = _texto(observacion, 'observacion')
    if resultado != Atencion.APROBADA and not observacion:
        raise ErrorApi('campo_vacio', 'observacion')
    with transaction.atomic():
        atencion = Atencion.objects.select_for_update().get(pk=pk)
        # Las aprobaciones de un mismo funcionario van de a una, para no pasarse del tope del 120%.
        User.objects.select_for_update().get(pk=atencion.responsable_id)
        motivo = motivo_no_valida(user, atencion)
        if motivo:
            raise ErrorApi(motivo, status=403)
        if not atencion.validacion:
            raise ErrorApi('no_requiere_validacion', status=409)
        anula = atencion.validacion == Atencion.APROBADA and resultado == Atencion.RECHAZADA
        if atencion.validacion != Atencion.POR_VALIDAR and not anula:
            raise ErrorApi('ya_validada', status=409)
        if resultado == Atencion.APROBADA and not atencion.evidencias.exists():
            raise ErrorApi('sin_evidencia', status=409)
        Validacion.objects.create(atencion=atencion, verificador=user, resultado=resultado, observacion=observacion)
        atencion.validacion = resultado
        alerta = M.asignar_puntaje(atencion)
        atencion.save(update_fields=['validacion', 'puntaje', 'tope_alcanzado'])
    return alerta


def exigir_sin_revisar(atencion):
    """Una actividad que un verificador ya revisó conserva su historial: no se borra."""
    if atencion.validacion == Atencion.APROBADA or atencion.validaciones.exists():
        raise ErrorApi('ya_validada', status=409)


def respuesta_archivo(evidencia):
    try:
        archivo = evidencia.archivo.open('rb')
    except FileNotFoundError:
        raise ErrorApi('archivo_perdido', status=404)
    respuesta = FileResponse(archivo, content_type=CONTENIDO[evidencia.tipo],
                             filename=f'{evidencia.codigo}.{evidencia.tipo}')
    respuesta['Cache-Control'] = 'private, no-store'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta


# ------------------------------------------------------------------ datos
def _cuando(momento):
    return timezone.localtime(momento).strftime('%d/%m/%Y %H:%M')


def serializar_evidencia(e):
    return {'id': e.pk, 'codigo': e.codigo, 'nombre': e.nombre_original, 'tipo': e.tipo, 'tamano': e.tamano,
            'subidaPor': P.nombre_visible(e.subida_por) if e.subida_por else 'Usuario eliminado',
            'subidaEl': _cuando(e.subida_el)}


def serializar_validacion(v):
    return {'resultado': v.resultado, 'observacion': v.observacion, 'fecha': _cuando(v.fecha),
            'verificador': P.nombre_visible(v.verificador) if v.verificador else 'Registro anterior',
            'respuesta': v.respuesta, 'descripcionAnterior': v.descripcion_anterior,
            'respondidaPor': P.nombre_visible(v.respondida_por) if v.respondida_por else '',
            'respondidaEl': _cuando(v.respondida_el) if v.respondida_el else ''}


def detalle(user, pk):
    """Todo lo que necesita la ventana de evidencias: archivos, historial y qué puede hacer este usuario."""
    atencion = obtener_visible(user, pk)
    historial = list(atencion.validaciones.select_related('verificador', 'respondida_por'))
    ultima = historial[0] if historial else None
    motivo = motivo_no_valida(user, atencion)
    return {
        'atencion': serializar_atencion(atencion, user),
        'evidencias': [{**serializar_evidencia(e), 'puedeQuitar': puede_quitar(user, e, atencion, ultima)}
                       for e in atencion.evidencias.select_related('subida_por')],
        'historial': [serializar_validacion(v) for v in historial],
        'puedeSubir': puede_mover_tubo(user) and recibe_evidencia(atencion),
        'puedeReenviar': puede_reenviar(user, atencion),
        'puedeValidar': not motivo and atencion.validacion == Atencion.POR_VALIDAR,
        'puedeAnular': not motivo and atencion.validacion == Atencion.APROBADA,
        'esVerificador': not motivo,  # si sube evidencia, dejará de poder validar esta actividad
        'esPropia': motivo == 'validacion_propia',
        'maxMb': MAX_MB,
    }


def pendientes(qs):
    """Actividades con evidencia esperando la decisión de un verificador."""
    return qs.filter(validacion=Atencion.POR_VALIDAR, evidencias__isnull=False).distinct()


def sin_evidencia(qs):
    return qs.filter(validacion=Atencion.POR_VALIDAR, evidencias__isnull=True)


def _con_plazo(qs):
    """Agrega 'en_plazo': si la última decisión todavía se puede corregir o apelar."""
    hoy = timezone.localdate()
    desde = hoy
    while True:  # la decisión más antigua que hoy sigue dentro del plazo
        anterior = desde - timedelta(days=1)
        inicio = timezone.make_aware(datetime.combine(anterior, time.min))
        if limite_respuesta(Validacion(fecha=inicio)) < hoy:
            break
        desde = anterior
    inicio = timezone.make_aware(datetime.combine(desde, time.min))
    return qs.annotate(en_plazo=Exists(Validacion.objects.filter(atencion=OuterRef('pk'), fecha__gte=inicio)))


def por_corregir(qs):
    """En corrección o rechazadas que todavía se pueden reenviar."""
    return _con_plazo(qs.filter(validacion__in=POR_CORREGIR)).filter(en_plazo=True)


def plazo_perdido(qs):
    return _con_plazo(qs.filter(validacion__in=POR_CORREGIR)).filter(en_plazo=False)


# Filtros de la pestaña «Historial de atenciones» (mismos nombres que en ingreso_atencion.js)
FILTROS_HISTORIAL = {
    'todas': lambda qs: qs,
    'pendientes': lambda qs: qs.filter(estado=Atencion.PREPARACION),
    'sin_evidencia': sin_evidencia,
    'por_corregir': por_corregir,
    'por_validar': pendientes,
    'aprobadas': lambda qs: qs.filter(validacion=Atencion.APROBADA),
    'plazo_vencido': plazo_perdido,
}
HISTORIAL_POR_PAGINA = 10


def leer_filtro(params):
    filtro = params.get('filtro') or 'todas'
    if filtro not in FILTROS_HISTORIAL:
        raise ErrorApi('referencia_invalida', 'filtro')
    return filtro


def solo_mias(qs, user, params):
    return qs.filter(responsable=user) if params.get('mias') == '1' else qs


def filtrar(qs, user, params):
    """Los mismos filtros del historial, para la API REST (la usa la app móvil)."""
    return FILTROS_HISTORIAL[leer_filtro(params)](solo_mias(qs, user, params))


# ------------------------------------------------------------------ API web
@api_login_requerido
@con_errores
@require_http_methods(['GET'])
def lista(request):
    """Bandeja del verificador. Filtros: estado (uno de VALIDACIONES o 'Sin evidencia'), delegacion y q."""
    exigir(request, P.PERM_VALIDAR)
    qs = atenciones_visibles(request.user).exclude(validacion='')
    delegacion = request.GET.get('delegacion') or ''
    if delegacion.isdigit():
        qs = qs.filter(delegacion_id=int(delegacion))
    for palabra in (request.GET.get('q') or '').split()[:6]:
        qs = qs.filter(Q(codigo__icontains=palabra) | Q(descripcion__icontains=palabra)
                       | Q(responsable__first_name__icontains=palabra) | Q(responsable__last_name__icontains=palabra)
                       | Q(pk__in=Evidencia.objects.filter(codigo__iexact=palabra).values('atencion')))
    conteo = {v: 0 for v, _ in Atencion.VALIDACIONES}
    conteo.update(qs.order_by().values('validacion').annotate(n=Count('pk')).values_list('validacion', 'n'))
    conteo[Atencion.POR_VALIDAR] = pendientes(qs).count()
    conteo[SIN_EVIDENCIA] = sin_evidencia(qs).count()

    estado = request.GET.get('estado') or Atencion.POR_VALIDAR
    if estado == Atencion.POR_VALIDAR:
        qs = pendientes(qs)
    elif estado == SIN_EVIDENCIA:
        qs = sin_evidencia(qs)
    elif estado in conteo:
        qs = qs.filter(validacion=estado)
    else:
        raise ErrorApi('referencia_invalida', 'estado')
    qs = qs.order_by('ejecutada_el', 'id')  # primero lo que lleva más tiempo esperando
    return JsonResponse({'actividades': [serializar_atencion(a, request.user) for a in qs[:500]], 'conteo': conteo})


@api_login_requerido
@con_errores
@require_http_methods(['GET'])
def historial(request):
    """Pestaña «Historial de atenciones»: las visibles para el usuario, por filtro y página.
    Con mias=1, solo aquellas en que es el responsable."""
    qs = atenciones_visibles(request.user)
    filtro = leer_filtro(request.GET)
    qs = solo_mias(qs, request.user, request.GET)
    conteo = {nombre: f(qs).count() for nombre, f in FILTROS_HISTORIAL.items()}
    total = conteo[filtro]
    paginas = max(1, -(-total // HISTORIAL_POR_PAGINA))
    pagina = request.GET.get('pagina') or '1'
    pagina = min(max(1, int(pagina)) if pagina.isdecimal() else 1, paginas)
    inicio = (pagina - 1) * HISTORIAL_POR_PAGINA
    qs = FILTROS_HISTORIAL[filtro](qs).order_by('-fecha', '-id')
    return JsonResponse({'resultados': [serializar_atencion(a, request.user) for a in qs[inicio:inicio + HISTORIAL_POR_PAGINA]],
                         'total': total, 'pagina': pagina, 'paginas': paginas, 'conteo': conteo})


@api_login_requerido
@con_errores
@require_http_methods(['POST'])
def reenviar_revision(request, pk):
    """Corrección o apelación del funcionario: {respuesta, descripcion (opcional)}."""
    obtener_visible(request.user, pk)
    datos = leer_json(request)
    reenviar(pk, request.user, datos.get('respuesta'), datos.get('descripcion'))
    return JsonResponse(detalle(request.user, pk))


@api_login_requerido
@con_errores
@require_http_methods(['GET', 'POST'])
def validacion(request, pk):
    """GET: evidencias e historial de una actividad. POST: decisión del verificador."""
    alerta = None
    if request.method == 'POST':
        exigir(request, P.PERM_VALIDAR)
        obtener_visible(request.user, pk)
        datos = leer_json(request)
        alerta = resolver(pk, request.user, datos.get('resultado'), datos.get('observacion'))
    return JsonResponse({**detalle(request.user, pk), 'alerta': alerta})


@api_login_requerido
@con_errores
@require_http_methods(['POST'])
def subir(request, pk):
    if not puede_mover_tubo(request.user):
        raise ErrorApi('prohibido', status=403)
    obtener_visible(request.user, pk)
    agregar_evidencia(pk, request.FILES.get('archivo'), request.user)
    return JsonResponse(detalle(request.user, pk), status=201)


@api_login_requerido
@con_errores
@require_http_methods(['GET', 'DELETE'])
def archivo(request, pk):
    evidencia = Evidencia.objects.select_related('atencion').filter(pk=pk).first()
    if evidencia is None:
        raise ErrorApi('no_encontrado', status=404)
    obtener_visible(request.user, evidencia.atencion_id)
    if request.method == 'DELETE':
        quitar_evidencia(pk, request.user)
        return JsonResponse(detalle(request.user, evidencia.atencion_id))
    return respuesta_archivo(evidencia)
