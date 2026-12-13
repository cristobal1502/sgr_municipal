"""Cálculo de la Matriz SGR: puntaje por TRIMESTRE, metas ajustadas por ausencias,
traspaso del sobrante al trimestre siguiente y tope de 120%.

Reglas:
  - Cada actividad EJECUTADA suma 1 punto a su ítem cuando un verificador aprueba su evidencia. Las de PREPARACIÓN no suman.
  - Solo suman las atenciones ciudadanas con nombre y teléfono del vecino y con ítem.
  - Los períodos son trimestres: Q1 ene-mar, Q2 abr-jun, Q3 jul-sep, Q4 oct-dic.
  - Meta del funcionario en un ítem = meta trimestral del ítem × días hábiles disponibles / días
    hábiles del trimestre (las ausencias que ingresa el Delegado rebajan los días disponibles).
  - Sobrante: lo que un funcionario logró por sobre el 100% de la meta de un ítem al cerrar el
    trimestre pasa al trimestre siguiente, en ese mismo ítem. Como nada supera el 120%, el
    sobrante es como máximo un 20% de la meta.
  - Cuando un ítem llega al 120% de su meta (contando el sobrante recibido), deja de sumar: la
    actividad se guarda con 0 puntos y se avisa al usuario para que se enfoque en los ítems más bajos.
  - Reclamos: cada reclamo que registra el Delegado descuenta sus puntos (1 a 5) del ítem indicado,
    en el trimestre de su fecha. El resultado de un ítem nunca baja de 0.
  - Semáforo: compara el cumplimiento con lo ESPERADO A HOY (días hábiles transcurridos / días
    hábiles del trimestre, sin contar las ausencias). Verde: igual o sobre lo esperado; amarillo:
    desde el 60% de lo esperado; rojo: menos que eso. En un trimestre cerrado lo esperado es 100%.
"""
import calendar
import math
from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone

from .models import Atencion, Ausencia, ItemMeta, Reclamo

TOPE = 1.2                  # 120% de cumplimiento
AMARILLO = 0.6              # semáforo: amarillo desde el 60% de lo esperado a hoy (verde desde el 100%)
TRIMESTRES_ARRASTRE = 8     # cuántos trimestres hacia atrás se revisan para calcular el sobrante


# ------------------------------------------------------------------ trimestres
def trimestre_de(dia):
    return dia.year, (dia.month - 1) // 3 + 1


def rango_trimestre(anio, q):
    mes_fin = q * 3
    return date(anio, mes_fin - 2, 1), date(anio, mes_fin, calendar.monthrange(anio, mes_fin)[1])


def trimestre_anterior(anio, q):
    return (anio, q - 1) if q > 1 else (anio - 1, 4)


def nombre_trimestre(anio, q):
    return f'Q{q} {anio}'


# ------------------------------------------------------------------ días y metas
def dias_habiles(desde, hasta):
    """Días de lunes a viernes entre dos fechas (ambas incluidas)."""
    if hasta < desde:
        return 0
    total = 0
    dia = desde
    while dia <= hasta:
        if dia.weekday() < 5:
            total += 1
        dia += timedelta(days=1)
    return total


def dias_ausente(user, desde, hasta, ausencias=None):
    """Días hábiles del rango en que el funcionario estuvo ausente (sin contar dos veces los traslapes)."""
    if ausencias is None:
        ausencias = Ausencia.objects.filter(funcionario=user, desde__lte=hasta, hasta__gte=desde)
    dias = set()
    for a in ausencias:
        dia = max(a.desde, desde)
        while dia <= min(a.hasta, hasta):
            if dia.weekday() < 5:
                dias.add(dia)
            dia += timedelta(days=1)
    return len(dias)


def factor_disponibilidad(user, anio, q, ausencias=None):
    """Fracción del trimestre que el funcionario estuvo disponible (1 = todo el trimestre)."""
    desde, hasta = rango_trimestre(anio, q)
    habiles = dias_habiles(desde, hasta)
    if not habiles:
        return 1.0
    return max(0, habiles - dias_ausente(user, desde, hasta, ausencias)) / habiles


