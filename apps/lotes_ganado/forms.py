from django import forms
from .models import Lote


class LoteForm(forms.ModelForm):
    class Meta:
        model = Lote
        fields = ('nombre', 'cantidad', 'activo')
        widgets = {
            'cantidad': forms.NumberInput(attrs={
                'placeholder': 'Ej.: 25'
            })
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Lote nuevo: el campo parte vacío para que se vea el ejemplo, en vez
        # del 1 que trae el modelo por defecto. Al editar se muestra el valor real.
        if not self.instance.pk and not self.is_bound:
            self.initial['cantidad'] = None

    def clean_cantidad(self):
        cantidad = self.cleaned_data['cantidad']
        if cantidad < 1:
            raise forms.ValidationError('La cantidad debe ser al menos 1.')
        return cantidad