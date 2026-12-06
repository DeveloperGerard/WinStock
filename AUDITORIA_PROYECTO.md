# Auditoría funcional de WinStock

Fecha de revisión: 2026-12-04

DESACTUALIZADO

## Alcance y método

Revisión estática de módulos, modelos, rutas, vistas, formularios, templates, configuración, migraciones, administración Django, documentación y pruebas. También se ejecutaron `python manage.py check`, `python manage.py test` y los módulos de pruebas de cada app explícitamente. No se modificó código existente ni se validó el comportamiento desde un navegador o con una base PostgreSQL real.

Las observaciones se separan entre comportamientos comprobados y recomendaciones que dependen de decisiones de negocio. La auditoría no sustituye una revisión de despliegue, privacidad ni permisos con usuarios reales.

## Resumen ejecutivo

WinStock es una aplicación Django para administrar alimentos y su stock, insumos de maquinaria, lotes de ganado, raciones, funcionarios y reportes. Tiene autenticación por correo, permisos de acceso por inventario/rol y una PWA que permite consultar algunas instantáneas de páginas cuando no hay conexión.

Los flujos principales están presentes, pero la autorización es inconsistente: varias vistas de alimentos y dos operaciones de insumos no exigen el permiso de inventario correspondiente en el servidor. Además, hay eliminaciones físicas capaces de borrar registros relacionados, y los movimientos de insumos no registran todos los cambios de cantidad que permite la interfaz.

La comprobación de configuración de Django pasó. En cambio, `python manage.py test` descubrió cero pruebas. Al invocar los módulos de tests directamente se ejecutaron 51: 15 fallaron y 13 terminaron con error. La suite, por tanto, no es una señal de regresión confiable en su estado actual.

## Funcionalidades implementadas

### Funcionarios y acceso

- Inicio y cierre de sesión con correo y contraseña; el modelo de usuario personalizado usa email como identificador.
- Alta de funcionarios desde una cuenta administradora, asignación de rol e inventarios, edición de datos, y habilitación/deshabilitación.
- Las cuentas se deshabilitan en vez de eliminarse desde la interfaz.
- Los permisos se determinan mediante los inventarios asignados al funcionario. El rol `adm` obtiene las claves de todos los inventarios existentes.
- La página inicial muestra, según permisos, las últimas raciones registradas.

### Alimentos

- Crear, listar, editar y deshabilitar alimentos.
- Consultar stock activo, sumar stock y registrar movimientos de suma con usuario y motivo.
- El stock no puede ser negativo según una restricción de base de datos.
- No se ofrece reactivación de alimentos deshabilitados ni borrado desde las pantallas normales.

### Insumos

- Crear, listar y filtrar insumos por categoría, editarlos, eliminarlos, descontar stock por uso y consultar movimientos paginados.
- El descuento de uso valida disponibilidad y registra responsable, motivo, stock anterior y resultante.
- El modelo de movimiento contempla tipos de ingreso y uso. La interfaz observada registra el uso, pero no ofrece un flujo específico para registrar ingresos.
- Las categorías se administran desde Django Admin, no desde una pantalla propia de la aplicación.

### Lotes de ganado

- Crear, listar, editar, activar/desactivar y eliminar lotes.
- Los lotes se usan como referencia al registrar raciones.

### Raciones

- Registrar raciones por fecha, turno y lote con detalle de alimentos y cantidades.
- El registro descuenta stock de alimentos y guarda sus movimientos dentro de una operación transaccional.
- Consultar historial con filtros y paginación.
- La interfaz no expone edición ni eliminación de raciones.

### Reportes

- Consultar inventario actual y filtrar/exportar informes a Excel.
- Consultar movimientos de alimentos e insumos.
- Las vistas de reportes requieren rol administrador.
- La app de reportes no mantiene modelos propios; consulta datos de las demás apps.

### PWA y funcionamiento sin conexión

- Incluye manifest, iconos, instalación guiada y Service Worker.
- Guarda recursos estáticos y ciertas instantáneas de consulta para uso offline.
- Las copias offline son de solo lectura y pueden estar desactualizadas; las operaciones de escritura, filtros y exportaciones requieren conexión.
- El cierre de sesión desde la interfaz solicita limpiar la caché de páginas. No se debe tratar la caché local como almacenamiento privado en dispositivos compartidos.

## Hallazgos y mejoras

### Prioridad alta

1. **Permisos de alimentos no aplicados en servidor.** Las vistas de alimentos usan autenticación, pero no exigen la clave `alimentos` mediante el control de inventarios. Ocultar enlaces en el menú no protege las rutas: un usuario autenticado sin ese inventario podría intentar acceder directamente a crear, editar, deshabilitar o sumar stock. Alinear todas las vistas con el mismo permiso del servidor usado en los demás módulos.

