from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import UpdateView
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import F
from django.contrib import messages
from django.utils.dateparse import parse_date
from django.core.paginator import Paginator
from urllib.parse import urlencode

from .models import Insumo, MovimientoInsumo
from .forms import FiltroCategoriaForm, InsumoEditarForm, InsumoForm, MovimientoInsumoForm
from apps.inventarios.acceso import InventarioRequeridoMixin, inventario_permiso, inventario_requerido
from apps.inventarios.stock_alerts import notificar_deshabilitacion
from apps.inventarios.formato import cantidad as fmt_cantidad

FILTROS_LISTA = ("q", "categoria")


def _url_lista(datos):
    """Vuelve al listado conservando la búsqueda que tenía el usuario."""
    filtros = {k: datos.get(k) for k in FILTROS_LISTA if datos.get(k)}
    url = reverse("insumos:lista")
    return f"{url}?{urlencode(filtros)}" if filtros else url


@inventario_requerido("insumos")
def lista_insumos(request):
    insumos = Insumo.objects.select_related("categoria").order_by("-activo", "nombre")
    offline_snapshot = request.GET.get("offline_snapshot") == "1"
    categoria = None
    busqueda = ""
    if offline_snapshot:
        filtro_form = None
    else:
        filtro_form = FiltroCategoriaForm(request.GET)
        if filtro_form.is_valid():
            categoria = filtro_form.cleaned_data["categoria"]
            busqueda = (filtro_form.cleaned_data.get("q") or "").strip()
            if categoria:
                insumos = insumos.filter(categoria=categoria)
            if busqueda:
                insumos = insumos.filter(nombre__icontains=busqueda)

    insumos = list(insumos)
    activos = [i for i in insumos if i.activo]
    inactivos = [i for i in insumos if not i.activo]

    return render(
        request,
        "insumos/lista_insumos.html",
        {
            "insumos": insumos,
            "activos": activos,
            "inactivos": inactivos,
            "filtro_form": filtro_form,
            "categoria_seleccionada": categoria is not None,
            "hay_filtros": categoria is not None or bool(busqueda),
            "filtros_query": urlencode({k: request.GET[k] for k in FILTROS_LISTA if request.GET.get(k)}),
            "offline_snapshot": offline_snapshot,
        },
    )

@inventario_permiso("insumos", "agregar")
def crear_insumo(request):
    if request.method == "POST":
        form = InsumoForm(request.POST, usuario=request.user)
        if form.is_valid():
            insumo = form.save()
            messages.success(request, f'Insumo "{insumo.nombre}" creado correctamente.', fail_silently=True)
            return redirect("insumos:lista")
    else:
        form = InsumoForm()

    return render(request, "insumos/crear_insumo.html", {"form": form})

@method_decorator(inventario_permiso("insumos", "modificar"), name="dispatch")
class InsumoUpdateView(InventarioRequeridoMixin, UpdateView):
    claves_requeridas = ("insumos",)
    model = Insumo
    form_class = InsumoEditarForm
    template_name = "insumos/editar_insumo.html"
    success_url = reverse_lazy("insumos:lista")
    login_url = "funcionarios:iniciarSesion"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

    @transaction.atomic
    def form_valid(self, form):
        insumo = form.save()
        real = form.cleaned_data.get("cantidad_real")
        actual = Insumo.objects.select_for_update().get(pk=insumo.pk).cantidad
        mensaje = f'Datos de "{insumo.nombre}" actualizados correctamente.'
        if real is not None and real != actual:
            tipo = MovimientoInsumo.Tipo.INGRESO if real > actual else MovimientoInsumo.Tipo.USO
            registrar_movimiento(
                insumo_pk=insumo.pk,
                tipo=tipo,
                cantidad=abs(real - actual),
                responsable=self.request.user,
                motivo=f"Corrección: {form.cleaned_data['motivo_ajuste'].strip()}"[:100],
            )
            mensaje = (
                f'Stock de "{insumo.nombre}" corregido a {real} {insumo.get_unidad_display()}. '
                "La corrección quedó registrada en el historial."
            )
        messages.success(self.request, mensaje)
        return redirect(self.success_url)


@require_POST
@inventario_permiso("insumos", "eliminar")
def cambiar_estado_insumo(request, uuid):
    """Habilita o deshabilita el insumo (borrado lógico)."""
    insumo = get_object_or_404(Insumo, uuid=uuid)
    se_deshabilita = insumo.activo
    insumo.activo = not insumo.activo
    insumo.save(update_fields=["activo"])

    if se_deshabilita:
        notificar_deshabilitacion(
            clave_inventario="insumos",
            tipo="Insumo",
            nombre=insumo.nombre,
            objeto_id=insumo.pk,
            url="/insumos/",
        )

    estado = "habilitado" if insumo.activo else "deshabilitado"
    messages.success(request, f'Insumo "{insumo.nombre}" {estado} correctamente.')
    return redirect("insumos:lista")


