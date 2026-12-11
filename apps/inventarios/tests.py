from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.test import RequestFactory

from apps.alimentos.models import Alimento
from apps.funcionarios.forms import CrearFuncionarioForm
from apps.funcionarios.models import Funcionario, Rol
from apps.insumos.forms import InsumoForm
from apps.insumos.models import Categoria, Insumo, MovimientoInsumo
from apps.inventarios.models import Inventario, Notificacion, PermisoInventario, PushSubscription
from apps.inventarios.context_processors import inventarios_permitidos
from apps.inventarios.stock_alerts import (
    enviar_resumen_inicial,
    notificar_stock_agotado,
    notificar_stock_bajo,
)
from apps.lotes_ganado.models import Lote
from apps.raciones.models import Racion_diaria


class PushNotificationDestinationTests(TestCase):
    def setUp(self):
        admin_role, _ = Rol.objects.get_or_create(nombre="adm")
        self.admin = Funcionario.objects.create_user(
            email="push-admin@winstock.cl",
            password="Password123!",
            rut="88.888.888-8",
            first_name="Admin",
            last_name="Push",
            rol=admin_role,
        )
        self.subscription = PushSubscription.objects.create(
            usuario=self.admin,
            endpoint="https://push.example.com/subscription",
            p256dh="public-key",
            auth="auth-secret",
        )

    @patch("apps.inventarios.stock_alerts._enviar_a_suscripcion")
    def test_stock_bajo_push_incluye_url_de_la_seccion_afectada(self, enviar_push):
        notificar_stock_bajo(
            clave_inventario="alimentos",
            nombre="Maíz",
            cantidad="2.00",
            minimo="5.00",
            unidad="kg",
            url="/alimentos/stock/",
        )

        payload = enviar_push.call_args.args[1]
        self.assertEqual(payload["url"], "/alimentos/stock/")

    @patch("apps.inventarios.stock_alerts._enviar_a_suscripcion")
    @patch("apps.inventarios.stock_alerts._enviar_email_stock")
    def test_alertas_llegan_solo_a_usuarios_con_lectura_del_inventario(
        self, enviar_email, enviar_push
    ):
        rol_fun, _ = Rol.objects.get_or_create(nombre="fun")

        def crear_usuario(email, rut):
            return Funcionario.objects.create_user(
                email=email,
                password="Password123!",
                rut=rut,
                first_name="Usuario",
                last_name="Prueba",
                rol=rol_fun,
            )

        solo_alimentos = crear_usuario("solo-alimentos@example.com", "22.222.222-2")
        ambos = crear_usuario("ambos-inventarios@example.com", "33.333.333-3")
        solo_insumos = crear_usuario("solo-insumos@example.com", "44.444.444-4")
        crear_usuario("sin-inventarios@example.com", "55.555.555-5")
        lectura_denegada = crear_usuario("sin-lectura@example.com", "66.666.666-6")

        alimentos, _ = Inventario.objects.get_or_create(
            clave="alimentos", defaults={"nombre": "Alimentos"}
        )
        insumos, _ = Inventario.objects.get_or_create(
            clave="insumos", defaults={"nombre": "Insumos"}
        )
        solo_alimentos.inventarios.add(alimentos)
        ambos.inventarios.add(alimentos, insumos)
        solo_insumos.inventarios.add(insumos)
        lectura_denegada.inventarios.add(alimentos)
        PermisoInventario.objects.create(
            usuario=lectura_denegada,
            inventario=alimentos,
            puede_leer=False,
            puede_agregar=True,
        )
        destinatarios = {}

        def registrar_email(usuario, **kwargs):
            destinatarios.setdefault(kwargs["nombre"], set()).add(usuario.email)
            return True

        enviar_email.side_effect = registrar_email
        enviar_push.return_value = False

        notificar_stock_bajo(
            clave_inventario="alimentos",
            nombre="Maíz",
            cantidad="2.00",
            minimo="5.00",
            unidad="kg",
            url="/alimentos/stock/",
        )
        notificar_stock_bajo(
            clave_inventario="insumos",
            nombre="Filtro",
            cantidad="1",
            minimo="3",
            unidad="u",
            url="/insumos/",
        )

        self.assertEqual(
            destinatarios["Maíz"],
            {
                self.admin.email,
                solo_alimentos.email,
                ambos.email,
            },
        )
        self.assertEqual(
            destinatarios["Filtro"],
            {
                self.admin.email,
                ambos.email,
                solo_insumos.email,
            },
        )
        self.assertEqual(
            set(
                Notificacion.objects.filter(titulo="Stock bajo: Maíz")
                .values_list("usuario__email", flat=True)
            ),
            destinatarios["Maíz"],
        )

    @patch("apps.inventarios.stock_alerts._enviar_a_suscripcion")
    def test_stock_agotado_push_indica_agotamiento_y_seccion(self, enviar_push):
        notificar_stock_agotado(
            clave_inventario="insumos",
            nombre="Filtro",
            cantidad="0",
            unidad="u",
            url="/insumos/",
        )

        payload = enviar_push.call_args.args[1]
        self.assertEqual(payload["title"], "Stock agotado: Filtro")
        self.assertIn("llegó a 0", payload["body"])
        self.assertEqual(payload["url"], "/insumos/")
        notificacion = Notificacion.objects.get(
            usuario=self.admin, titulo="Stock agotado: Filtro"
        )
        self.assertEqual(notificacion.mensaje, "Filtro llegó a 0 u.")
        self.assertEqual(notificacion.url, "/insumos/")

    @patch("apps.inventarios.stock_alerts._enviar_a_suscripcion", return_value=True)
    @patch("apps.inventarios.stock_alerts._enviar_email_alerta", return_value=True)
    def test_deshabilitacion_notifica_por_email_banco_y_push(
        self, enviar_email, enviar_push
    ):
        from apps.inventarios.stock_alerts import notificar_deshabilitacion

        resultado = notificar_deshabilitacion(
            clave_inventario="insumos",
            tipo="Insumo",
            nombre="Filtro",
            objeto_id=42,
            url="/insumos/",
        )

        self.assertEqual(resultado, {"correos": 1, "push": 1})
        enviar_email.assert_called_once_with(
            self.admin,
            asunto="Insumo deshabilitado: Filtro",
            mensaje="El insumo Filtro fue deshabilitado.",
            url="/insumos/",
        )
        enviar_push.assert_called_once()
        payload = enviar_push.call_args.args[1]
        self.assertEqual(payload["title"], "Insumo deshabilitado: Filtro")
        self.assertEqual(payload["url"], "/insumos/")
        self.assertTrue(
            Notificacion.objects.filter(
                usuario=self.admin,
                titulo="Insumo deshabilitado: Filtro",
            ).exists()
        )

    @patch("apps.inventarios.stock_alerts._enviar_a_suscripcion")
    def test_resumen_con_varios_inventarios_abre_una_seccion_con_alertas(self, enviar_push):
        Alimento.objects.create(nombre="Avena", stock=10, stock_minimo=5)
        Insumo.objects.create(nombre="Filtro", cantidad=10, unidad="u", stock_minimo=5)
        Alimento.objects.filter(nombre="Avena").update(stock=2)
        Insumo.objects.filter(nombre="Filtro").update(cantidad=2)

        enviar_resumen_inicial(self.admin, self.subscription.endpoint)

        payload = enviar_push.call_args.args[1]
        self.assertEqual(payload["url"], "/alimentos/stock/")