2. **Editar y eliminar insumos no exigen el permiso `insumos`.** El listado, creación, uso e historial sí controlan ese permiso, pero las vistas de edición y eliminación basadas en clase solo exigen inicio de sesión. Añadir la misma autorización a esas dos operaciones y cubrir el acceso directo por UUID en pruebas.

3. **La eliminación física puede borrar historial.** Eliminar un lote puede borrar en cascada sus raciones y detalles. Eliminar un alimento también puede borrar sus movimientos y detalles de raciones por las relaciones `CASCADE`. Esto puede alterar retrospectivamente reportes y trazabilidad. Para registros operacionales, preferir baja lógica/archivado o impedir la eliminación cuando exista historial; reservar la purga física para un proceso explícito y protegido.

4. **Cambios de cantidad de insumos pueden no aparecer en el historial.** Crear y editar permiten asignar directamente `cantidad`, pero esos cambios no generan `MovimientoInsumo`. Como resultado, el historial no explica necesariamente el stock actual. Conviene definir una sola vía de ajuste de stock: entradas, consumos y correcciones registradas como movimientos auditables. Si la edición solo debe cambiar datos descriptivos, quitar `cantidad` de ese formulario.

5. **Las pruebas no se descubren por el comando estándar y las ejecutadas fallan.** `python manage.py test` encontró cero pruebas. La ejecución explícita de los módulos encontró 51, con 15 fallos y 13 errores. Entre los fallos observados hay respuestas 403 donde los tests esperan éxito (los fixtures no parecen configurar todos los permisos requeridos) y aserciones incompatibles con pantallas o firmas actuales. Corregir primero descubrimiento/configuración de tests y luego actualizar expectativas a los contratos vigentes; no relajar controles de acceso para hacer pasar tests desactualizados.

### Prioridad media

6. **Las restricciones de lotes y detalles de ración no están respaldadas por el modelo/base de datos.** Los formularios establecen valores mínimos, pero las entidades no tienen restricciones equivalentes. Escrituras desde Django Admin, shell u otro código pueden saltarse validación de formularios. Definir invariantes en modelos y, cuando corresponda, en la base de datos: cantidad de animales positiva y kg de detalle positivos.

7. **No hay flujo de reactivación para alimentos.** La baja es lógica, pero no hay una ruta/pantalla normal que revierta el estado. Agregar una operación de reactivación restringida o documentar que la baja es definitiva para usuarios normales y definir el procedimiento administrativo.

8. **Las raciones no tienen mantenimiento operativo desde la interfaz.** La ausencia de edición/borrado puede ser adecuada para conservar trazabilidad. Si hay errores de registro, sería preferible una acción de anulación/corrección auditada (quién, cuándo, motivo y movimientos compensatorios) en vez de editar o borrar silenciosamente una ración.

9. **Cierre de sesión mediante GET.** La ruta de cierre se invoca como enlace y no restringe el método HTTP. El cambio de estado debería hacerse mediante POST con CSRF, para evitar que una navegación externa cierre una sesión involuntariamente.

10. **Posible bloqueo de administración.** El rol del funcionario puede modificarse y las cuentas pueden deshabilitarse. No se aprecia una salvaguarda que impida dejar el sistema sin administradores activos. Definir y probar una regla para proteger al último administrador habilitado y evitar cambios accidentales sobre la cuenta actual.

11. **Permisos de inventario tienen catálogo fijo y administración limitada.** El modelo `Inventario` funciona como catálogo de claves y las claves iniciales se crean mediante migración. No hay pantallas propias para mantener ese catálogo. Esto puede ser suficiente mientras el conjunto sea fijo; si se espera agregar módulos desde administración, habrá que diseñar un mantenimiento controlado y validar la clave consumida por cada vista.

12. **La caché offline conserva datos de usuario en el dispositivo.** Las instantáneas pueden incluir datos de funcionarios y vistas de consulta. Mantener el borrado en logout, comprobar que funciona en navegadores objetivo y documentar el riesgo de dispositivos compartidos; evaluar expiración o exclusión de datos sensibles.

### Prioridad de mantenimiento

13. **Documentación operativa desactualizada y potencialmente destructiva.** `Consejitos.txt` recomienda vaciar la base de datos y crear roles manualmente con nombres `Admin`/`Func`, mientras las migraciones normalizan los roles a `adm`/`fun`. Reemplazar esas instrucciones por pasos de migración que preserven datos, con respaldo antes de cambios de esquema.

