#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generador de JSONs de facturas para Siigo API
Con correcciones de redondeo y tracking completo
"""

import pyodbc
import json
import os
from datetime import datetime
from pathlib import Path
from configparser import ConfigParser
from typing import Dict, List, Optional
from database.sql_connection import SQLConnection
import requests
from decimal import Decimal, ROUND_HALF_UP


class InvoiceJSONGenerator:
    """Generador de JSONs de facturas para Siigo API"""
    
    def __init__(self, config_file='config.ini'):
        self.config = ConfigParser()
        self.config.read(config_file, encoding='utf-8')
        self.output_dir = Path('output_jsons')
        self._ensure_output_directory()
        
        # IDs hardcodeados - AJUSTA SEGÚN TU SIIGO
        self.DOCUMENT_ID = 26861       # ID de Factura de Venta
        self.SELLER_ID = 438         # ID de tu vendedor
        self.PAYMENT_ID = 3916       # ID de Contado
        self.TAX_ID_IVA_19 = 9145   # ID de IVA 19%
        
        # Auto-sync habilitado por defecto (se puede cambiar desde GUI)
        self.auto_sync_enabled = True

        from auto_sync_helper import AutoSyncHelper
        self.helper = AutoSyncHelper(config_file)
        self.partner_id = self.config.get('Siigo', 'partner_id')
    
    def _ensure_output_directory(self):
        """Crea estructura de carpetas para JSONs"""
        self.output_dir.mkdir(exist_ok=True)
        
        # Subcarpetas por fecha
        today = datetime.now().strftime('%Y-%m-%d')
        self.today_dir = self.output_dir / today
        self.today_dir.mkdir(exist_ok=True)
        
        # Subcarpetas por estado
        (self.today_dir / 'success').mkdir(exist_ok=True)
        (self.today_dir / 'errors').mkdir(exist_ok=True)
        (self.today_dir / 'validations').mkdir(exist_ok=True)
    
    def get_connection(self) -> pyodbc.Connection:
        """Establece conexión con SQL Server"""
        server = self.config.get('Database', 'server')
        database = self.config.get('Database', 'database')
        use_windows_auth = self.config.getboolean('Database', 'use_windows_auth', fallback=False)
        
        if use_windows_auth:
            conn_str = (
                f'DRIVER={{SQL Server}};'
                f'SERVER={server};'
                f'DATABASE={database};'
                f'Trusted_Connection=yes;'
            )
        else:
            username = self.config.get('Database', 'username')
            password = self.config.get('Database', 'password')
            conn_str = (
                f'DRIVER={{SQL Server}};'
                f'SERVER={server};'
                f'DATABASE={database};'
                f'UID={username};'
                f'PWD={password}'
            )
        
        return pyodbc.connect(conn_str)
    
    def validate_invoice_ready(self, invoice_number: str, auto_sync: bool = True) -> Dict:
        """
        Valida que la factura esté lista para enviar
        Verifica que cliente y productos estén sincronizados
        
        Args:
            invoice_number: Número de factura
            auto_sync: Si es True, intenta auto-sincronizar clientes/productos faltantes
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        validation = {
            'invoice_number': invoice_number,
            'is_valid': True,
            'errors': [],
            'warnings': [],
            'auto_synced': []
        }
        
        try:
            # 1. Verificar que la factura existe
            cursor.execute("""
                SELECT COUNT(*) FROM SAFACT 
                WHERE NumeroD = ?
            """, invoice_number)
            
            if cursor.fetchone()[0] == 0:
                validation['is_valid'] = False
                validation['errors'].append(f"Factura {invoice_number} no encontrada")
                return validation
            
            # 2. Verificar cliente sincronizado
            cursor.execute("""
                SELECT F.CodClie, SC.SyncStatus, SC.SiigoId, C.Descrip
                FROM SAFACT F
                INNER JOIN SACLIE C ON F.CodClie = C.CodClie
                LEFT JOIN SiigoSyncControl SC ON SC.LocalId = F.CodClie 
                    AND SC.EntityType = 'Customer'
                WHERE F.NumeroD = ?
            """, invoice_number)
            
            customer_row = cursor.fetchone()
            customer_code = customer_row[0] if customer_row else None
            customer_synced = customer_row and customer_row[1] == 'Synced' and customer_row[2]
            
            if not customer_synced and auto_sync and customer_code:
                # AUTO-SYNC: Intentar sincronizar cliente automáticamente
                from auto_sync_helper import AutoSyncHelper
                helper = AutoSyncHelper()
                success, siigo_id, msg = helper.auto_sync_customer(customer_code)
                
                if success:
                    validation['auto_synced'].append(f"Cliente {customer_code}: {msg}")
                    customer_synced = True
                else:
                    validation['errors'].append(f"Cliente no pudo sincronizarse: {msg}")
            
            if not customer_synced:
                customer_name = customer_row[3] if customer_row else "Desconocido"
                validation['is_valid'] = False
                if not auto_sync:
                    validation['errors'].append(f"Cliente '{customer_name}' no sincronizado")
            
            # 3. Verificar productos sincronizados
            cursor.execute("""
                SELECT I.CodItem, SC.SyncStatus, SC.SiigoId
                FROM SAITEMFAC I
                LEFT JOIN SiigoSyncControl SC ON SC.LocalId = I.CodItem 
                    AND SC.EntityType = 'Product'
                WHERE I.NumeroD = ?
            """, invoice_number)
            
            unsync_products = []
            for row in cursor.fetchall():
                product_code = row[0]
                product_synced = row[1] == 'Synced' and row[2]
                
                if not product_synced and auto_sync:
                    # AUTO-SYNC: Intentar sincronizar producto automáticamente
                    from auto_sync_helper import AutoSyncHelper
                    helper = AutoSyncHelper()
                    success, siigo_id, msg = helper.auto_sync_product(product_code)
                    
                    if success:
                        validation['auto_synced'].append(f"Producto {product_code}: {msg}")
                    else:
                        unsync_products.append(product_code)
                elif not product_synced:
                    unsync_products.append(product_code)
            
            if unsync_products:
                validation['is_valid'] = False
                validation['errors'].append(
                    f"Productos no sincronizados: {', '.join(map(str, unsync_products))}"
                )
            
            # 4. Verificar si ya fue enviada
            cursor.execute("""
                SELECT SendStatus, SiigoInvoiceNumber, SentDate
                FROM SiigoInvoiceTracking
                WHERE LocalInvoiceId = ?
            """, invoice_number)
            
            tracking = cursor.fetchone()
            if tracking and tracking[0] == 'Sent':
                validation['warnings'].append(
                    f"Factura ya enviada: {tracking[1]} el {tracking[2]}"
                )
        
        finally:
            cursor.close()
            conn.close()
        
        return validation
    
    def get_invoice_data(self, invoice_number: str) -> Optional[Dict]:
        """
        Lee los datos de la factura directamente de las tablas
        Incluye TODOS los datos del cliente necesarios para la API
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # QUERY 1: HEADER de la factura + DATOS COMPLETOS DEL CLIENTE
            cursor.execute("""
                SELECT 
                    getdate() as FechaE,
                    F.CodClie,
                    CASE 
                        WHEN CHARINDEX('-', C.ID3) > 0 THEN 
                            SUBSTRING(C.ID3, 1, CHARINDEX('-', C.ID3) - 1)
                        ELSE 
                            C.ID3
                    END AS CustomerIdentification,
                    C.Descrip AS CustomerName,
                    CASE 
                        WHEN C.TipoID3 = 0 THEN 31
                        WHEN C.TipoID3 = 1 THEN 13
                        ELSE 31
                    END AS CustomerIdType,
                    CASE 
                        WHEN C.TipoID3 = 0 THEN 'Company'
                        WHEN C.TipoID3 = 1 THEN 'Person'
                        ELSE 'Company'
                    END AS CustomerPersonType,
                    C.Direc1 AS CustomerAddress,
                    C.Ciudad AS CustomerCity,
                    'Co' AS CustomerCountry,
                    C.Telef AS CustomerPhone,
                    C.Email AS CustomerEmail,
                    SC_Cliente.SiigoId AS CustomerSiigoId
                FROM SAFACT F
                INNER JOIN SACLIE C ON F.CodClie = C.CodClie
                LEFT JOIN SiigoSyncControl SC_Cliente ON SC_Cliente.LocalId = F.CodClie 
                    AND SC_Cliente.EntityType = 'Customer'
                WHERE F.NumeroD = ?
            """, invoice_number)
            
            header_row = cursor.fetchone()
            if not header_row:
                print(f"Factura {invoice_number} no encontrada")
                return None
            
            header = {
                'date': header_row[0].strftime('%Y-%m-%d') if header_row[0] else None,
                'customer_code': header_row[1],
                'customer_identification': str(header_row[2]) if header_row[2] else None,
                'customer_name': header_row[3],
                'customer_id_type': str(header_row[4]) if header_row[4] else '31',
                'customer_person_type': header_row[5] or 'Company',
                'customer_address': header_row[6],
                'customer_city': header_row[7],
                'customer_country': header_row[8] or 'Co',
                'customer_phone': header_row[9],
                'customer_email': header_row[10],
                'customer_siigo_id': header_row[11]
            }
            
            # QUERY 2: ITEMS de la factura
            cursor.execute("""
                SELECT 
                    I.CodItem,
                    I.Cantidad,
                    I.Precio,
                    SC_Producto.SiigoId AS ProductSiigoId
                FROM SAITEMFAC I
                LEFT JOIN SiigoSyncControl SC_Producto ON SC_Producto.LocalId = I.CodItem 
                    AND SC_Producto.EntityType = 'Product'
                WHERE I.NumeroD = ?
                ORDER BY I.CodItem
            """, invoice_number)
            
            items = []
            total_siigo = Decimal('0')
            
            for item_row in cursor.fetchall():
                quantity = Decimal(str(item_row[1])) if item_row[1] else Decimal('0')
                price = Decimal(str(item_row[2])) if item_row[2] else Decimal('0')
                
                # Subtotal
                subtotal = quantity * price
                
                # IVA redondeado
                iva_exact = subtotal * Decimal('0.19')
                iva_value = iva_exact.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                
                # Total del ítem = subtotal + iva (como hace Siigo)
                item_total = subtotal + iva_value
                
                # Acumular el total ítem por ítem (como hace Siigo)
                total_siigo += item_total
                
                items.append({
                    'code': str(item_row[0]),
                    'quantity': float(quantity),
                    'price': float(price),
                    'product_siigo_id': item_row[3],
                    'iva_value': float(iva_value)
                })
            
            if not items:
                print(f"Factura {invoice_number} no tiene items")
                return None
            
            total_final = total_siigo.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            
            return {
                'invoice_number': invoice_number,
                'header': header,
                'items': items,
                'total': round(float(total_final), 2)
            }
        
        except Exception as e:
            print(f"Error leyendo factura {invoice_number}: {e}")
            import traceback
            traceback.print_exc()
            return None
        
        finally:
            cursor.close()
            conn.close()

    def build_siigo_payload(self, invoice_data: Dict, debug_mode: bool = True) -> Dict:
        """
        Construye el payload JSON completo para Siigo API
        Incluye TODOS los campos requeridos según la documentación oficial
        """
        header = invoice_data['header']
        items = invoice_data['items']
        total = invoice_data['total']
        
        # Identificación ya viene limpia desde el SQL
        identification = header['customer_identification']
        
        # Parsear nombre del cliente
        customer_name = header['customer_name'] or "Cliente"
        name_parts = customer_name.strip().split(' ', 1)
        if len(name_parts) == 1:
            name_array = [name_parts[0]]
        else:
            name_array = name_parts
        
        # Teléfono
        phone_raw = str(header.get('customer_phone', '')).strip()
        phone_clean = ''.join(c for c in phone_raw if c.isdigit())
        phone_number = phone_clean[:10] if phone_clean else "3000000000"
        if len(phone_number) < 7:
            phone_number = "3000000000"
        
        # Email
        email = str(header.get('customer_email', '')).strip()
        if not email or '@' not in email:
            email = f"facturacion{identification}@cliente.com"
        
        # Dirección
        address_str = str(header.get('customer_address', '')).strip()
        if not address_str:
            address_str = "Dirección no especificada"
        
        # Ciudad (valores por defecto Medellín)
        city_data = {
            "country_code": "Co",
            "country_name": "Colombia",
            "state_code": "05",
            "state_name": "Antioquia",
            "city_code": "05001",
            "city_name": "Medellín"
        }
        
        payload = {
            "document": {
                "id": self.DOCUMENT_ID
            },
            "date": header['date'],
            "customer": {
                "person_type": header.get('customer_person_type', 'Company'),
                "id_type": header.get('customer_id_type', '31'),
                "identification": identification,
                "branch_office": 0,
                "name": name_array,
                "address": {
                    "address": address_str,
                    "city": city_data
                },
                "phones": [
                    {
                        "indicative": "57",
                        "number": phone_number
                    }
                ],
                "contacts": [
                    {
                        "first_name": name_array[0],
                        "last_name": name_array[1] if len(name_array) > 1 else name_array[0],
                        "email": email,
                        "phone": {
                            "indicative": "57",
                            "number": phone_number
                        }
                    }
                ]
            },
            "seller": self.SELLER_ID,
            "items": [
                {
                    "code": item['code'],
                    "quantity": item['quantity'],
                    "price": item['price'],
                    "discount": 0,
                    "taxes": [
                        {
                            "id": self.TAX_ID_IVA_19,
                            "value": item['iva_value']
                        }
                    ]
                }
                for item in items
            ],
            "payments": [
                {
                    "id": self.PAYMENT_ID,
                    "value": total
                }
            ],
            "stamp": {
                "send": not debug_mode
            },
            "mail": {
                "send": not debug_mode
            }
        }
        
        return payload
    
    def send_to_siigo_api(self, payload: Dict, invoice_number: str) -> Dict:
        """
        Envía el payload al API de Siigo
        
        Returns:
            Dict con 'success', 'response' (si éxito) o 'error' (si falla)
        """
        import requests
        from auto_sync_helper import AutoSyncHelper
        
        try:
            # Obtener token
            helper = AutoSyncHelper()
            token = helper.get_token()
            
            # Headers según documentación Siigo
            headers = {
                'Content-Type': 'application/json',
                'Authorization': token,
                'Partner-Id': self.config.get('Siigo', 'partner_id')
            }
            
            # Endpoint de facturas
            url = 'https://api.siigo.com/v1/invoices'
            
            print(f"\n📤 Enviando factura {invoice_number} al API de Siigo...")
            print(f"   URL: {url}")
            
            # Hacer POST
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=30
            )
            
            print(f"   Status: {response.status_code}")
            
            # Procesar respuesta
            if response.status_code == 201:
                # Éxito
                data = response.json()
                print(f"   ✅ Factura creada: {data.get('name', 'N/A')}")
                
                cufe = data.get('stamp', {}).get('cufe', '')
                if cufe:
                    print(f"   CUFE: {cufe[:50]}...")
                
                return {
                    'success': True,
                    'response': data,
                    'siigo_invoice_number': data.get('name'),
                    'siigo_invoice_id': data.get('id'),
                    'cufe': cufe,
                    'dian_status': data.get('stamp', {}).get('status'),
                    'public_url': data.get('public_url')
                }
            else:
                # Error
                error_data = response.json() if response.text else {}
                error_msg = error_data.get('message', response.text)
                
                print(f"   ❌ Error {response.status_code}: {error_msg}")
                
                return {
                    'success': False,
                    'error': {
                        'code': str(response.status_code),
                        'message': error_msg,
                        'details': error_data
                    }
                }
        
        except requests.exceptions.Timeout:
            return {
                'success': False,
                'error': {
                    'code': 'TIMEOUT',
                    'message': 'Timeout conectando al API de Siigo'
                }
            }
        except requests.exceptions.ConnectionError:
            return {
                'success': False,
                'error': {
                    'code': 'CONNECTION_ERROR',
                    'message': 'Error de conexión al API de Siigo'
                }
            }
        except Exception as e:
            import traceback
            return {
                'success': False,
                'error': {
                    'code': 'EXCEPTION',
                    'message': str(e),
                    'traceback': traceback.format_exc()
                }
            }
    
    def check_invoice_status(self, siigo_invoice_id: str) -> Dict:
        """
        Consulta el estado de una factura en Siigo API
        
        Args:
            siigo_invoice_id: ID de la factura en Siigo
            
        Returns:
            Dict con 'success' y datos del estado
        """
        import requests
        from auto_sync_helper import AutoSyncHelper
        
        try:
            helper = AutoSyncHelper()
            token = helper.get_token()
            
            headers = {
                'Content-Type': 'application/json',
                'Authorization': token,
                'Partner-Id': self.config.get('Siigo', 'partner_id')
            }
            
            url = f'https://api.siigo.com/v1/invoices/{siigo_invoice_id}'
            
            response = requests.get(url, headers=headers, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    'success': True,
                    'dian_status': data.get('stamp', {}).get('status'),
                    'cufe': data.get('stamp', {}).get('cufe'),
                    'public_url': data.get('public_url')
                }
            else:
                return {
                    'success': False,
                    'error': f"Error {response.status_code}"
                }
        
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def update_tracking(
        self, 
        invoice_number: str, 
        status: str,
        customer_identification: str = None,
        total: float = None,
        api_result: Dict = None, 
        error_info: Dict = None
    ) -> None:
        """
        Actualiza o crea registro en SiigoInvoiceTracking
        
        Args:
            invoice_number: Número de factura local
            status: 'Sent' o 'Failed'
            customer_identification: NIT del cliente
            total: Total de la factura
            api_result: Respuesta del API si fue exitoso
            error_info: Info del error si falló
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Verificar si existe
            cursor.execute("""
                SELECT COUNT(*) FROM SiigoInvoiceTracking
                WHERE LocalInvoiceId = ?
            """, invoice_number)
            
            exists = cursor.fetchone()[0] > 0
            
            if status == 'Sent' and api_result:
                # ✅ ÉXITO - Insertar o actualizar
                if exists:
                    cursor.execute("""
                        UPDATE SiigoInvoiceTracking
                        SET SendStatus = 'Sent',
                            SiigoInvoiceNumber = ?,
                            SiigoInvoiceId = ?,
                            CustomerIdentification = ?,
                            Total = ?,
                            CUFE = ?,
                            DianStatus = ?,
                            PublicUrl = ?,
                            SentDate = GETDATE(),
                            SendAttempts = SendAttempts + 1,
                            LastStatusUpdate = GETDATE(),
                            ErrorCode = NULL,
                            ErrorMessage = NULL
                        WHERE LocalInvoiceId = ?
                    """, (
                        api_result.get('siigo_invoice_number'),
                        api_result.get('siigo_invoice_id'),
                        customer_identification,
                        total,
                        api_result.get('cufe'),
                        api_result.get('dian_status'),
                        api_result.get('public_url'),
                        invoice_number
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO SiigoInvoiceTracking (
                            LocalInvoiceId, 
                            SendStatus, 
                            SiigoInvoiceNumber,
                            SiigoInvoiceId, 
                            CustomerIdentification,
                            Total,
                            CUFE, 
                            DianStatus, 
                            PublicUrl,
                            SentDate, 
                            SendAttempts, 
                            LastStatusUpdate, 
                            CreatedDate
                        ) VALUES (
                            ?, 'Sent', ?, ?, ?, ?, ?, ?, ?, 
                            GETDATE(), 1, GETDATE(), GETDATE()
                        )
                    """, (
                        invoice_number,
                        api_result.get('siigo_invoice_number'),
                        api_result.get('siigo_invoice_id'),
                        customer_identification,
                        total,
                        api_result.get('cufe'),
                        api_result.get('dian_status'),
                        api_result.get('public_url')
                    ))
            
            elif status == 'Failed' and error_info:
                # ❌ ERROR - Insertar o actualizar
                if exists:
                    cursor.execute("""
                        UPDATE SiigoInvoiceTracking
                        SET SendStatus = 'Failed',
                            CustomerIdentification = ?,
                            Total = ?,
                            ErrorCode = ?,
                            ErrorMessage = ?,
                            SendAttempts = SendAttempts + 1,
                            LastStatusUpdate = GETDATE()
                        WHERE LocalInvoiceId = ?
                    """, (
                        customer_identification,
                        total,
                        error_info.get('code', 'UNKNOWN')[:50],
                        error_info.get('message', 'Error desconocido')[:500],
                        invoice_number
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO SiigoInvoiceTracking (
                            LocalInvoiceId, 
                            SendStatus, 
                            CustomerIdentification,
                            Total,
                            ErrorCode, 
                            ErrorMessage,
                            SendAttempts, 
                            LastStatusUpdate, 
                            CreatedDate
                        ) VALUES (
                            ?, 'Failed', ?, ?, ?, ?, 1, GETDATE(), GETDATE()
                        )
                    """, (
                        invoice_number,
                        customer_identification,
                        total,
                        error_info.get('code', 'UNKNOWN')[:50],
                        error_info.get('message', 'Error desconocido')[:500]
                    ))
            
            conn.commit()
            
            if customer_identification and total:
                print(f"   ✅ Tracking actualizado: {status} (Cliente: {customer_identification}, Total: ${total:,.2f})")
            else:
                print(f"   ✅ Tracking actualizado: {status}")
        
        except Exception as e:
            print(f"   ⚠️ Error actualizando tracking: {e}")
            import traceback
            traceback.print_exc()
            conn.rollback()
        
        finally:
            cursor.close()
            conn.close()
    
    def save_json(self, invoice_number: str, payload: Dict, 
                  validation: Dict, invoice_data: Dict = None) -> str:
        """
        Guarda el JSON en el directorio correspondiente
        """
        # Determinar subcarpeta según validación
        if validation['is_valid']:
            folder = self.today_dir / 'success'
        else:
            folder = self.today_dir / 'errors'
        
        # Nombre de archivo con timestamp
        timestamp = datetime.now().strftime('%H%M%S')
        filename = f"{invoice_number}_{timestamp}.json"
        filepath = folder / filename
        
        # Construir objeto completo para guardar
        output = {
            'invoice_number': invoice_number,
            'generated_at': datetime.now().isoformat(),
            'validation': validation,
            'payload': payload
        }
        
        if invoice_data:
            output['metadata'] = {
                'customer_name': invoice_data['header']['customer_name'],
                'customer_code': invoice_data['header']['customer_code'],
                'items_count': len(invoice_data['items']),
                'total': invoice_data['total']
            }
        
        # Guardar archivo
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        # También guardar archivo de validación
        validation_file = self.today_dir / 'validations' / f"{invoice_number}_validation.json"
        with open(validation_file, 'w', encoding='utf-8') as f:
            json.dump(validation, f, indent=2, ensure_ascii=False)
        
        return str(filepath)
    
    def generate_invoice_json(self, invoice_number: str, 
                              debug_mode: bool = True,
                              auto_sync: bool = None) -> Dict:
        """
        Proceso completo: valida, genera y guarda el JSON
        En modo PRODUCCIÓN también envía al API de Siigo
        
        Args:
            invoice_number: Número de factura
            debug_mode: Si es True, no envía a API (solo genera JSON)
            auto_sync: Si es True, auto-sincroniza clientes/productos faltantes
                      Si es None, usa self.auto_sync_enabled
        """
        # Usar auto_sync_enabled si no se especifica
        if auto_sync is None:
            auto_sync = self.auto_sync_enabled
        
        print(f"\n{'='*80}")
        print(f"GENERANDO JSON PARA FACTURA: {invoice_number}")
        print(f"{'='*80}")
        
        # 1. Validar (con auto-sync si está habilitado)
        print("\n1️⃣ Validando factura...")
        if auto_sync:
            print("   🔄 Auto-sync activado: sincronizará automáticamente si es necesario")
        
        validation = self.validate_invoice_ready(invoice_number, auto_sync=auto_sync)
        
        # Mostrar auto-sync realizados
        if validation.get('auto_synced'):
            print("\n🔄 AUTO-SINCRONIZACIÓN REALIZADA:")
            for sync_msg in validation['auto_synced']:
                print(f"   ✅ {sync_msg}")
        
        if not validation['is_valid']:
            print("\n❌ VALIDACIÓN FALLIDA:")
            for error in validation['errors']:
                print(f"   - {error}")
            
            # Guardar validación de error
            error_file = self.today_dir / 'errors' / f"{invoice_number}_error.json"
            with open(error_file, 'w', encoding='utf-8') as f:
                json.dump(validation, f, indent=2, ensure_ascii=False)
            
            return {
                'success': False,
                'invoice_number': invoice_number,
                'validation': validation,
                'file_path': str(error_file)
            }
        
        if validation['warnings']:
            print("\n⚠️  ADVERTENCIAS:")
            for warning in validation['warnings']:
                print(f"   - {warning}")
        
        print("✅ Validación exitosa")
        
        # 2. Obtener datos
        print("\n2️⃣ Leyendo datos de SQL Server...")
        invoice_data = self.get_invoice_data(invoice_number)
        
        if not invoice_data:
            validation['is_valid'] = False
            validation['errors'].append("No se pudieron leer datos de la factura")
            return {
                'success': False,
                'invoice_number': invoice_number,
                'validation': validation
            }
        
        print(f"✅ Datos leídos: {len(invoice_data['items'])} items, Total: ${invoice_data['total']:,.2f}")
        
        # ✅ EXTRAER DATOS PARA TRACKING
        customer_identification = invoice_data['header']['customer_identification']
        total = invoice_data['total']
        
        # 3. Construir payload
        print("\n3️⃣ Construyendo payload JSON...")
        payload = self.build_siigo_payload(invoice_data, debug_mode)
        print(f"✅ Payload construido (debug_mode={debug_mode})")
        
        # 4. Guardar JSON
        print("\n4️⃣ Guardando JSON...")
        file_path = self.save_json(invoice_number, payload, validation, invoice_data)
        print(f"✅ JSON guardado: {file_path}")
        
        # 5. ENVIAR AL API (solo en modo producción)
        api_result = None
        if not debug_mode:
            print("\n5️⃣ Enviando al API de Siigo...")
            api_result = self.send_to_siigo_api(payload, invoice_number)
            
            if api_result['success']:
                # ✅ CORRECCIÓN: Pasar customer_identification y total
                self.update_tracking(
                    invoice_number, 
                    'Sent',
                    customer_identification=customer_identification,
                    total=total,
                    api_result=api_result
                )
                print(f"✅ Factura enviada exitosamente")
            else:
                # ✅ CORRECCIÓN: Pasar customer_identification y total también en error
                self.update_tracking(
                    invoice_number, 
                    'Failed',
                    customer_identification=customer_identification,
                    total=total,
                    error_info=api_result['error']
                )
                print(f"❌ Error enviando factura")
                
                return {
                    'success': False,
                    'invoice_number': invoice_number,
                    'validation': validation,
                    'file_path': file_path,
                    'error': api_result['error']
                }
        else:
            print("\n⏭️  Modo DEBUG: No se envía al API")
        
        print(f"\n{'='*80}")
        print(f"✅ PROCESO COMPLETADO")
        if validation.get('auto_synced'):
            print(f"🔄 Se auto-sincronizaron {len(validation['auto_synced'])} elementos")
        if not debug_mode and api_result and api_result['success']:
            print(f"📄 Factura Siigo: {api_result.get('siigo_invoice_number')}")
        print(f"{'='*80}\n")
        
        result = {
            'success': True,
            'invoice_number': invoice_number,
            'validation': validation,
            'payload': payload,
            'file_path': file_path,
            'item_count': len(invoice_data['items']),
            'total': invoice_data['total'],
            'auto_synced_count': len(validation.get('auto_synced', []))
        }
        
        # Agregar datos del API si fue enviado
        if api_result and api_result['success']:
            result.update({
                'siigo_invoice_number': api_result.get('siigo_invoice_number'),
                'siigo_invoice_id': api_result.get('siigo_invoice_id'),
                'cufe': api_result.get('cufe'),
                'public_url': api_result.get('public_url')
            })
        
        return result
    
    def generate_batch(self, invoice_numbers: List[str], 
                       debug_mode: bool = True,
                       auto_sync: bool = None) -> Dict:
        """
        Genera JSONs para múltiples facturas
        
        Args:
            invoice_numbers: Lista de números de factura
            debug_mode: Si es True, no envía a API (solo genera JSON)
            auto_sync: Si es True, auto-sincroniza clientes/productos faltantes
                      Si es None, usa self.auto_sync_enabled
        """
        # Usar auto_sync_enabled si no se especifica
        if auto_sync is None:
            auto_sync = self.auto_sync_enabled
        
        results = {
            'total': len(invoice_numbers),
            'success': 0,
            'failed': 0,
            'details': []
        }
        
        for invoice_number in invoice_numbers:
            result = self.generate_invoice_json(invoice_number, debug_mode, auto_sync)
            results['details'].append(result)
            
            if result['success']:
                results['success'] += 1
            else:
                results['failed'] += 1
        
        # Guardar resumen
        summary_file = self.today_dir / f"batch_summary_{datetime.now().strftime('%H%M%S')}.json"
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        
        return results
    
    def get_all_pending_invoices(self, cutoff_date: str = '2025-10-01') -> List[str]:
        """
        Obtiene todas las facturas pendientes de enviar
        
        Args:
            cutoff_date: Fecha mínima para filtrar facturas
            
        Returns:
            Lista de números de factura
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            query = f"""
                SELECT F.NumeroD
                FROM SAFACT F
                WHERE F.FechaE >= CONVERT(datetime, '{cutoff_date}', 120)
                AND F.NumeroD LIKE 'V%'
                AND NOT EXISTS (
                    SELECT 1 FROM SiigoInvoiceTracking 
                    WHERE LocalInvoiceId = F.NumeroD 
                        AND SendStatus = 'Sent'
                )
                ORDER BY F.FechaE ASC, F.NumeroD ASC
            """
            
            cursor.execute(query)
            invoices = [row[0] for row in cursor.fetchall()]
            
            return invoices
        
        finally:
            cursor.close()
            conn.close()
    
    def update_invoice_statuses_with_progress(self, progress_callback=None):
        """
        Actualiza estado DIAN de todas las facturas enviadas.
        
        Args:
            progress_callback: Callable(current: int, invoice_num: str) -> bool
                            Retorna False para cancelar
        
        Returns:
            dict: {'total': int, 'updated': int, 'errors': int, 'details': list}
        """
        from database.sql_connection import SQLConnection
        import requests
        
        conn = SQLConnection()
        
        # Obtener facturas enviadas
        query = """
            SELECT 
                LocalInvoiceId,
                SiigoInvoiceId
            FROM SiigoInvoiceTracking
            WHERE SendStatus = 'Sent'
            AND SiigoInvoiceId IS NOT NULL
            ORDER BY SentDate DESC
        """
        
        invoices = conn.execute_query(query)
        
        total = len(invoices)
        updated = 0
        errors = 0
        details = []
        
        print(f"\n🔄 Actualizando {total} facturas...")
        
        for idx, invoice in enumerate(invoices, 1):
            local_id = invoice['LocalInvoiceId']
            siigo_id = invoice['SiigoInvoiceId']
            
            # Callback de progreso
            if progress_callback:
                should_continue = progress_callback(idx, f"{local_id}")
                if should_continue is False:
                    print(f"\n⚠️ Cancelación solicitada en factura {idx}/{total}")
                    break
            
            try:
                # Obtener token
                from auto_sync_helper import AutoSyncHelper
                helper = AutoSyncHelper()
                token = helper.get_token()
                
                # Consultar estado en Siigo API
                url = f"https://api.siigo.com/v1/invoices/{siigo_id}"
                headers = {
                    'Authorization': token,
                    'Partner-Id': self.partner_id,
                    'Content-Type': 'application/json'
                }
                
                response = requests.get(url, headers=headers, timeout=15)
                
                if response.status_code == 200:
                    invoice_data = response.json()
                    
                    # Extraer información
                    stamp = invoice_data.get('stamp', {})
                    cufe = stamp.get('cufe', '') if stamp else ''
                    dian_status = stamp.get('status', '') if stamp else ''
                    
                    # Obtener URL pública (puede estar en varios lugares)
                    public_url = invoice_data.get('public_url', '')
                    if not public_url and stamp:
                        public_url = stamp.get('url', '')
                    
                    # Actualizar en BD
                    update_query = """
                        UPDATE SiigoInvoiceTracking
                        SET 
                            CUFE = ?,
                            DianStatus = ?,
                            PublicUrl = ?,
                            LastStatusUpdate = GETDATE()
                        WHERE SiigoInvoiceId = ?
                    """
                    
                    conn.execute_non_query(
                        update_query, 
                        (cufe, dian_status, public_url, siigo_id)
                    )
                    
                    updated += 1
                    print(f"[{idx}/{total}] ✅ {local_id}: {dian_status}")
                    
                    details.append({
                        'invoice': local_id,
                        'status': dian_status,
                        'success': True
                    })
                    
                elif response.status_code == 404:
                    print(f"[{idx}/{total}] ⚠️ {local_id}: No encontrada en Siigo")
                    errors += 1
                    details.append({
                        'invoice': local_id,
                        'error': 'Not found',
                        'success': False
                    })
                else:
                    print(f"[{idx}/{total}] ❌ {local_id}: HTTP {response.status_code}")
                    errors += 1
                    details.append({
                        'invoice': local_id,
                        'error': f"HTTP {response.status_code}",
                        'success': False
                    })
                    
            except requests.exceptions.Timeout:
                print(f"[{idx}/{total}] ⏱️ {local_id}: Timeout")
                errors += 1
                details.append({'invoice': local_id, 'error': 'Timeout', 'success': False})
            except Exception as e:
                print(f"[{idx}/{total}] ❌ {local_id}: {str(e)}")
                errors += 1
                details.append({'invoice': local_id, 'error': str(e), 'success': False})
        
        result = {
            'total': total,
            'updated': updated,
            'errors': errors,
            'details': details
        }
        
        print(f"\n✅ Actualización completada: {updated}/{total} exitosas, {errors} errores")
        
        return result

    def update_invoice_statuses(self):
        """Wrapper sin callback para compatibilidad"""
        return self.update_invoice_statuses_with_progress(progress_callback=None)


# Ejemplo de uso
if __name__ == '__main__':
    generator = InvoiceJSONGenerator()
    
    # Generar JSON para una factura
    result = generator.generate_invoice_json('V00140111', debug_mode=True)
    
    print(f"\nResultado: {'✅ ÉXITO' if result['success'] else '❌ ERROR'}")
    print(f"Archivo: {result.get('file_path', 'N/A')}")
    if result.get('total'):
        print(f"Total: ${result['total']:,.2f}")