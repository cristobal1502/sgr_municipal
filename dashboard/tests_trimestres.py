"""Pruebas de los trimestres, del semáforo según la fecha y de los KPI del panel.
La fecha de hoy se fija en cada prueba para que el resultado no dependa del día en que se corren."""
from datetime import date
from unittest import mock

from django.contrib.auth.models import User
from django.urls import reverse

from . import matriz as M
from .indicadores import indicadores, trimestre_por_crear
from .api import atenciones_visibles
from .models import (
    Atencion, Ausencia, Delegacion, Felicitacion, ItemMeta, Reclamo, Rol, SubAtencion, TipoAtencion, Trimestre,
)
from .tests import BaseApi


def hoy_es(anio, mes, dia):
    """Fija la fecha local para todo el sistema (todos los módulos comparten django.utils.timezone)."""
    return mock.patch('django.utils.timezone.localdate', return_value=date(anio, mes, dia))


class CrearTrimestres(BaseApi):
    def setUp(self):
        Trimestre.objects.all().delete()
        fecha = hoy_es(2026, 12, 13)  # Q4 2026
        fecha.start()
        self.addCleanup(fecha.stop)

    def crear(self, anio, trimestre):
        r = self.api('post', 'trimestres/', {'anio': anio, 'trimestre': trimestre})
        return r.status_code, self.json(r)

    def test_administrador_crea_el_actual_y_los_que_vienen(self):
        self.entrar_admin()
        estado, r = self.crear(2026, 'Q4')
        self.assertEqual((estado, r['nombre'], r['situacion']), (201, 'Q4 2026', 'En curso'))
        estado, r = self.crear('2027', 'Q1 · enero a marzo')  # así lo envía el formulario
        self.assertEqual((estado, r['periodo'], r['situacion']), (201, '01/01/2027 – 31/03/2027', 'Próximo'))
        self.assertEqual(Trimestre.objects.get(anio=2027).creado_por.username, 'admin')

    def test_no_se_crea_un_trimestre_pasado(self):
        self.entrar_admin()
        for anio, q in ((2026, 'Q3'), (2026, 'Q1'), (2025, 'Q4')):
            estado, r = self.crear(anio, q)
            self.assertEqual((estado, r['error']), (400, 'trimestre_pasado'), (anio, q))
        self.assertFalse(Trimestre.objects.exists())

    def test_limite_entre_trimestres(self):
        self.entrar_admin()
        with hoy_es(2026, 12, 31):  # último día: todavía se puede
            self.assertEqual(self.crear(2026, 'Q4')[0], 201)
        Trimestre.objects.all().delete()
        with hoy_es(2027, 1, 1):    # al día siguiente ya pasó
            self.assertEqual(self.crear(2026, 'Q4')[1]['error'], 'trimestre_pasado')

    def test_datos_invalidos_y_repetidos(self):
        self.entrar_admin()
        self.assertEqual(self.crear('', 'Q1')[1]['error'], 'campo_vacio')
        self.assertEqual(self.crear(2027, '')[1]['error'], 'campo_vacio')
        self.assertEqual(self.crear('abc', 'Q1')[1]['error'], 'numero_invalido')
        self.assertEqual(self.crear(2028, 'Q1')[1]['error'], 'numero_invalido')  # máximo el año siguiente
        self.assertEqual(self.crear(2027, 'Q5')[1]['error'], 'referencia_invalida')
        self.assertEqual(self.crear(2027, 'Q1')[0], 201)
        self.assertEqual(self.crear(2027, 'Q1')[1]['error'], 'duplicado')

    def test_solo_el_administrador(self):
        t = Trimestre.objects.create(anio=2027, numero=2)
        pagina = reverse('administracion', args=['trimestres'])
        # Laura es Supervisora: administra catálogos, pero no trimestres.
        for usuario in ('juan.perez', 'maria.rojas', 'laura.mena', 'diego.vera'):
            self.entrar(usuario)
            self.assertEqual(self.crear(2027, 'Q1')[0], 403, usuario)
            self.assertEqual(self.api('delete', f'trimestres/{t.pk}/').status_code, 403, usuario)
            self.assertEqual(self.client.get(pagina).status_code, 403, usuario)
        self.assertEqual(Trimestre.objects.count(), 1)
        self.entrar_admin()
        self.assertEqual(self.client.get(pagina).status_code, 200)

    def test_boton_de_la_matriz_solo_con_el_permiso(self):
        for usuario in ('juan.perez', 'maria.rojas', 'laura.mena'):
            self.entrar(usuario)
            self.assertNotIn('trimestreBtn', self.client.get(reverse('matriz')).content.decode(), usuario)
        self.entrar_admin()
        self.assertIn('trimestreBtn', self.client.get(reverse('matriz')).content.decode())

    def test_un_rol_con_el_permiso_tambien_puede(self):
        rol = Rol.objects.get(nombre='Funcionario')
        rol.permisos = rol.permisos + ['Gestionar trimestres']
        rol.save()
        self.entrar('juan.perez')
        self.assertEqual(self.client.get(reverse('administracion', args=['trimestres'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('administracion', args=['usuarios'])).status_code, 403)
        self.assertEqual(self.crear(2027, 'Q1')[0], 201)

    def test_no_se_edita_y_solo_se_elimina_si_no_ha_comenzado(self):
        self.entrar_admin()
        actual = Trimestre.objects.create(anio=2026, numero=4)
        proximo = Trimestre.objects.create(anio=2027, numero=1)
        r = self.api('put', f'trimestres/{proximo.pk}/', {'anio': 2027, 'trimestre': 'Q2'})
        self.assertEqual((r.status_code, self.json(r)['error']), (409, 'trimestre_no_editable'))
        r = self.api('delete', f'trimestres/{actual.pk}/')
        self.assertEqual((r.status_code, self.json(r)['error']), (409, 'trimestre_iniciado'))
        self.assertEqual(self.api('delete', f'trimestres/{proximo.pk}/').status_code, 200)

    def test_la_matriz_ofrece_los_creados_y_avisa_si_falta_el_actual(self):
        Trimestre.objects.create(anio=2027, numero=1)
        self.entrar_admin()
        r = self.json(self.api('get', 'matriz/'))
        self.assertEqual([t['valor'] for t in r['trimestres']], ['2027-Q1', '2026-Q4'])
        self.assertEqual((r['trimestre'], r['trimestreCreado']), ('2026-Q4', False))
        self.crear(2026, 'Q4')
        self.assertTrue(self.json(self.api('get', 'matriz/'))['trimestreCreado'])


class SemaforoSegunLaFecha(BaseApi):
    def test_colores(self):
        # Al 79% del trimestre: al día desde 79%, amarillo desde 47,4% (60% de 79), rojo bajo eso.
        self.assertEqual(M.semaforo(0.80, 0.79), 'verde')
        self.assertEqual(M.semaforo(0.79, 0.79), 'verde')
        self.assertEqual(M.semaforo(0.78, 0.79), 'amarillo')
        self.assertEqual(M.semaforo(0.48, 0.79), 'amarillo')
        self.assertEqual(M.semaforo(0.47, 0.79), 'rojo')
        # Trimestre cerrado: se exige el 100%
        self.assertEqual([M.semaforo(v) for v in (1, 0.99, 0.6, 0.59)], ['verde', 'amarillo', 'amarillo', 'rojo'])

    def test_esperado_a_hoy(self):
        carla = User.objects.get(username='carla.tapia')
        self.assertAlmostEqual(M.esperado_a_hoy(carla, 2026, 4, hoy=date(2026, 12, 13)), 52 / 66)
        self.assertEqual(M.esperado_a_hoy(carla, 2026, 4, hoy=date(2026, 12, 31)), 1)
        self.assertEqual(M.esperado_a_hoy(carla, 2026, 4, hoy=date(2027, 2, 1)), 1)   # cerrado
        self.assertEqual(M.esperado_a_hoy(carla, 2027, 1, hoy=date(2026, 12, 13)), 0)  # no ha comenzado

    def test_las_ausencias_no_atrasan(self):
        carla = User.objects.get(username='carla.tapia')
        Ausencia.objects.create(funcionario=carla, tipo='Vacaciones', desde=date(2026, 10, 1), hasta=date(2026, 10, 31))
        # 22 días hábiles ausente: quedan 44 disponibles y todavía no transcurre ninguno.
        self.assertEqual(M.esperado_a_hoy(carla, 2026, 4, hoy=date(2026, 10, 31)), 0)
        self.assertAlmostEqual(M.esperado_a_hoy(carla, 2026, 4, hoy=date(2026, 12, 13)), 30 / 44)

    def test_matriz_separa_equilibrio_de_atraso(self):
        self.entrar_admin()
        d = Delegacion.objects.get(codigo='DEL-001').pk
        with hoy_es(2026, 12, 13):
            g = self.json(self.api('get', f'matriz/?delegacion={d}&trimestre=2026-Q4'))['grupo']
        self.assertEqual(g['esperado'], 78)            # 79% por fecha; baja a 78% por las vacaciones de Juan
        self.assertTrue(g['equilibrado'])             # todos llevan casi lo mismo...
        self.assertEqual(g['bajoLoEsperado'], 4)      # ...pero todos van atrasados
        self.assertEqual(g['semaforo'], 'rojo')


class IndicadoresDelPanel(BaseApi):
    def setUp(self):
        fecha = hoy_es(2026, 12, 13)
        fecha.start()
        self.addCleanup(fecha.stop)

    def kpi(self, usuario, delegacion=None):
        user = User.objects.get(username=usuario)
        return indicadores(user, atenciones_visibles(user), delegacion)

    def test_funcionario_ve_solo_lo_suyo(self):
        k = self.kpi('juan.perez')
        self.assertEqual([a['nombre'] for a in k['actividad']], ['Juan Pérez'])
        self.assertEqual((k['compromisos'], k['realizados'], k['pct_realizados']), (1, 1, 100))
        self.assertEqual(k['actividad'][0]['dias_sin'], 66)  # última actividad: 8 de octubre
        self.assertEqual(k['cumplimiento']['total'], 1)

    def test_equipo_sin_repetir_personas_y_por_delegacion(self):
        k = self.kpi('admin')
        nombres = [a['nombre'] for a in k['actividad']]
        self.assertEqual(len(nombres), len(set(nombres)))  # Carla y Laura están en dos delegaciones
        self.assertNotIn('Pedro Soto', nombres)            # administrador: no es parte del equipo
        self.assertIsNone(k['actividad'][0]['dias_sin'])   # primero, quienes nunca han registrado
        solo = self.kpi('admin', Delegacion.objects.get(codigo='DEL-003'))
        self.assertEqual([a['nombre'] for a in solo['actividad']], ['Carla Tapia'])

    def test_compromisos_vencidos(self):
        base = Atencion.objects.get(codigo='AT-002')
        base.pk, base.codigo, base.etapa, base.estado = None, 'AT-900', Atencion.PENDIENTE, Atencion.PREPARACION
        base.ejecutada_el, base.puntaje = None, 0
        base.save()
        k = self.kpi('juan.perez')
        self.assertEqual((k['vencidos'], k['pct_realizados']), (1, 50))

    def test_sin_datos_no_falla(self):
        ItemMeta.objects.update(activo=False)
        for usuario in ('juan.perez', 'laura.mena', 'pedro.soto'):
            self.entrar(usuario)
            self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200, usuario)

    def test_el_panel_los_muestra(self):
        self.entrar_admin()
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('Esperado a hoy: 78%', html)
        self.assertIn('bloqueActividad', html)
        self.entrar('juan.perez')
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('Días sin registrar', html)
        self.assertNotIn('bloqueActividad', html)  # un funcionario no ve al resto del equipo


class SinTrimestreNoSeRegistra(BaseApi):
    """Martes 5 de enero de 2027: comenzó el Q1 2027 y todavía nadie lo crea."""
    def setUp(self):
        fecha = hoy_es(2027, 1, 5)
        fecha.start()
        self.addCleanup(fecha.stop)
        Trimestre.objects.filter(anio=2027).delete()

    def datos(self, **cambios):
        return {'solicitante': 'Rosa Vega', 'telefono': '+56 9 1234 5678', 'estado': 'Ejecutada',
                'itemId': ItemMeta.objects.get(codigo='ITM-001').pk,
                'tipoId': TipoAtencion.objects.get(codigo='TAT-002').pk,
                'subId': SubAtencion.objects.get(codigo='SUB-003').pk,
                'delegacionId': Delegacion.objects.get(codigo='DEL-001').pk,
                'responsableId': User.objects.get(username='juan.perez').pk,
                'descripcion': 'Visita para revisar la techumbre.', 'fecha': '2027-01-05', **cambios}

    def assertBloqueado(self, r):
        self.assertEqual((r.status_code, self.json(r)['error'], self.json(r)['detalle']),
                         (409, 'trimestre_no_creado', 'Q1 2027'))

    def test_atencion_se_bloquea_hasta_que_el_administrador_lo_crea(self):
        antes = Atencion.objects.count()
        self.entrar('juan.perez')
        self.assertBloqueado(self.api('post', 'atenciones/', self.datos()))
        self.assertBloqueado(self.api('post', 'atenciones/', self.datos(estado='Preparación')))
        self.assertEqual(Atencion.objects.count(), antes)
        self.entrar_admin()
        self.assertEqual(self.api('post', 'trimestres/', {'anio': 2027, 'trimestre': 'Q1'}).status_code, 201)
        self.entrar('juan.perez')
        r = self.api('post', 'atenciones/', self.datos())
        self.assertEqual((r.status_code, self.json(r)['validacion']), (201, 'Por validar'))

    def test_realizar_una_pendiente_tambien_se_bloquea(self):
        # Se anotó en el Q4 2026, pero el punto iría al Q1 2027.
        a = Atencion.objects.get(codigo='AT-002')
        Atencion.objects.filter(pk=a.pk).update(estado=Atencion.PREPARACION, etapa=Atencion.PENDIENTE,
                                                ejecutada_el=None, puntaje=0)
        self.entrar('juan.perez')
        self.assertBloqueado(self.api('post', f'atenciones/{a.pk}/ejecutar/', {'fecha': '2027-01-05'}))
        self.assertBloqueado(self.api('post', f'atenciones/{a.pk}/etapa/', {'etapa': 'Realizado'}))
        a.refresh_from_db()
        self.assertEqual((a.estado, a.etapa, a.puntaje), (Atencion.PREPARACION, Atencion.PENDIENTE, 0))
        # Moverla entre etapas sin realizarla no entrega puntos: se permite.
        self.assertEqual(self.api('post', f'atenciones/{a.pk}/etapa/', {'etapa': 'En proceso'}).status_code, 200)

    def test_reclamos_y_felicitaciones(self):
        comun = {'delegacionId': Delegacion.objects.get(codigo='DEL-002').pk, 'fecha': '2027-01-05',
                 'funcionarioId': User.objects.get(username='laura.mena').pk, 'motivo': 'Motivo del registro de prueba',
                 'respaldoTipo': 'Carta firmada', 'respaldoReferencia': 'Folio 2027-001'}
        total = Reclamo.objects.count() + Felicitacion.objects.count()
        self.entrar('maria.rojas')
        self.assertBloqueado(self.api('post', 'felicitaciones/', {**comun, 'emisor': 'Junta de Vecinos'}))
        self.assertBloqueado(self.api('post', 'reclamos/', {
            **comun, 'reclamante': 'Rosa Vega', 'puntos': 1, 'itemId': ItemMeta.objects.get(codigo='ITM-001').pk}))
        self.assertEqual(Reclamo.objects.count() + Felicitacion.objects.count(), total)

    def test_la_api_rest_aplica_la_misma_regla(self):
        r = self.client.post('/api/v1/token/', {'username': 'juan.perez', 'password': 'Demo1234!'},
                             content_type='application/json')
        r = self.client.post('/api/v1/atenciones/', self.datos(), content_type='application/json',
                             headers={'Authorization': f"Bearer {self.json(r)['access']}"})
        self.assertBloqueado(r)

    def test_avisos_del_panel(self):
        self.assertEqual(trimestre_por_crear(), {'nombre': 'Q1 2027', 'bloquea': True})
        self.entrar('juan.perez')
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('El trimestre Q1 2027 no está creado', html)
        self.assertIn('Pide a un administrador', html)
        with hoy_es(2026, 12, 13):  # falta poco: solo se avisa a quien puede crearlo
            self.assertEqual(trimestre_por_crear()['nombre'], 'Q1 2027')
            self.assertNotIn('Falta crear', self.client.get(reverse('dashboard')).content.decode())
            self.entrar_admin()
            self.assertIn('Falta crear el trimestre Q1 2027', self.client.get(reverse('dashboard')).content.decode())
            Trimestre.objects.create(anio=2027, numero=1)
            self.assertIsNone(trimestre_por_crear())
        with hoy_es(2026, 11, 1):   # todavía falta mucho
            Trimestre.objects.filter(anio=2027).delete()
            self.assertIsNone(trimestre_por_crear())
