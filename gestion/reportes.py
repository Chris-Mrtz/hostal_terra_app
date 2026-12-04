"""
Reportes de gestión (RF-14, HU-06). Solo ADMIN (RNF-SEG-02).

Regla de agregaciones y anotaciones:
  * aggregate -> la respuesta es UN número del periodo (ingresos, ticket promedio, total de reservas, noches ocupadas).
  * annotate  -> hay UN valor por grupo (por mes, categoría, canal o nacionalidad).
Todo con el ORM (consultas parametrizadas, RNF-SEG-07).
"""
import csv
import io
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, Count, DateField, DurationField, F, Sum, Value
from django.db.models.functions import Greatest, Least, TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from .models import (
    CategoriaServicio, CanalOrigen, ConsumoServicio, EstadoConsumo, EstadoPago, EstadoReembolso, EstadoReserva, Habitacion, Pago,
    Reembolso, Reserva,
)

MAX_DIAS = 366
# Granularidad del gráfico de evolución según el largo del periodo: día, semana (lunes) o mes.
UMBRAL_DIA, UMBRAL_SEMANA = 31, 93


def _limites(desde: date, hasta: date):
    """Periodo inclusivo [desde, hasta] como instantes locales: [00:00 de desde, 00:00 del día siguiente a hasta)."""
    zona = timezone.get_current_timezone()
    ini = timezone.make_aware(datetime.combine(desde, time.min), zona)
    fin = timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min), zona)
    return ini, fin


def _pct(parte, total):
    """Porcentaje con un decimal; 0.0 si el total es 0."""
    return round(parte * 100 / total, 1) if total else 0.0


def _noches_ocupadas(no_canceladas, desde: date, hasta: date) -> int:
    """Noches de reservas no canceladas recortadas a [desde, hasta]; la salida no ocupa la noche."""
    fin_noches = hasta + timedelta(days=1)
    noches = Least(F("fecha_fin"), Value(fin_noches, output_field=DateField())) - Greatest(
        F("fecha_inicio"), Value(desde, output_field=DateField())
    )
    recortadas = no_canceladas.filter(fecha_inicio__lt=fin_noches, fecha_fin__gt=desde).aggregate(
        total=Sum(noches, output_field=DurationField())
    )["total"]
    return round(recortadas.total_seconds() / 86400) if recortadas else 0


def _granularidad(dias: int) -> str:
    return "dia" if dias <= UMBRAL_DIA else "semana" if dias <= UMBRAL_SEMANA else "mes"


def _inicio_tramo(d: date, gran: str) -> date:
    if gran == "semana":
        return d - timedelta(days=d.weekday())
    if gran == "mes":
        return d.replace(day=1)
    return d


