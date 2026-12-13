"""Los cargos de la directiva pasan a una lista libre (modelo Dirigente). Los tesoreros y secretarios
ya registrados se traspasan antes de eliminar sus columnas, así no se pierde nada."""
import django.db.models.deletion
from django.db import migrations, models

CARGOS = [('tesorero', 'Tesorero(a)'), ('secretario', 'Secretario(a)')]


def traspasar(apps, schema_editor):
    Organizacion = apps.get_model('dashboard', 'OrganizacionComunitaria')
    Dirigente = apps.get_model('dashboard', 'Dirigente')
    for o in Organizacion.objects.all():
        for campo, cargo in CARGOS:
            nombre, rut, telefono = (getattr(o, f'{campo}_{d}') for d in ('nombre', 'rut', 'telefono'))
            if nombre or rut or telefono:
                Dirigente.objects.create(organizacion=o, cargo=cargo, nombre=nombre or 'Sin nombre',
                                         rut=rut, telefono=telefono)


def devolver(apps, schema_editor):
    """Al revertir solo caben un tesorero y un secretario: los demás cargos se pierden."""
    for campo, cargo in CARGOS:
        for d in apps.get_model('dashboard', 'Dirigente').objects.filter(cargo=cargo).order_by('-pk'):
            o = d.organizacion
            for dato in ('nombre', 'rut', 'telefono'):
                setattr(o, f'{campo}_{dato}', getattr(d, dato))
            o.save()


class Migration(migrations.Migration):

    dependencies = [('dashboard', '0014_apelaciones')]

    operations = [
        migrations.CreateModel(
            name='Dirigente',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('cargo', models.CharField(max_length=60)),
                ('nombre', models.CharField(max_length=150)),
                ('rut', models.CharField(blank=True, db_index=True, max_length=12)),
                ('telefono', models.CharField(blank=True, max_length=30)),
                ('organizacion', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                                   related_name='dirigentes', to='dashboard.organizacioncomunitaria')),
            ],
            options={'ordering': ['pk']},
        ),
        migrations.RunPython(traspasar, devolver),
    ] + [
        migrations.RemoveField(model_name='organizacioncomunitaria', name=f'{campo}_{dato}')
        for campo, _ in CARGOS for dato in ('nombre', 'rut', 'telefono')
    ]
