from decimal import Decimal

from django import forms

from .models import Alimento


class SumarStockForm(forms.Form):
    cantidad = forms.DecimalField(
        label="Cantidad a sumar (kg)",
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        error_messages={
            "required": "Ingresa una cantidad.",
            "min_value": "La cantidad debe ser mayor que cero.",
        },
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "min": "0.01",
            "step": "0.01",
            "placeholder": "Ej: 25.00",
        }),
    )
    motivo = forms.CharField(
        label="Motivo (opcional)",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Ej: Compra de alimento",
        }),
    )


class AlimentoForm(forms.ModelForm):
    class Meta:
        model = Alimento
        fields = ("nombre", "stock")
        labels = {
            "nombre": "Nombre",
            "stock": "Stock actual en Kg",
        }
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Heno'
            }),
            'stock': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': 'Ej: 500'
            }),
        }

    def clean_stock(self):
        stock = self.cleaned_data["stock"]
        if stock < 0:
            raise forms.ValidationError("El stock no puede ser negativo.")
        return stock