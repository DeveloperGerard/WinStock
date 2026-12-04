import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.urls import resolve, reverse

from .views import InsumoDeleteView, crear_insumo, lista_insumos
from apps.funcionarios.models import Funcionario
from apps.inventarios.models import Inventario
from .models import Insumo


class ListaInsumosTests(TestCase):
    def setUp(self):
        self.user = Funcionario.objects.create_user(
            rut="11111111-1",
            password="test1234",
            first_name="Test",
            last_name="Usuario",
            email="filtro-insumos@example.com",
        )
        self.user.inventarios.add(Inventario.objects.get(clave="insumos"))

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
        request.user = self.user
        categoria = object()

        with (
            patch("apps.insumos.views.Insumo") as insumo_model,
            patch("apps.insumos.views.FiltroCategoriaForm") as form_class,
            patch("apps.insumos.views.render") as render,
        ):
            queryset = insumo_model.objects.select_related.return_value
            queryset.order_by.return_value = queryset
            form = form_class.return_value
            form.is_valid.return_value = True
            form.cleaned_data = {"categoria": categoria}

            lista_insumos(request)

        queryset.filter.assert_called_once_with(categoria=categoria)
        self.assertTrue(render.call_args.args[2]["categoria_seleccionada"])


class CrearInsumoViewTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.url = reverse("insumos:crear")
        self.user = Funcionario.objects.create_user(
            rut="22222222-2",
            password="test1234",
            first_name="Test",
            last_name="Usuario",
            email="crear-insumos@example.com",
        )
        self.user.inventarios.add(Inventario.objects.get(clave="insumos"))

    @patch("apps.insumos.views.InsumoForm")
    def test_valid_post_saves_and_redirects_to_inventory(self, form_class):
        form = form_class.return_value
        form.is_valid.return_value = True
        request = self.factory.post(self.url, {"nombre": "Filtro hidráulico"})
        request.user = self.user

        response = crear_insumo(request)

        form.save.assert_called_once_with()
        self.assertRedirects(
            response,
            reverse("insumos:lista"),
            fetch_redirect_response=False,
        )

    @patch("apps.insumos.views.InsumoForm")
    def test_invalid_post_renders_form_without_saving(self, form_class):
        form = form_class.return_value
        form.is_valid.return_value = False
        request = self.factory.post(self.url, {})
        request.user = self.user

        response = crear_insumo(request)

        form.save.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Registrar insumo")


class InsumoDeleteViewTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.uuid = uuid.uuid4()
        self.url = reverse("insumos:eliminar", kwargs={"uuid": self.uuid})
        self.insumo = SimpleNamespace(nombre="Filtro hidráulico", delete=Mock())
        self.user = Funcionario.objects.create_user(
            rut="33333333-3",
            password="test1234",
            first_name="Test",
            last_name="Usuario",
            email="borrar-insumos@example.com",
        )
        self.user.inventarios.add(Inventario.objects.get(clave="insumos"))

    def test_get_displays_confirmation_without_deleting(self):
        request = self.factory.get(self.url)
        request.user = self.user

        with patch.object(InsumoDeleteView, "get_object", return_value=self.insumo):
            response = InsumoDeleteView.as_view()(request, uuid=self.uuid)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Esta acción no se puede deshacer.")
        self.insumo.delete.assert_not_called()

    def test_post_deletes_and_redirects_to_inventory(self):
        request = self.factory.post(self.url)
        request.user = self.user

        with patch.object(InsumoDeleteView, "get_object", return_value=self.insumo):
            response = InsumoDeleteView.as_view()(request, uuid=self.uuid)

        self.insumo.delete.assert_called_once_with()
        self.assertRedirects(
            response,
            reverse("insumos:lista"),
            fetch_redirect_response=False,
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
        funcionario.inventarios.add(Inventario.objects.get(clave="insumos"))
        self.client.force_login(funcionario)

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