def _siguiente_tramo(d: date, gran: str) -> date:
    if gran == "dia":
        return d + timedelta(days=1)
    if gran == "semana":
        return d + timedelta(days=7)
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _evolucion(no_canceladas, pagos, reembolsos, desde: date, hasta: date, n_habitaciones: int) -> dict:
    """Por tramo: reservas que llegan (por canal), ingresos netos de reembolsos y cantidad de pagos.

    Usa annotate con Trunc y deja los tramos vacíos en 0."""
    dias = (hasta - desde).days + 1
    gran = _granularidad(dias)
    trunc = {"dia": TruncDay, "semana": TruncWeek, "mes": TruncMonth}[gran]
    filas = (
        no_canceladas.filter(fecha_inicio__gte=desde, fecha_inicio__lte=hasta)
        .annotate(tramo=trunc("fecha_inicio")).values("tramo", "canal_origen").annotate(n=Count("id"))
    )
    conteo = {}
    for f in filas:
        t = f["tramo"]
        t = t.date() if isinstance(t, datetime) else t
        conteo.setdefault(t, {})[f["canal_origen"]] = f["n"]

    def _por_tramo(qs, campo, **agregados):
        """Un valor por tramo (annotate + Trunc sobre un campo de fecha y hora)."""
        sal = {}
        for f in qs.annotate(tramo=trunc(campo)).values("tramo").annotate(**agregados):
            t = f["tramo"]
            sal[t.date() if isinstance(t, datetime) else t] = f
        return sal

    cobrado = _por_tramo(pagos, "fecha_pago", total=Sum("monto_total"), n=Count("id"))
    devuelto = _por_tramo(reembolsos, "fecha_completado", total=Sum("monto"))

    tramos, ini = [], _inicio_tramo(desde, gran)
    while ini <= hasta:
        sig = _siguiente_tramo(ini, gran)
        t_desde, t_hasta = max(ini, desde), min(sig - timedelta(days=1), hasta)  # recortado al periodo
        por_canal = {c.value: conteo.get(ini, {}).get(c.value, 0) for c in CanalOrigen}
        noches = _noches_ocupadas(no_canceladas, t_desde, t_hasta)
        disponibles = n_habitaciones * ((t_hasta - t_desde).days + 1)
        etiqueta = ini.strftime("%Y-%m") if gran == "mes" else ini.strftime("%d-%m")
        tramos.append({
            "etiqueta": etiqueta, "desde": t_desde.isoformat(), "hasta": t_hasta.isoformat(),
            "total": sum(por_canal.values()), "por_canal": por_canal,
            "noches_ocupadas": noches, "ocupacion_pct": _pct(noches, disponibles),
            "ingresos": int((cobrado.get(ini) or {}).get("total") or 0) - int((devuelto.get(ini) or {}).get("total") or 0),
            "cantidad_pagos": (cobrado.get(ini) or {}).get("n", 0),
        })
        ini = sig
    return {"granularidad": gran, "tramos": tramos}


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
    no_canceladas = Reserva.objects.exclude(estado_reserva=EstadoReserva.CANCELADA)
    reservas = no_canceladas.filter(fecha_inicio__gte=desde, fecha_inicio__lte=hasta)
    total_reservas = reservas.aggregate(n=Count("id"))["n"]
    por_canal = {f["canal_origen"]: f["n"] for f in reservas.values("canal_origen").annotate(n=Count("id"))}
    canales = [
        {"canal": c.value, "etiqueta": c.label, "cantidad": (n := por_canal.get(c.value, 0)), "porcentaje": _pct(n, total_reservas)}
        for c in CanalOrigen
    ]

    # --- Visitantes por nacionalidad: check-ins reales del periodo ----------------
    filas_nacionalidad = list(
        Reserva.objects.filter(
            estado_reserva__in=(EstadoReserva.CHECKIN, EstadoReserva.CHECKOUT),
            fecha_checkin__gte=ini,
            fecha_checkin__lt=fin,
        )
        .values("huesped__nacionalidad")
        .annotate(cantidad=Count("id"))
        .order_by("-cantidad", "huesped__nacionalidad")
    )
    total_visitas = sum(f["cantidad"] for f in filas_nacionalidad)
    nacionalidades_visitantes = [
        {
            "nacionalidad": f["huesped__nacionalidad"],
            "cantidad": f["cantidad"],
            "porcentaje": _pct(f["cantidad"], total_visitas),
        }
        for f in filas_nacionalidad
    ]

    # --- Cancelaciones y estadía promedio (de las reservas que llegan en el periodo) ----
    canceladas = Reserva.objects.filter(
        estado_reserva=EstadoReserva.CANCELADA, fecha_inicio__gte=desde, fecha_inicio__lte=hasta
    ).count()
    tasa_cancelacion = _pct(canceladas, total_reservas + canceladas)
    suma_noches = reservas.aggregate(t=Sum(F("fecha_fin") - F("fecha_inicio"), output_field=DurationField()))["t"]
    estadia_promedio = round(suma_noches.total_seconds() / 86400 / total_reservas, 1) if total_reservas else 0.0

    # --- Ocupación: noches recortadas al periodo ÷ (habitaciones × días) -----------
    noches_ocupadas = _noches_ocupadas(no_canceladas, desde, hasta)
    # Las 6 habitaciones siempre: el denominador no cambia si una se bloquea, y los periodos son comparables.
    n_habitaciones = Habitacion.objects.count()
    noches_disponibles = n_habitaciones * dias
    ocupacion_pct = _pct(noches_ocupadas, noches_disponibles)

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
        "nacionalidades_visitantes": nacionalidades_visitantes,
        "reservas_canceladas": canceladas,
        "tasa_cancelacion": tasa_cancelacion,
        "estadia_promedio": estadia_promedio,
        "evolucion": _evolucion(no_canceladas, pagos, reembolsos, desde, hasta, n_habitaciones),
        "ocupacion": {"noches_ocupadas": noches_ocupadas, "noches_disponibles": noches_disponibles, "porcentaje": ocupacion_pct},
    }