def esperado_a_hoy(user, anio, q, ausencias=None, hoy=None):
    """Fracción de la meta que el funcionario debería llevar a la fecha (0 a 1): sus días hábiles
    disponibles transcurridos (hoy incluido) sobre los de todo el trimestre."""
    hoy = hoy or timezone.localdate()
    desde, hasta = rango_trimestre(anio, q)
    if hoy >= hasta:
        return 1.0
    if hoy < desde:
        return 0.0
    if ausencias is None:
        ausencias = list(Ausencia.objects.filter(funcionario=user, desde__lte=hasta, hasta__gte=desde))
    disponibles = dias_habiles(desde, hasta) - dias_ausente(user, desde, hasta, ausencias)
    if disponibles <= 0:
        return 1.0
    return (dias_habiles(desde, hoy) - dias_ausente(user, desde, hoy, ausencias)) / disponibles


def meta_ajustada(item, factor):
    return round(item.meta_trimestral * factor, 1)


def tope_puntos(meta):
    """Máximo de puntos que puede llegar a tener un ítem (120% de la meta)."""
    return math.floor(meta * TOPE + 1e-9)


def puntos(user, item, anio, q):
    """Puntos ganados en el trimestre (sin contar el sobrante recibido)."""
    desde, hasta = rango_trimestre(anio, q)
    return (Atencion.objects.filter(responsable=user, item=item, ejecutada_el__range=(desde, hasta))
            .aggregate(t=Sum('puntaje'))['t'] or 0)


def descuentos(user, item, anio, q):
    """Puntos descontados por reclamos en el trimestre, en ese ítem."""
    desde, hasta = rango_trimestre(anio, q)
    return (Reclamo.objects.filter(funcionario=user, item=item, fecha__range=(desde, hasta))
            .aggregate(t=Sum('puntos'))['t'] or 0)


def arrastre(user, item, anio, q):
    """Sobrante que llega al trimestre (anio, q) desde el trimestre anterior, en ese ítem.
    Se calcula en cadena: lo recibido en un trimestre también cuenta para su propio sobrante."""
    cadena = []
    a, t = anio, q
    for _ in range(TRIMESTRES_ARRASTRE):
        a, t = trimestre_anterior(a, t)
        cadena.append((a, t))
    cadena.reverse()  # del más antiguo al más reciente
    desde = rango_trimestre(*cadena[0])[0]
    hasta = rango_trimestre(*cadena[-1])[1]
    # Dos consultas en total: los puntos del período y las ausencias del período.
    por_trimestre = {}
    for dia, pts in Atencion.objects.filter(responsable=user, item=item, puntaje__gt=0,
                                            ejecutada_el__range=(desde, hasta)).values_list('ejecutada_el', 'puntaje'):
        clave = trimestre_de(dia)
        por_trimestre[clave] = por_trimestre.get(clave, 0) + pts
    if not por_trimestre:
        return 0.0
    for dia, pts in Reclamo.objects.filter(funcionario=user, item=item,
                                           fecha__range=(desde, hasta)).values_list('fecha', 'puntos'):
        clave = trimestre_de(dia)
        por_trimestre[clave] = por_trimestre.get(clave, 0) - pts
    ausencias = list(Ausencia.objects.filter(funcionario=user, desde__lte=hasta, hasta__gte=desde))
    sobrante = 0.0
    for a, t in cadena:
        pts = por_trimestre.get((a, t), 0)
        if not pts and not sobrante:
            continue
        meta = meta_ajustada(item, factor_disponibilidad(user, a, t, ausencias))
        sobrante = max(0.0, max(0.0, pts + sobrante) - meta)
    return round(sobrante, 1)


def cumplimiento(pts, meta):
    if meta <= 0:
        return 1.0 if pts == 0 else TOPE
    return pts / meta


def semaforo(valor, esperado=1.0):
    """Color según el cumplimiento y lo esperado a la fecha (ambos como fracción de la meta)."""
    margen = 1e-9  # evita que un redondeo de coma flotante cambie el color justo en el límite
    if valor >= esperado - margen:
        return 'verde'
    if valor >= esperado * AMARILLO - margen:
        return 'amarillo'
    return 'rojo'


# ------------------------------------------------------------------ puntaje de una actividad
def puede_sumar(atencion):
    """True si la actividad cumple las condiciones para sumar (sin mirar la validación ni el tope)."""
    return (atencion.estado == Atencion.EJECUTADA and atencion.clasificacion == Atencion.CIUDADANA
            and bool(atencion.telefono) and atencion.item_id is not None
            and atencion.ejecutada_el is not None)


