"""Pruebas de las evidencias y su validación.  python manage.py test dashboard.tests_evidencias"""
import importlib
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.apps import apps
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from . import evidencias as EV
from . import matriz as M
from .models import Atencion, Delegacion, Evidencia, ItemMeta, Perfil, Rol, Validacion
from .tests import Atenciones, BaseApi

JPG = b'\xff\xd8\xff\xe0' + b'0' * 60
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 60
PDF = b'%PDF-1.7 ' + b'0' * 60


class BaseEvidencias(BaseApi):
    """Los archivos de prueba van a una carpeta temporal, nunca a la del proyecto."""
    datos = Atenciones.datos

    @classmethod
    def setUpClass(cls):
        cls.carpeta = tempfile.mkdtemp()
        cls.media = override_settings(MEDIA_ROOT=cls.carpeta)
        cls.media.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.media.disable()
        shutil.rmtree(cls.carpeta, ignore_errors=True)

    def crear(self, **cambios):
        r = self.api('post', 'atenciones/', self.datos(**cambios))
        self.assertEqual(r.status_code, 201, r.content)
        return self.json(r)

    def subir(self, pk, contenido=JPG, nombre='foto.jpg'):
        return self.client.post(reverse('api_subir_evidencia', args=[pk]),
                                {'archivo': SimpleUploadedFile(nombre, contenido)})

    def validar(self, pk, resultado, observacion=''):
        return self.api('post', f'atenciones/{pk}/validacion/', {'resultado': resultado, 'observacion': observacion})

    def estado(self, pk):
        a = Atencion.objects.get(pk=pk)
        return a.validacion, a.puntaje

    def assertCaso(self, r, status, caso):
        self.assertEqual((r.status_code, self.json(r)['error']), (status, caso))


class CicloDeValidacion(BaseEvidencias):
    def test_el_punto_se_suma_solo_al_aprobar(self):
        juan = User.objects.get(username='juan.perez')
        item = ItemMeta.objects.get(codigo='ITM-001')
        trimestre = M.trimestre_de(timezone.localdate())
        self.entrar('juan.perez')
        a = self.crear()
        self.assertEqual((a['etapa'], a['validacion'], a['evidencias'], a['puntaje']), ('Realizado', 'Por validar', 0, 0))
        self.assertIsNone(a['fechaCompromiso'])  # ya se realizó: no tiene plazo
        r = self.subir(a['id'])
        self.assertEqual(r.status_code, 201, r.content)
        self.assertRegex(self.json(r)['evidencias'][0]['codigo'], r'^EV-\d{5}$')
        self.assertEqual(M.puntos(juan, item, *trimestre), 0)

        self.entrar('laura.mena')
        r = self.validar(a['id'], 'Aprobada')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.estado(a['id']), ('Aprobada', 1))
        self.assertEqual(M.puntos(juan, item, *trimestre), 1)
        registro = self.json(r)['historial'][0]
        self.assertEqual((registro['resultado'], registro['verificador']), ('Aprobada', 'Laura Mena'))
        self.assertTrue(registro['fecha'])
        self.assertCaso(self.validar(a['id'], 'Aprobada'), 409, 'ya_validada')  # el punto se suma una sola vez

    def test_rechazada_se_corrige_y_se_aprueba(self):
        for decision in ('Rechazada', 'Corrección solicitada'):
            self.entrar('juan.perez')
            pk = self.crear()['id']
            self.subir(pk)
            self.entrar('laura.mena')
            self.assertCaso(self.validar(pk, decision), 400, 'campo_vacio')  # sin observación no hay qué corregir
            self.assertEqual(self.validar(pk, decision, 'La foto está borrosa.').status_code, 200)
            self.assertEqual(self.estado(pk), (decision, 0))
            self.assertCaso(self.validar(pk, 'Aprobada'), 409, 'ya_validada')

            self.entrar('juan.perez')  # ve el motivo y vuelve a enviar
            d = self.json(self.api('get', f'atenciones/{pk}/validacion/'))
            self.assertEqual((d['historial'][0]['observacion'], d['puedeSubir']), ('La foto está borrosa.', True))
            self.subir(pk, PDF, 'acta.pdf')
            self.assertEqual(self.estado(pk), ('Por validar', 0))
            self.entrar('laura.mena')
            self.validar(pk, 'Aprobada')
            self.assertEqual(self.estado(pk), ('Aprobada', 1))
            self.assertEqual(Validacion.objects.filter(atencion=pk).count(), 2)

    def test_anular_una_aprobacion_quita_el_punto(self):
        self.entrar('juan.perez')
        pk = self.crear()['id']
        self.subir(pk)
        self.entrar('laura.mena')
        self.validar(pk, 'Aprobada')
        self.assertCaso(self.validar(pk, 'Corrección solicitada', 'x'), 409, 'ya_validada')
        self.assertEqual(self.validar(pk, 'Rechazada', 'Se aprobó por error.').status_code, 200)
        self.assertEqual(self.estado(pk), ('Rechazada', 0))

    def test_sin_evidencia_no_se_aprueba(self):
        self.entrar('juan.perez')
        pk = self.crear()['id']
        self.entrar('laura.mena')
        self.assertCaso(self.validar(pk, 'Aprobada'), 409, 'sin_evidencia')
        self.assertCaso(self.validar(pk, 'Inventada'), 400, 'referencia_invalida')

    def test_lo_que_no_suma_no_requiere_validacion(self):
        self.entrar('juan.perez')
        otra = self.crear(solicitanteEsDelegado=True)
        self.assertEqual(otra['validacion'], '')
        self.assertCaso(self.subir(otra['id']), 409, 'no_requiere_validacion')
        pendiente = self.crear(estado='Preparación')
        self.assertEqual((pendiente['validacion'], pendiente['fechaCompromiso']),
                         ('', (timezone.localdate() + timedelta(days=7)).isoformat()))
        self.assertCaso(self.subir(pendiente['id']), 409, 'no_realizada')
        self.assertEqual(self.json(self.api('post', f"atenciones/{pendiente['id']}/ejecutar/", {}))['validacion'],
                         'Por validar')