class StockAgotadoSignalTests(TestCase):
    @patch("apps.inventarios.stock_signals.notificar_stock_bajo")
    @patch("apps.inventarios.stock_signals.notificar_stock_agotado")
    def test_alarma_una_vez_al_llegar_a_cero_y_se_rearma_al_reponer(
        self, notificar, notificar_bajo
    ):
        alimento = Alimento.objects.create(nombre="Avena", stock="1.00", stock_minimo=0)
        insumo = Insumo.objects.create(
            nombre="Filtro", cantidad=1, unidad="u", stock_minimo=0
        )

        with self.captureOnCommitCallbacks(execute=True):
            alimento.stock = "0.00"
            alimento.save()
            alimento.save()
            insumo.cantidad = 0
            insumo.save()
            insumo.save()

        self.assertEqual(notificar.call_count, 2)
        notificar_bajo.assert_not_called()
        destinos = {call.kwargs["clave_inventario"] for call in notificar.call_args_list}
        self.assertEqual(destinos, {"alimentos", "insumos"})

        with self.captureOnCommitCallbacks(execute=True):
            alimento.stock = "1.00"
            alimento.save()
            alimento.stock = "0.00"
            alimento.save()
            insumo.cantidad = 1
            insumo.save()
            insumo.cantidad = 0
            insumo.save()

        self.assertEqual(notificar.call_count, 4)

