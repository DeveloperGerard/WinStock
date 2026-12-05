# PWA de WinStock

## Qué puede hacer actualmente

- Presenta un manifest con el nombre, iconos, colores y modo `standalone` de WinStock.
- Enlaza el manifest y registra un Service Worker desde `/service-worker.js` tanto en `base.html` como en la pantalla de acceso.
- Muestra una tarjeta "Instalar app" en el menú lateral. Usa `beforeinstallprompt` cuando el navegador ofrece la instalación directa y muestra instrucciones alternativas en iOS y otros navegadores.
- Precarga recursos estáticos y guarda una lista blanca de páginas de consulta con estrategia red primero y caché como respaldo.
- Sin conexión, permite consultar las últimas instantáneas de `/`, `/alimentos/`, `/alimentos/stock/`, `/cuentas/`, `/insumos/`, `/ganado/lotes/`, `/raciones/` y `/reportes/`.
- Las instantáneas son de solo lectura: no incluyen formularios, filtros ni acciones de escritura; tampoco guardan tokens CSRF. Crear/editar/eliminar, registrar raciones, filtrar y exportar informes requieren conexión. Las demás rutas muestran `offline.html` cuando no hay red.
- La pantalla base muestra un aviso de modo sin conexión, ofrece revisar la conexión y bloquea las acciones marcadas como solo online. Al recuperar la red, una instantánea abierta se recarga para restaurar los controles.
- Las vistas de cuentas y reportes incluyen datos de funcionarios; al cerrar sesión se borran las instantáneas guardadas del dispositivo.
- Al usar **Cerrar sesión**, la caché de páginas se elimina; la caché de recursos estáticos se conserva.
- Las páginas guardadas son instantáneas y pueden quedar desactualizadas. Al volver la conexión se reactivan los controles; si se estaba viendo la copia de lectura de `/alimentos/`, se actualiza automáticamente para restaurar el formulario online.

## Archivos PWA

```text
ProyectoGit/
├── PWA_README.md
└── winStock/
    ├── templates/
    │   └── base.html
    ├── winstock_project/
    │   ├── urls.py
    │   ├── pwa_views.py
    │   └── settings.py
    ├── static/
    │   ├── manifest.webmanifest
    │   ├── service-worker.js
    │   ├── style.css
    │   └── pwa/
    │       ├── icon-192.png
    │       ├── icon-512.png
    │       └── offline.html
    └── apps/
        └── funcionarios/
            └── templates/
                └── forms/
                    └── inifunc.html
```

### Cómo se conectan

1. `base.html` y `inifunc.html` enlazan `static/manifest.webmanifest` y registran el Service Worker. `base.html` también ofrece la tarjeta de instalación junto al menú lateral.
2. Desde esas plantillas, Django resuelve la ruta `service_worker` definida en `winstock_project/urls.py`.
3. Esa ruta llama a `pwa_views.py`, que entrega `static/service-worker.js` desde la raíz para darle alcance a toda la aplicación.
4. El Service Worker mantiene cachés versionadas separadas para recursos estáticos y páginas. Guarda las rutas de consulta indicadas arriba solo tras una respuesta correcta y no redirigida. Para guardarlas solicita una variante `offline_snapshot=1`, que elimina controles y tokens CSRF. Si una navegación falla, sirve la instantánea permitida o `offline.html`.
5. `settings.py` define `/static/`, el directorio fuente de estáticos y el destino de `collectstatic`; `style.css` da formato a los controles PWA.
6. La pantalla `apps/funcionarios/templates/forms/inifunc.html` es independiente y **no extiende `base.html`**; por eso tiene sus propios metadatos PWA y registro del Service Worker.

## Instalación según plataforma

- **Windows/Edge o Chrome:** utiliza **Instalar app** en el menú lateral cuando esté disponible. Si el navegador no ofrece el diálogo directo, sigue las instrucciones de la tarjeta y utiliza la opción de instalación del menú del navegador. Si ya está instalada en ese perfil de Edge, puede abrirse desde `edge://apps`.
- **Android:** abre el sitio en Chrome y utiliza la opción del navegador para instalar o añadir a la pantalla de inicio.
- **iPhone/iPad:** en Safari, utiliza **Compartir → Añadir a pantalla de inicio**.

Una PWA no es un `.exe` ni un APK. Para que otros dispositivos accedan, el sitio debe estar publicado en un dominio accesible con HTTPS. `localhost` y `127.0.0.1` sirven para pruebas en el mismo dispositivo, no para conectar un teléfono al servidor del computador.

## Prueba local

Desde `winStock/`, inicia Django con `python manage.py runserver` y abre `http://localhost:8000/` o `http://127.0.0.1:8000/`. Inicia sesión y navega por las secciones que tu cuenta tenga permiso para ver mientras hay conexión; WinStock guarda las vistas permitidas para consultarlas después.

En Edge, abre F12 → **Application** → **Service Workers**, espera a que el Service Worker esté activo y marca **Offline**. Recarga las rutas permitidas para consultar sus copias; las demás deben mostrar la pantalla offline. Comprueba que las acciones (por ejemplo, crear insumos, registrar raciones o exportar informes) no se puedan ejecutar. Desmarca **Offline** para comprobar que el aviso desaparece y que la vista se actualiza. Finalmente, usa **Cerrar sesión** para borrar las páginas guardadas.

## Producción y caché

