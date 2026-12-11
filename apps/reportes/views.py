from io import BytesIO
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from apps.alimentos.models import Alimento, Movimientos_alimentos
from apps.funcionarios.models import Funcionario
from apps.insumos.models import Categoria, Insumo, MovimientoInsumo
from apps.inventarios.acceso import inventario_requerido
from datetime import datetime, timedelta
from decimal import Decimal
from django.core.paginator import Paginator
from apps.raciones.models import Racion_diaria

COLOR_PRIMARIO = "2E7D32"   # verde del sidebar, cámbialo si quieres
COLOR_ALERTA = "FDE2E2"
BORDE = Border(
    left=Side(style="thin", color="D0D0D0"),
    right=Side(style="thin", color="D0D0D0"),
    top=Side(style="thin", color="D0D0D0"),
    bottom=Side(style="thin", color="D0D0D0"),
)


@inventario_requerido("reportes")
def index(request):
    filtro_alimento = request.GET.get("alimento_q", "").strip()
    filtro_insumo = request.GET.get("insumo_q", "").strip()
    categoria_id = request.GET.get("categoria", "").strip()

    estado = request.GET.get("estado", "todos").strip()
    estado_insumos = request.GET.get("estado_insumos", "todos").strip()

    alimentos, insumos = obtener_datos_reporte(
        filtro_alimento=filtro_alimento,
        filtro_insumo=filtro_insumo,
        categoria_id=categoria_id,
        estado=estado,
        estado_insumos=estado_insumos,
    )
    # La página y el Excel usan los mismos datos, el mismo estado por fila y
    # las mismas cifras. Recorrer la consulta deja los registros guardados en
    # ella, así la plantilla los usa sin consultar de nuevo.
    for a in alimentos:
        a.estado_reporte = estado_alimento(a)
    for i in insumos:
        i.estado_reporte = estado_insumo(i)
    resumen = calcular_resumen(alimentos, insumos)

    if request.GET.get("export") == "xlsx":
        return exportar_excel(alimentos, insumos, resumen)

    return render(request, "reportes/reportes.html", {
        **resumen,
        "alimentos": alimentos,
        "insumos": insumos,
        "categorias": Categoria.objects.order_by("nombre"),
        "categoria_seleccionada": categoria_id,
        "filtro_alimento": filtro_alimento,
        "filtro_insumo": filtro_insumo,
        "fecha_generacion": timezone.localtime(),
        "estado": estado,
        "estado_insumos": estado_insumos,
        "offline_snapshot": request.GET.get("offline_snapshot") == "1",
    })

def obtener_datos_reporte(filtro_alimento="", filtro_insumo="", categoria_id="", estado="todos",
                          estado_insumos=None):
    """Alimentos e insumos del reporte. ``estado`` filtra los alimentos y
    ``estado_insumos`` los insumos (si no se indica, usa el mismo ``estado``)."""
    if estado_insumos is None:
        estado_insumos = estado
    alimentos = Alimento.objects.order_by("-estado", "nombre")  # activos primero
    insumos = Insumo.objects.select_related("categoria").order_by("-activo", "categoria__nombre", "nombre")

    if estado == "activos":
        alimentos = alimentos.filter(estado=True)
    elif estado == "inactivos":
        alimentos = alimentos.filter(estado=False)

    if estado_insumos == "activos":
        insumos = insumos.filter(activo=True)
    elif estado_insumos == "inactivos":
        insumos = insumos.filter(activo=False)

    if filtro_alimento:
        alimentos = alimentos.filter(nombre__icontains=filtro_alimento)

    if filtro_insumo:
        insumos = insumos.filter(
            Q(nombre__icontains=filtro_insumo) | Q(categoria__nombre__icontains=filtro_insumo)
        )

    if categoria_id:
        try:
            insumos = insumos.filter(categoria_id=int(categoria_id))
        except (TypeError, ValueError):
            pass

    return alimentos, insumos



