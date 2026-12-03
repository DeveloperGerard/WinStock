from django.contrib.auth.models import BaseUserManager

from core.validators import normalizar_rut, validar_rut


class FuncionarioManager(BaseUserManager):
    use_in_migrations = True

    def get_by_natural_key(self, email):
        return self.get(email=self.normalize_email(email))

    def _create_user(self, rut, password, email=None, **extra_fields):
        if not rut:
            raise ValueError("El RUT es obligatorio.")
        if not email:
            raise ValueError("El correo electronico es obligatorio.")
        validar_rut(rut)
        rut = normalizar_rut(rut)
        email = self.normalize_email(email)

        user = self.model(rut=rut, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email=None, password=None, rut=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(rut, password, email=email, **extra_fields)

    def create_superuser(self, email=None, password=None, rut=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("El superusuario debe tener is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("El superusuario debe tener is_superuser=True.")

        from .models import Rol

        rol_admin, _ = Rol.objects.get_or_create(nombre="adm")
        extra_fields["rol"] = rol_admin

        return self._create_user(rut, password, email=email, **extra_fields)