"""Deja funcionando los trimestres en bases existentes:
  - crea los que ya tienen actividades y los del año en curso, hasta el trimestre actual;
  - da el permiso «Gestionar trimestres» a los roles que ya gestionan usuarios (Administrador)."""
from django.db import migrations
from django.utils import timezone

PERMISO = 'Gestionar trimestres'


def _trimestre(dia):
    return dia.year, (dia.month - 1) // 3 + 1


def cargar(apps, schema_editor):
    Trimestre = apps.get_model('dashboard', 'Trimestre')
    Atencion = apps.get_model('dashboard', 'Atencion')
    Rol = apps.get_model('dashboard', 'Rol')

    hoy = timezone.localdate()
    primera = Atencion.objects.order_by('fecha').values_list('fecha', flat=True).first() or hoy
    anio, q = min(_trimestre(primera), (hoy.year, 1))
    while (anio, q) <= _trimestre(hoy):
        Trimestre.objects.get_or_create(anio=anio, numero=q)
        anio, q = (anio, q + 1) if q < 4 else (anio + 1, 1)

    for rol in Rol.objects.all():
        permisos = rol.permisos or []
        if 'Gestionar usuarios' in permisos and PERMISO not in permisos:
            rol.permisos = permisos + [PERMISO]
            rol.save(update_fields=['permisos'])


def quitar_permiso(apps, schema_editor):
    Rol = apps.get_model('dashboard', 'Rol')
    for rol in Rol.objects.all():
        if PERMISO in (rol.permisos or []):
            rol.permisos = [p for p in rol.permisos if p != PERMISO]
            rol.save(update_fields=['permisos'])


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0010_trimestres'),
    ]

    operations = [
        migrations.RunPython(cargar, quitar_permiso),
    ]
