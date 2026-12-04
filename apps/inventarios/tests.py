from django.test import TestCase
from django.urls import reverse

from apps.alimentos.models import Alimento
from apps.funcionarios.models import Funcionario, Rol
from apps.insumos.models import Insumo
from apps.lotes_ganado.models import Lote
from .models import Inventario


class InventarioAuthorizationTests(TestCase):
	def setUp(self):
		self.user = Funcionario.objects.create_user(
			rut="11111111-1",
			password="test1234",
			first_name="Test",
			last_name="Usuario",
			email="permisos@example.com",
		)
		self.client.force_login(self.user)

		self.inventarios = {
			clave: Inventario.objects.get_or_create(
				clave=clave,
				defaults={"nombre": nombre},
			)[0]
			for clave, nombre in (
				("alimentos", "Alimentos"),
				("insumos", "Insumos"),
				("lotes", "Lotes"),
			)
		}
		self.alimento = Alimento.objects.create(nombre="Avena")
		self.insumo = Insumo.objects.create(
			nombre="Filtro",
			cantidad=1,
			unidad="Unidades",
		)
		self.lote = Lote.objects.create(nombre="Lote de prueba")

	def test_inventory_views_deny_users_without_the_matching_inventory(self):
		rutas = {
			"alimentos": [
				("GET", reverse("alimentos:crearalimentos")),
				("GET", reverse("alimentos:editar_alimentos")),
				("GET", reverse("alimentos:modificar_alimentos", args=[self.alimento.pk])),
				("POST", reverse("alimentos:deshabilitar_alimentos", args=[self.alimento.pk])),
				("GET", reverse("alimentos:quedastock")),
				("GET", reverse("alimentos:sumar_stock", args=[self.alimento.pk])),
				("POST", reverse("alimentos:sumar_stock", args=[self.alimento.pk])),
			],
			"insumos": [
				("GET", reverse("insumos:lista")),
				("GET", reverse("insumos:crear")),
				("GET", reverse("insumos:editar", kwargs={"uuid": self.insumo.uuid})),
				("POST", reverse("insumos:cambiar_estado", kwargs={"uuid": self.insumo.uuid})),
				("POST", reverse("insumos:usar", kwargs={"uuid": self.insumo.uuid})),
				("GET", reverse("insumos:movimientos")),
			],
			"lotes": [
				("GET", reverse("ganado:lotes")),
				("GET", reverse("ganado:crear_lote")),
				("GET", reverse("ganado:editar_lote", kwargs={"uuid": self.lote.uuid})),
				("POST", reverse("ganado:cambiar_estado_lote", kwargs={"uuid": self.lote.uuid})),
			],
		}

		for rutas_inventario in rutas.values():
			for metodo, url in rutas_inventario:
				with self.subTest(method=metodo, url=url):
					response = getattr(self.client, metodo.lower())(url)
					self.assertEqual(response.status_code, 403)

	def test_inventory_views_allow_users_with_the_matching_inventory(self):
		rutas = {
			"alimentos": [
				reverse("alimentos:crearalimentos"),
				reverse("alimentos:editar_alimentos"),
				reverse("alimentos:modificar_alimentos", args=[self.alimento.pk]),
				reverse("alimentos:quedastock"),
				reverse("alimentos:sumar_stock", args=[self.alimento.pk]),
			],
			"insumos": [
				reverse("insumos:lista"),
				reverse("insumos:crear"),
				reverse("insumos:editar", kwargs={"uuid": self.insumo.uuid}),
				reverse("insumos:movimientos"),
			],
			"lotes": [
				reverse("ganado:lotes"),
				reverse("ganado:crear_lote"),
				reverse("ganado:editar_lote", kwargs={"uuid": self.lote.uuid}),
			],
		}

		for clave, urls in rutas.items():
			self.user.inventarios.set([self.inventarios[clave]])
			for url in urls:
				with self.subTest(inventory=clave, url=url):
					self.assertEqual(self.client.get(url).status_code, 200)

	def test_insumo_state_change_is_available_to_authorized_users(self):
		self.user.inventarios.set([self.inventarios["insumos"]])
		response = self.client.post(
			reverse("insumos:cambiar_estado", kwargs={"uuid": self.insumo.uuid})
		)

		self.assertEqual(response.status_code, 302)
		self.insumo.refresh_from_db()
		self.assertFalse(self.insumo.activo)

	def test_rations_require_both_food_and_livestock_inventories(self):
		self.user.inventarios.set([self.inventarios["alimentos"]])
		self.assertEqual(self.client.get(reverse("raciones:raciones")).status_code, 403)

		self.user.inventarios.add(self.inventarios["lotes"])
		self.assertEqual(self.client.get(reverse("raciones:raciones")).status_code, 200)
		self.assertEqual(self.client.get(reverse("raciones:historial")).status_code, 200)

	def test_accounts_and_reports_require_admin_role(self):
		self.user.inventarios.set(list(self.inventarios.values()))
		for url in (
			reverse("funcionarios:cuentas"),
			reverse("funcionarios:crearFuncionario"),
			reverse("reportes:index"),
			reverse("reportes:movimientos_alimentos"),
			reverse("reportes:movimientos_insumos"),
		):
			with self.subTest(url=url):
				self.assertEqual(self.client.get(url).status_code, 403)

		self.user.rol = Rol.objects.get_or_create(nombre="adm")[0]
		self.user.save(update_fields=["rol"])
		self.assertEqual(self.client.get(reverse("funcionarios:cuentas")).status_code, 200)
		self.assertEqual(self.client.get(reverse("reportes:index")).status_code, 200)

	def test_authorized_user_can_sum_food_stock(self):
		self.user.inventarios.set([self.inventarios["alimentos"]])
		response = self.client.post(
			reverse("alimentos:sumar_stock", args=[self.alimento.pk]),
			{"cantidad": "5.00", "motivo": "Compra de prueba"},
		)

		self.assertEqual(response.status_code, 302)
		self.alimento.refresh_from_db()
		self.assertEqual(self.alimento.stock, 5)

	def test_admin_role_without_role_record_is_denied_cleanly(self):
		Funcionario.objects.filter(pk=self.user.pk).update(rol=None)
		self.user.refresh_from_db()
		response = self.client.get(reverse("reportes:index"))
		self.assertEqual(response.status_code, 403)
