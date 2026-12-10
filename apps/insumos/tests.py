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


class FlujoStockInsumoTests(TestCase):
    """Uso, ingreso, creación y corrección: todo cambio de cantidad queda en el historial."""

    def setUp(self):
        self.funcionario = Funcionario.objects.create_user(
            rut="22222222-2",
            password="Clave-Prueba-2026!",
            first_name="Pedro",
            last_name="Bodega",
            email="insumo-flujo@example.com",
        )
        inventario, _ = Inventario.objects.get_or_create(
            clave="insumos", defaults={"nombre": "Insumos"}
        )
        inventario.usuarios.add(self.funcionario)
        self.client.force_login(self.funcionario)
        self.insumo = Insumo.objects.create(nombre="Aceite 15W40", cantidad=10, unidad="Litros")

    def _movimientos(self):
        from .models import MovimientoInsumo
        return MovimientoInsumo.objects.filter(insumo=self.insumo)

    def test_sumar_aumenta_stock_y_registra_ingreso(self):
        respuesta = self.client.post(
            reverse("insumos:sumar", args=[self.insumo.uuid]),
            {"cantidad": 5, "motivo": "Compra"},
        )
        self.assertRedirects(respuesta, reverse("insumos:lista"))
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 15)
        mov = self._movimientos().get()
        self.assertEqual((mov.tipo, mov.cantidad, mov.stock_anterior, mov.stock_resultante), ("ingreso", 5, 10, 15))

    def test_sacar_mas_de_lo_que_hay_no_cambia_nada(self):
        self.client.post(reverse("insumos:usar", args=[self.insumo.uuid]), {"cantidad": 11})
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 10)
        self.assertFalse(self._movimientos().exists())

    def test_sacar_conserva_la_busqueda_al_volver(self):
        respuesta = self.client.post(
            reverse("insumos:usar", args=[self.insumo.uuid]),
            {"cantidad": 2, "q": "aceite"},
        )
        self.assertRedirects(respuesta, reverse("insumos:lista") + "?q=aceite")
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 8)

    def test_sumar_get_no_permitido(self):
        respuesta = self.client.get(reverse("insumos:sumar", args=[self.insumo.uuid]))
        self.assertEqual(respuesta.status_code, 405)

    def test_crear_registra_cantidad_inicial_en_historial(self):
        from .models import MovimientoInsumo
        self.client.post(
            reverse("insumos:crear"),
            {"nombre": "Grasa", "cantidad": "7", "unidad": "Kilogramos", "categoria": "", "stock_minimo": "1"},
        )
        mov = MovimientoInsumo.objects.get(insumo_nombre="Grasa")
        self.assertEqual((mov.tipo, mov.cantidad, mov.stock_resultante, mov.motivo), ("ingreso", 7, 7, "Cantidad inicial"))

    def test_editar_sin_corregir_no_cambia_cantidad_ni_historial(self):
        self.client.post(
            reverse("insumos:editar", args=[self.insumo.uuid]),
            {"nombre": "Aceite motor", "unidad": "Litros", "categoria": "", "stock_minimo": "3"},
        )
        self.insumo.refresh_from_db()
        self.assertEqual((self.insumo.nombre, self.insumo.cantidad, self.insumo.stock_minimo), ("Aceite motor", 10, 3))
        self.assertFalse(self._movimientos().exists())

    def test_editar_con_correccion_exige_motivo(self):
        respuesta = self.client.post(
            reverse("insumos:editar", args=[self.insumo.uuid]),
            {"nombre": "Aceite 15W40", "unidad": "Litros", "categoria": "", "stock_minimo": "0", "cantidad_real": "6"},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Indique el motivo de la corrección.")
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 10)

    def test_editar_con_correccion_registra_movimiento(self):
        self.client.post(
            reverse("insumos:editar", args=[self.insumo.uuid]),
            {
                "nombre": "Aceite 15W40", "unidad": "Litros", "categoria": "", "stock_minimo": "0",
                "cantidad_real": "6", "motivo_ajuste": "Conteo en bodega",
            },
        )
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 6)
        mov = self._movimientos().get()
        self.assertEqual((mov.tipo, mov.cantidad, mov.motivo), ("uso", 4, "Corrección: Conteo en bodega"))

    def test_lista_muestra_acciones_claras_y_busca_por_nombre(self):
        Insumo.objects.create(nombre="Filtro de aire", cantidad=0, unidad="Unidades")
        respuesta = self.client.get(reverse("insumos:lista"), {"q": "aceite"})
        self.assertContains(respuesta, "Aceite 15W40")
        self.assertNotContains(respuesta, "Filtro de aire")
        self.assertContains(respuesta, "Registrar uso")
        self.assertContains(respuesta, "Registrar ingreso")
        self.assertContains(respuesta, 'class="ws-editar"')