# Estado que se muestra en la página y en el Excel (misma regla que las alertas).
DESHABILITADO, SIN_STOCK, STOCK_BAJO, DISPONIBLE = "Deshabilitado", "Sin stock", "Stock bajo", "Disponible"
COLOR_ESTADO = {DESHABILITADO: "ECEEED", SIN_STOCK: "FDECEA", STOCK_BAJO: "FFF4C2"}


def _estado_stock(activo, cantidad, minimo):
    if not activo:
        return DESHABILITADO
    if cantidad <= 0:
        return SIN_STOCK
    if minimo and cantidad <= minimo:
        return STOCK_BAJO
    return DISPONIBLE


def estado_alimento(a):
    return _estado_stock(a.estado, a.stock, getattr(a, "stock_minimo", 0))


def estado_insumo(i):
    return _estado_stock(getattr(i, "activo", True), i.cantidad, getattr(i, "stock_minimo", 0))


def calcular_resumen(alimentos, insumos, contar_mes=True):
    """Cifras de las tarjetas de la página y de la hoja Resumen del Excel."""
    inicio_mes = timezone.localdate().replace(day=1)
    est_alimentos = [estado_alimento(a) for a in alimentos]
    est_insumos = [estado_insumo(i) for i in insumos]
    return {
        "fecha_generacion": timezone.localtime(),
        "inicio_mes": inicio_mes,
        "alimentos_activos": sum(1 for e in est_alimentos if e != DESHABILITADO),
        "alimentos_inactivos": est_alimentos.count(DESHABILITADO),
        "alimentos_sin_stock": est_alimentos.count(SIN_STOCK),
        "alimentos_stock_bajo": est_alimentos.count(STOCK_BAJO),
        "insumos_registrados": len(insumos),
        "insumos_inactivos": est_insumos.count(DESHABILITADO),
        "insumos_sin_stock": est_insumos.count(SIN_STOCK),
        "insumos_stock_bajo": est_insumos.count(STOCK_BAJO),
        "raciones_mes": (
            Racion_diaria.objects.filter(fecha__gte=inicio_mes).count() if contar_mes else None
        ),
        "movimientos_mes": (
            Movimientos_alimentos.objects.filter(fecha_movimiento__date__gte=inicio_mes).count()
            if contar_mes else None
        ),
    }


def _formato_cantidad(ws, columna):
    """Enteros sin decimales (30 000) y decimales solo cuando existen (2 250,70)."""
    for fila in ws.iter_rows(min_row=2, min_col=columna, max_col=columna):
        celda = fila[0]
        if isinstance(celda.value, (int, float, Decimal)):
            celda.number_format = "#,##0" if celda.value == int(celda.value) else "#,##0.00"


def _colorear_estado(ws, columna_estado, n_columnas):
    for fila in ws.iter_rows(min_row=2):
        color = COLOR_ESTADO.get(fila[columna_estado - 1].value)
        if color:
            for celda in fila[:n_columnas]:
                celda.fill = PatternFill("solid", fgColor=color)


def exportar_excel(alimentos, insumos, resumen=None):
    alimentos, insumos = list(alimentos), list(insumos)
    if resumen is None:
        resumen = calcular_resumen(alimentos, insumos, contar_mes=False)
    ahora = resumen["fecha_generacion"]

    wb = Workbook()
    _hoja_resumen(wb.active, ahora, resumen)

    ws = _crear_hoja(
        wb, "Alimentos",
        ["Nombre", "Stock actual (kg)", "Estado"],
        [[a.nombre, a.stock, estado_alimento(a)] for a in alimentos],
    )
    _formato_cantidad(ws, 2)
    _colorear_estado(ws, 3, 3)

    ws = _crear_hoja(
        wb, "Insumos",
        ["Nombre", "Categoría", "Stock actual", "Unidad", "Estado"],
        [
            [
                i.nombre,
                i.categoria.nombre if i.categoria else "Sin categoría",
                i.cantidad,
                i.get_unidad_display(),
                estado_insumo(i),
            ]
            for i in insumos
        ],
    )
    _formato_cantidad(ws, 3)
    _colorear_estado(ws, 5, 5)

    buffer = BytesIO()
    wb.save(buffer)

    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="reporte-winstock-{ahora:%Y-%m-%d}.xlsx"'
    )
    return response


