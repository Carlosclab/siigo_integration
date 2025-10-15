#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interfaz completa Siigo Integration
Con actualización de estados, reintento de errores y envío masivo
VERSIÓN CORREGIDA - Fix para "bad window path name"
"""

import customtkinter as ctk
from tkinter import ttk, messagebox, Menu
from typing import List, Dict
from datetime import datetime, timedelta
import threading
import sys
import webbrowser
from pathlib import Path
from configparser import ConfigParser
import os

# Importar módulos del proyecto
sys.path.insert(0, str(Path(__file__).parent.parent))

from invoice_generator import InvoiceJSONGenerator
from auto_sync_helper import AutoSyncHelper
from progress_dialog import ProgressDialog

# Configuración tema
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class InvoiceTableFrame(ctk.CTkFrame):
    """Tab de facturas para enviar"""
    
    def __init__(self, parent, on_send_callback=None, on_send_all_callback=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.on_send_callback = on_send_callback
        self.on_send_all_callback = on_send_all_callback
        
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        ctk.CTkLabel(
            header, 
            text="📄 Facturas para Enviar",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        # Botón Enviar Todo
        ctk.CTkButton(
            header,
            text="📤 Enviar TODO el Lote",
            fg_color="#dc3545",
            hover_color="#c82333",
            width=150,
            command=self.on_send_all_callback
        ).pack(side="right", padx=(10, 0))
        
        # Filtros
        filter_frame = ctk.CTkFrame(header, fg_color="transparent")
        filter_frame.pack(side="right")
        
        ctk.CTkLabel(filter_frame, text="Desde:").pack(side="left", padx=(0, 5))
        self.date_from = ctk.CTkEntry(filter_frame, width=100)
        self.date_from.insert(0, (datetime.now() - timedelta(days=11)).strftime('%Y-%m-%d'))
        self.date_from.pack(side="left", padx=(0, 10))
        
        ctk.CTkButton(
            filter_frame,
            text="Actualizar",
            width=80,
            command=self.load_invoices
        ).pack(side="left")
        
        # Tabla
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        # Estilo
        style = ttk.Style()
        style.theme_use('clam')
        style.configure(
            "Treeview",
            background="#2b2b2b",
            foreground="white",
            fieldbackground="#2b2b2b",
            borderwidth=0
        )
        style.map('Treeview', background=[('selected', '#1f6aa5')])
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero", "fecha", "cliente", "total", "estado"),
            show="tree headings",
            selectmode="extended",
            yscrollcommand=y_scroll.set
        )
        
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero", width=120, anchor="center")
        self.tree.column("fecha", width=100, anchor="center")
        self.tree.column("cliente", width=350, anchor="w")
        self.tree.column("total", width=120, anchor="e")
        self.tree.column("estado", width=100, anchor="center")
        
        self.tree.heading("numero", text="Nro. Documento")
        self.tree.heading("fecha", text="Fecha")
        self.tree.heading("cliente", text="Cliente")
        self.tree.heading("total", text="Total")
        self.tree.heading("estado", text="Estado")
        
        y_scroll.configure(command=self.tree.yview)
        self.tree.pack(fill="both", expand=True)
        
        # Footer
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=10, pady=(5, 10))
        
        self.info_label = ctk.CTkLabel(
            footer,
            text="0 facturas seleccionadas | 0 total",
            font=ctk.CTkFont(size=12)
        )
        self.info_label.pack(side="left")
        
        self.tree.bind("<<TreeviewSelect>>", self.on_selection_changed)
        
        # Cargar facturas al inicio
        self.load_invoices()
    
    def load_invoices(self):
        """Carga facturas desde BD"""
        try:
            from database.sql_connection import SQLConnection
            from configparser import ConfigParser
            
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            conn = SQLConnection()
            
            # Leer fecha de corte desde config
            config = ConfigParser()
            config.read('config.ini', encoding='utf-8')
            cutoff_date = config.get('App', 'cutoff_date', fallback='2025-10-01')
            
            # Usar la fecha más reciente entre cutoff y el filtro del usuario
            date_from = self.date_from.get()
            if date_from < cutoff_date:
                date_from = cutoff_date
                self.date_from.delete(0, 'end')
                self.date_from.insert(0, cutoff_date)
            
            query = f"""
                SELECT 
                    F.NumeroD,
                    F.FechaE,
                    C.Descrip AS Cliente,
                    F.MtoTotal as Total
                FROM SAFACT F
                INNER JOIN SACLIE C ON F.CodClie = C.codClie
                WHERE F.FechaE >= CONVERT(datetime, '{date_from}', 120)
                AND F.NumeroD LIKE 'V%'
                AND NOT EXISTS (
                    SELECT 1 FROM SiigoInvoiceTracking 
                    WHERE LocalInvoiceId = F.NumeroD 
                        AND SendStatus = 'Sent'
                )
                and NumeroD not in(select DocumentoSaint from sigmasiigolog)
                ORDER BY F.FechaE DESC, F.NumeroD DESC
            """
            
            invoices = conn.execute_query(query)
            
            for inv in invoices:
                fecha_str = ""
                if inv.get("FechaE"):
                    if isinstance(inv["FechaE"], datetime):
                        fecha_str = inv["FechaE"].strftime('%Y-%m-%d')
                    else:
                        fecha_str = str(inv["FechaE"])[:10]
                
                self.tree.insert(
                    "",
                    "end",
                    values=(
                        inv.get("NumeroD", ""),
                        fecha_str,
                        inv.get("Cliente", "")[:40],
                        f"${inv.get('Total', 0):,.2f}",
                        "Pendiente"
                    )
                )
            
            self.update_info()
            
        except Exception as e:
            messagebox.showerror("Error", f"Error cargando facturas:\n{str(e)}")
    
    def on_selection_changed(self, event):
        self.update_info()
    
    def update_info(self):
        selected = len(self.tree.selection())
        total = len(self.tree.get_children())
        self.info_label.configure(
            text=f"{selected} facturas seleccionadas | {total} total"
        )
    
    def get_selected_invoices(self):
        """Retorna números de facturas seleccionadas"""
        selected = []
        for item in self.tree.selection():
            values = self.tree.item(item)['values']
            if values:
                selected.append(values[0])
        return selected
    
    def get_all_invoices(self):
        """Retorna todos los números de facturas en la tabla"""
        all_invoices = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            if values:
                all_invoices.append(values[0])
        return all_invoices


class ErrorViewerFrame(ctk.CTkFrame):
    """Tab de errores"""
    
    def __init__(self, parent, on_retry_callback=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.on_retry_callback = on_retry_callback
        
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        ctk.CTkLabel(
            header,
            text="⚠️ Facturas con Error",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        ctk.CTkButton(
            header,
            text="🔄 Reintentar TODAS",
            fg_color="#dc3545",
            hover_color="#c82333",
            width=150,
            command=self.retry_all
        ).pack(side="right", padx=(10, 0))
        
        ctk.CTkButton(
            header,
            text="🔄 Reintentar Seleccionadas",
            fg_color="#28a745",
            hover_color="#218838",
            width=180,
            command=self.retry_selected
        ).pack(side="right")
        
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero", "fecha", "categoria", "mensaje", "intentos"),
            show="tree headings",
            selectmode="extended",
            yscrollcommand=y_scroll.set
        )
        
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero", width=120, anchor="center")
        self.tree.column("fecha", width=120, anchor="center")
        self.tree.column("categoria", width=150, anchor="w")
        self.tree.column("mensaje", width=400, anchor="w")
        self.tree.column("intentos", width=80, anchor="center")
        
        self.tree.heading("numero", text="Documento")
        self.tree.heading("fecha", text="Fecha Error")
        self.tree.heading("categoria", text="Categoría")
        self.tree.heading("mensaje", text="Mensaje")
        self.tree.heading("intentos", text="Intentos")
        
        y_scroll.configure(command=self.tree.yview)
        self.tree.pack(fill="both", expand=True)
        
        details_frame = ctk.CTkFrame(self)
        details_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        ctk.CTkLabel(
            details_frame,
            text="Detalles y Sugerencias:",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        self.details_text = ctk.CTkTextbox(details_frame, height=200, wrap="word")
        self.details_text.pack(fill="both", expand=True, pady=(0, 10))
        
        self.tree.bind("<<TreeviewSelect>>", self.on_error_selected)
        
        self.full_error_data = {}
        
        self.load_errors()
    
    def load_errors(self):
        """Carga errores desde BD"""
        try:
            from database.sql_connection import SQLConnection
            
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            self.full_error_data = {}
            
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
            
            for err in errors:
                severity = self._get_severity(err.get('ErrorCode', ''))
                
                fecha_str = ""
                if err.get("CreatedDate"):
                    if isinstance(err["CreatedDate"], datetime):
                        fecha_str = err["CreatedDate"].strftime('%Y-%m-%d %H:%M')
                    else:
                        fecha_str = str(err["CreatedDate"])[:16]
                
                invoice_id = err.get("LocalInvoiceId", "")
                
                self.full_error_data[invoice_id] = {
                    'fecha': fecha_str,
                    'categoria': err.get("ErrorCode", ""),
                    'mensaje': err.get("ErrorMessage", ""),
                    'intentos': err.get("SendAttempts", 0)
                }
                
                self.tree.insert(
                    "",
                    "end",
                    values=(
                        invoice_id,
                        fecha_str,
                        err.get("ErrorCode", "")[:30],
                        err.get("ErrorMessage", "")[:80],
                        err.get("SendAttempts", 0)
                    ),
                    tags=(f"severity_{severity}",)
                )
            
            self.tree.tag_configure("severity_critical", foreground="#dc3545")
            self.tree.tag_configure("severity_high", foreground="#ffc107")
            self.tree.tag_configure("severity_medium", foreground="#17a2b8")
            
        except Exception as e:
            print(f"Error cargando errores: {e}")
    
    def _get_severity(self, error_code):
        """Determina severidad del error"""
        if error_code in ['401', '403', 'EXCEPTION']:
            return 'critical'
        elif error_code in ['customer_settings', 'product_not_found']:
            return 'high'
        else:
            return 'medium'
    
    def on_error_selected(self, event):
        """Muestra detalles del error seleccionado"""
        selection = self.tree.selection()
        if not selection:
            return
        
        values = self.tree.item(selection[0])['values']
        if not values:
            return
        
        numero = values[0]
        
        if numero in self.full_error_data:
            err_data = self.full_error_data[numero]
            categoria = err_data['categoria']
            mensaje = err_data['mensaje']
            fecha = err_data['fecha']
            intentos = err_data['intentos']
        else:
            categoria = values[2]
            mensaje = values[3]
            fecha = values[1]
            intentos = values[4]
        
        details = f"""╔═══════════════════════════════════════════╗