class QuienPuede(BaseEvidencias):
    def test_nadie_valida_lo_propio(self):
        laura = User.objects.get(username='laura.mena')
        self.entrar('laura.mena')
        propia = self.crear(responsableId=laura.pk)
        self.subir(propia['id'])
        self.assertCaso(self.validar(propia['id'], 'Aprobada'), 403, 'validacion_propia')
        # tampoco una que registró para otra persona, ni una a la que le subió la evidencia
        registrada = self.crear()
        self.subir(registrada['id'])
        self.assertCaso(self.validar(registrada['id'], 'Aprobada'), 403, 'validacion_propia')
        self.entrar('juan.perez')
        ajena = self.crear()
        self.entrar('laura.mena')
        self.subir(ajena['id'])
        self.assertCaso(self.validar(ajena['id'], 'Aprobada'), 403, 'validacion_propia')
        self.entrar_admin()
        for a in (propia, registrada, ajena):
            self.assertEqual(self.validar(a['id'], 'Aprobada').status_code, 200)

    def test_permisos_y_alcance(self):
        self.entrar('juan.perez')
        pk = self.crear()['id']
        evidencia = self.json(self.subir(pk))['evidencias'][0]['id']
        self.assertCaso(self.validar(pk, 'Aprobada'), 403, 'prohibido')
        self.assertEqual(self.client.get(reverse('validacion')).status_code, 403)
        self.assertEqual(self.api('get', 'validacion/').status_code, 403)
        self.assertNotIn(reverse('validacion'), self.client.get(reverse('dashboard')).content.decode())

        self.entrar('diego.vera')  # alcance propio: no ve la actividad de Juan ni sus archivos
        self.assertEqual(self.subir(pk).status_code, 404)
        self.assertEqual(self.api('get', f'evidencias/{evidencia}/').status_code, 404)
        self.client.logout()
        self.assertEqual(self.api('get', f'evidencias/{evidencia}/').status_code, 401)

        # un verificador de otra delegación tampoco
        u = User.objects.create_user('verifica', 'v@x.cl', 'Verifica123!', first_name='Vera')
        perfil = Perfil.objects.create(user=u, rol=Rol.objects.get(nombre='Verificador'))
        perfil.delegaciones.set(Delegacion.objects.filter(codigo='DEL-003'))
        self.entrar('verifica', 'Verifica123!')
        if perfil.rol.alcance != 'Todas las delegaciones':
            self.assertEqual(self.validar(pk, 'Aprobada').status_code, 404)
        perfil.delegaciones.set(Delegacion.objects.filter(codigo='DEL-001'))
        self.assertCaso(self.subir(pk), 403, 'prohibido')  # valida, pero no aporta evidencia
        self.assertEqual(self.client.get(reverse('validacion')).status_code, 200)
        self.assertEqual(self.validar(pk, 'Aprobada').status_code, 200)

    def test_bandeja_y_avisos(self):
        self.entrar('juan.perez')
        con, sin = self.crear()['id'], self.crear()['id']
        codigo = self.json(self.subir(con))['evidencias'][0]['codigo']
        self.subir(con, PNG, 'otra.png')  # dos archivos: la actividad aparece una sola vez
        self.assertIn('Tienes 1 actividad ', self.client.get(reverse('dashboard')).content.decode())
        self.entrar('laura.mena')
        r = self.json(self.api('get', 'validacion/'))
        self.assertEqual([a['id'] for a in r['actividades']], [con])
        self.assertEqual((r['conteo']['Por validar'], r['conteo']['Sin evidencia'], r['conteo']['Aprobada']), (1, 1, 1))
        r = self.json(self.api('get', 'validacion/?estado=Sin evidencia'))
        self.assertEqual([a['id'] for a in r['actividades']], [sin])
        self.assertIn('Hay 1 actividad con evidencia', self.client.get(reverse('dashboard')).content.decode())
        # con el código de la evidencia se llega a la actividad
        for ruta in ('validacion/', 'busqueda/'):
            r = self.json(self.api('get', f'{ruta}?q={codigo.lower()}'))
            self.assertEqual([a['id'] for a in r.get('actividades', r.get('resultados'))], [con], ruta)


