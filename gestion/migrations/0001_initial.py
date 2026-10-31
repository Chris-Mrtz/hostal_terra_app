# Django 5.2.18

import django.core.validators
import django.db.models.deletion
import django.utils.timezone
import gestion.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BitacoraAuditoria",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("accion_realizada", models.CharField(max_length=100)),
                ("tabla_afectada", models.CharField(max_length=60)),
                (
                    "id_registro_afectado",
                    models.PositiveBigIntegerField(blank=True, null=True),
                ),
                ("fecha_hora", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "usuario",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="auditorias",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "bitácora de auditoría",
                "verbose_name_plural": "bitácora de auditoría",
                "db_table": "bitacora_auditoria",
                "ordering": ["-fecha_hora"],
            },
        ),
        migrations.CreateModel(
            name="Habitacion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("numero", models.CharField(max_length=10, unique=True)),
                (
                    "tipo_habitacion",
                    models.CharField(
                        choices=[
                            ("DOBLE", "Doble con baño privado"),
                            ("MATRIMONIAL", "Matrimonial con baño privado"),
                        ],
                        default="DOBLE",
                        max_length=15,
                    ),
                ),
                (
                    "capacidad_plazas",
                    models.PositiveIntegerField(
                        validators=[django.core.validators.MinValueValidator(1)]
                    ),
                ),
                (
                    "precio_noche",
                    models.DecimalField(
                        decimal_places=0,
                        max_digits=10,
                        validators=[django.core.validators.MinValueValidator(0)],
                    ),
                ),
                (
                    "estado_limpieza",
                    models.CharField(
                        choices=[
                            ("LIMPIA", "Limpia"),
                            ("SUCIA", "Sucia"),
                            ("MANTENIMIENTO", "Mantenimiento"),
                        ],
                        default="LIMPIA",
                        max_length=15,
                    ),
                ),
                ("disponible", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "habitación",
                "verbose_name_plural": "habitaciones",
                "db_table": "habitacion",
                "ordering": ["numero"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("capacidad_plazas__gt", 0)),
                        name="ck_hab_capacidad",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("precio_noche__gte", 0)),
                        name="ck_hab_precio",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Huesped",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombres", models.CharField(max_length=100)),
                ("apellidos", models.CharField(max_length=100)),
                (
                    "tipo_documento",
                    models.CharField(
                        choices=[
                            ("RUT", "RUT"),
                            ("PASAPORTE", "Pasaporte"),
                            ("DNI", "DNI"),
                        ],
                        default="RUT",
                        max_length=10,
                    ),
                ),
                ("num_documento_cifrado", models.CharField(max_length=255)),
                (
                    "documento_hash",
                    models.CharField(editable=False, max_length=64, unique=True),
                ),
                ("fec_vencimiento_doc", models.DateField(blank=True, null=True)),
                ("nacionalidad", models.CharField(max_length=60)),
                ("email", models.EmailField(max_length=254)),
                ("telefono", models.CharField(blank=True, max_length=20)),
                (
                    "consentimiento_ley",
                    models.BooleanField(
                        default=False,
                        help_text="Consentimiento informado (Leyes N° 19.628 y N° 21.719). Obligatorio.",
                    ),
                ),
                (
                    "fecha_retencion_max",
                    models.DateField(
                        default=gestion.models.fecha_retencion_por_defecto,
                        help_text="Fecha límite legal para conservar los datos; luego se eliminan.",
                    ),
                ),
            ],
            options={
                "verbose_name": "huésped",
                "verbose_name_plural": "huéspedes",
                "db_table": "huesped",
                "ordering": ["apellidos", "nombres"],
                "indexes": [models.Index(fields=["email"], name="ix_huesped_email")],
            },
        ),
        migrations.CreateModel(
            name="Reserva",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "codigo_reserva",
                    models.CharField(
                        default=gestion.models.generar_codigo_reserva,
                        editable=False,
                        max_length=20,
                        unique=True,
                    ),
                ),
                (
                    "fecha_inicio",
                    models.DateField(help_text="Fecha de llegada (check-in)."),
                ),
                (
                    "fecha_fin",
                    models.DateField(help_text="Fecha de salida (check-out)."),
                ),
                (
                    "canal_origen",
                    models.CharField(
                        choices=[
                            ("BOOKING", "Booking.com"),
                            ("DIRECTA", "Directa"),
                            ("WEB", "Pre-registro web"),
                        ],
                        default="DIRECTA",
                        max_length=10,
                    ),
                ),
                (
                    "estado_reserva",
                    models.CharField(
                        choices=[
                            ("PENDIENTE", "Pendiente"),
                            ("CONFIRMADA", "Confirmada"),
                            ("CHECKIN", "Check-in"),
                            ("CHECKOUT", "Check-out"),
                            ("CANCELADA", "Cancelada"),
                        ],
                        default="PENDIENTE",
                        max_length=10,
                    ),
                ),
                ("fecha_checkin", models.DateTimeField(blank=True, null=True)),
                ("fecha_checkout", models.DateTimeField(blank=True, null=True)),
                (
                    "habitacion",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="reservas",
                        to="gestion.habitacion",
                    ),
                ),
                (
                    "huesped",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="reservas",
                        to="gestion.huesped",
                    ),
                ),
                (
                    "usuario_crea",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reservas_creadas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "reserva",
                "ordering": ["-fecha_inicio"],
            },
        ),
        migrations.CreateModel(
            name="Pago",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "monto_total",
                    models.DecimalField(
                        decimal_places=0,
                        max_digits=10,
                        validators=[django.core.validators.MinValueValidator(0)],
                    ),
                ),
                (
                    "metodo_pago",
                    models.CharField(
                        choices=[
                            ("EFECTIVO", "Efectivo"),
                            ("TARJETA", "Tarjeta"),
                            ("TRANSFERENCIA", "Transferencia"),
                        ],
                        default="EFECTIVO",
                        max_length=15,
                    ),
                ),
                (
                    "estado_pago",
                    models.CharField(
                        choices=[
                            ("PENDIENTE", "Pendiente"),
                            ("PAGADO", "Pagado"),
                            ("ANULADO", "Anulado"),
                        ],
                        default="PAGADO",
                        max_length=10,
                    ),
                ),
                (
                    "num_comprobante",
                    models.CharField(
                        default=gestion.models.generar_num_comprobante,
                        max_length=30,
                        unique=True,
                    ),
                ),
                ("fecha_pago", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "reserva",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="pagos",
                        to="gestion.reserva",
                    ),
                ),
            ],
            options={
                "db_table": "pago",
                "ordering": ["-fecha_pago"],
            },
        ),
        migrations.CreateModel(
            name="LogSincronizacion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("fecha_hora", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "canal_externo",
                    models.CharField(default="Booking.com", max_length=40),
                ),
                (
                    "codigo_http",
                    models.IntegerField(
                        help_text="Código HTTP de la respuesta (0 = sin conexión)."
                    ),
                ),
                (
                    "estado_sync",
                    models.CharField(
                        choices=[("EXITO", "Éxito"), ("ERROR", "Error")], max_length=10
                    ),
                ),
                ("mensaje_detalle", models.CharField(max_length=255)),
                (
                    "reserva",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="logs_sync",
                        to="gestion.reserva",
                    ),
                ),
            ],
            options={
                "verbose_name": "log de sincronización",
                "verbose_name_plural": "logs de sincronización",
                "db_table": "log_sincronizacion",
                "ordering": ["-fecha_hora"],
            },
        ),
        migrations.CreateModel(
            name="ServicioSecundario",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("nombre_producto", models.CharField(max_length=120)),
                (
                    "categoria",
                    models.CharField(
                        choices=[
                            ("ARTESANIA", "Artesanía"),
                            ("CAMPING", "Camping"),
                            ("CAFETERIA", "Cafetería"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "precio_unitario",
                    models.DecimalField(
                        decimal_places=0,
                        max_digits=10,
                        validators=[django.core.validators.MinValueValidator(0)],
                    ),
                ),
                ("stock_disponible", models.PositiveIntegerField(default=0)),
                ("activo", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "servicio secundario",
                "verbose_name_plural": "servicios secundarios",
                "db_table": "servicio_secundario",
                "ordering": ["categoria", "nombre_producto"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("precio_unitario__gte", 0)),
                        name="ck_serv_precio",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ConsumoServicio",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "tipo_operacion",
                    models.CharField(
                        choices=[
                            ("VENTA", "Venta"),
                            ("ARRIENDO", "Arriendo"),
                            ("SOLICITUD_HUESPED", "Solicitud del huésped"),
                        ],
                        default="VENTA",
                        max_length=20,
                    ),
                ),
                (
                    "cantidad",
                    models.PositiveIntegerField(
                        default=1,
                        validators=[django.core.validators.MinValueValidator(1)],
                    ),
                ),
                (
                    "subtotal",
                    models.DecimalField(
                        decimal_places=0, default=0, editable=False, max_digits=12
                    ),
                ),
                (
                    "fecha_solicitud",
                    models.DateTimeField(default=django.utils.timezone.now),
                ),
                (
                    "reserva",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="consumos",
                        to="gestion.reserva",
                    ),
                ),
                (
                    "servicio",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="consumos",
                        to="gestion.serviciosecundario",
                    ),
                ),
            ],
            options={
                "verbose_name": "consumo de servicio",
                "verbose_name_plural": "consumos de servicios",
                "db_table": "consumo_servicio",
                "ordering": ["-fecha_solicitud"],
            },
        ),
        migrations.CreateModel(
            name="PerfilUsuario",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "rol",
                    models.CharField(
                        choices=[
                            ("ADMIN", "Administradora / Gerente"),
                            ("RECEPCIONISTA", "Recepcionista"),
                        ],
                        default="RECEPCIONISTA",
                        max_length=15,
                    ),
                ),
                (
                    "usuario",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="perfil",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "perfil de usuario",
                "verbose_name_plural": "perfiles de usuario",
                "db_table": "perfil_usuario",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("rol__in", ["ADMIN", "RECEPCIONISTA"])),
                        name="ck_perfil_rol",
                    )
                ],
            },
        ),
        migrations.AddIndex(
            model_name="reserva",
            index=models.Index(
                fields=["habitacion", "fecha_inicio", "fecha_fin"],
                name="ix_reserva_hab_fechas",
            ),
        ),
        migrations.AddIndex(
            model_name="reserva",
            index=models.Index(fields=["estado_reserva"], name="ix_reserva_estado"),
        ),
        migrations.AddConstraint(
            model_name="reserva",
            constraint=models.CheckConstraint(
                condition=models.Q(("fecha_fin__gt", models.F("fecha_inicio"))),
                name="ck_reserva_fechas",
            ),
        ),
        migrations.AddConstraint(
            model_name="reserva",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "estado_reserva__in",
                        ["PENDIENTE", "CONFIRMADA", "CHECKIN", "CHECKOUT", "CANCELADA"],
                    )
                ),
                name="ck_reserva_estado",
            ),
        ),
        migrations.AddConstraint(
            model_name="reserva",
            constraint=models.CheckConstraint(
                condition=models.Q(("canal_origen__in", ["BOOKING", "DIRECTA", "WEB"])),
                name="ck_reserva_canal",
            ),
        ),
        migrations.AddConstraint(
            model_name="pago",
            constraint=models.CheckConstraint(
                condition=models.Q(("monto_total__gte", 0)), name="ck_pago_monto"
            ),
        ),
        migrations.AddConstraint(
            model_name="consumoservicio",
            constraint=models.CheckConstraint(
                condition=models.Q(("cantidad__gt", 0)), name="ck_consumo_cantidad"
            ),
        ),
        migrations.AddConstraint(
            model_name="consumoservicio",
            constraint=models.CheckConstraint(
                condition=models.Q(("subtotal__gte", 0)), name="ck_consumo_subtotal"
            ),
        ),
    ]
