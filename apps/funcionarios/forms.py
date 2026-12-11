from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Funcionario
from core.validators import normalizar_rut
from apps.inventarios.models import Inventario, PermisoInventario


class LoginForm(AuthenticationForm):
    """Inicio de sesión con correo electrónico y contraseña."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Correo electrónico"
        self.fields["username"].widget.attrs.update(
            placeholder="correo@ejemplo.cl", autocomplete="email"
        )
        self.fields["password"].widget.attrs.update(placeholder="••••••••")

    def clean_username(self):
        return Funcionario.objects.normalize_email(self.cleaned_data["username"])

    def get_invalid_login_error(self):
        user = Funcionario.objects.filter(
            email=self.cleaned_data.get("username"), is_active=False
        ).first()
        if user and user.check_password(self.cleaned_data.get("password")):
            return forms.ValidationError(
                "Lo sentimos, tu cuenta está desactivada. Contacta con un administrador."
            )
        return super().get_invalid_login_error()


class RegistroForm(UserCreationForm):
    """Registro público: el rol lo asigna el sistema (funcionario), nunca el usuario."""

    class Meta:
        model = Funcionario
        fields = ("rut", "first_name", "last_name", "email")
        labels = {
            "rut": "RUT",
            "first_name": "Nombres",
            "last_name": "Apellidos",
            "email": "Correo electrónico",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Contraseña"
        self.fields["password2"].label = "Repetir contraseña"
        placeholders = {
            "rut": "12.345.678-9",
            "first_name": "Juan Andrés",
            "last_name": "Pérez Soto",
            "email": "correo@ejemplo.cl",
        }
        for nombre, texto in placeholders.items():
            self.fields[nombre].widget.attrs["placeholder"] = texto

    def clean_rut(self):
        return normalizar_rut(self.cleaned_data["rut"])

class InventariosMixin:
    """Permisos de lectura y escritura para cada inventario."""

    # Inventarios que solo se consultan (no tienen formularios para agregar,
    # modificar ni eliminar): ahí solo se ofrece el permiso de lectura.
    SOLO_LECTURA = {"reportes"}

    def _agregar_campo_inventarios(self):
        self.configuracion_inventarios = []
        acciones = (
            ("leer", "Lectura"),
            ("agregar", "Agregar"),
            ("modificar", "Modificar"),
            ("eliminar", "Eliminar/deshabilitar"),
        )
        for inventario in Inventario.objects.all():
            nombre_campo = f"permisos_{inventario.pk}"
            opciones = acciones[:1] if inventario.clave in self.SOLO_LECTURA else acciones
            campo = forms.MultipleChoiceField(
                choices=opciones,
                required=False,
                widget=forms.CheckboxSelectMultiple,
                label=inventario.nombre,
            )
            permiso = None
            if self.instance.pk:
                permiso = PermisoInventario.objects.filter(
                    usuario=self.instance, inventario=inventario
                ).first()
            if permiso:
                campo.initial = [
                    clave
                    for clave, atributo in (
                        ("leer", "puede_leer"),
                        ("agregar", "puede_agregar"),
                        ("modificar", "puede_modificar"),
                        ("eliminar", "puede_eliminar"),
                    )
                    if getattr(permiso, atributo)
                ]
            self.fields[nombre_campo] = campo
            self.configuracion_inventarios.append(
                {"inventario": inventario, "campo": self[nombre_campo]}
            )

    def guardar_inventarios(self, funcionario):
        inventarios_asignados = []
        for configuracion in self.configuracion_inventarios:
            inventario = configuracion["inventario"]
            seleccionados = self.cleaned_data.get(f"permisos_{inventario.pk}", [])
            permiso, _ = PermisoInventario.objects.get_or_create(
                usuario=funcionario, inventario=inventario
            )
            permiso.puede_leer = bool(seleccionados)
            permiso.puede_agregar = "agregar" in seleccionados
            permiso.puede_modificar = "modificar" in seleccionados
            permiso.puede_eliminar = "eliminar" in seleccionados
            if seleccionados:
                permiso.save()
                inventarios_asignados.append(inventario)
            else:
                permiso.delete()
        funcionario.inventarios.set(inventarios_asignados)

class CrearFuncionarioForm(InventariosMixin, RegistroForm):
    """Alta de funcionarios hecha por un administrador: permite elegir el rol."""

    class Meta(RegistroForm.Meta):
        fields = RegistroForm.Meta.fields + ("rol",)
        labels = {**RegistroForm.Meta.labels, "rol": "Rol"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].empty_label = "Seleccione un rol"
        self.fields["rol"].required = True  # todo funcionario debe tener rol
        self._agregar_campo_inventarios()


class EditarFuncionarioForm(InventariosMixin, forms.ModelForm):
    """Edición de datos del funcionario sin modificar su contraseña o permisos técnicos."""

    class Meta:
        model = Funcionario
        fields = ("rut", "first_name", "last_name", "email", "phone_number", "rol")
        labels = {
            "rut": "RUT",
            "first_name": "Nombres",
            "last_name": "Apellidos",
            "email": "Correo electrónico",
            "phone_number": "Teléfono",
            "rol": "Rol",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rut"].disabled = True
        self.fields["rol"].empty_label = "Seleccione un rol"
        self.fields["rol"].required = True  # todo funcionario debe tener rol
        self._agregar_campo_inventarios()