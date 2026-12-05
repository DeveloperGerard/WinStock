# WinStock

Sistema web con tecnología PWA para la gestión de inventarios de alimentos
para ganado e insumos de maquinaria del Fundo San Carlos.

## Requisitos

- Python 3.x
- PostgreSQL
- Django 6.1.2 (se instala con `requirements.txt`)

## Instalación

### 1. Clonar el repositorio y crear el entorno virtual

**Linux / macOS**
```sh
git clone <url-del-repositorio>
cd winstock
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**
```powershell
git clone <url-del-repositorio>
cd winstock
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Instalar PostgreSQL

- **Windows:** descargar desde https://www.enterprisedb.com/downloads/postgres-postgresql-downloads
  (incluye pgAdmin 4).
- **Arch Linux:**
  ```sh
  sudo pacman -S postgresql
  sudo -iu postgres initdb -D /var/lib/postgres/data
  sudo systemctl enable --now postgresql
  ```

### 3. Crear usuario y base de datos

**Por consola (Linux):**
```sh
sudo -iu postgres psql
```
```sql
CREATE USER winstock_user WITH PASSWORD 'cambiar_contraseña' CREATEDB;
CREATE DATABASE winstock_db OWNER winstock_user ENCODING 'UTF8';
\q
```

**Por pgAdmin 4:**
1. Abrir pgAdmin 4 e ingresar con la contraseña definida en la instalación.
2. Expandir *Servers* → *Login/Group Roles* → clic derecho → *Create*.
3. Crear el usuario `winstock_user` con permiso de *login* y una contraseña propia.
4. Clic derecho en *Databases* → *Create* → nombre `winstock_db`, dueño `winstock_user`, codificación UTF8.

### 4. Configurar variables de entorno

```sh
cp .env.example .env          # Windows: Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Copiar la clave generada en `SECRET_KEY` y completar `DB_NAME`, `DB_USER` y
`DB_PASSWORD` con los datos del paso anterior.

> **Nunca subir `.env` al repositorio.**

### 5. Claves VAPID (notificaciones push)

Generar el par de claves **una sola vez para todo el equipo** y compartir
la clave pública y el archivo `.pem` por un canal privado (no por el repo).

```sh
# Clave privada (se guarda como archivo .pem)
openssl ecparam -genkey -name prime256v1 -noout -out private_key.pem

# Clave pública en base64url (para el .env y el frontend)
openssl ec -in private_key.pem -pubout -outform DER 2>/dev/null | tail -c 65 | base64 -w0 | tr '/+' '_-' | tr -d '='; echo
```

En `.env`:

```
VAPID_PUBLIC_KEY=<clave pública generada arriba>
VAPID_PRIVATE_KEY_FILE=private_key.pem
VAPID_ADMIN_EMAIL=mailto:correo@example.com
```

> `private_key.pem` está en `.gitignore`: **nunca subirlo al repositorio**.
> Si se regenera el par, las suscripciones push existentes dejan de funcionar.

### 6. Aplicar las migraciones

Las migraciones ya están incluidas en el repositorio, por lo que solo hay
que aplicarlas:

```sh
python manage.py migrate
```

Esto crea todas las tablas en la base de datos.

> Solo ejecutar `makemigrations` si se modificaron modelos, y subir los
> archivos generados al repositorio. Avisar al equipo para evitar
> migraciones en conflicto.

### 7. Ejecutar el proyecto

```sh
python manage.py runserver
```

Abrir http://127.0.0.1:8000

## Notas sobre la PWA

Si el service worker o el manifest cambian y no ves los cambios, limpiar la
caché: DevTools → Application → Clear storage.