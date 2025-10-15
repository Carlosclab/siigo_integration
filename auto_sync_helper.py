#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auto-Sync Helper - Sincronización Automática Just-In-Time
Cuando se detecta que un cliente o producto no está sincronizado,
automáticamente lo busca en Siigo o lo crea si no existe
"""

import pyodbc
import requests
import json
import time
from configparser import ConfigParser
from typing import Tuple, Optional


class AutoSyncHelper:
    """Helper para sincronización automática de clientes y productos"""
    
    def __init__(self, config_file='config.ini'):
        self.config = ConfigParser()
        self.config.read(config_file, encoding='utf-8')
        self.token = None
    
    def get_connection(self) -> pyodbc.Connection:
        """Conexión a SQL Server"""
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
    
    def get_token(self) -> str:
        """Obtiene token de Siigo (caché en memoria)"""
        if self.token:
            return self.token
        
        url = "https://api.siigo.com/auth"
        payload = {
            "username": self.config.get('Siigo', 'username'),
            "access_key": self.config.get('Siigo', 'access_key')
        }
        
        response = requests.post(url, json=payload)
        
        if response.status_code == 200:
            self.token = response.json()['access_token']
            return self.token
        else:
            raise Exception(f"Error obteniendo token: {response.status_code}")
    
    def auto_sync_customer(self, customer_code: str) -> Tuple[bool, Optional[str], str]:
        """
        Auto-sincroniza un cliente:
        1. Busca si ya existe en Siigo
        2. Si existe, marca como Synced
        3. Si no existe, lo crea
        
        Returns:
            (success, siigo_id, message)
        """
        print(f"\n🔄 AUTO-SYNC Cliente: {customer_code}")
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Obtener datos del cliente
            cursor.execute("""
                SELECT 
                    C.CodClie,
                    C.ID3,
                    C.Descrip,
                    C.Email,
                    C.Telef,
                    C.Direc1
                FROM SACLIE C
                WHERE C.CodClie = ?
            """, customer_code)
            
            row = cursor.fetchone()
            if not row:
                return False, None, f"Cliente {customer_code} no encontrado en BD local"
            
            customer = {
                'code': row[0],
                'nit': str(row[1]).split('-')[0] if row[1] else None,
                'name': row[2],
                'email': row[3],
                'phone': row[4],
                'address': row[5]
            }
            
            # 1. Buscar si existe en Siigo
            print(f"   1️⃣ Buscando en Siigo por NIT: {customer['nit']}")
            exists, siigo_id = self._search_customer_in_siigo(customer['nit'])
            
            if exists:
                # Marcar como Synced
                print(f"   ✅ Cliente YA existe en Siigo (ID: {siigo_id})")
                self._mark_customer_synced(customer_code, siigo_id)
                return True, siigo_id, "Cliente encontrado y marcado como Synced"
            
            # 2. No existe, crear en Siigo
            print(f"   2️⃣ Cliente NO existe, creando en Siigo...")
            success, siigo_id, error = self._create_customer_in_siigo(customer)
            
            if success:
                self._mark_customer_synced(customer_code, siigo_id)
                print(f"   ✅ Cliente creado en Siigo (ID: {siigo_id})")
                return True, siigo_id, "Cliente creado exitosamente"
            else:
                print(f"   ❌ Error creando cliente: {error}")
                return False, None, f"Error: {error}"
        
        finally:
            cursor.close()
            conn.close()
    
    def auto_sync_product(self, product_code: str) -> Tuple[bool, Optional[str], str]:
        """
        Auto-sincroniza un producto:
        1. Busca si ya existe en Siigo
        2. Si existe, marca como Synced
        3. Si no existe, lo crea
        
        Returns:
            (success, siigo_id, message)
        """
        print(f"\n🔄 AUTO-SYNC Producto: {product_code}")
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Obtener datos del producto
            cursor.execute("""
                SELECT 
                    P.CodProd,
                    P.Descrip
                FROM SAPROD P
                WHERE P.CodProd = ?
            """, product_code)
            
            row = cursor.fetchone()
            if not row:
                return False, None, f"Producto {product_code} no encontrado en BD local"
            
            product = {
                'code': str(row[0]),
                'name': row[1]
            }
            
            # 1. Buscar si existe en Siigo
            print(f"   1️⃣ Buscando en Siigo por código: {product['code']}")
            exists, siigo_id = self._search_product_in_siigo(product['code'])
            
            if exists:
                # Marcar como Synced
                print(f"   ✅ Producto YA existe en Siigo (ID: {siigo_id})")
                self._mark_product_synced(product_code, siigo_id)
                return True, siigo_id, "Producto encontrado y marcado como Synced"
            
            # 2. No existe, crear en Siigo
            print(f"   2️⃣ Producto NO existe, creando en Siigo...")
            success, siigo_id, error = self._create_product_in_siigo(product)
            
            if success:
                self._mark_product_synced(product_code, siigo_id)
                print(f"   ✅ Producto creado en Siigo (ID: {siigo_id})")
                return True, siigo_id, "Producto creado exitosamente"
            else:
                print(f"   ❌ Error creando producto: {error}")
                return False, None, f"Error: {error}"
        
        finally:
            cursor.close()
            conn.close()
    
    # ========================================
    # MÉTODOS PRIVADOS - BÚSQUEDA
    # ========================================
    
    def _search_customer_in_siigo(self, nit: str) -> Tuple[bool, Optional[str]]:
        """Busca cliente en Siigo por NIT"""
        token = self.get_token()
        partner_id = self.config.get('Siigo', 'partner_id')
        
        url = "https://api.siigo.com/v1/customers"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Partner-Id": partner_id
        }
        params = {"identification": nit}
        
        try:
            response = requests.get(url, headers=headers, params=params)
            
            if response.status_code == 200:
                results = response.json().get('results', [])
                for customer in results:
                    if str(customer.get('identification')) == str(nit):
                        return True, customer.get('id')
            
            return False, None
        except:
            return False, None
    
    def _search_product_in_siigo(self, code: str) -> Tuple[bool, Optional[str]]:
        """Busca producto en Siigo por código"""
        token = self.get_token()
        partner_id = self.config.get('Siigo', 'partner_id')
        
        url = "https://api.siigo.com/v1/products"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Partner-Id": partner_id
        }
        params = {"code": str(code)}
        
        try:
            response = requests.get(url, headers=headers, params=params)
            
            if response.status_code == 200:
                results = response.json().get('results', [])
                for product in results:
                    if str(product.get('code')) == str(code):
                        return True, product.get('id')
            
            return False, None
        except:
            return False, None
    
    # ========================================
    # MÉTODOS PRIVADOS - CREACIÓN
    # ========================================
    
    def _create_customer_in_siigo(self, customer: dict) -> Tuple[bool, Optional[str], str]:
        """Crea cliente en Siigo"""
        token = self.get_token()
        partner_id = self.config.get('Siigo', 'partner_id')
        
        payload = {
            "type": "Customer",
            "person_type": "Company",
            "id_type": "31",
            "identification": customer['nit'],
            "name": [customer['name']],
            "address": {
                "address": customer['address'] if customer['address'] else "SIN DIRECCIÓN",
                "city": {
                    "country_code": "Co",
                    "state_code": "05",
                    "city_code": "05001"  # Medellín por defecto
                }
            },
            "phones": [{
                "number": str(customer['phone']) if customer['phone'] else "0000000"
            }],
            "contacts": [{
                "first_name": customer['name'].split()[0] if customer['name'] else "Contacto",
                "last_name": customer['name'].split()[1] if len(customer['name'].split()) > 1 else "Principal",
                "email": customer['email'] if customer['email'] else "sincorreo@example.com"
            }]
        }
        
        url = "https://api.siigo.com/v1/customers"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Partner-Id": partner_id
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers)
            
            if response.status_code in [200, 201]:
                siigo_id = response.json().get('id')
                return True, siigo_id, "OK"
            else:
                error_msg = response.text[:200]
                return False, None, error_msg
        except Exception as e:
            return False, None, str(e)
    
    def _create_product_in_siigo(self, product: dict) -> Tuple[bool, Optional[str], str]:
        """Crea producto en Siigo"""
        token = self.get_token()
        partner_id = self.config.get('Siigo', 'partner_id')
        
        payload = {
            "code": product['code'],
            "name": product['name'][:100] if product['name'] else product['code'],
            "account_group": 871,  # AJUSTAR según tu configuración
            "type": "Product",
            "tax": [{"id": 13156}]  # IVA 19%
        }
        
        url = "https://api.siigo.com/v1/products"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Partner-Id": partner_id
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers)
            
            if response.status_code in [200, 201]:
                siigo_id = response.json().get('id')
                return True, siigo_id, "OK"
            else:
                error_msg = response.text[:200]
                return False, None, error_msg
        except Exception as e:
            return False, None, str(e)
    
    # ========================================
    # MÉTODOS PRIVADOS - ACTUALIZACIÓN BD
    # ========================================
    
    def _mark_customer_synced(self, customer_code: str, siigo_id: str):
        """Marca cliente como Synced en SiigoSyncControl"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Verificar si existe registro
            cursor.execute("""
                SELECT COUNT(*) FROM SiigoSyncControl
                WHERE EntityType = 'Customer' AND LocalId = ?
            """, customer_code)
            
            if cursor.fetchone()[0] > 0:
                # UPDATE
                cursor.execute("""
                    UPDATE SiigoSyncControl
                    SET SyncStatus = 'Synced',
                        SiigoId = ?,
                        SyncedAt = GETUTCDATE(),
                        LastSyncAttempt = GETUTCDATE(),
                        ErrorMessage = NULL,
                        ErrorCode = NULL
                    WHERE EntityType = 'Customer' AND LocalId = ?
                """, siigo_id, customer_code)
            else:
                # INSERT
                cursor.execute("""
                    INSERT INTO SiigoSyncControl 
                        (EntityType, LocalId, SyncStatus, SiigoId, SyncedAt, CreatedAt)
                    VALUES ('Customer', ?, 'Synced', ?, GETUTCDATE(), GETUTCDATE())
                """, customer_code, siigo_id)
            
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def _mark_product_synced(self, product_code: str, siigo_id: str):
        """Marca producto como Synced en SiigoSyncControl"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Verificar si existe registro
            cursor.execute("""
                SELECT COUNT(*) FROM SiigoSyncControl
                WHERE EntityType = 'Product' AND LocalId = ?
            """, product_code)
            
            if cursor.fetchone()[0] > 0:
                # UPDATE
                cursor.execute("""
                    UPDATE SiigoSyncControl
                    SET SyncStatus = 'Synced',
                        SiigoId = ?,
                        SyncedAt = GETUTCDATE(),
                        LastSyncAttempt = GETUTCDATE(),
                        ErrorMessage = NULL,
                        ErrorCode = NULL
                    WHERE EntityType = 'Product' AND LocalId = ?
                """, siigo_id, product_code)
            else:
                # INSERT
                cursor.execute("""
                    INSERT INTO SiigoSyncControl 
                        (EntityType, LocalId, SyncStatus, SiigoId, SyncedAt, CreatedAt)
                    VALUES ('Product', ?, 'Synced', ?, GETUTCDATE(), GETUTCDATE())
                """, product_code, siigo_id)
            
            conn.commit()
        finally:
            cursor.close()
            conn.close()


# Ejemplo de uso
if __name__ == '__main__':
    helper = AutoSyncHelper()
    
    # Ejemplo: Auto-sync de cliente
    success, siigo_id, msg = helper.auto_sync_customer('CLIENTE123')
    print(f"\nResultado: {msg}")
    
    # Ejemplo: Auto-sync de producto
    success, siigo_id, msg = helper.auto_sync_product('PROD456')
    print(f"\nResultado: {msg}")