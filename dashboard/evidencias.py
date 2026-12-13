"""Evidencias y validación de las actividades realizadas.

  1. El funcionario marca la actividad como realizada y adjunta su respaldo (foto o PDF).
  2. Un verificador —que no sea parte de esa actividad— la aprueba, pide corrección o la rechaza.
  3. El punto se suma al aprobar. Si se corrige, vuelve a quedar por validar.

Las reglas están en funciones sin 'request' para que las use también la API REST (sgrApi).
"""
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import matriz as M
from . import permisos as P
from .api import (
    ErrorApi, api_login_requerido, atenciones_visibles, con_errores, exigir, leer_json, puede_mover_tubo,
    serializar_atencion,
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


def recibe_evidencia(atencion):
    return atencion.validacion in (Atencion.POR_VALIDAR, Atencion.CORRECCION, Atencion.RECHAZADA)


def tipo_de_archivo(archivo):
    archivo.seek(0)
    inicio = archivo.read(16)
    archivo.seek(0)
    for firma, tipo in FIRMAS:
        if inicio.startswith(firma):
            return tipo
    raise ErrorApi('archivo_formato', 'archivo', 'JPG, PNG o PDF')


def agregar_evidencia(pk, archivo, user):
    """Adjunta un archivo. Si la actividad estaba rechazada o en corrección, vuelve a quedar por validar."""
    if not archivo or not archivo.size:
        raise ErrorApi('campo_vacio', 'archivo')
    if archivo.size > MAX_MB * 1024 * 1024:
        raise ErrorApi('archivo_grande', 'archivo', str(MAX_MB))
    tipo = tipo_de_archivo(archivo)
    with transaction.atomic():
        atencion = Atencion.objects.select_for_update().get(pk=pk)
        if atencion.estado != Atencion.EJECUTADA:
            raise ErrorApi('no_realizada', status=409)
        if not recibe_evidencia(atencion):
            raise ErrorApi('ya_validada' if atencion.validacion else 'no_requiere_validacion', status=409)
        if atencion.evidencias.count() >= MAX_ARCHIVOS:
            raise ErrorApi('archivo_maximo', 'archivo', str(MAX_ARCHIVOS), status=409)
        evidencia = Evidencia.objects.create(
            atencion=atencion, archivo=archivo, nombre_original=archivo.name[-150:], tipo=tipo,
            tamano=archivo.size, subida_por=user)
        if atencion.validacion != Atencion.POR_VALIDAR:
            atencion.validacion = Atencion.POR_VALIDAR
            atencion.save(update_fields=['validacion'])
    return evidencia


def puede_quitar(user, evidencia, atencion, ultima):
    """Solo quien la subió, y mientras ningún verificador haya decidido con ella a la vista."""
    return (evidencia.subida_por_id == user.pk and atencion.validacion == Atencion.POR_VALIDAR
            and (ultima is None or evidencia.subida_el > ultima.fecha))


def quitar_evidencia(evidencia_pk, user):
    with transaction.atomic():
        evidencia = Evidencia.objects.get(pk=evidencia_pk)
        atencion = Atencion.objects.select_for_update().get(pk=evidencia.atencion_id)
        ultima = atencion.validaciones.first()
        if not puede_quitar(user, evidencia, atencion, ultima):
            raise ErrorApi('evidencia_revisada', status=409)
        evidencia.delete()
        # Si era la única corrección enviada, la actividad vuelve a lo que había decidido el verificador.
        if ultima is not None and not atencion.evidencias.filter(subida_el__gt=ultima.fecha).exists():
            atencion.validacion = ultima.resultado
            atencion.save(update_fields=['validacion'])


def resolver(pk, user, resultado, observacion=''):
    """Decisión del verificador: queda en el historial y, al aprobar, se suma el punto.
    Una actividad ya aprobada solo se puede rechazar (se anula el punto). Devuelve la alerta del 120%."""
    if resultado not in dict(Validacion.RESULTADOS):
        raise ErrorApi('referencia_invalida', 'resultado')
    observacion = observacion.strip() if isinstance(observacion, str) else ''
    if len(observacion) > MAX_OBSERVACION:
        raise ErrorApi('texto_largo', 'observacion', str(MAX_OBSERVACION))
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
            'verificador': P.nombre_visible(v.verificador) if v.verificador else 'Registro anterior'}


def detalle(user, pk):
    """Todo lo que necesita la ventana de evidencias: archivos, historial y qué puede hacer este usuario."""
    atencion = obtener_visible(user, pk)
    historial = list(atencion.validaciones.select_related('verificador'))
    ultima = historial[0] if historial else None
    motivo = motivo_no_valida(user, atencion)
    return {
        'atencion': serializar_atencion(atencion),
        'evidencias': [{**serializar_evidencia(e), 'puedeQuitar': puede_quitar(user, e, atencion, ultima)}
                       for e in atencion.evidencias.select_related('subida_por')],
        'historial': [serializar_validacion(v) for v in historial],
        'puedeSubir': puede_mover_tubo(user) and recibe_evidencia(atencion),
        'puedeValidar': not motivo and atencion.validacion == Atencion.POR_VALIDAR,
        'puedeAnular': not motivo and atencion.validacion == Atencion.APROBADA,
        'esVerificador': not motivo,  # si sube evidencia, dejará de poder validar esta actividad
        'esPropia': motivo == 'validacion_propia',
        'maxMb': MAX_MB,
    }


def pendientes(qs):
    """Actividades con evidencia esperando la decisión de un verificador."""
    return qs.filter(validacion=Atencion.POR_VALIDAR, evidencias__isnull=False).distinct()


def por_completar(qs):
    """Actividades realizadas que esperan al funcionario: sin evidencia, en corrección o rechazadas."""
    return qs.filter(Q(validacion=Atencion.POR_VALIDAR, evidencias__isnull=True)
                     | Q(validacion__in=(Atencion.CORRECCION, Atencion.RECHAZADA)))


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
    conteo[SIN_EVIDENCIA] = qs.filter(validacion=Atencion.POR_VALIDAR, evidencias__isnull=True).count()

    estado = request.GET.get('estado') or Atencion.POR_VALIDAR
    if estado == Atencion.POR_VALIDAR:
        qs = pendientes(qs)
    elif estado == SIN_EVIDENCIA:
        qs = qs.filter(validacion=Atencion.POR_VALIDAR, evidencias__isnull=True)
    elif estado in conteo:
        qs = qs.filter(validacion=estado)
    else:
        raise ErrorApi('referencia_invalida', 'estado')
    qs = qs.order_by('ejecutada_el', 'id')  # primero lo que lleva más tiempo esperando
    return JsonResponse({'actividades': [serializar_atencion(a) for a in qs[:500]], 'conteo': conteo})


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