║ DETALLES DEL ERROR                        ║
╚═══════════════════════════════════════════╝

Factura: {numero}
Fecha: {fecha}
Categoría: {categoria}
Intentos: {intentos}

MENSAJE COMPLETO:
{mensaje}

╔═══════════════════════════════════════════╗
║ SUGERENCIAS DE SOLUCIÓN                   ║
╚═══════════════════════════════════════════╝

{self._get_suggestion(categoria)}
"""
        
        self.details_text.delete("1.0", "end")
        self.details_text.insert("1.0", details)
    
    def _get_suggestion(self, categoria):
        """Retorna sugerencia según categoría"""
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

🔄 Reintentar automáticamente renovará token"""
        }
        
        return suggestions.get(categoria, "Revisar logs para más detalles")
    
    def retry_selected(self):
        """Reintenta facturas seleccionadas"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Advertencia", "Selecciona al menos un error")
            return
        
        invoices = [self.tree.item(item)['values'][0] for item in selection]
        
        if self.on_retry_callback:
            self.on_retry_callback(invoices)
    
    def retry_all(self):
        """Reintenta TODAS las facturas con error"""
        all_invoices = self.get_all_error_invoices()
        
        if not all_invoices:
            messagebox.showinfo("Info", "No hay facturas con error para reintentar")
            return
        
        confirm = messagebox.askyesno(
            "⚠️ CONFIRMAR REINTENTO MASIVO",
            f"¿Reintentar TODAS las {len(all_invoices)} facturas con error?\n\n"
            f"Este proceso puede tardar varios minutos.\n"
            f"¿Estás seguro de continuar?"
        )
        
        if not confirm:
            return
        
        if self.on_retry_callback:
            self.on_retry_callback(all_invoices)
    
    def get_selected_invoices(self):
        """Retorna números de facturas seleccionadas"""
        selected = []
        for item in self.tree.selection():
            values = self.tree.item(item)['values']
            if values:
                selected.append(values[0])
        return selected
    
    def get_all_error_invoices(self):
        """Retorna todas las facturas con error"""
        all_invoices = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            if values:
                all_invoices.append(values[0])
        return all_invoices


class HistorialFrame(ctk.CTkFrame):
    """Tab de historial"""
    
    def __init__(self, parent, on_update_status_callback=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.on_update_status_callback = on_update_status_callback
        
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        ctk.CTkLabel(
            header,
            text="📊 Facturas Emitidas Recientemente",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        ctk.CTkButton(
            header,
            text="🔄 Actualizar Estados DIAN",
            fg_color="#17a2b8",
            hover_color="#117a8b",
            width=180,
            command=self.on_update_status_callback
        ).pack(side="right", padx=(10, 0))
        
        ctk.CTkLabel(header, text="Últimos:").pack(side="right", padx=(0, 5))
        self.days_combo = ctk.CTkComboBox(
            header,
            values=["7 días", "30 días", "90 días"],
            width=100,
            command=self.load_history
        )
        self.days_combo.pack(side="right", padx=(0, 10))
        self.days_combo.set("7 días")
        
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero_local", "numero_siigo", "fecha", "cliente", "cufe", "estado_dian",'url_factura'),
            show="tree headings",
            yscrollcommand=y_scroll.set
        )
        
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero_local", width=120, anchor="center")
        self.tree.column("numero_siigo", width=120, anchor="center")
        self.tree.column("fecha", width=130, anchor="center")
        self.tree.column("cliente", width=250, anchor="w")
        self.tree.column("cufe", width=200, anchor="w")
        self.tree.column("estado_dian", width=100, anchor="center")
        self.tree.column("url_factura", width=150, anchor="center")
        
        self.tree.heading("numero_local", text="Factura Local")
        self.tree.heading("numero_siigo", text="Factura Siigo")
        self.tree.heading("fecha", text="Fecha Emisión")
        self.tree.heading("cliente", text="Cliente")
        self.tree.heading("cufe", text="CUFE")
        self.tree.heading("estado_dian", text="DIAN")
        self.tree.heading("url_factura", text="URL Factura")
        
        y_scroll.configure(command=self.tree.yview)
        self.tree.pack(fill="both", expand=True)
        
        self.context_menu = Menu(self.tree, tearoff=0)
        self.context_menu.add_command(label="📋 Copiar URL", command=self.copy_url)
        self.context_menu.add_command(label="🌐 Abrir en navegador", command=self.open_url)
        
        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<Button-3>", self.show_context_menu)
        
        self.url_data = {}
        
        self.load_history()
    
    def load_history(self, *args):
        """Carga historial desde BD"""
        try:
            from database.sql_connection import SQLConnection
            
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            self.url_data = {}
            
            days_text = self.days_combo.get()
            days = int(days_text.split()[0])
            
            conn = SQLConnection()
            query = f"""
                SELECT TOP 100
                    IT.LocalInvoiceId,
                    IT.SiigoInvoiceNumber,
                    IT.SentDate,
                    IT.CustomerIdentification,
                    IT.CUFE,
                    IT.DianStatus,
                    IT.PublicUrl
                FROM SiigoInvoiceTracking IT
                WHERE IT.SendStatus = 'Sent'
                  AND IT.SentDate >= DATEADD(DAY, -{days}, GETDATE())
                ORDER BY IT.SentDate DESC
            """
            
            logs = conn.execute_query(query)
            
            for log in logs:
                dian_status = log.get("DianStatus", "")
                tag = "approved" if dian_status == "Accepted" else "pending"
                
                cufe = log.get("CUFE", "")
                if(cufe is not None):
                    cufe_short = cufe[:24] + "..." if len(cufe) > 24 else cufe
                else:
                    cufe_short = ''
                
                fecha_str = ""
                if log.get("SentDate"):
                    if isinstance(log["SentDate"], datetime):
                        fecha_str = log["SentDate"].strftime('%Y-%m-%d %H:%M')
                    else:
                        fecha_str = str(log["SentDate"])[:16]
                
                invoice_id = log.get("LocalInvoiceId", "")
                url = log.get("PublicUrl", "")
                
                self.url_data[invoice_id] = url
                
                url_display = "🔗 Ver" if url else "-"
                
                item_id = self.tree.insert(
                    "",
                    "end",
                    values=(
                        invoice_id,
                        log.get("SiigoInvoiceNumber", ""),
                        fecha_str,
                        log.get("CustomerIdentification", ""),
                        cufe_short,
                        "✓ Aprobada" if dian_status == "Accepted" else "⏳ Pendiente",
                        url_display,
                    ),
                    tags=(tag,)
                )
            
            self.tree.tag_configure("approved", foreground="#28a745")
            self.tree.tag_configure("pending", foreground="#ffc107")
            
        except Exception as e:
            print(f"Error cargando historial: {e}")
    
    def on_double_click(self, event):
        """Maneja doble click en la tabla"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            column = self.tree.identify_column(event.x)
            if column == '#7':
                self.open_url()
    
    def show_context_menu(self, event):
        """Muestra menú contextual"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            column = self.tree.identify_column(event.x)
            if column == '#7':
                item = self.tree.identify_row(event.y)
                if item:
                    self.tree.selection_set(item)
                    self.context_menu.post(event.x_root, event.y_root)
    
    def copy_url(self):
        """Copia URL al portapapeles"""
        selection = self.tree.selection()
        if not selection:
            return
        
        values = self.tree.item(selection[0])['values']
        if not values:
            return
        
        invoice_id = values[0]
        url = self.url_data.get(invoice_id, "")
        
        if url:
            self.clipboard_clear()
            self.clipboard_append(url)
            messagebox.showinfo("Copiado", f"URL copiada al portapapeles:\n\n{url}")
        else:
            messagebox.showwarning("Sin URL", "Esta factura no tiene URL disponible")
    
    def open_url(self):
        """Abre URL en navegador"""
        selection = self.tree.selection()
        if not selection:
            return
        
        values = self.tree.item(selection[0])['values']
        if not values:
            return
        
        invoice_id = values[0]
        url = self.url_data.get(invoice_id, "")
        
        if url:
            try:
                webbrowser.open(url)
            except Exception as e:
                messagebox.showerror("Error", f"Error abriendo navegador:\n{str(e)}")
        else:
            messagebox.showwarning("Sin URL", "Esta factura no tiene URL disponible")


class ConfigFrame(ctk.CTkScrollableFrame):
    """Panel de configuración"""
    
    def __init__(self, parent, on_save_callback=None, **kwargs):
        super().__init__(parent, **kwargs)
        
        self.on_save_callback = on_save_callback
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        
        self.entries = {}
        
        ctk.CTkLabel(
            self,
            text="⚙️ Configuración",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(pady=20)
        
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
            ('cutoff_date', 'Fecha de Corte (YYYY-MM-DD) - No procesar facturas anteriores'),
            ('sede', 'Sede / Nombre de Empresa'),
            ('cliente_generico', 'ID Cliente Genérico (para facturas sin cliente)')
        ])
        
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=20)
        
        ctk.CTkButton(
            btn_frame,
            text="💾 Guardar Configuración",
            command=self.save_config,
            fg_color="#28a745",
            hover_color="#218838",
            width=200,
            height=40
        ).pack(side="left", padx=10)
        
        ctk.CTkButton(
            btn_frame,
            text="🔄 Recargar",
            command=self.reload_config,
            width=150,
            height=40
        ).pack(side="left", padx=10)
        
        ctk.CTkButton(
            btn_frame,
            text="🧪 Probar Conexión",
            command=self.test_connection,
            width=150,
            height=40
        ).pack(side="left", padx=10)
    
    def _create_section(self, section_name, fields):
        """Crea una sección de configuración"""
        section_frame = ctk.CTkFrame(self)
        section_frame.pack(fill="x", padx=20, pady=10)
        
        ctk.CTkLabel(
            section_frame,
            text=section_name,
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        for field_data in fields:
            field_key = field_data[0]
            field_label = field_data[1]
            is_password = len(field_data) > 2 and field_data[2]
            
            row_frame = ctk.CTkFrame(section_frame, fg_color="transparent")
            row_frame.pack(fill="x", padx=10, pady=5)
            
            ctk.CTkLabel(
                row_frame,
                text=field_label + ":",
                width=300,
                anchor="w"
            ).pack(side="left", padx=5)
            
            entry = ctk.CTkEntry(
                row_frame,
                width=400,
                show="*" if is_password else ""
            )
            entry.pack(side="left", padx=5)
            
            try:
                current_value = self.config.get(section_name, field_key)
                entry.insert(0, current_value)
            except:
                pass
            
            self.entries[f"{section_name}.{field_key}"] = entry
    
    def save_config(self):
        """Guarda configuración en config.ini"""
        try:
            for key, entry in self.entries.items():
                section, field = key.split('.')
                value = entry.get()
                
                if not self.config.has_section(section):
                    self.config.add_section(section)
                
                self.config.set(section, field, value)
            
            with open('config.ini', 'w', encoding='utf-8') as f:
                self.config.write(f)
            
            messagebox.showinfo(
                "Éxito", 
                "Configuración guardada correctamente.\n\n"
                "Los cambios se aplicarán en el próximo envío de facturas."
            )
            
            if self.on_save_callback:
                self.on_save_callback()
                
        except Exception as e:
            messagebox.showerror("Error", f"Error guardando configuración:\n{str(e)}")
    
    def reload_config(self):
        """Recarga configuración desde archivo"""
        self.config.read('config.ini', encoding='utf-8')
        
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
        """Prueba conexión a BD y Siigo"""
        results = []
        
        try:
            from database.sql_connection import SQLConnection
            conn = SQLConnection()
            conn.execute_query("SELECT 1")
            results.append("✅ Conexión a SQL Server: OK")
        except Exception as e:
            results.append(f"❌ Conexión a SQL Server: {str(e)[:50]}")
        
        try:
            helper = AutoSyncHelper()
            token = helper.get_token()
            results.append("✅ Autenticación Siigo: OK")
        except Exception as e:
            results.append(f"❌ Autenticación Siigo: {str(e)[:50]}")
        
        messagebox.showinfo("Prueba de Conexión", "\n".join(results))


class MainWindow(ctk.CTk):
    """Ventana principal"""
    
    def __init__(self):
        super().__init__()
        
        self.title("Siigo Integration - Facturación Electrónica DIAN")
        self.geometry("1400x900")
        
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        
        self.json_generator = InvoiceJSONGenerator()
        
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        
        self.create_sidebar()
        
        self.main_area = ctk.CTkTabview(self, width=850)
        self.main_area.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        
        self.main_area.add("Enviar Facturas")
        self.main_area.add("Errores")
        self.main_area.add("Historial")
        
        self.invoice_table = InvoiceTableFrame(
            self.main_area.tab("Enviar Facturas"),
            on_send_callback=self.send_invoices,
            on_send_all_callback=self.send_all_invoices
        )
        self.invoice_table.pack(fill="both", expand=True)
        
        self.error_viewer = ErrorViewerFrame(
            self.main_area.tab("Errores"),
            on_retry_callback=self.retry_failed_invoices
        )
        self.error_viewer.pack(fill="both", expand=True)
        
        self.historial = HistorialFrame(
            self.main_area.tab("Historial"),
            on_update_status_callback=self.update_invoice_statuses
        )
        self.historial.pack(fill="both", expand=True)
        
        self.update_status()
    
    def create_sidebar(self):
        """Crea sidebar"""
        sidebar = ctk.CTkFrame(self, width=200, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        sidebar.grid_rowconfigure(10, weight=1)
        
        ctk.CTkLabel(
            sidebar,
            text="📷 Siigo Integration",
            font=ctk.CTkFont(size=18, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=(20, 10))
        
        sede = self.config.get('App', 'sede', fallback='Be Green')
        ctk.CTkLabel(
            sidebar,
            text=sede,
            font=ctk.CTkFont(size=14)
        ).grid(row=1, column=0, padx=20, pady=(0, 20))
        
        ctk.CTkButton(
            sidebar,
            text="📤 Enviar a Siigo",
            font=ctk.CTkFont(size=14),
            height=40,
            fg_color="#28a745",
            hover_color="#218838",
            command=self.send_invoices
        ).grid(row=2, column=0, padx=20, pady=10)
        
        ctk.CTkButton(
            sidebar,
            text="🔄 Sincronizar",
            font=ctk.CTkFont(size=14),
            height=40,
            command=self.sync_data
        ).grid(row=3, column=0, padx=20, pady=10)
        
        status_config = ctk.CTkFrame(sidebar)
        status_config.grid(row=4, column=0, padx=20, pady=20, sticky="ew")
        
        ctk.CTkLabel(
            status_config,
            text="Estado actual:",
            font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        auto_sync = self.config.getboolean('App', 'auto_sync', fallback=True)
        
        debug_status = "🔧 Modo DEBUG" if debug_mode else "🚀 Modo PRODUCCIÓN"
        auto_sync_status = "✓ Auto-Sync activado" if auto_sync else "✗ Auto-Sync desactivado"
        
        self.status_config_label = ctk.CTkLabel(
            status_config,
            text=f"{debug_status}\n{auto_sync_status}",
            font=ctk.CTkFont(size=10),
            text_color="gray",
            justify="left"
        )
        self.status_config_label.pack(anchor="w", padx=10, pady=5)
        
        ctk.CTkLabel(
            status_config,
            text="Cambiar en ⚙️ Configuración",
            font=ctk.CTkFont(size=9),
            text_color="gray"
        ).pack(anchor="w", padx=10, pady=(0, 10))
        
        ctk.CTkLabel(sidebar, text="").grid(row=5, column=0, pady=10)
        
        ctk.CTkButton(
            sidebar,
            text="⚙️ Configuración",
            fg_color="transparent",
            border_width=2,
            text_color=("gray10", "#DCE4EE"),
            command=self.open_config
        ).grid(row=6, column=0, padx=20, pady=10)
        
        status_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        status_frame.grid(row=11, column=0, padx=20, pady=20, sticky="s")
        
        self.status_label = ctk.CTkLabel(
            status_frame,
            text="● Conectado",
            font=ctk.CTkFont(size=12),
            text_color="#28a745"
        )
        self.status_label.pack()
        
        self.sync_label = ctk.CTkLabel(
            status_frame,
            text="Últ. sync: Ahora",
            font=ctk.CTkFont(size=10),
            text_color="gray"
        )
        self.sync_label.pack()
    
    def send_invoices(self):
        """Envía facturas seleccionadas"""
        selected = self.invoice_table.get_selected_invoices()
        
        if not selected:
            messagebox.showwarning("Advertencia", "Selecciona al menos una factura")
            return
        
        self._process_invoices(selected)
    
    def send_all_invoices(self):
        """Envía TODAS las facturas pendientes"""
        all_invoices = self.invoice_table.get_all_invoices()
        
        if not all_invoices:
            messagebox.showinfo("Info", "No hay facturas pendientes para enviar")
            return
        
        self.config.read('config.ini', encoding='utf-8')
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        
        mode_text = "DEBUG (solo JSON)" if debug_mode else "PRODUCCIÓN (enviar a Siigo API)"
        
        confirm = messagebox.askyesno(
            "⚠️ CONFIRMAR ENVÍO MASIVO",
            f"¿Procesar TODO el lote de {len(all_invoices)} facturas?\n\n"
            f"Modo: {mode_text}\n\n"
            f"Este proceso puede tardar varios minutos.\n"
            f"¿Estás seguro de continuar?"
        )
        
        if not confirm:
            return
        
        self._process_invoices(all_invoices)
    
    def retry_failed_invoices(self, invoice_numbers):
        """Reintenta facturas fallidas"""
        if not invoice_numbers:
            return
        
        confirm = messagebox.askyesno(
            "Reintentar",
            f"¿Reintentar {len(invoice_numbers)} factura(s) fallida(s)?\n\n"
            f"Se enviará nuevamente al API de Siigo."
        )
        
        if not confirm:
            return
        
        self._process_invoices(invoice_numbers)
    
    def _process_invoices(self, invoice_numbers):
        """Procesa un lote de facturas CON progress bar - CORREGIDO"""
        self.config.read('config.ini', encoding='utf-8')
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        auto_sync = self.config.getboolean('App', 'auto_sync', fallback=True)
        
        progress = ProgressDialog(
            self, 
            title="Procesando Facturas",
            total=len(invoice_numbers)
        )
        
        def process():
            try:
                print(f"\n{'='*60}")
                print(f"INICIANDO PROCESO DE GENERACIÓN")
                print(f"Facturas: {len(invoice_numbers)}")
                print(f"{'='*60}\n")
                
                if hasattr(self.json_generator, 'auto_sync_enabled'):
                    self.json_generator.auto_sync_enabled = auto_sync
                
                total = len(invoice_numbers)
                success_count = 0
                failed_count = 0
                
                for idx, invoice_num in enumerate(invoice_numbers, 1):
                    if progress.is_cancelled():
                        print(f"\n⚠️ Proceso CANCELADO")
                        break
                    
                    progress.update_progress(idx, detail=invoice_num)
                    
                    result = self.json_generator.generate_batch(
                        [invoice_num], 
                        debug_mode=debug_mode
                    )
                    
                    if result['success'] > 0:
                        success_count += 1
                    else:
                        failed_count += 1
                
                success_msg = f"✅ Procesadas: {total}\n"
                success_msg += f"✅ Exitosas: {success_count}\n"
                success_msg += f"❌ Fallidas: {failed_count}\n\n"
                
                if success_count > 0:
                    if debug_mode:
                        success_msg += f"📁 JSONs generados en output_jsons/"
                    else:
                        success_msg += f"📤 Facturas enviadas a Siigo"
                
                if progress.is_cancelled():
                    success_msg = f"⚠️ CANCELADO\n\n{success_msg}"
                
                # CORREGIDO: Cerrar progress y luego mostrar mensaje
                progress.close()
                
                # CORREGIDO: Dar más tiempo antes de mostrar diálogo
                self.after(300, lambda: messagebox.showinfo("Resultado", success_msg))
                self.after(400, self.invoice_table.load_invoices)
                self.after(400, self.error_viewer.load_errors)
                self.after(400, self.historial.load_history)
                
            except Exception as e:
                import traceback
                print(traceback.format_exc())
                progress.close()
                self.after(300, lambda: messagebox.showerror("Error", str(e)))
        
        threading.Thread(target=process, daemon=True).start()
    
    def update_invoice_statuses(self):
        """Actualiza estado de facturas CON progress bar - CORREGIDO"""
        confirm = messagebox.askyesno(
            "Actualizar Estados",
            "¿Consultar el estado actual de todas las facturas\n"
            "enviadas a Siigo?\n\n"
            "Este proceso puede tardar varios segundos."
        )
        
        if not confirm:
            return
        
        try:
            from database.sql_connection import SQLConnection
            conn = SQLConnection()
            count_query = """
                SELECT COUNT(*) as total 
                FROM SiigoInvoiceTracking 
                WHERE SendStatus = 'Sent'
            """
            result = conn.execute_query(count_query)
            total = result[0]['total'] if result else 0
        except Exception as e:
            messagebox.showerror("Error", f"Error consultando facturas:\n{str(e)}")
            return
        
        if total == 0:
            messagebox.showinfo("Info", "No hay facturas enviadas para actualizar")
            return
        
        progress = ProgressDialog(
            self,
            title="Actualizando Estados DIAN",
            total=total
        )
        
        def update():
            try:
                print("\n🔄 Actualizando estados...")
                
                # CORREGIDO: Usar método con callback si existe
                if hasattr(self.json_generator, 'update_invoice_statuses_with_progress'):
                    def progress_callback(current, invoice_num):
                        if progress.is_cancelled():
                            return False
                        progress.update_progress(current, detail=invoice_num)
                        return True
                    
                    result = self.json_generator.update_invoice_statuses_with_progress(progress_callback)
                else:
                    # Fallback al método original
                    progress.set_title("Actualizando...")
                    result = self.json_generator.update_invoice_statuses()
                
                msg = f"✅ Actualización completada\n\n"
                msg += f"Total: {result['total']}\n"
                msg += f"Actualizadas: {result['updated']}\n"
                msg += f"Errores: {result['errors']}"
                
                if progress.is_cancelled():
                    msg = f"⚠️ CANCELADA\n\n{msg}"
                
                # CORREGIDO: Cerrar progress primero
                progress.close()
                self.after(300, lambda: messagebox.showinfo("Estados Actualizados", msg))
                self.after(400, self.historial.load_history)
            
            except Exception as e:
                import traceback
                print(traceback.format_exc())
                progress.close()
                self.after(300, lambda: messagebox.showerror("Error", str(e)))
        
        threading.Thread(target=update, daemon=True).start()
    
    def sync_data(self):
        """Sincroniza clientes y productos"""
        messagebox.showinfo(
            "Sincronización",
            "El sistema auto-sincroniza automáticamente\n"
            "cuando detecta elementos faltantes."
        )
    
    def open_config(self):
        """Abre ventana de configuración"""
        config_window = ctk.CTkToplevel(self)
        config_window.title("Configuración")
        config_window.geometry("900x750")
        
        config_frame = ConfigFrame(
            config_window,
            on_save_callback=self.on_config_saved
        )
        config_frame.pack(fill="both", expand=True, padx=10, pady=10)
    
    def on_config_saved(self):
        """Callback cuando se guarda la configuración"""
        self.config.read('config.ini', encoding='utf-8')
        
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        auto_sync = self.config.getboolean('App', 'auto_sync', fallback=True)
        
        debug_status = "🔧 Modo DEBUG" if debug_mode else "🚀 Modo PRODUCCIÓN"
        auto_sync_status = "✓ Auto-Sync activado" if auto_sync else "✗ Auto-Sync desactivado"
        
        self.status_config_label.configure(
            text=f"{debug_status}\n{auto_sync_status}"
        )
    
    def update_status(self):
        """Actualiza estado de conexión"""
        try:
            from database.sql_connection import SQLConnection
            conn = SQLConnection()
            conn.execute_query("SELECT 1")
            self.status_label.configure(
                text="● Conectado",
                text_color="#28a745"
            )
            self.sync_label.configure(text="Últ. sync: Ahora")
        except Exception as e:
            self.status_label.configure(
                text="● Desconectado",
                text_color="#dc3545"
            )
            self.sync_label.configure(text=f"Error: {str(e)[:20]}")


if __name__ == "__main__":
    app = MainWindow()
    app.mainloop()