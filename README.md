# Siigo Integration System

Sistema de integración automática para facturación electrónica DIAN a través de Siigo API. Permite sincronizar, validar y enviar facturas desde tu sistema ERP local hacia Siigo con auto-sincronización de clientes y productos.

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Siigo API](https://img.shields.io/badge/Siigo%20API-v1-orange.svg)](https://api.siigo.com/docs)

## 🚀 Características Principales

- ✅ **Facturación Electrónica DIAN** vía Siigo API v1
- 🔄 **Auto-sincronización JIT** (Just-In-Time) de clientes y productos
- 📊 **Interfaz Gráfica Moderna** con CustomTkinter (modo oscuro)
- 🎯 **Validación Pre-envío** con detección automática de datos faltantes
- 📝 **Tracking Completo** de estados (Enviado/Fallido/DIAN)
- 🔁 **Reintento Automático** de facturas fallidas
- 🧪 **Modo Debug** para testing sin enviar a producción
- 📦 **Procesamiento por Lotes** con barra de progreso
- 🔍 **Consulta de Estados DIAN** post-envío
- 💾 **Exportación de JSONs** por fecha

## 📋 Requisitos Previos

- **Python 3.8+**
- **SQL Server** (con ODBC Driver 17)
- **Cuenta Siigo** con acceso a API
- **Sistema ERP** con tablas `SAFACT`, `SAITEMFAC`, `SACLIE`, `SAPROD`

## 🛠️ Instalación

### 1. Clonar el repositorio

```bash
git clone https://github.com/tu-usuario/siigo-integration.git
cd siigo-integration
```

### 2. Crear entorno virtual

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 3. Instalar dependencias

```bash
pip install -r requirements.txt
```

**requirements.txt:**
```txt
customtkinter>=5.0.0
pyodbc>=4.0.39
requests>=2.28.0
```

### 4. Instalar SQL Server ODBC Driver

**Windows:**
- Descargar: [Microsoft ODBC Driver 17 for SQL Server](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server)

**Linux:**
```bash
# Ubuntu/Debian
curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add -
curl https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list > /etc/apt/sources.list.d/mssql-release.list
apt-get update
ACCEPT_EULA=Y apt-get install -y msodbcsql17
```

## ⚙️ Configuración

### 1. Configurar `config.ini`

Crea o edita el archivo `config.ini` en la raíz del proyecto:

```ini
[Database]
server = TU_SERVIDOR\SQLEXPRESS
database = TU_BASE_DE_DATOS
use_windows_auth = False
username = tu_usuario
password = tu_password

[Siigo]
username = tu_email@empresa.com
access_key = TU_ACCESS_KEY_BASE64
partner_id = TuPartnerID

[App]
debug_mode = True              # False para producción
auto_sync = True               # Auto-sincronizar clientes/productos
cutoff_date = 2025-10-01      # No procesar facturas anteriores
sede = Tu Empresa
cliente_generico = 12345
```

### 2. Obtener credenciales Siigo

1. Inicia sesión en [Siigo](https://www.siigo.com)
2. Ve a **Configuración → API → Credenciales**
3. Copia:
   - **Username** (tu email)
   - **Access Key** (string base64)
   - **Partner ID** (identificador de aplicación)

### 3. Crear tablas de control

Ejecuta el siguiente script en tu SQL Server:

```sql
-- Tabla de control de sincronización
CREATE TABLE SiigoSyncControl (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    EntityType VARCHAR(50) NOT NULL,        -- 'Customer' o 'Product'
    LocalId VARCHAR(100) NOT NULL,          -- Código local
    SyncStatus VARCHAR(20) NOT NULL,        -- 'Synced', 'Pending', 'Failed'
    SiigoId VARCHAR(100),                   -- ID en Siigo
    SyncedAt DATETIME,
    LastSyncAttempt DATETIME,
    ErrorMessage VARCHAR(500),
    ErrorCode VARCHAR(50),
    CreatedAt DATETIME DEFAULT GETDATE(),
    CONSTRAINT UK_SyncControl UNIQUE(EntityType, LocalId)
);

-- Tabla de tracking de facturas
CREATE TABLE SiigoInvoiceTracking (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    LocalInvoiceId VARCHAR(50) NOT NULL UNIQUE,
    SendStatus VARCHAR(20) NOT NULL,        -- 'Sent', 'Failed'
    SiigoInvoiceNumber VARCHAR(50),
    SiigoInvoiceId VARCHAR(100),
    CustomerIdentification VARCHAR(50),
    Total DECIMAL(18,2),
    CUFE VARCHAR(500),                      -- Código único factura electrónica
    DianStatus VARCHAR(50),                 -- 'Accepted', 'Rejected', 'Pending'
    PublicUrl VARCHAR(500),
    SentDate DATETIME,
    SendAttempts INT DEFAULT 0,
    ErrorCode VARCHAR(50),
    ErrorMessage VARCHAR(500),
    LastStatusUpdate DATETIME,
    CreatedDate DATETIME DEFAULT GETDATE()
);

CREATE INDEX IX_Tracking_Status ON SiigoInvoiceTracking(SendStatus, SentDate);
```

### 4. Configurar IDs de Siigo

Edita `invoice_generator.py` y ajusta estos valores según tu configuración en Siigo:

```python
self.DOCUMENT_ID = 26861       # ID de tu "Factura de Venta"
self.SELLER_ID = 438           # ID de tu vendedor predeterminado
self.PAYMENT_ID = 3916         # ID de forma de pago "Contado"
self.TAX_ID_IVA_19 = 9145      # ID de impuesto IVA 19%
```

**¿Cómo obtener estos IDs?**
- Usa Postman/curl para consultar los endpoints de Siigo:
  - `GET /v1/document-types`
  - `GET /v1/users`
  - `GET /v1/payment-types`
  - `GET /v1/taxes`

## 🚦 Uso

### Iniciar la aplicación

```bash
python main.py
```

### Flujo de trabajo

1. **Enviar Facturas:**
   - Selecciona facturas en la tabla "Enviar Facturas"
   - Clic en "📤 Enviar a Siigo"
   - Monitorea el progreso en la barra

2. **Revisar Errores:**
   - Pestaña "Errores" muestra facturas fallidas
   - Lee detalles y sugerencias
   - Usa "🔄 Reintentar" después de corregir

3. **Consultar Historial:**
   - Pestaña "Historial" muestra facturas enviadas
   - Botón "🔄 Actualizar Estados DIAN" consulta estado actual
   - Doble clic en URL para abrir PDF

4. **Envío Forzado Individual:**
   - Sidebar → "🚀 Envío Forzado"
   - Ingresa número de documento
   - Revisa preview y confirma

### Modo Debug vs Producción

**Modo Debug** (`debug_mode = True`):
- ✅ Valida facturas
- ✅ Genera JSONs en `output_jsons/`
- ❌ NO envía a Siigo API
- Ideal para testing

**Modo Producción** (`debug_mode = False`):
- ✅ Todo lo anterior
- ✅ Envía a Siigo API
- ✅ Actualiza estado DIAN
- ✅ Envía notificaciones

## 📁 Estructura del Proyecto

```
siigo-integration/
│
├── main.py                      # 🚀 Entry point
├── config.ini                   # ⚙️ Configuración
│
├── database/
│   └── sql_connection.py        # 🗄️ Conexión SQL Server
│
├── gui/
│   ├── main_window.py           # 🎛️ Ventana principal (orquestador)
│   ├── components/              # 🧩 Componentes UI
│   │   ├── sidebar.py
│   │   ├── invoice_table.py
│   │   ├── error_viewer.py
│   │   ├── historial.py
│   │   └── config_panel.py
│   ├── dialogs/                 # 💬 Diálogos modales
│   │   ├── force_send_dialog.py
│   │   └── progress_dialog.py
│   └── utils/
│       └── styles.py            # 🎨 Tema y estilos
│
├── invoice_generator.py         # ⚙️ Core: generación y envío
├── auto_sync_helper.py          # 🔄 Auto-sincronización JIT
├── auth.py                      # 🔐 Autenticación OAuth 2.0
│
└── output_jsons/                # 📦 JSONs generados (por fecha)
    └── 2025-10-15/
        ├── success/
        ├── errors/
        └── validations/
```

## 🔧 Componentes Clave

### InvoiceGenerator

Núcleo del sistema. Maneja todo el ciclo de vida de una factura:

```python
from invoice_generator import InvoiceJSONGenerator

generator = InvoiceJSONGenerator()

# Generar y enviar una factura
result = generator.generate_invoice_json(
    invoice_number='V00140111',
    debug_mode=False,
    auto_sync=True
)

if result['success']:
    print(f"✅ Factura enviada: {result['siigo_invoice_number']}")
    print(f"📄 CUFE: {result['cufe']}")
else:
    print(f"❌ Error: {result['error']['message']}")
```

### AutoSyncHelper

Sincronización automática "just-in-time":

```python
from auto_sync_helper import AutoSyncHelper

helper = AutoSyncHelper()

# Sincronizar cliente
success, siigo_id, msg = helper.auto_sync_customer('CLIENTE123')

# Sincronizar producto
success, siigo_id, msg = helper.auto_sync_product('PROD456')
```

### SQL Connection

Capa de abstracción para SQL Server:

```python
from database.sql_connection import SQLConnection

with SQLConnection() as conn:
    invoices = conn.execute_query("""
        SELECT NumeroD, FechaE, MtoTotal 
        FROM SAFACT 
        WHERE FechaE >= ?
    """, ('2025-10-01',))
    
    for invoice in invoices:
        print(f"{invoice['NumeroD']}: ${invoice['MtoTotal']}")
```

## 🧪 Testing

### Test de conexión BD
```bash
python database/sql_connection.py
```

### Test de autenticación Siigo
```bash
python auth.py
```

### Test de generación de factura
```bash
python invoice_generator.py
# Edita el __main__ para probar factura específica
```

## 📊 Payload de Factura (Ejemplo)

```json
{
  "document": {"id": 26861},
  "date": "2025-10-15",
  "customer": {
    "person_type": "Company",
    "id_type": "31",
    "identification": "900123456",
    "name": ["EMPRESA EJEMPLO SAS"],
    "address": {
      "address": "Calle 123 #45-67",
      "city": {
        "country_code": "Co",
        "state_code": "05",
        "city_code": "05001"
      }
    },
    "phones": [{"indicative": "57", "number": "3001234567"}],
    "contacts": [{
      "first_name": "EMPRESA",
      "last_name": "EJEMPLO",
      "email": "contacto@empresa.com",
      "phone": {"indicative": "57", "number": "3001234567"}
    }]
  },
  "seller": 438,
  "items": [{
    "code": "PROD001",
    "quantity": 2,
    "price": 10000,
    "discount": 0,
    "taxes": [{"id": 9145, "value": 3800}]
  }],
  "payments": [{"id": 3916, "value": 23800}],
  "stamp": {"send": true},
  "mail": {"send": true}
}
```

## 🐛 Troubleshooting

### Error: "Driver not found"
```bash
# Verifica drivers instalados
odbcinst -q -d

# Instala ODBC Driver 17
# Ver sección de instalación
```

### Error: "401 Unauthorized"
- Verifica `username` y `access_key` en `config.ini`
- Asegúrate que las credenciales estén activas en Siigo
- Revisa que el `partner_id` sea correcto

### Error: "Customer not found"
- Habilita `auto_sync = True` en config
- O sincroniza manualmente desde Siigo
- Verifica tabla `SiigoSyncControl`

### Facturas no aparecen en tabla
- Revisa `cutoff_date` en config.ini
- Verifica query en `invoice_table.py`
- Confirma que no existan en `SiigoInvoiceTracking` con status 'Sent'

## 📚 Recursos

- [Documentación Siigo API](https://api.siigo.com/docs)
- [DIAN - Facturación Electrónica](https://www.dian.gov.co/impuestos/factura-electronica)
- [CustomTkinter Docs](https://customtkinter.tomschimansky.com/)
- [pyodbc Documentation](https://github.com/mkleehammer/pyodbc/wiki)

1. Fork el proyecto
2. Crea una rama para tu feature (`git checkout -b feature/AmazingFeature`)
3. Commit tus cambios (`git commit -m 'Add some AmazingFeature'`)
4. Push a la rama (`git push origin feature/AmazingFeature`)
5. Abre un Pull Request

### Guía de estilo
- Sigue PEP 8
- Usa type hints cuando sea posible
- Documenta funciones con docstrings (Google style)
- Prueba en modo debug antes de PR

## 📝 Changelog

### v1.0.0 (2025-10-15)
- ✨ Release inicial
- 🔄 Auto-sincronización JIT
- 📊 Interfaz gráfica completa
- 🔍 Tracking de estados DIAN
- 🧪 Modo debug

## 📄 Licencia

Este proyecto está bajo la Licencia MIT - ver el archivo [LICENSE](LICENSE) para detalles.

## ✨ Créditos

Desarrollado por Groupit

**Stack:** Python • CustomTkinter • SQL Server • Siigo API

---

