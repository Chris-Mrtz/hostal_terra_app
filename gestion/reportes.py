"""
Reportes de gestión (RF-14, HU-06). Solo ADMIN (RNF-SEG-02).

Regla de agregaciones y anotaciones:
  * aggregate -> la respuesta es UN número del periodo (ingresos, ticket promedio, total de reservas, noches ocupadas).
  * annotate  -> hay UN valor por grupo (por mes, por categoría, por canal).
Todo con el ORM (consultas parametrizadas, RNF-SEG-07).
"""
import csv
import io
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Sum, Value, DateField
from django.db.models.functions import Greatest, Least, TruncMonth
from django.utils import timezone

from .models import (
    CategoriaServicio, CanalOrigen, ConsumoServicio, EstadoConsumo, EstadoPago, EstadoReembolso, EstadoReserva, Habitacion, Pago,
    Reembolso, Reserva,
)

MAX_DIAS = 366


def _limites(desde: date, hasta: date):
    """Periodo inclusivo [desde, hasta] como instantes locales: [00:00 de desde, 00:00 del día siguiente a hasta)."""
    zona = timezone.get_current_timezone()
    ini = timezone.make_aware(datetime.combine(desde, time.min), zona)
    fin = timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min), zona)
    return ini, fin


def calcular(desde: date, hasta: date) -> dict:
    """Todas las métricas de un periodo inclusivo [desde, hasta]."""
    dias = (hasta - desde).days + 1
    ini, fin = _limites(desde, hasta)

    # --- Pagos PAGADO del periodo (los anulados no cuentan como ingreso) ----------
    pagos = Pago.objects.filter(estado_pago=EstadoPago.PAGADO, fecha_pago__gte=ini, fecha_pago__lt=fin)

    # aggregate: un solo número del periodo (ingresos por alojamiento, ticket promedio, cantidad).
    totales = pagos.aggregate(total=Sum("monto_total"), promedio=Avg("monto_total"), cantidad=Count("id"))
    # Los reembolsos completados en el periodo se descuentan (por su fecha de devolución).
    reembolsos = Reembolso.objects.filter(
        estado=EstadoReembolso.COMPLETADO, fecha_completado__gte=ini, fecha_completado__lt=fin
    )
    reembolsado = int(reembolsos.aggregate(total=Sum("monto"))["total"] or 0)
    ingresos = int(totales["total"] or 0) - reembolsado

    # annotate: un valor por mes (TruncMonth sobre fecha_pago), neto de reembolsos del mes.
    neto_mes: dict[str, int] = {}
    for f in pagos.annotate(mes=TruncMonth("fecha_pago")).values("mes").annotate(total=Sum("monto_total")):
        neto_mes[f["mes"].strftime("%Y-%m")] = int(f["total"])
    for f in reembolsos.annotate(mes=TruncMonth("fecha_completado")).values("mes").annotate(total=Sum("monto")):
        clave = f["mes"].strftime("%Y-%m")
        neto_mes[clave] = neto_mes.get(clave, 0) - int(f["total"])
    por_mes = [{"mes": mes, "total": total} for mes, total in sorted(neto_mes.items())]

    # --- Servicios por categoría: consumos confirmados o devueltos -----------------
    consumos = ConsumoServicio.objects.filter(
        estado__in=(EstadoConsumo.CONFIRMADO, EstadoConsumo.DEVUELTO), fecha_solicitud__gte=ini, fecha_solicitud__lt=fin
    )
    por_cat = {
        f["servicio__categoria"]: int(f["total"])
        for f in consumos.values("servicio__categoria").annotate(total=Sum("subtotal"))
    }
    servicios_categoria = [
        {"categoria": c.value, "etiqueta": c.label, "total": por_cat.get(c.value, 0)} for c in CategoriaServicio
    ]
    ingresos_servicios = sum(c["total"] for c in servicios_categoria)

    # --- Reservas por canal (sin canceladas): estadías que LLEGAN en el periodo ----
    reservas = Reserva.objects.exclude(estado_reserva=EstadoReserva.CANCELADA).filter(
        fecha_inicio__gte=desde, fecha_inicio__lte=hasta
    )
    total_reservas = reservas.aggregate(n=Count("id"))["n"]
    por_canal = {f["canal_origen"]: f["n"] for f in reservas.values("canal_origen").annotate(n=Count("id"))}
    canales = [
        {
            "canal": c.value, "etiqueta": c.label, "cantidad": por_canal.get(c.value, 0),
            "porcentaje": round(por_canal.get(c.value, 0) * 100 / total_reservas, 1) if total_reservas else 0.0,
        }
        for c in CanalOrigen
    ]

    # --- Ocupación: noches recortadas al periodo ÷ (habitaciones × días) -----------
    # noches = min(salida, hasta+1) - max(llegada, desde); la salida no ocupa la noche.
    fin_noches = hasta + timedelta(days=1)
    recortadas = (
        Reserva.objects.exclude(estado_reserva=EstadoReserva.CANCELADA)
        .filter(fecha_inicio__lt=fin_noches, fecha_fin__gt=desde)
        .annotate(
            noches_periodo=ExpressionWrapper(
                Least(F("fecha_fin"), Value(fin_noches, output_field=DateField()))
                - Greatest(F("fecha_inicio"), Value(desde, output_field=DateField())),
                output_field=DurationField(),
            )
        )
        .aggregate(total=Sum("noches_periodo"))["total"]
    )
    noches_ocupadas = round(recortadas.total_seconds() / 86400) if recortadas else 0
    # Las 6 habitaciones siempre: el denominador no cambia si una se bloquea, y los periodos son comparables.
    noches_disponibles = Habitacion.objects.count() * dias
    ocupacion_pct = round(noches_ocupadas * 100 / noches_disponibles, 1) if noches_disponibles else 0.0

    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "dias": dias},
        "ingresos_alojamiento": ingresos,
        "reembolsos_total": reembolsado,
        "cantidad_pagos": totales["cantidad"],
        "ticket_promedio": int(round(totales["promedio"])) if totales["promedio"] is not None else 0,
        "ingresos_por_mes": por_mes,
        "ingresos_servicios": ingresos_servicios,
        "servicios_por_categoria": servicios_categoria,
        "reservas_total": total_reservas,
        "reservas_por_canal": canales,
        "ocupacion": {"noches_ocupadas": noches_ocupadas, "noches_disponibles": noches_disponibles, "porcentaje": ocupacion_pct},
    }