class Archivos(BaseEvidencias):
    def setUp(self):
        self.entrar('juan.perez')
        self.pk = self.crear()['id']

    def test_formato_y_tamano(self):
        # manda el contenido, no el nombre
        self.assertCaso(self.subir(self.pk, b'<html><script>1</script>', 'foto.jpg'), 400, 'archivo_formato')
        self.assertCaso(self.subir(self.pk, JPG + b'0' * (EV.MAX_MB * 1024 * 1024), 'grande.jpg'), 400, 'archivo_grande')
        self.assertCaso(self.subir(self.pk, b'', 'vacia.jpg'), 400, 'campo_vacio')
        self.assertCaso(self.client.post(reverse('api_subir_evidencia', args=[self.pk])), 400, 'campo_vacio')
        self.assertFalse(Evidencia.objects.exists())
        for _ in range(EV.MAX_ARCHIVOS):
            self.subir(self.pk)
        self.assertCaso(self.subir(self.pk), 409, 'archivo_maximo')

    def test_descarga(self):
        e = self.json(self.subir(self.pk, PDF, 'C:\\fotos\\acta firmada.pdf'))['evidencias'][0]
        r = self.client.get(reverse('api_evidencia', args=[e['id']]))
        self.assertEqual((r.status_code, r['Content-Type'], b''.join(r.streaming_content)), (200, 'application/pdf', PDF))
        self.assertEqual((r['X-Content-Type-Options'], r['Cache-Control']), ('nosniff', 'private, no-store'))
        r.close()
        ruta = Evidencia.objects.get(pk=e['id']).archivo
        self.assertNotIn('acta', ruta.name)  # en disco queda con un nombre al azar
        Path(ruta.path).unlink()
        self.assertEqual(self.client.get(reverse('api_evidencia', args=[e['id']])).status_code, 404)

    def test_quitar_solo_antes_de_la_revision(self):
        e = self.json(self.subir(self.pk))['evidencias'][0]
        self.assertTrue(e['puedeQuitar'])
        ruta = Path(Evidencia.objects.get(pk=e['id']).archivo.path)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api('delete', f"evidencias/{e['id']}/").status_code, 200)
        self.assertFalse(ruta.exists())
        segunda = self.json(self.subir(self.pk))['evidencias'][0]
        self.assertNotEqual(segunda['codigo'], e['codigo'])  # los códigos no se reutilizan
        self.entrar('laura.mena')
        self.assertCaso(self.api('delete', f"evidencias/{segunda['id']}/"), 409, 'evidencia_revisada')  # no es suya
        self.validar(self.pk, 'Corrección solicitada', 'Falta el acta.')
        self.entrar('juan.perez')
        self.assertCaso(self.api('delete', f"evidencias/{segunda['id']}/"), 409, 'evidencia_revisada')
        # quitar la corrección recién enviada devuelve la actividad a «Corrección solicitada»
        tercera = self.json(self.subir(self.pk))['evidencias'][1]
        self.assertEqual(self.estado(self.pk)[0], 'Por validar')
        self.api('delete', f"evidencias/{tercera['id']}/")
        self.assertEqual(self.estado(self.pk)[0], 'Corrección solicitada')

    def test_aprobada_no_recibe_mas_archivos(self):
        self.subir(self.pk)
        self.entrar('laura.mena')
        self.validar(self.pk, 'Aprobada')
        self.entrar('juan.perez')
        self.assertCaso(self.subir(self.pk), 409, 'ya_validada')


