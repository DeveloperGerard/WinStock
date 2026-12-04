from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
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
from .forms import FiltroCategoriaForm, InsumoForm, UsoInsumoForm
from apps.inventarios.acceso import inventario_requerido

@inventario_requerido("insumos")
def lista_insumos(request):
    if request.user.is_authenticated:
        insumos = Insumo.objects.select_related("categoria").order_by("nombre")
        offline_snapshot = request.GET.get("offline_snapshot") == "1"
        categoria = None
        if offline_snapshot:
            filtro_form = None
        else:
            filtro_form = FiltroCategoriaForm(request.GET)
            if filtro_form.is_valid():
                categoria = filtro_form.cleaned_data["categoria"]
                if categoria:
                    insumos = insumos.filter(categoria=categoria)

        return render(
            request,
            "insumos/lista_insumos.html",
            {
                "insumos": insumos,
                "filtro_form": filtro_form,
                "categoria_seleccionada": categoria is not None,
                "offline_snapshot": offline_snapshot,
            },
        )
    return redirect("funcionarios:iniciarSesion")

@login_required(login_url="funcionarios:iniciarSesion")
@inventario_requerido("insumos")
def crear_insumo(request):
    if request.method == "POST":
        form = InsumoForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("insumos:lista")
    else:
        form = InsumoForm()

    return render(request, "insumos/crear_insumo.html", {"form": form})

@method_decorator(inventario_requerido("insumos"), name="dispatch")
class InsumoUpdateView(LoginRequiredMixin, UpdateView):
    model = Insumo
    form_class = InsumoForm
    template_name = "insumos/editar_insumo.html"
    success_url = reverse_lazy("insumos:lista")
    login_url = "funcionarios:iniciarSesion"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

@login_required(login_url="funcionarios:iniciarSesion")
@require_POST
@inventario_requerido("insumos")
def cambiar_estado_insumo(request, uuid):
    with transaction.atomic():
        insumo = get_object_or_404(Insumo.objects.select_for_update(), uuid=uuid)
        insumo.activo = not insumo.activo
        insumo.save(update_fields=["activo"])

    estado = "habilitado" if insumo.activo else "deshabilitado"
    messages.success(request, f"Insumo {insumo.nombre} {estado}.")
    return redirect("insumos:lista")


@login_required
@require_POST
@inventario_requerido("insumos")
def usar_insumo(request, uuid):
    insumo = get_object_or_404(Insumo, uuid=uuid)
    form = UsoInsumoForm(request.POST)
 
    if not form.is_valid():
        messages.error(request, "Indica una cantidad válida.")
        return redirect("insumos:lista")

    if not insumo.activo:
        messages.error(request, f"No se puede usar el insumo deshabilitado {insumo.nombre}.")
        return redirect("insumos:lista")
 
    try:
        movimiento = registrar_movimiento(
            insumo_pk=insumo.pk,
            tipo=MovimientoInsumo.Tipo.USO,
            cantidad=form.cleaned_data["cantidad"],
            responsable=request.user,
            motivo=form.cleaned_data["motivo"],
        )
    except StockInsuficiente:
        messages.error(request, f"No hay suficiente stock de {insumo.nombre}.")
    except InsumoInactivo:
        messages.error(request, f"No se puede usar el insumo deshabilitado {insumo.nombre}.")
    else:
        messages.success(
            request,
            f"Se descontaron {movimiento.cantidad} {movimiento.unidad} de "
            f"{movimiento.insumo_nombre}. Quedan {movimiento.stock_resultante}.",
        )
    return redirect("insumos:lista")



class StockInsuficiente(Exception):
    """Se intentó usar más cantidad de la que hay disponible."""


class InsumoInactivo(Exception):
    """Se intentó registrar un movimiento para un insumo deshabilitado."""


@transaction.atomic
def registrar_movimiento(*, insumo_pk, tipo, cantidad, responsable, motivo=""):
    """Actualiza el stock del insumo y guarda el movimiento en una sola transacción.

    Si algo falla, no queda ni el cambio de stock ni el movimiento.
    """
    # Bloquea la fila: dos usos simultáneos no pueden restar sobre el mismo valor.
    insumo = Insumo.objects.select_for_update().get(pk=insumo_pk)
    if not insumo.activo:
        raise InsumoInactivo(insumo.nombre)
    anterior = insumo.cantidad

    if tipo == MovimientoInsumo.Tipo.USO:
        if cantidad > anterior:
            raise StockInsuficiente(
                f"Hay {anterior} {insumo.unidad} de {insumo.nombre} y se intentó usar {cantidad}."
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


@login_required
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