def _hoja_resumen(ws, ahora, r):
    ws.title = "Resumen"
    ws["A1"] = "WINSTOCK · Inventario actual del predio"
    ws["A1"].font = Font(size=16, bold=True, color=COLOR_PRIMARIO)
    ws["A2"] = f"Generado el {ahora:%d/%m/%Y %H:%M}"
    ws["A2"].font = Font(italic=True, color="666666")

    filas = [
        ("Alimentos activos", r["alimentos_activos"], None),
        ("Alimentos con stock bajo", r["alimentos_stock_bajo"], COLOR_ESTADO[STOCK_BAJO]),
        ("Alimentos sin stock", r["alimentos_sin_stock"], COLOR_ESTADO[SIN_STOCK]),
        ("Alimentos deshabilitados", r["alimentos_inactivos"], None),
        ("Insumos registrados", r["insumos_registrados"], None),
        ("Insumos con stock bajo", r["insumos_stock_bajo"], COLOR_ESTADO[STOCK_BAJO]),
        ("Insumos sin stock", r["insumos_sin_stock"], COLOR_ESTADO[SIN_STOCK]),
        ("Insumos deshabilitados", r["insumos_inactivos"], None),
        (f"Raciones del mes (desde el {r['inicio_mes']:%d/%m})", r["raciones_mes"], None),
        (f"Movimientos de alimentos del mes (desde el {r['inicio_mes']:%d/%m})", r["movimientos_mes"], None),
    ]
    filas = [f for f in filas if f[1] is not None]
    for idx, (etiqueta, valor, color) in enumerate(filas, start=4):
        ws.cell(idx, 1, etiqueta).font = Font(bold=True)
        celda = ws.cell(idx, 2, valor)
        celda.alignment = Alignment(horizontal="center")
        for c in (ws.cell(idx, 1), celda):
            c.border = BORDE
            if color and valor:
                c.fill = PatternFill("solid", fgColor=color)

    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 12
    ws.sheet_view.showGridLines = False

def _crear_hoja(wb, titulo, encabezados, filas, resaltar_si=None, col_suma=None):
    ws = wb.create_sheet(titulo)
    ws.append(encabezados)

    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=COLOR_PRIMARIO)
        celda.alignment = Alignment(horizontal="center", vertical="center")
        celda.border = BORDE
    ws.row_dimensions[1].height = 22

    for fila in filas:
        ws.append(fila)
        numero = ws.max_row
        for celda in ws[numero]:
            celda.border = BORDE
            if isinstance(celda.value, datetime):
                celda.number_format = "dd/mm/yyyy hh:mm"
            elif isinstance(celda.value, Decimal):
                celda.number_format = "#,##0.00"
                celda.alignment = Alignment(horizontal="right")
            elif isinstance(celda.value, (int, float)):
                celda.alignment = Alignment(horizontal="right")
        if resaltar_si and resaltar_si(fila):
            for celda in ws[numero]:
                celda.fill = PatternFill("solid", fgColor=COLOR_ALERTA)

    # fila de total
    total = ws.max_row + 1
    ws.cell(total, 1, f"Total de registros: {len(filas)}").font = Font(bold=True)
    if col_suma and filas:
        letra = get_column_letter(col_suma)
        celda = ws.cell(total, col_suma, f"=SUM({letra}2:{letra}{total - 1})")
        celda.font = Font(bold=True)
        celda.number_format = "#,##0.00"
    for celda in ws[total]:
        celda.fill = PatternFill("solid", fgColor="E8F5E9")
        celda.border = BORDE

    # ajustar ancho de columnas al contenido
    for col in range(1, len(encabezados) + 1):
        ancho = max(len(str(c.value or "")) for c in ws[get_column_letter(col)])
        ws.column_dimensions[get_column_letter(col)].width = min(ancho + 4, 45)

    ws.freeze_panes = "A2"
    if filas:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(encabezados))}{len(filas) + 1}"
    return ws

