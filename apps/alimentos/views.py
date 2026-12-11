from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.contrib import messages

from apps.inventarios.acceso import inventario_permiso, inventario_requerido
from apps.inventarios.stock_alerts import notificar_deshabilitacion
from apps.inventarios.formato import cantidad as fmt_cantidad
from .forms import AlimentoForm, SumarStockForm
from .models import Alimento, Movimientos_alimentos


@inventario_permiso("alimentos", "agregar")
def crearalimentos(request):
    offline_snapshot = request.GET.get("offline_snapshot") == "1"
    if request.method == "POST":
        form = AlimentoForm(data=request.POST)
        if form.is_valid():
            form.guardar(request.user)
            messages.success(request, "Alimento registrado correctamente.")
            return redirect("alimentos:crearalimentos")
    else:
        form = None if offline_snapshot else AlimentoForm()

    # Primero los activos y después los deshabilitados, cada grupo por nombre.
    alimentos = Alimento.objects.order_by("-estado", "nombre")
    return render(
        request,
        "alimentos/agregar_alimentos.html",
        {
            "alimentos": alimentos,
            "form": form,
            "offline_snapshot": offline_snapshot,
        },
    )


@inventario_requerido("alimentos")
def Editaralimentos(request):
    alimentos = Alimento.objects.order_by("nombre")
    # Se muestran en dos grupos: primero los activos y después los deshabilitados.
    grupos = [
        {
            "titulo": "Alimentos activos",
            "descripcion": "Disponibles para registrar raciones e ingresos.",
            "alimentos": [a for a in alimentos if a.estado],
            "vacio": "No hay alimentos activos.",
        },
        {
            "titulo": "Alimentos deshabilitados",
            "descripcion": "No aparecen en el stock ni en las raciones. Puede habilitarlos nuevamente.",
            "alimentos": [a for a in alimentos if not a.estado],
            "vacio": "No hay alimentos deshabilitados.",
        },
    ]
    return render(request, "alimentos/editar_alimentos.html", {
        "alimentos": alimentos,
        "grupos": grupos,
    })


@inventario_permiso("alimentos", "eliminar")
@require_POST
def desabilitar_alimentos(request, alimento_id):
    alimento = get_object_or_404(Alimento, pk=alimento_id)
    if alimento.estado:
        alimento.estado = False
        alimento.save(update_fields=["estado"])
        notificar_deshabilitacion(
            clave_inventario="alimentos",
            tipo="Alimento",
            nombre=alimento.nombre,
            objeto_id=alimento.pk,
            url="/alimentos/editar/",
        )
        messages.success(request, f'Alimento "{alimento.nombre}" deshabilitado.')
    return redirect("alimentos:editar_alimentos")


@inventario_permiso("alimentos", "eliminar")
@require_POST
def habilitar_alimentos(request, alimento_id):
    alimento = get_object_or_404(Alimento, pk=alimento_id)
    if not alimento.estado:
        alimento.estado = True
        alimento.save(update_fields=["estado"])
        messages.success(request, f'Alimento "{alimento.nombre}" habilitado.')
    return redirect("alimentos:editar_alimentos")


@inventario_permiso("alimentos", "modificar")
def modificar_alimentos(request, alimento_id):
    alimento = get_object_or_404(Alimento, pk=alimento_id)
    form = AlimentoForm(
        data=request.POST if request.method == "POST" else None,
        instance=alimento,
    )
    if request.method == "POST" and form.is_valid():
        form.guardar(request.user)
        return redirect("alimentos:editar_alimentos")

    return render(
        request,
        "alimentos/modificar_alimentos.html",
        {"alimento": alimento, "form": form},
    )


@inventario_requerido("alimentos")
def quedastock(request):
    alimentos = Alimento.objects.filter(estado=True).order_by("nombre")
    return render(request, "alimentos/lista_alimentos.html", {
        "alimentos": alimentos,
        "offline_snapshot": request.GET.get("offline_snapshot") == "1",
    })


@inventario_permiso("alimentos", "modificar")
def sumar_stock(request, alimento_id):
    alimento = get_object_or_404(Alimento, pk=alimento_id)
    form = SumarStockForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            alimento = get_object_or_404(
                Alimento.objects.select_for_update(), pk=alimento_id
            )
            cantidad = form.cleaned_data["cantidad"]
            alimento.stock += cantidad
            alimento.save(update_fields=["stock"])
            Movimientos_alimentos.objects.create(
                alimento=alimento,
                cantidad=cantidad,
                usuario=request.user,
                motivo=form.cleaned_data["motivo"],
            )
        messages.success(request, f"Se sumaron {fmt_cantidad(cantidad)} kg a {alimento.nombre}.")
        return redirect("alimentos:quedastock")

    return render(request, "alimentos/sumar_stock.html", {
        "alimento": alimento,
        "form": form,
    })