INDICADORES = (
    ("ingresos_alojamiento", "Ingresos por alojamiento (CLP)", lambda r: r["ingresos_alojamiento"]),
    ("ingresos_servicios", "Ingresos por servicios (CLP)", lambda r: r["ingresos_servicios"]),
    ("ticket_promedio", "Ticket promedio (CLP)", lambda r: r["ticket_promedio"]),
    ("reservas_total", "Reservas (sin canceladas)", lambda r: r["reservas_total"]),
    ("ocupacion", "Ocupación (%)", lambda r: r["ocupacion"]["porcentaje"]),
)


def comparar(actual: dict, anterior: dict) -> list[dict]:
    """Diferencia absoluta y porcentual de cada indicador (porcentaje nulo si el periodo base vale 0)."""
    filas = []
    for clave, etiqueta, valor in INDICADORES:
        a, b = valor(actual), valor(anterior)
        filas.append({
            "clave": clave, "etiqueta": etiqueta, "actual": a, "comparado": b,
            "diferencia": round(a - b, 1), "porcentaje": round((a - b) * 100 / b, 1) if b else None,
        })
    return filas


# ---------------------------------------------------------------------------
# Exportación
# ---------------------------------------------------------------------------
def _celda_segura(valor):
    """Evita la inyección de fórmulas en planillas (OWASP CSV injection)."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor
    return valor


def _tablas(reporte: dict, comparado: dict | None, filas_comp: list[dict] | None):
    """Estructura común para CSV y PDF: lista de (título, encabezados, filas)."""
    p = reporte["periodo"]
    tablas = [("Resumen " + f"{p['desde']} a {p['hasta']}", ["Indicador", "Valor"], [
        ["Ingresos por alojamiento (CLP)", reporte["ingresos_alojamiento"]],
        ["Pagos registrados", reporte["cantidad_pagos"]],
        ["Ticket promedio (CLP)", reporte["ticket_promedio"]],
        ["Ingresos por servicios (CLP)", reporte["ingresos_servicios"]],
        ["Reservas (sin canceladas)", reporte["reservas_total"]],
        ["Noches ocupadas", reporte["ocupacion"]["noches_ocupadas"]],
        ["Noches disponibles", reporte["ocupacion"]["noches_disponibles"]],
        ["Ocupación (%)", reporte["ocupacion"]["porcentaje"]],
    ])]
    tablas.append(("Ingresos por mes", ["Mes", "Total (CLP)"], [[m["mes"], m["total"]] for m in reporte["ingresos_por_mes"]] or [["—", 0]]))
    tablas.append(("Servicios por categoría", ["Categoría", "Total (CLP)"], [[c["etiqueta"], c["total"]] for c in reporte["servicios_por_categoria"]]))
    tablas.append(("Reservas por canal", ["Canal", "Reservas", "%"], [[c["etiqueta"], c["cantidad"], c["porcentaje"]] for c in reporte["reservas_por_canal"]]))
    if filas_comp:
        q = comparado["periodo"]
        tablas.append((f"Comparación con {q['desde']} a {q['hasta']}", ["Indicador", "Periodo actual", "Periodo comparado", "Diferencia", "Variación %"],
                       [[f["etiqueta"], f["actual"], f["comparado"], f["diferencia"], "" if f["porcentaje"] is None else f["porcentaje"]] for f in filas_comp]))
    return tablas


def exportar_csv(reporte, comparado=None, filas_comp=None) -> bytes:
    """CSV para Excel en Chile: separador ';', UTF-8 con BOM."""
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    for titulo, cab, filas in _tablas(reporte, comparado, filas_comp):
        w.writerow([_celda_segura(titulo)])
        w.writerow(cab)
        for f in filas:
            w.writerow([_celda_segura(c) for c in f])
        w.writerow([])
    return salida.getvalue().encode("utf-8-sig")


def exportar_pdf(reporte, comparado=None, filas_comp=None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    estilos = getSampleStyleSheet()
    p = reporte["periodo"]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Reporte Hostal Terra {p['desde']} a {p['hasta']}")
    elementos = [Paragraph("Hostal Terra — Reporte de gestión", estilos["Title"]),
                 Paragraph(f"Periodo: {p['desde']} a {p['hasta']} ({p['dias']} días). Generado: {timezone.localtime():%d-%m-%Y %H:%M}", estilos["Normal"]),
                 Spacer(1, 6 * mm)]
    for titulo, cab, filas in _tablas(reporte, comparado, filas_comp):
        elementos.append(Paragraph(titulo, estilos["Heading3"]))
        datos = [cab] + [[f"{c:,}".replace(",", ".") if isinstance(c, int) else c for c in fila] for fila in filas]
        t = Table(datos, hAlign="LEFT", repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9ecef")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#adb5bd")),
            ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ]))
        elementos += [t, Spacer(1, 4 * mm)]
    doc.build(elementos)
    return buffer.getvalue()