def _parse_fecha(valor):
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _rango_fechas(request):
    """Por defecto: del día 1 del mes en curso a hoy. Máximo 12 meses."""
    hoy = timezone.localdate()
    desde = _parse_fecha(request.GET.get("desde")) or hoy.replace(day=1)
    hasta = _parse_fecha(request.GET.get("hasta")) or hoy
    if desde > hasta:
        desde, hasta = hasta, desde
    if (hasta - desde).days > 366:
        desde = hasta - timedelta(days=366)
    return desde, hasta


def obtener_movimientos_alimentos(desde, hasta, alimento_id="", tipo="", motivo=""):
    qs = (
        Movimientos_alimentos.objects
        .select_related("alimento", "usuario")
        .filter(fecha_movimiento__date__range=(desde, hasta))
    )
    if alimento_id.isdigit():
        qs = qs.filter(alimento_id=int(alimento_id))
    if tipo == "entradas":
        qs = qs.filter(cantidad__gt=0)
    elif tipo == "salidas":
        qs = qs.filter(cantidad__lt=0)
    if motivo:
        qs = qs.filter(motivo__icontains=motivo)

    resumen = (
        qs.order_by()
        .values("alimento__nombre")
        .annotate(
            entradas=Sum("cantidad", filter=Q(cantidad__gt=0), default=Decimal("0")),
            salidas=Sum("cantidad", filter=Q(cantidad__lt=0), default=Decimal("0")),
            neto=Sum("cantidad", default=Decimal("0")),
        )
        .order_by("alimento__nombre")
    )
    return qs.order_by("-fecha_movimiento", "-id"), list(resumen)


@inventario_requerido("reportes")
def movimientos_alimentos(request):
    desde, hasta = _rango_fechas(request)
    alimento_id = request.GET.get("alimento", "").strip()
    tipo = request.GET.get("tipo", "").strip()
    motivo = request.GET.get("motivo", "").strip()

    qs, resumen = obtener_movimientos_alimentos(desde, hasta, alimento_id, tipo, motivo)

    if request.GET.get("export") == "xlsx":
        nombre = Alimento.objects.filter(pk=alimento_id).values_list("nombre", flat=True).first() if alimento_id.isdigit() else None
        return exportar_movimientos(qs, resumen, desde, hasta, filtros={
            "Alimento": nombre or "Todos", "Tipo de movimiento": _TIPOS_FILTRO.get(tipo, "Todos"), "Motivo": motivo or "—",
        })

    params = request.GET.copy()
    params.pop("page", None)
    params.pop("export", None)

    return render(request, "reportes/movimientos_alimentos.html", {
        "page_obj": Paginator(qs, 50).get_page(request.GET.get("page")),
        "resumen": resumen,
        "alimentos": Alimento.objects.order_by("nombre"),
        "desde": desde, "hasta": hasta,
        "alimento_seleccionado": alimento_id,
        "tipo": tipo, "motivo": motivo,
        "querystring": params.urlencode(),
        "fecha_generacion": timezone.localtime(),
    })


_TIPOS_FILTRO = {"entradas": "Ingresos", "salidas": "Salidas"}
_TIPOS_FILTRO_INSUMOS = {"entradas": "Ingresos", "salidas": "Usos"}
COLOR_INGRESO, COLOR_SALIDA = "E9F4EE", "FDECEA"