INDICADORES = (
    ("ingresos_alojamiento", "Ingresos por alojamiento (CLP)", lambda r: r["ingresos_alojamiento"]),
    ("ingresos_servicios", "Ingresos por servicios (CLP)", lambda r: r["ingresos_servicios"]),
    ("ticket_promedio", "Ticket promedio (CLP)", lambda r: r["ticket_promedio"]),
    ("reservas_total", "Reservas (sin canceladas)", lambda r: r["reservas_total"]),
    ("ocupacion", "Ocupación (%)", lambda r: r["ocupacion"]["porcentaje"]),
    ("tasa_cancelacion", "Tasa de cancelación (%)", lambda r: r["tasa_cancelacion"]),
    ("estadia_promedio", "Estadía promedio (noches)", lambda r: r["estadia_promedio"]),
)


def comparar(actual: dict, anterior: dict) -> list[dict]:
    """Diferencia absoluta y porcentual de cada indicador (porcentaje nulo si el periodo base vale 0)."""
    return [
        {
            "clave": clave, "etiqueta": etiqueta, "actual": (a := valor(actual)), "comparado": (b := valor(anterior)),
            "diferencia": round(a - b, 1), "porcentaje": _pct(a - b, b) if b else None,
        }
        for clave, etiqueta, valor in INDICADORES
    ]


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
    tablas = [(f"Resumen {p['desde']} a {p['hasta']}", ["Indicador", "Valor"], [
        ["Ingresos por alojamiento (CLP)", reporte["ingresos_alojamiento"]],
        ["Pagos registrados", reporte["cantidad_pagos"]],
        ["Ticket promedio (CLP)", reporte["ticket_promedio"]],
        ["Ingresos por servicios (CLP)", reporte["ingresos_servicios"]],
        ["Reservas (sin canceladas)", reporte["reservas_total"]],
        ["Reservas canceladas", reporte["reservas_canceladas"]],
        ["Tasa de cancelación (%)", reporte["tasa_cancelacion"]],
        ["Estadía promedio (noches)", reporte["estadia_promedio"]],
        ["Noches ocupadas", reporte["ocupacion"]["noches_ocupadas"]],
        ["Noches disponibles", reporte["ocupacion"]["noches_disponibles"]],
        ["Ocupación (%)", reporte["ocupacion"]["porcentaje"]],
    ])]
    tablas.append(("Ingresos por mes", ["Mes", "Total (CLP)"], [[m["mes"], m["total"]] for m in reporte["ingresos_por_mes"]] or [["—", 0]]))
    ev = reporte["evolucion"]
    tablas.append((f"Evolución de reservas (por {ev['granularidad']})", ["Tramo", "Desde", "Hasta"] + [c.label for c in CanalOrigen] + ["Total", "Noches ocupadas", "Ocupación (%)", "Ingresos (CLP)", "Pagos"],
                   [[t["etiqueta"], t["desde"], t["hasta"]] + [t["por_canal"][c.value] for c in CanalOrigen] + [t["total"], t["noches_ocupadas"], t["ocupacion_pct"], t["ingresos"], t["cantidad_pagos"]] for t in ev["tramos"]]))
    tablas.append(("Servicios por categoría", ["Categoría", "Total (CLP)"], [[c["etiqueta"], c["total"]] for c in reporte["servicios_por_categoria"]]))
    tablas.append(("Reservas por canal", ["Canal", "Reservas", "%"], [[c["etiqueta"], c["cantidad"], c["porcentaje"]] for c in reporte["reservas_por_canal"]]))
    visitas = reporte["nacionalidades_visitantes"]
    tablas.append((
        "Visitas por nacionalidad (check-in realizado)",
        ["Nacionalidad", "Visitas", "Porcentaje (%)"],
        [[v["nacionalidad"], v["cantidad"], v["porcentaje"]] for v in visitas] or [["Sin check-ins en el periodo", 0, 0]],
    ))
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
    estilo_tabla = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9ecef")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#adb5bd")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
    ])
    for titulo, cab, filas in _tablas(reporte, comparado, filas_comp):
        datos = [cab] + [[f"{c:,}".replace(",", ".") if isinstance(c, int) else c for c in fila] for fila in filas]
        elementos += [Paragraph(titulo, estilos["Heading3"]), Table(datos, hAlign="LEFT", repeatRows=1, style=estilo_tabla), Spacer(1, 4 * mm)]
    doc.build(elementos)
    return buffer.getvalue()