- Publica el sitio con HTTPS, define `DEBUG=False` y configura `ALLOWED_HOSTS` con el dominio publicado.
- Ejecuta `python manage.py collectstatic` y configura el servidor/plataforma para servir `STATIC_ROOT` bajo `/static/`.
- Al cambiar la lista de recursos, incrementa la versión correspondiente (`STATIC_CACHE_NAME` o `PAGES_CACHE_NAME`) en `winStock/static/service-worker.js`.


## Alertas push de stock bajo

WinStock puede enviar notificaciones al celular incluso cuando la PWA está cerrada. Las alertas se generan para **alimentos** e **insumos** cuando una operación deja la cantidad en el stock mínimo configurado o por debajo de él. Se envían a los administradores y a los funcionarios que tienen permiso para ver ese inventario.

### Configuración inicial del servidor

1. Instala las dependencias del proyecto:
   ```sh
   pip install -r requirements.txt
   ```
2. Genera el par de claves VAPID una sola vez, desde la carpeta `WinStock`:
   ```sh
   vapid --gen
   vapid --applicationServerKey
   ```
   El segundo comando imprime el valor público que se debe copiar en `VAPID_PUBLIC_KEY` dentro de `.env`.
3. Configura estas variables en `.env`:
   ```env
   VAPID_PUBLIC_KEY=PEGA_AQUI_LA_CLAVE_PUBLICA
   VAPID_PRIVATE_KEY_FILE=private_key.pem
   VAPID_ADMIN_EMAIL=correo-de-administracion@tudominio.cl
   ```
   Mantén `private_key.pem` fuera del repositorio y no compartas la clave privada. Las claves deben conservarse; no las regeneres después de registrar dispositivos, porque las suscripciones existentes están asociadas a la clave pública original.
4. Aplica las migraciones:
   ```sh
   python manage.py migrate
   ```
5. Publica WinStock en un dominio con HTTPS. Web Push requiere un contexto seguro y que el servidor pueda conectarse a los servicios push del navegador. `localhost` sirve para desarrollo, pero para probar desde un celular usa la dirección HTTPS publicada.

### Activación en el celular

- **Android:** abre WinStock en Chrome, instala la PWA desde el menú del navegador y pulsa **Activar alertas**. Acepta el permiso de notificaciones.
- **iPhone/iPad:** abre WinStock en Safari, usa **Compartir → Añadir a pantalla de inicio**, abre la aplicación instalada y pulsa **Activar alertas**. Web Push para aplicaciones web instaladas está disponible desde iOS/iPadOS 16.4.
- Cada usuario activa las notificaciones en cada dispositivo donde quiera recibirlas. Al cerrar sesión, WinStock desvincula la suscripción de ese dispositivo para no seguir enviando avisos a la cuenta anterior.

### Configurar los mínimos y probar

1. Entra en **Alimentos → Administrar** o edita un alimento y define **Stock mínimo en Kg**. Para insumos, entra a **Insumos → Editar** y define **Stock mínimo**.
2. El valor inicial del mínimo es `0`; configura un número apropiado para cada elemento.
3. Registra una salida de stock o una ración que deje la cantidad igual o inferior al mínimo. El dispositivo inscrito recibirá una notificación.
4. Si vuelves a aumentar el stock por encima del mínimo, el aviso queda rearmado. Cuando vuelva a caer al mínimo, se enviará otra alerta. No se repiten avisos en cada movimiento mientras el producto siga bajo el mínimo.

Las alertas push necesitan conexión a Internet y claves VAPID válidas; la PWA conserva sus funciones offline existentes, pero no puede recibir nuevos avisos push mientras el dispositivo esté sin conexión.

## Alertas de stock por correo electrónico

Además de las notificaciones push, WinStock puede enviar un correo cuando un alimento o insumo llega al stock mínimo o queda por debajo. El correo se envía a la dirección registrada en la cuenta de cada administrador o funcionario que tenga acceso al inventario afectado. Se utiliza el mismo control anti-repetición: no se envían correos en cada movimiento mientras el producto siga bajo el mínimo; la alerta se rearma al reponer el stock por encima del mínimo.

### Configuración SMTP (ejemplo con Gmail)

1. En el `.env` de cada entorno, agrega y completa estas variables:
   ```env
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST=smtp.gmail.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=True
   EMAIL_USE_SSL=False
   EMAIL_HOST_USER=tu-cuenta@gmail.com
   EMAIL_HOST_PASSWORD=CLAVE_DE_APLICACION_GMAIL
   DEFAULT_FROM_EMAIL=WinStock <tu-cuenta@gmail.com>
   WINSTOCK_BASE_URL=https://tu-dominio.cl
   ```
2. Para Gmail, utiliza una **contraseña de aplicación** de Google (con la verificación en dos pasos activada); no utilices la contraseña normal de la cuenta.
3. Verifica que los correos de los usuarios estén correctamente registrados en sus perfiles. Solo recibirán alertas los administradores y funcionarios con permiso sobre el inventario correspondiente.
4. Reinicia Django después de editar `.env`. No se requieren migraciones nuevas para esta función.
5. Para una prueba de correo, haz que un producto supere su mínimo y luego registra una salida que lo deje nuevamente en el mínimo o por debajo. Revisa también la carpeta de spam.

En desarrollo, si no se configura SMTP, Django utiliza el backend de consola y muestra el contenido del mensaje en la terminal en lugar de enviarlo. No subas `.env` ni contraseñas SMTP al repositorio; comparte solo `.env.example`.