def _mover_stock(request, uuid, tipo):
    insumo = get_object_or_404(Insumo, uuid=uuid)
    volver = _url_lista(request.POST)
    if not insumo.activo:
        messages.error(request, f'El insumo "{insumo.nombre}" está deshabilitado.')
        return redirect(volver)

    form = MovimientoInsumoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Ingrese una cantidad válida (número entero mayor que 0).")
        return redirect(volver)

    try:
        movimiento = registrar_movimiento(
            insumo_pk=insumo.pk,
            tipo=tipo,
            cantidad=form.cleaned_data["cantidad"],
            responsable=request.user,
            motivo=form.cleaned_data["motivo"],
        )
    except StockInsuficiente:
        messages.error(
            request,
            f"No es posible registrar el uso: el stock disponible de {insumo.nombre} es "
            f"{fmt_cantidad(insumo.cantidad)} {insumo.get_unidad_display()}.",
        )
    else:
        accion = "Uso" if tipo == MovimientoInsumo.Tipo.USO else "Ingreso"
        messages.success(
            request,
            f"{accion} registrado: {fmt_cantidad(movimiento.cantidad)} {movimiento.unidad} de "
            f"{movimiento.insumo_nombre}. Stock actual: {fmt_cantidad(movimiento.stock_resultante)} {movimiento.unidad}.",
        )
    return redirect(volver)


@require_POST
@inventario_permiso("insumos", "modificar")
def usar_insumo(request, uuid):
    """Registra un uso: descuenta stock."""
    return _mover_stock(request, uuid, MovimientoInsumo.Tipo.USO)


@require_POST
@inventario_permiso("insumos", "modificar")
def sumar_insumo(request, uuid):
    """Registra un ingreso: suma stock (compra, devolución, etc.)."""
    return _mover_stock(request, uuid, MovimientoInsumo.Tipo.INGRESO)


class StockInsuficiente(Exception):
    """Se intentó usar más cantidad de la que hay disponible."""


@transaction.atomic
def registrar_movimiento(*, insumo_pk, tipo, cantidad, responsable, motivo=""):
    """Actualiza el stock del insumo y guarda el movimiento en una sola transacción.

    Si algo falla, no queda ni el cambio de stock ni el movimiento.
    """
    # Bloquea la fila: dos usos simultáneos no pueden restar sobre el mismo valor.
    insumo = Insumo.objects.select_for_update().get(pk=insumo_pk)
    anterior = insumo.cantidad

    if tipo == MovimientoInsumo.Tipo.USO:
        if cantidad > anterior:
            raise StockInsuficiente(
                f"Hay {fmt_cantidad(anterior)} {insumo.unidad} de {insumo.nombre} y se intentó usar {fmt_cantidad(cantidad)}."
            )
        nuevo = anterior - cantidad
    else:
        nuevo = anterior + cantidad

    insumo.cantidad = nuevo
    insumo.save(update_fields=["cantidad"])

    return MovimientoInsumo.objects.create(
        insumo=insumo,
        insumo_nombre=insumo.nombre,
        unidad=insumo.unidad,
        tipo=tipo,
        cantidad=cantidad,
        stock_anterior=anterior,
        stock_resultante=nuevo,
        responsable=responsable,
        motivo=motivo,
    )


@inventario_requerido("insumos")
def movimientos_insumo(request):
    q = request.GET.get("q", "").strip()
    tipo = request.GET.get("tipo", "")
    desde = request.GET.get("desde", "")
    hasta = request.GET.get("hasta", "")
 
    movimientos = MovimientoInsumo.objects.select_related("responsable")
 
    if q:
        movimientos = movimientos.filter(insumo_nombre__icontains=q)
    if tipo in MovimientoInsumo.Tipo.values:
        movimientos = movimientos.filter(tipo=tipo)
    if (fecha_desde := parse_date(desde)):
        movimientos = movimientos.filter(fecha__date__gte=fecha_desde)
    if (fecha_hasta := parse_date(hasta)):
        movimientos = movimientos.filter(fecha__date__lte=fecha_hasta)
 
    page_obj = Paginator(movimientos, 25).get_page(request.GET.get("page"))
 
    # Filtros que siguen aplicados al cambiar de página
    filtros = {k: v for k, v in {"q": q, "tipo": tipo, "desde": desde, "hasta": hasta}.items() if v}
 
    return render(request, "insumos/historial_movimientos.html", {
        "page_obj": page_obj,
        "q": q,
        "tipo": tipo,
        "desde": desde,
        "hasta": hasta,
        "tipos": MovimientoInsumo.Tipo.choices,
        "filtros_activos": bool(filtros),
        "querystring": urlencode(filtros),
    })