class ApiRest(BaseEvidencias):
    def rest(self, usuario):
        cliente = APIClient()
        r = cliente.post('/api/v1/token/', {'username': usuario, 'password': 'Demo1234!'}, format='json')
        cliente.credentials(HTTP_AUTHORIZATION='Bearer ' + r.json()['access'])
        return cliente

    def test_ciclo_por_la_api(self):
        juan, laura, diego = self.rest('juan.perez'), self.rest('laura.mena'), self.rest('diego.vera')
        self.entrar('juan.perez')
        a = juan.post('/api/v1/atenciones/', self.datos(), format='json').json()
        self.assertEqual((a['validacion'], a['evidencias'], a['puntaje']), ('Por validar', 0, 0))
        url = f"/api/v1/atenciones/{a['id']}/"
        r = juan.post(url + 'evidencias/', {'archivo': SimpleUploadedFile('f.png', PNG)}, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(juan.get(url + 'evidencias/').json()), 1)
        r = laura.get(f"{url}evidencias/{r.json()['id']}/")
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'image/png'))
        r.close()
        self.assertEqual(diego.get(url + 'evidencias/').status_code, 404)
        self.assertEqual(juan.post(url + 'validar/', {'resultado': 'Aprobada'}, format='json').status_code, 403)

        r = laura.post(url + 'validar/', {'resultado': 'Corrección solicitada', 'observacion': 'Corrige la descripción.'},
                       format='json')
        self.assertEqual((r.status_code, r.json()['validacion']), (200, 'Corrección solicitada'))
        # ya revisada: no se borra, pero se puede corregir y vuelve a la bandeja
        self.assertEqual((juan.delete(url).status_code, juan.delete(url).json()['error']), (409, 'ya_validada'))
        r = juan.put(url, self.datos(descripcion='Descripción ya corregida.'), format='json')
        self.assertEqual((r.status_code, r.json()['validacion']), (200, 'Por validar'))
        r = laura.post(url + 'validar/', {'resultado': 'Aprobada'}, format='json')
        self.assertEqual((r.json()['validacion'], r.json()['puntaje']), ('Aprobada', 1))
        # aprobada: no se modifica ni se borra
        r = juan.put(url, self.datos(), format='json')
        self.assertEqual((r.status_code, r.json()['error']), (409, 'ya_validada'))
        self.assertEqual(juan.delete(url).status_code, 409)


class DatosExistentes(BaseEvidencias):
    def test_la_migracion_conserva_los_puntos(self):
        Validacion.objects.all().delete()
        Atencion.objects.update(validacion='')
        otra = Atencion.objects.get(codigo='AT-001')
        Atencion.objects.filter(pk=otra.pk).update(clasificacion=Atencion.OTRA_GESTION)
        migracion = importlib.import_module('dashboard.migrations.0013_validar_existentes')
        migracion.aprobar_existentes(apps, None)
        a = Atencion.objects.get(codigo='AT-002')
        self.assertEqual((a.validacion, a.puntaje, a.validaciones.get().verificador), ('Aprobada', 1, None))
        otra.refresh_from_db()
        self.assertEqual((otra.validacion, otra.validaciones.count()), ('', 0))
