from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import resolve, reverse

from .views import crear_insumo, lista_insumos
from apps.funcionarios.models import Funcionario
from apps.inventarios.models import Inventario, Notificacion
from .models import Insumo


class ListaInsumosTests(SimpleTestCase):
    def test_offline_snapshot_hides_actions_and_filters(self):
        request = RequestFactory().get("/insumos/", {"offline_snapshot": "1"})
        request.user = AnonymousUser()
        request.resolver_match = resolve("/insumos/")
        html = render_to_string(
            "insumos/lista_insumos.html",
            {
                "insumos": [],
                "filtro_form": None,
                "categoria_seleccionada": False,
                "offline_snapshot": True,
            },
            request=request,
        )

        self.assertIn('name="winstock-offline-snapshot"', html)
        self.assertNotIn("Registrar insumo", html)
        self.assertNotIn("<form", html)
        self.assertNotIn("csrfmiddlewaretoken", html)

    def test_selected_category_filters_inventory(self):
        request = RequestFactory().get("/insumos/", {"categoria": "3"})
        request.user = SimpleNamespace(is_authenticated=True)
        categoria = object()

        with (
            patch("apps.insumos.views.Insumo") as insumo_model,
            patch("apps.insumos.views.FiltroCategoriaForm") as form_class,
            patch("apps.insumos.views.render") as render,
            patch("apps.inventarios.acceso.claves_permitidas", return_value={"insumos"}),
        ):
            queryset = insumo_model.objects.select_related.return_value
            queryset.order_by.return_value = queryset
            form = form_class.return_value
            form.is_valid.return_value = True
            form.cleaned_data = {"categoria": categoria}

            lista_insumos(request)

        queryset.filter.assert_called_once_with(categoria=categoria)
        self.assertTrue(render.call_args.args[2]["categoria_seleccionada"])


class CrearInsumoViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.url = reverse("insumos:crear")

    @patch("apps.inventarios.acceso.claves_permitidas", return_value={"insumos"})
    @patch("apps.inventarios.acceso.puede_accion", return_value=True)
    @patch("apps.insumos.views.InsumoForm")
    def test_valid_post_saves_and_redirects_to_inventory(
        self, form_class, _puede_accion, _claves
    ):
        form = form_class.return_value
        form.is_valid.return_value = True
        request = self.factory.post(self.url, {"nombre": "Filtro hidráulico"})
        request.user = SimpleNamespace(is_authenticated=True)

        response = crear_insumo(request)

        form.save.assert_called_once_with()
        self.assertRedirects(
            response,
            reverse("insumos:lista"),
            fetch_redirect_response=False,
        )

    @patch("apps.inventarios.acceso.claves_permitidas", return_value={"insumos"})
    @patch("apps.insumos.views.render")
    @patch("apps.inventarios.acceso.puede_accion", return_value=True)
    @patch("apps.insumos.views.InsumoForm")
    def test_invalid_post_renders_form_without_saving(
        self, form_class, _puede_accion, render, _claves
    ):
        form = form_class.return_value
        form.is_valid.return_value = False
        request = self.factory.post(self.url, {})
        request.user = SimpleNamespace(is_authenticated=True)
        render.return_value = HttpResponse("Registrar insumo")

        response = crear_insumo(request)

        form.save.assert_not_called()
        render.assert_called_once_with(
            request, "insumos/crear_insumo.html", {"form": form}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Registrar insumo")


class InsumoStateViewTests(TestCase):
    def setUp(self):
        funcionario = Funcionario.objects.create_user(
            rut="11111111-1",
            password="Clave-Prueba-2026!",
            first_name="Usuario",
            last_name="Prueba",
            email="insumo-estado@example.com",
        )
        inventario, _ = Inventario.objects.get_or_create(
            clave="insumos", defaults={"nombre": "Insumos"}
        )
        inventario.usuarios.add(funcionario)
        self.client.force_login(funcionario)
        self.insumo = Insumo.objects.create(
            nombre="Filtro hidráulico", cantidad=4, unidad="Unidades"
        )
        self.url = reverse("insumos:cambiar_estado", kwargs={"uuid": self.insumo.uuid})

    def test_get_does_not_change_state(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)
        self.insumo.refresh_from_db()
        self.assertTrue(self.insumo.activo)

    def test_post_disables_insumo_without_deleting_it(self):
        response = self.client.post(self.url)

        self.assertRedirects(
            response,
            reverse("insumos:lista"),
        )
        self.insumo.refresh_from_db()
        self.assertFalse(self.insumo.activo)
        self.assertTrue(Insumo.objects.filter(pk=self.insumo.pk).exists())
        self.assertEqual(
            Notificacion.objects.filter(
                titulo=f"Insumo deshabilitado: {self.insumo.nombre}"
            ).count(),
            1,
        )

        self.client.post(self.url)
        self.assertEqual(
            Notificacion.objects.filter(
                titulo=f"Insumo deshabilitado: {self.insumo.nombre}"
            ).count(),
            1,
        )


class InsumoTextInjectionTests(TestCase):
    def setUp(self):
        funcionario = Funcionario.objects.create_user(
            rut="11111111-1",
            password="Clave-Prueba-2026!",
            first_name="Usuario",
            last_name="Prueba",
            email="insumo-xss@example.com",
        )
        self.client.force_login(funcionario)
        inventario, _ = Inventario.objects.get_or_create(
            clave="insumos", defaults={"nombre": "Insumos"}
        )
        inventario.usuarios.add(funcionario)

    def test_script_in_insumo_name_is_html_escaped(self):
        nombre = "<script>alert(1)</script>"
        response = self.client.post(
            reverse("insumos:crear"),
            {
                "nombre": nombre,
                "cantidad": "2",
                "unidad": "Unidades",
                "categoria": "",
            },
        )

        self.assertRedirects(response, reverse("insumos:lista"))
        self.assertTrue(Insumo.objects.filter(nombre=nombre).exists())
        listing = self.client.get(reverse("insumos:lista"))
        self.assertContains(listing, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(listing, "<script>alert(1)</script>")