def _portada_movimientos(ws, titulo, desde, hasta, ahora, filtros, cifras):
    """Hoja Resumen: período, filtros aplicados y cifras del período (igual que la página)."""
    ws.title = "Resumen"
    ws["A1"] = f"WINSTOCK · {titulo}"
    ws["A1"].font = Font(size=16, bold=True, color=COLOR_PRIMARIO)
    ws["A2"] = f"Período: {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
    ws["A3"] = f"Generado el {ahora:%d/%m/%Y %H:%M}"
    ws["A3"].font = Font(italic=True, color="666666")
    fila = 5
    for seccion, datos in (("Filtros aplicados", filtros or {}), ("Cifras del período", cifras)):
        if not datos:
            continue
        ws.cell(fila, 1, seccion).font = Font(bold=True, color=COLOR_PRIMARIO)
        fila += 1
        for etiqueta, valor in datos.items():
            ws.cell(fila, 1, etiqueta).font = Font(bold=True)
            celda = ws.cell(fila, 2, valor)
            for c in (ws.cell(fila, 1), celda):
                c.border = BORDE
            fila += 1
        fila += 1
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 28
    ws.sheet_view.showGridLines = False


def _colorear_tipo(ws, columna_tipo, n_columnas):
    for fila in ws.iter_rows(min_row=2):
        tipo = fila[columna_tipo - 1].value
        color = COLOR_INGRESO if tipo == "Ingreso" else COLOR_SALIDA if tipo in ("Salida", "Uso") else None
        if color:
            fila[columna_tipo - 1].fill = PatternFill("solid", fgColor=color)


def exportar_movimientos(qs, resumen, desde, hasta, filtros=None):
    ahora = timezone.localtime()
    movimientos_lista = list(qs)
    ingresos = [m for m in movimientos_lista if m.cantidad > 0]

    wb = Workbook()
    _portada_movimientos(wb.active, "Movimientos de alimentos", desde, hasta, ahora, filtros, {
        "Movimientos": len(movimientos_lista),
        "Ingresos": len(ingresos),
        "Salidas": len(movimientos_lista) - len(ingresos),
    })

    # Mismo orden y columnas que la página: el tipo dice si entró o salió,
    # así la cantidad va siempre positiva.
    ws = _crear_hoja(
        wb, "Detalle",
        ["Fecha", "Alimento", "Tipo", "Cantidad (kg)", "Motivo", "Usuario"],
        [
            [
                timezone.localtime(m.fecha_movimiento).replace(tzinfo=None),
                m.alimento.nombre,
                "Ingreso" if m.cantidad > 0 else "Salida",
                abs(m.cantidad),
                m.motivo or "—",
                m.usuario.full_name,
            ]
            for m in movimientos_lista
        ],
    )
    _formato_cantidad(ws, 4)
    _colorear_tipo(ws, 3, 6)

    ws = _crear_hoja(
        wb, "Resumen por alimento",
        ["Alimento", "Ingresos (kg)", "Salidas (kg)", "Saldo neto (kg)"],
        [[r["alimento__nombre"], r["entradas"], r["salidas"], r["neto"]] for r in resumen],
    )
    for col in (2, 3, 4):
        _formato_cantidad(ws, col)

    buffer = BytesIO()
    wb.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="movimientos-winstock-{desde:%Y%m%d}-{hasta:%Y%m%d}.xlsx"'
    )
    return response


def obtener_movimientos_insumos(desde, hasta, insumo_id="", tipo="", motivo=""):
    qs = (
        MovimientoInsumo.objects
        .select_related("responsable")
        .filter(fecha__date__range=(desde, hasta))
    )
    if insumo_id.isdigit():
        qs = qs.filter(insumo_id=int(insumo_id))
    if tipo == "entradas":
        qs = qs.filter(tipo=MovimientoInsumo.Tipo.INGRESO)
    elif tipo == "salidas":
        qs = qs.filter(tipo=MovimientoInsumo.Tipo.USO)
    if motivo:
        qs = qs.filter(motivo__icontains=motivo)
 
    # Se agrupa por nombre y unidad guardados en cada movimiento, así los
    # insumos eliminados siguen apareciendo y nunca se mezclan unidades distintas.
    resumen = (
        qs.order_by()
        .values("insumo_nombre", "unidad")
        .annotate(
            entradas=Sum("cantidad", filter=Q(tipo=MovimientoInsumo.Tipo.INGRESO), default=0),
            salidas=Sum("cantidad", filter=Q(tipo=MovimientoInsumo.Tipo.USO), default=0),
        )
        .order_by("insumo_nombre")
    )
    resumen = [{**r, "neto": r["entradas"] - r["salidas"]} for r in resumen]
    return qs.order_by("-fecha", "-id"), resumen
 
 
