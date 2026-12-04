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

    def clean_stock_minimo(self):
        # Mantiene compatibilidad con formularios antiguos que no enviaban este campo.
        minimo = self.cleaned_data.get("stock_minimo")
        return 0 if minimo is None else minimo


class UsoInsumoForm(forms.Form):
    cantidad = forms.IntegerField(min_value=1)
    motivo = forms.CharField(max_length=100, required=False)