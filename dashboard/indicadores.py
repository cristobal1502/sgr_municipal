"""Indicadores (KPI) del panel: cumplimiento del trimestre, compromisos y actividad reciente.

Usan las mismas reglas que la Matriz SGR (matriz.py), para que los números coincidan.
"""
from datetime import timedelta

from django.db.models import Count, Max
from django.utils import timezone

from . import matriz as M
from . import permisos as P
from .api import equipo_de
from .models import Atencion, Ausencia, ItemMeta, Trimestre

DIAS_ALERTA = 7  # días sin registrar desde los que se destaca a un funcionario
DIAS_AVISO_TRIMESTRE = 30  # con cuánta anticipación se avisa que falta crear el trimestre siguiente


def trimestre_por_crear():
    """Aviso del panel: el trimestre actual no está creado (nadie puede registrar) o falta poco para
    que comience el siguiente y tampoco está creado. None si no hay nada pendiente."""
    hoy = timezone.localdate()
    actual = M.trimestre_de(hoy)
    fin = M.rango_trimestre(*actual)[1]
    siguiente = M.trimestre_de(fin + timedelta(days=1))
    creados = set(Trimestre.objects.filter(anio__in=(actual[0], siguiente[0])).values_list('anio', 'numero'))
    if actual not in creados:
        return {'nombre': M.nombre_trimestre(*actual), 'bloquea': True}
    if siguiente not in creados and (fin - hoy).days <= DIAS_AVISO_TRIMESTRE:
        return {'nombre': M.nombre_trimestre(*siguiente), 'bloquea': False, 'comienza': fin + timedelta(days=1)}
    return None


def personas_medidas(user, delegacion=None):
    """A quiénes mide el panel: con alcance «Propio», solo a sí mismo; si no, el equipo de la
    delegación elegida o de todas las del usuario."""
    if P.alcance_de(user) == P.ALCANCE_PROPIO:
        return [user]
    delegaciones = [delegacion] if delegacion is not None else list(P.delegaciones_de(user).filter(activo=True))
    return list(equipo_de(*delegaciones))


def indicadores(user, atenciones, delegacion=None):
    """KPI del trimestre en curso. 'atenciones' son las que el usuario puede ver."""
    hoy = timezone.localdate()
    anio, q = M.trimestre_de(hoy)
    desde, hasta = M.rango_trimestre(anio, q)
    personas = personas_medidas(user, delegacion)
    items = list(ItemMeta.objects.filter(activo=True))
    ausencias = list(Ausencia.objects.filter(funcionario__in=personas, desde__lte=hasta, hasta__gte=desde))
    ultimas = dict(Atencion.objects.filter(responsable__in=personas).order_by()
                   .values('responsable').annotate(u=Max('fecha')).values_list('responsable', 'u'))
    cantidades = dict(Atencion.objects.filter(responsable__in=personas, fecha__range=(desde, hasta)).order_by()
                      .values('responsable').annotate(n=Count('id')).values_list('responsable', 'n'))
    dias = M.dias_habiles(desde, hoy)

    todas_las_filas, actividad = [], []
    for persona in personas:
        propias = [a for a in ausencias if a.funcionario_id == persona.pk]
        _, filas = M.resumen_funcionario(persona, anio, q, items, propias)
        todas_las_filas += filas
        ultima, n = ultimas.get(persona.pk), cantidades.get(persona.pk, 0)
        dias_sin = (hoy - ultima).days if ultima else None
        ausente = any(a.desde <= hoy <= a.hasta for a in propias)
        actividad.append({
            'nombre': P.nombre_visible(persona), 'ultima': ultima, 'dias_sin': dias_sin, 'registros': n,
            'promedio': round(n / dias, 1) if dias else 0, 'ausente_hoy': ausente,
            'alerta': not ausente and (dias_sin is None or dias_sin >= DIAS_ALERTA),
            **M.totales(filas),
        })
    # Primero quienes nunca han registrado; después, los que llevan más días sin hacerlo.
    actividad.sort(key=lambda a: (a['dias_sin'] is not None, -(a['dias_sin'] or 0), a['nombre']))

    del_trimestre = atenciones.filter(fecha__range=(desde, hasta))
    compromisos = del_trimestre.count()
    por_validar = atenciones.filter(ejecutada_el__range=(desde, hasta), validacion=Atencion.POR_VALIDAR).count()
    realizados = del_trimestre.filter(etapa=Atencion.REALIZADO).count()
    return {
        'hay_metas': bool(todas_las_filas),
        'cumplimiento': M.totales(todas_las_filas),
        'por_validar': por_validar,  # realizadas que todavía no suman su punto
        'compromisos': compromisos,
        'realizados': realizados,
        'pct_realizados': round(realizados * 100 / compromisos) if compromisos else None,
        # Los vencidos se cuentan todos, aunque vengan de un trimestre anterior.
        'vencidos': atenciones.exclude(etapa=Atencion.REALIZADO).filter(fecha_compromiso__lt=hoy).count(),
        'actividad': actividad,
        'sin_registrar': sum(1 for a in actividad if a['alerta']),
        'dias_alerta': DIAS_ALERTA,
    }