@inventario_requerido("reportes")
def movimientos_insumos(request):
    desde, hasta = _rango_fechas(request)
    insumo_id = request.GET.get("insumo", "").strip()
    tipo = request.GET.get("tipo", "").strip()
    motivo = request.GET.get("motivo", "").strip()
 
    qs, resumen = obtener_movimientos_insumos(desde, hasta, insumo_id, tipo, motivo)
 
    if request.GET.get("export") == "xlsx":
        nombre = Insumo.objects.filter(pk=insumo_id).values_list("nombre", flat=True).first() if insumo_id.isdigit() else None
        return exportar_movimientos_insumos(qs, resumen, desde, hasta, filtros={
            "Insumo": nombre or "Todos", "Tipo de movimiento": _TIPOS_FILTRO_INSUMOS.get(tipo, "Todos"), "Motivo": motivo or "—",
        })
 
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("export", None)
 
    return render(request, "reportes/movimientos_insumos.html", {
        "page_obj": Paginator(qs, 50).get_page(request.GET.get("page")),
        "resumen": resumen,
        "insumos": Insumo.objects.order_by("nombre"),
        "desde": desde, "hasta": hasta,
        "insumo_seleccionado": insumo_id,
        "tipo": tipo, "motivo": motivo,
        "querystring": params.urlencode(),
        "fecha_generacion": timezone.localtime(),
    })

def exportar_movimientos_insumos(qs, resumen, desde, hasta, filtros=None):
    ahora = timezone.localtime()
    movimientos_lista = list(qs)
    usos = sum(1 for m in movimientos_lista if m.tipo == MovimientoInsumo.Tipo.USO)

    wb = Workbook()
    _portada_movimientos(wb.active, "Movimientos de insumos", desde, hasta, ahora, filtros, {
        "Movimientos": len(movimientos_lista),
        "Ingresos": len(movimientos_lista) - usos,
        "Usos": usos,
    })

    # Mismas columnas que la página. No se suma la cantidad: hay unidades distintas.
    ws = _crear_hoja(
        wb, "Detalle",
        ["Fecha", "Insumo", "Tipo", "Cantidad", "Unidad", "Stock anterior", "Stock final", "Motivo", "Usuario"],
        [
            [
                timezone.localtime(m.fecha).replace(tzinfo=None),
                m.insumo_nombre,
                m.get_tipo_display(),
                m.cantidad,
                m.unidad,
                m.stock_anterior,
                m.stock_resultante,
                m.motivo or "—",
                m.responsable.full_name,
            ]
            for m in movimientos_lista
        ],
    )
    for col in (4, 6, 7):
        _formato_cantidad(ws, col)
    _colorear_tipo(ws, 3, 9)

    # Los usos van en negativo, igual que en la página (−150).
    ws = _crear_hoja(
        wb, "Resumen por insumo",
        ["Insumo", "Unidad", "Ingresos", "Usos", "Saldo neto"],
        [[r["insumo_nombre"], r["unidad"], r["entradas"], -r["salidas"], r["neto"]] for r in resumen],
    )
    for col in (3, 4, 5):
        _formato_cantidad(ws, col)

    buffer = BytesIO()
    wb.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="movimientos-insumos-winstock-{desde:%Y%m%d}-{hasta:%Y%m%d}.xlsx"'
    )
    return response