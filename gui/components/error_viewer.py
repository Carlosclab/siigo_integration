#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Componente: Visor de errores y reintento
"""

import customtkinter as ctk
from tkinter import ttk, messagebox
from datetime import datetime
from typing import Callable, List, Dict

from database.sql_connection import SQLConnection
from gui.utils.styles import Colors, get_treeview_style


class ErrorViewerFrame(ctk.CTkFrame):
    """
    Tab de facturas con error.
    
    Responsabilidades:
    - Listar errores desde SiigoInvoiceTracking
    - Mostrar detalles y sugerencias
    - Callbacks para reintento individual/masivo
    
    Futuro: Agregar opción de descarte también aquí
    """
    
    def __init__(
        self, 
        parent, 
        on_retry_callback: Callable[[List[str]], None] = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        self.on_retry_callback = on_retry_callback
        self.full_error_data: Dict[str, Dict] = {}
        
        self._build_ui()
        self.load_errors()
    
    def _build_ui(self):
        """Construye la interfaz"""
        self._create_header()
        self._create_table()
        self._create_details_panel()
    
    def _create_header(self):
        """Header con botones de acción"""
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        ctk.CTkLabel(
            header,
            text="⚠️ Facturas con Error",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        # Botón reintentar todas
        ctk.CTkButton(
            header,
            text="🔄 Reintentar TODAS",
            fg_color=Colors.DANGER,
            hover_color=Colors.DANGER_HOVER,
            width=150,
            command=self._retry_all
        ).pack(side="right", padx=(10, 0))
        
        # Botón reintentar seleccionadas
        ctk.CTkButton(
            header,
            text="🔄 Reintentar Seleccionadas",
            fg_color=Colors.SUCCESS,
            hover_color=Colors.SUCCESS_HOVER,
            width=180,
            command=self._retry_selected
        ).pack(side="right")
    
    def _create_table(self):
        """Tabla de errores"""
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        get_treeview_style()
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero", "fecha", "categoria", "mensaje", "intentos"),
            show="tree headings",
            selectmode="extended",
            yscrollcommand=y_scroll.set
        )
        
        # Configurar columnas
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero", width=120, anchor="center")
        self.tree.column("fecha", width=120, anchor="center")
        self.tree.column("categoria", width=150, anchor="w")
        self.tree.column("mensaje", width=400, anchor="w")
        self.tree.column("intentos", width=80, anchor="center")
        
        # Headers
        self.tree.heading("numero", text="Documento")
        self.tree.heading("fecha", text="Fecha Error")
        self.tree.heading("categoria", text="Categoría")
        self.tree.heading("mensaje", text="Mensaje")
        self.tree.heading("intentos", text="Intentos")
        
        y_scroll.configure(command=self.tree.yview)
        self.tree.pack(fill="both", expand=True)
        
        # Bind eventos
        self.tree.bind("<<TreeviewSelect>>", self._on_error_selected)
    
    def _create_details_panel(self):
        """Panel inferior con detalles del error"""
        details_frame = ctk.CTkFrame(self)
        details_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        ctk.CTkLabel(
            details_frame,
            text="Detalles y Sugerencias:",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        self.details_text = ctk.CTkTextbox(details_frame, height=200, wrap="word")
        self.details_text.pack(fill="both", expand=True, pady=(0, 10))
    
    def load_errors(self):
        """Carga errores desde BD"""
        try:
            # Limpiar tabla
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            self.full_error_data = {}
            
            # Query de errores
            conn = SQLConnection()
            query = """
                SELECT 
                    IT.LocalInvoiceId,
                    IT.CreatedDate,
                    IT.ErrorCode,
                    IT.ErrorMessage,
                    IT.SendAttempts
                FROM SiigoInvoiceTracking IT
                WHERE IT.SendStatus = 'Failed'
                  AND IT.SendAttempts < 5
                ORDER BY IT.CreatedDate DESC
            """
            
            errors = conn.execute_query(query)
            
            # Poblar tabla
            for err in errors:
                invoice_id = err.get("LocalInvoiceId", "")
                error_code = err.get("ErrorCode", "")
                severity = self._get_severity(error_code)
                
                fecha_str = self._format_datetime(err.get("CreatedDate"))
                
                # Guardar datos completos para detalles
                self.full_error_data[invoice_id] = {
                    'fecha': fecha_str,
                    'categoria': error_code,
                    'mensaje': err.get("ErrorMessage", ""),
                    'intentos': err.get("SendAttempts", 0)
                }
                
                # Insertar en tabla
                self.tree.insert(
                    "",
                    "end",
                    values=(
                        invoice_id,
                        fecha_str,
                        error_code[:30],
                        err.get("ErrorMessage", "")[:80],
                        err.get("SendAttempts", 0)
                    ),
                    tags=(f"severity_{severity}",)
                )
            
            # Aplicar colores por severidad
            self.tree.tag_configure("severity_critical", foreground=Colors.DANGER)
            self.tree.tag_configure("severity_high", foreground=Colors.WARNING)
            self.tree.tag_configure("severity_medium", foreground=Colors.INFO)
            
        except Exception as e:
            print(f"Error cargando errores: {e}")
    
    def _on_error_selected(self, event):
        """Handler de selección - muestra detalles"""
        selection = self.tree.selection()
        if not selection:
            return
        
        values = self.tree.item(selection[0])['values']
        if not values:
            return
        
        numero = values[0]
        
        # Obtener datos completos
        if numero in self.full_error_data:
            err_data = self.full_error_data[numero]
            categoria = err_data['categoria']
            mensaje = err_data['mensaje']
            fecha = err_data['fecha']
            intentos = err_data['intentos']
        else:
            # Fallback a valores de tabla
            categoria = values[2]
            mensaje = values[3]
            fecha = values[1]
            intentos = values[4]
        
        # Construir texto de detalles
        details = f"""╔════════════════════════════════════════╗
