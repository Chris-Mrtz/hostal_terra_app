import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('gestion', '0004_merge_20261114_1027'),
    ]

    operations = [
        migrations.CreateModel(
            name='FotoHabitacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo_mime', models.CharField(choices=[('image/jpeg', 'JPEG'), ('image/png', 'PNG'), ('application/pdf', 'PDF')], editable=False, max_length=30)),
                ('tamano_bytes', models.PositiveIntegerField(editable=False)),
                ('hash_sha256', models.CharField(editable=False, max_length=64)),
                ('fecha_carga', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('contenido', models.BinaryField()),
                ('orden', models.PositiveSmallIntegerField(default=0)),
                ('descripcion', models.CharField(blank=True, help_text="Texto alternativo para lectores de pantalla. Ej.: 'Cama matrimonial y ventana al jardín'.", max_length=120)),
                ('habitacion', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='fotos', to='gestion.habitacion')),
            ],
            options={
                'verbose_name': 'foto de habitación',
                'verbose_name_plural': 'fotos de habitaciones',
                'db_table': 'foto_habitacion',
                'ordering': ['habitacion', 'orden'],
            },
        ),
        migrations.AddConstraint(
            model_name='fotohabitacion',
            constraint=models.UniqueConstraint(fields=('habitacion', 'orden'), name='uq_foto_hab_orden'),
        ),
        migrations.AddConstraint(
            model_name='fotohabitacion',
            constraint=models.CheckConstraint(condition=models.Q(('tamano_bytes__gt', 0)), name='ck_foto_hab_tamano'),
        ),
        migrations.AddConstraint(
            model_name='fotohabitacion',
            constraint=models.CheckConstraint(condition=models.Q(('tipo_mime', 'image/jpeg')), name='ck_foto_hab_mime'),
        ),
    ]
