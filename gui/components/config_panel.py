#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Componente: Panel de configuración
"""

import customtkinter as ctk
from tkinter import messagebox
from configparser import ConfigParser
from typing import Callable, List, Tuple

from database.sql_connection import SQLConnection
from auto_sync_helper import AutoSyncHelper
from gui.utils.styles import Colors


class ConfigFrame(ctk.CTkScrollableFrame):
    """
    Panel de configuración.
    
    Responsabilidades:
    - Editar config.ini
    - Validar conexiones
    - Guardar cambios
    """
    
    def __init__(
        self, 
        parent, 
        on_save_callback: Callable = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        
        self.on_save_callback = on_save_callback
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        self.entries = {}
        
        self._build_ui()
    
    def _build_ui(self):
        """Construye la interfaz"""
        # Título
        ctk.CTkLabel(
            self,
            text="⚙️ Configuración",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(pady=20)
        
        # Secciones
        self._create_section("Database", [
            ('server', 'Servidor SQL'),
            ('database', 'Base de Datos'),
            ('username', 'Usuario'),
            ('password', 'Contraseña', True),
            ('use_windows_auth', 'Autenticación Windows (True/False)')
        ])
        
        self._create_section("Siigo", [
            ('username', 'Username (email)'),
            ('access_key', 'Access Key', True),
            ('partner_id', 'Partner ID')
        ])
        
        self._create_section("App", [
            ('debug_mode', 'Modo DEBUG (True/False)'),
            ('auto_sync', 'Auto-Sincronización (True/False)'),
            ('cutoff_date', 'Fecha de Corte (YYYY-MM-DD)'),
            ('sede', 'Sede / Nombre de Empresa'),
            ('cliente_generico', 'ID Cliente Genérico')
        ])
        
        # Botones de acción
        self._create_action_buttons()
    
    def _create_section(self, section_name: str, fields: List[Tuple]):
        """Crea una sección de configuración"""
        section_frame = ctk.CTkFrame(self)
        section_frame.pack(fill="x", padx=20, pady=10)
        
        # Título de sección
        ctk.CTkLabel(
            section_frame,
            text=section_name,
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        # Campos
        for field_data in fields:
            field_key = field_data[0]
            field_label = field_data[1]
            is_password = len(field_data) > 2 and field_data[2]
            
            self._create_field(section_frame, section_name, field_key, field_label, is_password)
    
    def _create_field(self, parent, section: str, key: str, label: str, is_password: bool):
        """Crea un campo de entrada"""
        row_frame = ctk.CTkFrame(parent, fg_color="transparent")
        row_frame.pack(fill="x", padx=10, pady=5)
        
        # Label
        ctk.CTkLabel(
            row_frame,
            text=label + ":",
            width=300,
            anchor="w"
        ).pack(side="left", padx=5)
        
        # Entry
        entry = ctk.CTkEntry(
            row_frame,
            width=400,
            show="*" if is_password else ""
        )
        entry.pack(side="left", padx=5)
        
        # Cargar valor actual
        try:
            current_value = self.config.get(section, key)
            entry.insert(0, current_value)
        except:
            pass
        
        # Guardar referencia
        self.entries[f"{section}.{key}"] = entry
    
    def _create_action_buttons(self):
        """Botones de acción"""
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)
        
        # Guardar
        ctk.CTkButton(
            btn_frame,
            text="💾 Guardar Configuración",
            command=self.save_config,
            fg_color=Colors.SUCCESS,
            hover_color=Colors.SUCCESS_HOVER,
            width=200,
            height=40
        ).pack(side="left", padx=10)
        
        # Recargar
        ctk.CTkButton(
            btn_frame,
            text="🔄 Recargar",
            command=self.reload_config,
            width=150,
            height=40
        ).pack(side="left", padx=10)
        
        # Probar conexión
        ctk.CTkButton(
            btn_frame,
            text="🧪 Probar Conexión",
            command=self.test_connection,
            width=150,
            height=40
        ).pack(side="left", padx=10)
    
    def save_config(self):
        """Guarda configuración en config.ini"""
        try:
            # Actualizar config con valores de entries
            for key, entry in self.entries.items():
                section, field = key.split('.')
                value = entry.get()
                
                if not self.config.has_section(section):
                    self.config.add_section(section)
                
                self.config.set(section, field, value)
            
            # Escribir archivo
            with open('config.ini', 'w', encoding='utf-8') as f:
                self.config.write(f)
            
            messagebox.showinfo(
                "Éxito", 
                "Configuración guardada correctamente.\n\n"
                "Los cambios se aplicarán en el próximo envío."
            )
            
            # Callback
            if self.on_save_callback:
                self.on_save_callback()
                
        except Exception as e:
            messagebox.showerror("Error", f"Error guardando:\n{str(e)}")
    
    def reload_config(self):
        """Recarga configuración desde archivo"""
        self.config.read('config.ini', encoding='utf-8')
        
        # Actualizar entries
        for key, entry in self.entries.items():
            section, field = key.split('.')
            try:
                value = self.config.get(section, field)
                entry.delete(0, 'end')
                entry.insert(0, value)
            except:
                pass
        
        messagebox.showinfo("Éxito", "Configuración recargada")
    
    def test_connection(self):
        """Prueba conexiones a BD y Siigo"""
        results = []
        
        # Test SQL Server
        try:
            conn = SQLConnection()
            conn.execute_query("SELECT 1")
            results.append("✅ Conexión a SQL Server: OK")
        except Exception as e:
            results.append(f"❌ Conexión a SQL Server: {str(e)[:50]}")
        
        # Test Siigo API
        try:
            helper = AutoSyncHelper()
            helper.get_token()
            results.append("✅ Autenticación Siigo: OK")
        except Exception as e:
            results.append(f"❌ Autenticación Siigo: {str(e)[:50]}")
        
        messagebox.showinfo("Prueba de Conexión", "\n".join(results))