14. **Configuración de desarrollo puede ser insegura si se despliega sin variables.** `DEBUG` tiene valor predeterminado `True` y `ALLOWED_HOSTS` tiene valores locales por defecto. La guía PWA recuerda configurar producción, pero conviene fallar explícitamente o verificar el checklist de despliegue para evitar publicar con la configuración de desarrollo.

15. **Diferenciar errores de entorno de errores de aplicación al validar.** `manage.py check` pasó sin advertencias. La auditoría no pudo confirmar migraciones ni consultas contra una base PostgreSQL de producción, por lo que queda pendiente validar con una instancia de prueba representativa y datos de migración reales.

## CRUD recomendado por entidad

CRUD no significa que todas las tablas deban tener crear, leer, actualizar y borrar accesibles desde la interfaz. Para datos operacionales, conservar historia suele ser más importante que ofrecer borrado físico.

| Entidad | Operaciones razonables | Recomendación |
| --- | --- | --- |
| `Alimento` | Crear, leer, actualizar datos descriptivos y estado; ajustar stock mediante movimientos | Mantener baja lógica y agregar reactivación si el negocio la requiere. Evitar borrar físicamente si tiene movimientos o raciones. Separar edición descriptiva del ajuste de stock. |
| `Movimientos_alimentos` | Crear desde acciones de stock; leer en historial/reportes | No ofrecer edición ni borrado normal: es un registro de auditoría. Corregir mediante movimiento compensatorio. Proteger los registros ante borrado del alimento. |
| `Insumo` | CRUD funcional, con lectura y mantenimiento controlados | La eliminación puede conservar movimientos (el modelo ya usa referencia nullable y copia nombre/unidad), pero hay que autorizarla y definir qué hacer si el insumo tuvo uso. Preferir archivar si se necesita conservar catálogo. |
| `MovimientoInsumo` | Crear por ingreso, uso o ajuste; leer en historial/reportes | No ofrecer edición/borrado ordinarios. Completar el flujo de ingreso y registrar también correcciones de cantidad. |
| `Categoria` | Crear, leer, actualizar y eliminar solo si está sin uso | Django Admin puede ser suficiente si la gestión es técnica. La protección actual al eliminar categorías usadas es apropiada; valorar una interfaz si el usuario operativo debe mantenerlas. |
| `Lote` | Crear, leer, actualizar, activar/desactivar | El borrado físico no es recomendable si existen raciones. Usar archivado y proteger el historial asociado. |
| `Racion_diaria` y `Detalle_racion` | Crear, leer y reportar | Es razonable que sean inmutables en flujo normal. Para corregir errores, implementar anulación auditada con movimientos compensatorios. Evitar cascadas que borren el historial. |
| `Funcionario` | Crear, leer, actualizar, habilitar/deshabilitar | La baja lógica es preferible a borrar. Completar políticas de protección del último administrador y recuperación/cambio de contraseña si aún no hay proceso fuera de la aplicación. |
| `Rol` | Leer; administrar de forma muy restringida | Los roles actuales son un catálogo pequeño y fijo (`adm`/`fun`); no requieren CRUD abierto. Evitar borrar/renombrar roles en uso sin migración controlada. |
| `Inventario` | Leer y asignar a funcionarios; catálogo fijo | No necesita CRUD abierto si las claves son módulos estables. El mantenimiento actual por migración es válido bajo esa premisa; documentar cómo se añade una clave nueva y su control de acceso. |
| Reportes | Leer/exportar; sin CRUD de datos | Correcto que no tenga CRUD propio: los reportes son vistas agregadas de otras entidades. Aplicar permisos y filtros apropiados a los datos que exponen. |

## Pruebas y verificaciones realizadas

- `python manage.py check`: pasó, sin problemas reportados.
- `python manage.py test --verbosity 1`: descubrió 0 pruebas y terminó con `NO TESTS RAN`.
- Ejecución explícita de los módulos de pruebas de alimentos, insumos, lotes, raciones, funcionarios, inventarios y reportes: 51 pruebas; 15 fallos y 13 errores.
- La suite usa SQLite en memoria para su base de pruebas; la conexión PostgreSQL de desarrollo no formó parte de la ejecución de tests.

## Orden sugerido de trabajo

1. Corregir autorización de todas las vistas de alimentos y de edición/eliminación de insumos; añadir pruebas para usuario sin permiso y con permiso.
2. Resolver el descubrimiento y estado de la suite; actualizar fixtures para asignar permisos válidos y corregir expectativas obsoletas.
3. Proteger la trazabilidad: desactivar cascadas destructivas donde aplique y definir baja/anulación auditada.
4. Unificar todos los cambios de stock de insumos bajo movimientos registrados.
5. Añadir restricciones de dominio a lotes y detalles de ración.
6. Actualizar documentación de instalación/producción y retirar instrucciones de vaciar la base.