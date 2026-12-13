"""Las actividades que ya estaban realizadas antes de existir la validación conservan su puntaje:
quedan aprobadas, con una nota en el historial que lo explica."""
from django.db import migrations

NOTA = 'Registrada antes de que existiera la validación de evidencias: conserva su puntaje.'


def aprobar_existentes(apps, schema_editor):
    Atencion = apps.get_model('dashboard', 'Atencion')
    Validacion = apps.get_model('dashboard', 'Validacion')
    # Las mismas condiciones de matriz.puede_sumar: el resto no requiere validación.
    ids = list(Atencion.objects.filter(estado='Ejecutada', clasificacion='Atención ciudadana', item__isnull=False,
                                       ejecutada_el__isnull=False, validacion='')
               .exclude(telefono='').values_list('pk', flat=True))
    Atencion.objects.filter(pk__in=ids).update(validacion='Aprobada')
    Validacion.objects.bulk_create(
        [Validacion(atencion_id=pk, resultado='Aprobada', observacion=NOTA) for pk in ids], batch_size=500)


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0012_evidencias_y_validacion'),
    ]

    operations = [
        migrations.RunPython(aprobar_existentes, migrations.RunPython.noop),
    ]