class ModulosYPermisosTests(TestCase):
    def setUp(self):
        self.rol_fun, _ = Rol.objects.get_or_create(nombre="fun")
        self.rol_adm, _ = Rol.objects.get_or_create(nombre="adm")

        self.admin = Funcionario.objects.create_user(
            email="admin@winstock.cl",
            password="Password123!",
            rut="11.111.111-1",
            first_name="Admin",
            last_name="Principal",
            rol=self.rol_adm,
        )
        self.func_sin_permisos = Funcionario.objects.create_user(
            email="sinpermisos@winstock.cl",
            password="Password123!",
            rut="22.222.222-2",
            first_name="Sin",
            last_name="Permisos",
            rol=self.rol_fun,
        )
        self.alimento = Alimento.objects.create(
            nombre="Maíz", stock=Decimal("50.00"), stock_minimo=Decimal("5.00")
        )
        self.insumo = Insumo.objects.create(
            nombre="Filtro aceite", cantidad=10, unidad="u", stock_minimo=2
        )

    def _crear_funcionario_con_modulos(self, email, rut, *claves):
        user = Funcionario.objects.create_user(
            email=email,
            password="Password123!",
            rut=rut,
            first_name="Func",
            last_name="Modulos",
            rol=self.rol_fun,
        )
        modulos = Inventario.objects.filter(clave__in=claves)
        user.inventarios.set(modulos)
        return user

    def test_migracion_crea_modulos_raciones_y_reportes(self):
        claves = set(Inventario.objects.values_list("clave", flat=True))
        self.assertTrue({"alimentos", "insumos", "lotes", "raciones", "reportes"} <= claves)

    def test_formulario_crear_funcionario_muestra_modulos_nuevos(self):
        form = CrearFuncionarioForm()
        claves_form = {
            configuracion["inventario"].clave
            for configuracion in form.configuracion_inventarios
        }
        self.assertTrue({"raciones", "reportes"} <= claves_form)
        self.assertEqual(
            form.fields[f"permisos_{Inventario.objects.get(clave='alimentos').pk}"].choices,
            [
                ("leer", "Lectura"),
                ("agregar", "Agregar"),
                ("modificar", "Modificar"),
                ("eliminar", "Eliminar/deshabilitar"),
            ],
        )

    def test_usuario_con_solo_lectura_no_puede_crear_registros(self):
        usuario = self._crear_funcionario_con_modulos(
            "lectura@winstock.cl", "33.333.333-3", "lotes"
        )
        inventario = Inventario.objects.get(clave="lotes")
        PermisoInventario.objects.create(
            usuario=usuario,
            inventario=inventario,
            puede_leer=True,
        )
        self.client.force_login(usuario)

        self.assertEqual(self.client.get(reverse("ganado:lotes")).status_code, 200)
        self.assertEqual(
            self.client.post(reverse("ganado:crear_lote"), {}).status_code,
            403,
        )
        self.assertFalse(Lote.objects.exists())

    def test_usuario_solo_lectura_no_ve_acciones_de_insumos(self):
        usuario = self._crear_funcionario_con_modulos(
            "insumos-lectura@winstock.cl", "33.333.333-3", "insumos"
        )
        inventario = Inventario.objects.get(clave="insumos")
        PermisoInventario.objects.create(
            usuario=usuario,
            inventario=inventario,
            puede_leer=True,
        )
        self.client.force_login(usuario)

        respuesta = self.client.get(reverse("insumos:lista"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, "Nuevo insumo")
        self.assertNotContains(respuesta, 'data-modo="sacar"')
        self.assertNotContains(respuesta, 'data-modo="sumar"')
        self.assertNotContains(respuesta, 'class="ws-editar"')
        self.assertNotContains(respuesta, 'id="moverModal"')

        respuesta_crear = self.client.get(reverse("insumos:crear"))
        self.assertEqual(respuesta_crear.status_code, 200)
        self.assertNotContains(respuesta_crear, "Guardar insumo")

    def test_raciones_requiere_modulo_raciones(self):
        # Tener alimentos y lotes ya no basta sin el módulo raciones
        func_alimentos_lotes = self._crear_funcionario_con_modulos(
            "alilotes@winstock.cl", "33.333.333-3", "alimentos", "lotes"
        )
        func_raciones = self._crear_funcionario_con_modulos(
            "raciones@winstock.cl", "44.444.444-4", "raciones"
        )

        for url in (reverse("raciones:raciones"), reverse("raciones:historial")):
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 302)

            self.client.force_login(func_alimentos_lotes)
            self.assertEqual(self.client.get(url).status_code, 403)

            self.client.force_login(func_raciones)
            self.assertEqual(self.client.get(url).status_code, 200)

            self.client.force_login(self.admin)
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_reportes_requiere_modulo_reportes(self):
        func_reportes = self._crear_funcionario_con_modulos(
            "reportes@winstock.cl", "55.555.555-5", "reportes"
        )
        urls = (
            reverse("reportes:index"),
            reverse("reportes:movimientos_alimentos"),
            reverse("reportes:movimientos_insumos"),
        )
        for url in urls:
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 302)

            self.client.force_login(self.func_sin_permisos)
            self.assertEqual(self.client.get(url).status_code, 403)

            self.client.force_login(func_reportes)
            self.assertEqual(self.client.get(url).status_code, 200)

            self.client.force_login(self.admin)
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_alimentos_exige_modulo_alimentos(self):
        func_alimentos = self._crear_funcionario_con_modulos(
            "alimentos@winstock.cl", "66.666.666-6", "alimentos"
        )
        urls_get = (
            reverse("alimentos:crearalimentos"),
            reverse("alimentos:editar_alimentos"),
            reverse("alimentos:modificar_alimentos", args=[self.alimento.pk]),
            reverse("alimentos:quedastock"),
            reverse("alimentos:sumar_stock", args=[self.alimento.pk]),
        )
        url_post = reverse("alimentos:deshabilitar_alimentos", args=[self.alimento.pk])

        self.client.force_login(self.func_sin_permisos)
        for url in urls_get:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url_post).status_code, 403)

        self.client.force_login(func_alimentos)
        for url in urls_get:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url_post).status_code, 302)

    def test_insumos_editar_y_estado_exigen_modulo_insumos(self):
        func_insumos = self._crear_funcionario_con_modulos(
            "insumos@winstock.cl", "77.777.777-7", "insumos"
        )
        url_editar = reverse("insumos:editar", args=[self.insumo.uuid])
        url_estado = reverse("insumos:cambiar_estado", args=[self.insumo.uuid])

        self.client.force_login(self.func_sin_permisos)
        self.assertEqual(self.client.get(url_editar).status_code, 403)
        self.assertEqual(self.client.post(url_estado).status_code, 403)

        self.client.force_login(func_insumos)
        self.assertEqual(self.client.get(url_editar).status_code, 200)

        # Deshabilita el insumo sin borrarlo de la base de datos
        self.assertEqual(self.client.post(url_estado).status_code, 302)
        self.insumo.refresh_from_db()
        self.assertFalse(self.insumo.activo)

        # No permite usar un insumo deshabilitado
        url_usar = reverse("insumos:usar", args=[self.insumo.uuid])
        self.assertEqual(self.client.post(url_usar, {"cantidad": 1}).status_code, 302)
        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 10)

        # Permite volver a habilitarlo
        self.assertEqual(self.client.post(url_estado).status_code, 302)
        self.insumo.refresh_from_db()
        self.assertTrue(self.insumo.activo)

    def test_alimentos_deshabilitar_y_habilitar(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("alimentos:deshabilitar_alimentos", args=[self.alimento.pk]))
        self.alimento.refresh_from_db()
        self.assertFalse(self.alimento.estado)

        self.client.post(reverse("alimentos:habilitar_alimentos", args=[self.alimento.pk]))
        self.alimento.refresh_from_db()
        self.assertTrue(self.alimento.estado)

    def test_lote_con_raciones_no_se_elimina_y_sin_raciones_si(self):
        self.client.force_login(self.admin)
        lote_sin_uso = Lote.objects.create(nombre="Lote Nuevo", cantidad=5)
        lote_con_uso = Lote.objects.create(nombre="Lote Con Raciones", cantidad=10)
        Racion_diaria.objects.create(
            lote_id=lote_con_uso,
            usuario_id=self.admin,
            fecha=date.today(),
            turno="Mañana",
        )

        # Lote con raciones no se elimina físicamente
        self.client.post(reverse("ganado:eliminar_lote", args=[lote_con_uso.uuid]))
        self.assertTrue(Lote.objects.filter(pk=lote_con_uso.pk).exists())

        # Lote sin raciones sí se elimina físicamente
        self.client.post(reverse("ganado:eliminar_lote", args=[lote_sin_uso.uuid]))
        self.assertFalse(Lote.objects.filter(pk=lote_sin_uso.pk).exists())

    def test_unidades_permitidas_por_categoria(self):
        combustibles = Categoria.objects.get(nombre="Combustibles")
        lubricantes = Categoria.objects.get(nombre="Lubricantes y fluidos")
        otros = Categoria.objects.get(nombre="Otros")

        # Categoría clara: Combustibles solo permite Litros
        form_invalido = InsumoForm(data={
            "nombre": "Diésel",
            "categoria": combustibles.pk,
            "cantidad": 100,
            "unidad": "Unidades",
            "stock_minimo": 10,
        })
        self.assertFalse(form_invalido.is_valid())
        self.assertIn("unidad", form_invalido.errors)

        form_valido = InsumoForm(data={
            "nombre": "Diésel",
            "categoria": combustibles.pk,
            "cantidad": 100,
            "unidad": "Litros",
            "stock_minimo": 10,
        })
        self.assertTrue(form_valido.is_valid())

        # Categoría ambigua: Lubricantes y fluidos permite Tambor, pero no Metros
        self.assertIn("Tambor", lubricantes.obtener_unidades_permitidas())
        insumo_mal = Insumo(
            nombre="Aceite 15W40",
            categoria=lubricantes,
            cantidad=2,
            unidad="Metros",
        )
        with self.assertRaises(ValidationError):
            insumo_mal.clean()

        # Categoría Otros: permite todas las unidades
        self.assertEqual(
            otros.obtener_unidades_permitidas(),
            [clave for clave, _ in Insumo.UNIDADES],
        )

    def test_banco_notificaciones_crea_y_marca_leidas(self):
        # Crear insumo bajo mínimo genera notificación en BD para el admin
        with self.captureOnCommitCallbacks(execute=True):
            Insumo.objects.create(
                nombre="Correa ventilador",
                cantidad=1,
                stock_minimo=5,
                unidad="Unidades",
            )
        notifs = Notificacion.objects.filter(usuario=self.admin, leida=False)
        self.assertTrue(notifs.filter(titulo__icontains="Correa ventilador").exists())

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("inventarios:marcar_leidas"),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["restantes"], 0)
        self.assertFalse(Notificacion.objects.filter(usuario=self.admin, leida=False).exists())

    def test_banco_muestra_solo_las_cinco_notificaciones_mas_recientes(self):
        creadas = [
            Notificacion.objects.create(
                usuario=self.admin,
                titulo=f"Aviso {indice}",
                mensaje="Aviso de prueba",
            )
            for indice in range(7)
        ]
        request = RequestFactory().get("/")
        request.user = self.admin

        recientes = inventarios_permitidos(request)["notificaciones_recientes"]

        self.assertEqual(len(recientes), 5)
        self.assertEqual(
            [notificacion.pk for notificacion in recientes],
            [notificacion.pk for notificacion in reversed(creadas[-5:])],
        )

    def test_eliminar_notificacion_solo_afecta_al_usuario_autenticado(self):
        otro_usuario = Funcionario.objects.create_user(
            email="otro-banco@winstock.cl",
            password="Password123!",
            rut="33.333.333-3",
            first_name="Otro",
            last_name="Usuario",
            rol=self.rol_fun,
        )
        propia = Notificacion.objects.create(
            usuario=self.admin,
            titulo="Propia",
            mensaje="Notificación propia",
        )
        ajena = Notificacion.objects.create(
            usuario=otro_usuario,
            titulo="Ajena",
            mensaje="Notificación ajena",
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("inventarios:eliminar_notificacion"),
            data={"id": ajena.pk},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["eliminada"])
        self.assertTrue(Notificacion.objects.filter(pk=propia.pk).exists())
        self.assertTrue(Notificacion.objects.filter(pk=ajena.pk).exists())

        response = self.client.post(
            reverse("inventarios:eliminar_notificacion"),
            data={"id": propia.pk},
            content_type="application/json",
        )
        self.assertTrue(response.json()["eliminada"])
        self.assertFalse(Notificacion.objects.filter(pk=propia.pk).exists())
        self.assertTrue(Notificacion.objects.filter(pk=ajena.pk).exists())

    def test_movimientos_insumos_muestra_cantidad_positiva_y_tipo(self):
        MovimientoInsumo.objects.create(
            insumo=self.insumo,
            insumo_nombre=self.insumo.nombre,
            unidad=self.insumo.unidad,
            tipo=MovimientoInsumo.Tipo.USO,
            cantidad=5,
            stock_anterior=10,
            stock_resultante=5,
            responsable=self.admin,
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse("reportes:movimientos_insumos"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Uso")
        self.assertContains(response, '<span class="fw-semibold">5</span>', html=False)
        self.assertNotContains(response, '<span class="fw-semibold text-danger">−5</span>', html=False)


class PanelNotificacionesTests(TestCase):
    """Campana que se actualiza sin recargar y envío push con prioridad alta."""

    def setUp(self):
        rol, _ = Rol.objects.get_or_create(nombre="adm")
        self.usuario = Funcionario.objects.create_user(
            email="panel@winstock.cl", password="Password123!", rut="77.777.777-7",
            first_name="Panel", last_name="Prueba", rol=rol,
        )
        self.otro = Funcionario.objects.create_user(
            email="otro-panel@winstock.cl", password="Password123!", rut="66.666.666-6",
            first_name="Otro", last_name="Usuario", rol=rol,
        )
        self.url = reverse("inventarios:panel_notificaciones")

    def test_requiere_sesion(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 302)

    def test_devuelve_conteo_y_html_solo_del_usuario(self):
        Notificacion.objects.create(usuario=self.usuario, titulo="Stock bajo: Maíz", mensaje="Quedan 10 kg")
        Notificacion.objects.create(usuario=self.usuario, titulo="Stock agotado: Avena", mensaje="Sin stock", leida=True)
        Notificacion.objects.create(usuario=self.otro, titulo="Ajena", mensaje="No debe verse")
        self.client.force_login(self.usuario)

        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Cache-Control"], "no-store")
        datos = respuesta.json()
        self.assertEqual(datos["no_leidas"], 1)
        self.assertIn("Stock bajo: Maíz", datos["html"])
        self.assertIn("ws-notif__item--bajo", datos["html"])
        self.assertIn("ws-notif__item--agotado", datos["html"])
        self.assertNotIn("Ajena", datos["html"])

    def test_panel_vacio(self):
        self.client.force_login(self.usuario)
        datos = self.client.get(self.url).json()
        self.assertEqual(datos["no_leidas"], 0)
        self.assertIn("No tiene notificaciones recientes", datos["html"])

    def test_solo_get(self):
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_pagina_incluye_panel_y_ruta(self):
        Notificacion.objects.create(usuario=self.usuario, titulo="Stock bajo: Maíz", mensaje="Quedan 10 kg")
        self.client.force_login(self.usuario)
        respuesta = self.client.get("/")
        self.assertContains(respuesta, 'id="notifications-panel"')
        self.assertContains(respuesta, self.url)
        self.assertContains(respuesta, "Stock bajo: Maíz")

    @patch("pywebpush.webpush")
    def test_push_se_envia_con_urgencia_alta(self, webpush):
        from apps.inventarios.stock_alerts import _enviar_a_suscripcion

        suscripcion = PushSubscription.objects.create(
            usuario=self.usuario, endpoint="https://push.example.com/x", p256dh="k", auth="a",
        )
        with patch("apps.inventarios.stock_alerts.push_configurado", return_value=True), \
                patch("apps.inventarios.stock_alerts._private_key", return_value="clave"), \
                self.settings(VAPID_ADMIN_EMAIL="admin@winstock.cl"):
            self.assertTrue(_enviar_a_suscripcion(suscripcion, {"title": "t", "body": "b"}))
        self.assertEqual(webpush.call_args.kwargs["headers"], {"Urgency": "high"})