║ DETALLES DEL ERROR                        ║
╚════════════════════════════════════════╝

Factura: {numero}
Fecha: {fecha}
Categoría: {categoria}
Intentos: {intentos}

MENSAJE COMPLETO:
{mensaje}

╔════════════════════════════════════════╗
║ SUGERENCIAS DE SOLUCIÓN                   ║
╚════════════════════════════════════════╝

{self._get_suggestion(categoria)}
"""
        
        self.details_text.delete("1.0", "end")
        self.details_text.insert("1.0", details)
    
    def _retry_selected(self):
        """Reintenta facturas seleccionadas"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Advertencia", "Selecciona al menos un error")
            return
        
        invoices = [self.tree.item(item)['values'][0] for item in selection]
        
        if self.on_retry_callback:
            self.on_retry_callback(invoices)
    
    def _retry_all(self):
        """Reintenta TODAS las facturas con error"""
        all_invoices = self.get_all_error_invoices()
        
        if not all_invoices:
            messagebox.showinfo("Info", "No hay facturas con error")
            return
        
        confirm = messagebox.askyesno(
            "⚠️ CONFIRMAR REINTENTO MASIVO",
            f"¿Reintentar TODAS las {len(all_invoices)} facturas con error?\n\n"
            f"Este proceso puede tardar varios minutos."
        )
        
        if confirm and self.on_retry_callback:
            self.on_retry_callback(all_invoices)
    
    # ========================================
    # Helpers
    # ========================================
    
    @staticmethod
    def _get_severity(error_code: str) -> str:
        """Determina severidad del error"""
        if error_code in ['401', '403', 'EXCEPTION']:
            return 'critical'
        elif error_code in ['customer_settings', 'product_not_found']:
            return 'high'
        else:
            return 'medium'
    
    @staticmethod
    def _format_datetime(dt_value) -> str:
        """Formatea datetime para mostrar"""
        if not dt_value:
            return ""
        
        if isinstance(dt_value, datetime):
            return dt_value.strftime('%Y-%m-%d %H:%M')
        
        return str(dt_value)[:16]
    
    def _get_suggestion(self, categoria: str) -> str:
        """Retorna sugerencia según categoría de error"""
        suggestions = {
            'customer_settings': """
✓ Verificar datos del cliente en SACLIE
  - Email válido y existente
  - Teléfono registrado
  - Dirección completa

🔄 Usar auto-sync para re-sincronizar cliente""",
            
            'product_not_found': """
✓ Verificar que productos existan en SAPROD
  - Código de producto correcto
  - Descripción válida

🔄 Usar auto-sync para sincronizar productos""",
            
            '401': """
✓ Token expirado o inválido
  - Verificar credenciales en config.ini
  - Renovar access_key en Siigo

🔄 Reintentar automáticamente renovará token""",
            
            '400': """
✓ Error de validación en datos
  - Revisar formato de campos
  - Verificar datos requeridos
  - Consultar logs detallados"""
        }
        
        return suggestions.get(categoria, "Revisar logs para más detalles")
    
    # ========================================
    # Public API
    # ========================================
    
    def get_selected_invoices(self) -> List[str]:
        """Retorna facturas seleccionadas"""
        selected = []
        for item in self.tree.selection():
            values = self.tree.item(item)['values']
            if values:
                selected.append(values[0])
        return selected
    
    def get_all_error_invoices(self) -> List[str]:
        """Retorna todas las facturas con error"""
        all_invoices = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            if values:
                all_invoices.append(values[0])
        return all_invoices