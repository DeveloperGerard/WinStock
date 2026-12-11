from django import forms
from django.db import transaction

from .models import Categoria, Insumo, MovimientoInsumo


class FiltroCategoriaForm(forms.Form):
    q = forms.CharField(
        required=False,
        max_length=40,
        label="Buscar por nombre",
        widget=forms.TextInput(attrs={"placeholder": "Ej.: aceite", "type": "search"}),
    )
    categoria = forms.ModelChoiceField(
        queryset=Categoria.objects.order_by("nombre"),
        required=False,
        empty_label="Todas",
        label="Categoría",
    )


class InsumoForm(forms.ModelForm):
    class Meta:
        model = Insumo
        fields = ("nombre", "categoria", "cantidad", "unidad", "stock_minimo")
        labels = {
            "nombre": "Nombre del insumo",
            "categoria": "Categoría",
            "cantidad": "Stock inicial",
            "unidad": "Unidad de medida",
            "stock_minimo": "Stock mínimo",
        }
        help_texts = {
            "cantidad": "Cantidad disponible actualmente en bodega.",
            "stock_minimo": "Se enviará una alerta cuando el stock llegue a este valor o menos. Use 0 para desactivar las alertas.",
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej.: Aceite de motor 15W40", "autocomplete": "off"}),
            "cantidad": forms.NumberInput(attrs={"step": "1", "min": "0", "inputmode": "numeric"}),
            "stock_minimo": forms.NumberInput(attrs={"step": "1", "min": "0", "inputmode": "numeric", "placeholder": "Ej.: 5"}),
        }

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        self.fields["categoria"].empty_label = "Seleccione una categoría"
        categoria = self._categoria_actual()
        if categoria is not None:
            permitidas = set(categoria.obtener_unidades_permitidas())
            self.fields["unidad"].choices = [
                (clave, etiqueta)
                for clave, etiqueta in Insumo.UNIDADES
                if clave in permitidas
            ]

    def _categoria_actual(self):
        categoria_id = self.data.get("categoria") if self.is_bound else None
        if categoria_id:
            return Categoria.objects.filter(pk=categoria_id).first()
        if self.instance and self.instance.pk and self.instance.categoria_id:
            return self.instance.categoria
        return None

    def unidades_por_categoria(self):
        """Mapa {id_categoria: [unidades]} para filtrar opciones en el navegador."""
        mapa = {"": [clave for clave, _ in Insumo.UNIDADES]}
        for cat in Categoria.objects.order_by("nombre"):
            mapa[str(cat.pk)] = cat.obtener_unidades_permitidas()
        return mapa

    def clean_stock_minimo(self):
        # Mantiene compatibilidad con formularios antiguos que no enviaban este campo.
        minimo = self.cleaned_data.get("stock_minimo")
        return 0 if minimo is None else minimo

    def clean(self):
        cleaned = super().clean()
        categoria = cleaned.get("categoria")
        unidad = cleaned.get("unidad")
        if categoria and unidad:
            permitidas = categoria.obtener_unidades_permitidas()
            if unidad not in permitidas:
                self.add_error(
                    "unidad",
                    (
                        f'La unidad "{unidad}" no está permitida para la categoría '
                        f'"{categoria.nombre}". Opciones válidas: {", ".join(permitidas)}.'
                    ),
                )
        return cleaned


    @transaction.atomic
    def save(self, commit=True):
        """Al crear un insumo, deja la cantidad inicial registrada en el historial."""
        es_nuevo = self.instance.pk is None
        insumo = super().save(commit=commit)
        if commit and es_nuevo and insumo.cantidad > 0 and self.usuario is not None:
            MovimientoInsumo.objects.create(
                insumo=insumo,
                insumo_nombre=insumo.nombre,
                unidad=insumo.unidad,
                tipo=MovimientoInsumo.Tipo.INGRESO,
                cantidad=insumo.cantidad,
                stock_anterior=0,
                stock_resultante=insumo.cantidad,
                responsable=self.usuario,
                motivo="Cantidad inicial",
            )
        return insumo


class InsumoEditarForm(InsumoForm):
    """Edita los datos del insumo. La cantidad solo cambia con una corrección registrada."""

    cantidad_real = forms.IntegerField(
        required=False,
        min_value=0,
        label="Stock real (conteo físico)",
        help_text="Complete este campo solo si el conteo en bodega no coincide con el sistema.",
        widget=forms.NumberInput(attrs={"step": "1", "min": "0", "inputmode": "numeric"}),
    )
    motivo_ajuste = forms.CharField(
        required=False,
        max_length=80,
        label="Motivo de la corrección",
        widget=forms.TextInput(attrs={"placeholder": "Ej.: Conteo físico en bodega"}),
    )

    class Meta(InsumoForm.Meta):
        fields = ("nombre", "categoria", "unidad", "stock_minimo")

    def clean(self):
        cleaned = super().clean()
        real = cleaned.get("cantidad_real")
        if real is not None and real != self.instance.cantidad and not cleaned.get("motivo_ajuste", "").strip():
            self.add_error("motivo_ajuste", "Indique el motivo de la corrección.")
        return cleaned

    def save(self, commit=True):
        # Guarda solo los datos descriptivos: la cantidad la maneja la vista con un movimiento.
        insumo = forms.ModelForm.save(self, commit=False)
        if commit:
            insumo.save(update_fields=list(self.Meta.fields))
        return insumo


class MovimientoInsumoForm(forms.Form):
    cantidad = forms.IntegerField(min_value=1)
    motivo = forms.CharField(max_length=100, required=False)


# Nombre anterior, se mantiene por compatibilidad.
UsoInsumoForm = MovimientoInsumoForm