from django import forms

from .models import Categoria, Insumo


class FiltroCategoriaForm(forms.Form):
    categoria = forms.ModelChoiceField(
        queryset=Categoria.objects.order_by("nombre"),
        required=False,
        empty_label="Todas las categorías",
        label="Categoría",
    )


class InsumoForm(forms.ModelForm):
    class Meta:
        model = Insumo
        fields = ("nombre", "categoria", "cantidad", "unidad", "stock_minimo")
        labels = {
            "nombre": "Nombre",
            "categoria": "Categoría",
            "cantidad": "Cantidad",
            "unidad": "Unidad",
            "stock_minimo": "Stock mínimo",
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej.: Filtro hidráulico"}),
            "cantidad": forms.NumberInput(attrs={"step": "1"}),
            "stock_minimo": forms.NumberInput(attrs={"step": "1", "min": "0", "placeholder": "Ej.: 5"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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


class UsoInsumoForm(forms.Form):
    cantidad = forms.IntegerField(min_value=1)
    motivo = forms.CharField(max_length=100, required=False)