def alerta_tope(atencion):
    """Aviso (dict) si el ítem de la actividad ya está en el 120% de ese trimestre, o None."""
    if not puede_sumar(atencion):
        return None
    anio, q = trimestre_de(atencion.ejecutada_el)
    meta = meta_ajustada(atencion.item, factor_disponibilidad(atencion.responsable, anio, q))
    actuales = max(0, puntos(atencion.responsable, atencion.item, anio, q)
                   + arrastre(atencion.responsable, atencion.item, anio, q)
                   - descuentos(atencion.responsable, atencion.item, anio, q))
    if actuales >= tope_puntos(meta):
        return {
            'item': atencion.item.nombre,
            'cumplimiento': round(cumplimiento(actuales, meta) * 100),
            'trimestre': nombre_trimestre(anio, q),
            'sugeridos': items_mas_bajos(atencion.responsable, anio, q, excluir=atencion.item_id),
        }
    return None


def asignar_puntaje(atencion):
    """Calcula puntaje y tope_alcanzado antes de guardar. El punto se otorga solo si un verificador
    aprobó la evidencia. Devuelve la alerta del 120% (o None)."""
    atencion.puntaje, atencion.tope_alcanzado = 0, False
    if atencion.validacion != Atencion.APROBADA or not puede_sumar(atencion):
        return None
    alerta = alerta_tope(atencion)
    atencion.tope_alcanzado = alerta is not None
    atencion.puntaje = 0 if alerta else 1
    return alerta


def pedir_validacion(atencion):
    """Deja una actividad recién realizada (o corregida) esperando al verificador, sin puntaje.
    Devuelve la alerta del 120%, para avisar a tiempo que ese ítem ya no sumará."""
    atencion.puntaje, atencion.tope_alcanzado = 0, False
    atencion.validacion = Atencion.POR_VALIDAR if puede_sumar(atencion) else ''
    return alerta_tope(atencion)


# ------------------------------------------------------------------ resúmenes
def resumen_funcionario(user, anio, q, items=None, ausencias=None):
    """Puntos, sobrante recibido, meta y cumplimiento de cada ítem activo en un trimestre."""
    items = items if items is not None else list(ItemMeta.objects.filter(activo=True))
    factor = factor_disponibilidad(user, anio, q, ausencias)
    esperado = esperado_a_hoy(user, anio, q, ausencias)
    desde, hasta = rango_trimestre(anio, q)
    por_item = dict(Atencion.objects.filter(responsable=user, ejecutada_el__range=(desde, hasta))
                    .order_by().values('item').annotate(t=Sum('puntaje')).values_list('item', 't'))
    por_reclamo = dict(Reclamo.objects.filter(funcionario=user, fecha__range=(desde, hasta))
                       .order_by().values('item').annotate(t=Sum('puntos')).values_list('item', 't'))
    filas = []
    for item in items:
        meta = meta_ajustada(item, factor)
        pts = por_item.get(item.pk) or 0
        extra = arrastre(user, item, anio, q)
        menos = por_reclamo.get(item.pk) or 0
        total = max(0.0, pts + extra - menos)
        valor = cumplimiento(total, meta)
        filas.append({'itemId': item.pk, 'item': item.nombre, 'puntos': pts, 'arrastre': extra,
                      'descuento': menos, 'total': round(total, 1), 'meta': meta,
                      'sobrante': round(max(0.0, total - meta), 1),
                      'metaEsperada': meta * esperado, 'esperado': round(esperado * 100),
                      'cumplimiento': round(valor * 100), 'semaforo': semaforo(valor, esperado),
                      'enTope': total >= tope_puntos(meta)})
    return factor, filas


def items_mas_bajos(user, anio, q, excluir=None, cuantos=3):
    _, filas = resumen_funcionario(user, anio, q)
    filas = [f for f in filas if f['itemId'] != excluir and not f['enTope']]
    filas.sort(key=lambda f: (f['cumplimiento'], f['item']))
    return [{'item': f['item'], 'cumplimiento': f['cumplimiento']} for f in filas[:cuantos]]


def totales(filas):
    """Suma filas de resumen_funcionario (de una o varias personas) en un solo resultado."""
    total, meta = sum(f['total'] for f in filas), sum(f['meta'] for f in filas)
    esperado = sum(f['metaEsperada'] for f in filas) / meta if meta else 1.0
    valor = cumplimiento(total, meta) if filas else 0
    return {'total': round(total, 1), 'meta': round(meta, 1), 'cumplimiento': round(valor * 100),
            'esperado': round(esperado * 100), 'semaforo': semaforo(valor, esperado)}
