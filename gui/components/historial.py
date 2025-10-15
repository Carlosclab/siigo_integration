#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Componente: Historial de facturas emitidas
VERSIÓN MEJORADA con filtros avanzados
"""

import customtkinter as ctk
from tkinter import ttk, messagebox, Menu
from datetime import datetime, timedelta
import webbrowser
from typing import Callable, Dict

from database.sql_connection import SQLConnection
from gui.utils.styles import Colors, get_treeview_style


class HistorialFrame(ctk.CTkFrame):
    """
    Tab de historial con filtros avanzados.
    
    Funcionalidades:
    - Filtro por rango de fechas
    - Filtro por estado DIAN
    - Filtro por cliente
    - Límite de resultados configurable
    - Actualización masiva de estados DIAN
    """
    
    def __init__(
        self, 
        parent, 
        on_update_status_callback: Callable = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        self.on_update_status_callback = on_update_status_callback
        self.url_data: Dict[str, str] = {}
        
        self._build_ui()
        self.load_history()
    
    def _build_ui(self):
        """Construye la interfaz"""
        self._create_header()
        self._create_filters()
        self._create_table()
        self._create_footer()
        self._create_context_menu()
    
    def _create_header(self):
        """Header con título y botón actualizar"""
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        ctk.CTkLabel(
            header,
            text="📊 Historial de Facturas Emitidas",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        # Botón actualizar estados DIAN
        ctk.CTkButton(
            header,
            text="🔄 Actualizar Estados DIAN",
            fg_color=Colors.INFO,
            hover_color=Colors.INFO_HOVER,
            width=180,
            command=self.on_update_status_callback
        ).pack(side="right", padx=(10, 0))
        
        # Botón recargar tabla
        ctk.CTkButton(
            header,
            text="🔃 Recargar",
            width=100,
            command=self.load_history
        ).pack(side="right")
    
    def _create_filters(self):
        """Panel de filtros avanzados"""
        filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        filter_frame.pack(fill="x", padx=10, pady=5)
        
        # ========== Fila 1: Fechas y Estado DIAN ==========
        row1 = ctk.CTkFrame(filter_frame, fg_color="transparent")
        row1.pack(fill="x", pady=5)
        
        # Fecha desde
        ctk.CTkLabel(row1, text="Desde:", width=60).pack(side="left", padx=(0, 5))
        self.date_from = ctk.CTkEntry(row1, width=100)
        default_from = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        self.date_from.insert(0, default_from)
        self.date_from.pack(side="left", padx=(0, 10))
        
        # Fecha hasta
        ctk.CTkLabel(row1, text="Hasta:", width=60).pack(side="left", padx=(0, 5))
        self.date_to = ctk.CTkEntry(row1, width=100)
        self.date_to.insert(0, datetime.now().strftime('%Y-%m-%d'))
        self.date_to.pack(side="left", padx=(0, 10))
        
        # Estado DIAN
        ctk.CTkLabel(row1, text="Estado DIAN:", width=100).pack(side="left", padx=(10, 5))
        self.status_filter = ctk.CTkComboBox(
            row1,
            values=["Todos", "Aprobadas", "Pendientes", "Rechazadas"],
            width=120
        )
        self.status_filter.set("Todos")
        self.status_filter.pack(side="left", padx=(0, 10))
        
        # Límite de resultados
        ctk.CTkLabel(row1, text="Límite:", width=60).pack(side="left", padx=(10, 5))
        self.limit_filter = ctk.CTkComboBox(
            row1,
            values=["50", "100", "200", "500", "1000"],
            width=80
        )
        self.limit_filter.set("100")
        self.limit_filter.pack(side="left")
        
        # ========== Fila 2: Búsqueda por cliente ==========
        row2 = ctk.CTkFrame(filter_frame, fg_color="transparent")
        row2.pack(fill="x", pady=5)
        
        ctk.CTkLabel(row2, text="Buscar Cliente:", width=100).pack(side="left", padx=(0, 5))
        self.client_search = ctk.CTkEntry(row2, width=300, placeholder_text="NIT o nombre del cliente")
        self.client_search.pack(side="left", padx=(0, 10))
        
        # Botón aplicar filtros
        ctk.CTkButton(
            row2,
            text="🔍 Aplicar Filtros",
            command=self.load_history,
            fg_color=Colors.SUCCESS,
            hover_color=Colors.SUCCESS_HOVER,
            width=130
        ).pack(side="left", padx=5)
        
        # Botón limpiar filtros
        ctk.CTkButton(
            row2,
            text="🗑️ Limpiar",
            command=self._clear_filters,
            width=100
        ).pack(side="left")
    
    def _create_table(self):
        """Tabla de historial"""
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Scrollbars
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        x_scroll = ctk.CTkScrollbar(table_frame, orientation="horizontal")
        x_scroll.pack(side="bottom", fill="x")
        
        get_treeview_style()
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero_local", "numero_siigo", "fecha", "cliente", 
                     "total", "cufe", "estado_dian", "url_factura"),
            show="tree headings",
            yscrollcommand=y_scroll.set,
            xscrollcommand=x_scroll.set
        )
        
        # Configurar columnas
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero_local", width=110, anchor="center")
        self.tree.column("numero_siigo", width=110, anchor="center")
        self.tree.column("fecha", width=130, anchor="center")
        self.tree.column("cliente", width=180, anchor="w")
        self.tree.column("total", width=100, anchor="e")
        self.tree.column("cufe", width=180, anchor="w")
        self.tree.column("estado_dian", width=100, anchor="center")
        self.tree.column("url_factura", width=100, anchor="center")
        
        # Headers
        self.tree.heading("numero_local", text="Factura Local")
        self.tree.heading("numero_siigo", text="Factura Siigo")
        self.tree.heading("fecha", text="Fecha Emisión")
        self.tree.heading("cliente", text="Cliente (NIT)")
        self.tree.heading("total", text="Total")
        self.tree.heading("cufe", text="CUFE")
        self.tree.heading("estado_dian", text="Estado DIAN")
        self.tree.heading("url_factura", text="PDF")
        
        y_scroll.configure(command=self.tree.yview)
        x_scroll.configure(command=self.tree.xview)
        self.tree.pack(fill="both", expand=True)
        
        # Bind eventos
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Button-3>", self._show_context_menu)
    
    def _create_footer(self):
        """Footer con estadísticas"""
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=10, pady=(5, 10))
        
        self.stats_label = ctk.CTkLabel(
            footer,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="gray"
        )
        self.stats_label.pack(side="left")
    
    def _create_context_menu(self):
        """Menú contextual para URLs"""
        self.context_menu = Menu(self.tree, tearoff=0)
        self.context_menu.add_command(label="📋 Copiar URL", command=self._copy_url)
        self.context_menu.add_command(label="🌐 Abrir en navegador", command=self._open_url)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="📄 Ver detalles", command=self._show_details)
    
    def load_history(self, *args):
        """Carga historial con filtros aplicados"""
        try:
            # Limpiar tabla
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            self.url_data = {}
            
            # Construir query con filtros
            query = self._build_filtered_query()
            
            # Debug: imprimir query
            print(f"\n📊 Ejecutando query historial...")
            
            # Ejecutar query
            conn = SQLConnection()
            logs = conn.execute_query(query)
            
            # Contadores para estadísticas
            total_count = 0
            approved_count = 0
            pending_count = 0
            rejected_count = 0
            total_amount = 0
            
            # Poblar tabla
            for log in logs:
                invoice_id = log.get("LocalInvoiceId", "")
                dian_status = log.get("DianStatus", "")
                
                # Determinar tag según estado
                if dian_status == "Accepted":
                    tag = "approved"
                    approved_count += 1
                elif dian_status == "Rejected":
                    tag = "rejected"
                    rejected_count += 1
                else:
                    tag = "pending"
                    pending_count += 1
                
                total_count += 1
                total_amount += log.get("Total", 0) or 0
                
                # CUFE abreviado
                cufe = log.get("CUFE", "")
                cufe_short = cufe[:20] + "..." if cufe and len(cufe) > 20 else cufe or ""
                
                # Fecha formateada
                fecha_str = self._format_datetime(log.get("SentDate"))
                
                # Total formateado
                total = log.get("Total", 0) or 0
                total_str = f"${total:,.0f}"
                
                # Cliente con NIT
                customer_nit = log.get("CustomerIdentification", "")
                customer_display = customer_nit[:20] if customer_nit else "-"
                
                # Guardar URL completa
                url = log.get("PublicUrl", "")
                self.url_data[invoice_id] = url
                
                # Display de URL
                url_display = "🔗 Ver" if url else "-"
                
                # Display de estado
                if dian_status == "Accepted":
                    status_display = "✓ Aprobada"
                elif dian_status == "Rejected":
                    status_display = "✗ Rechazada"
                elif dian_status:
                    status_display = f"⏳ {dian_status}"
                else:
                    status_display = "⏳ Pendiente"
                
                self.tree.insert(
                    "",
                    "end",
                    values=(
                        invoice_id,
                        log.get("SiigoInvoiceNumber", ""),
                        fecha_str,
                        customer_display,
                        total_str,
                        cufe_short,
                        status_display,
                        url_display,
                    ),
                    tags=(tag,)
                )
            
            # Aplicar colores
            self.tree.tag_configure("approved", foreground=Colors.SUCCESS)
            self.tree.tag_configure("pending", foreground=Colors.WARNING)
            self.tree.tag_configure("rejected", foreground=Colors.DANGER)
            
            # Actualizar estadísticas en footer
            self._update_stats(total_count, approved_count, pending_count, 
                              rejected_count, total_amount)
            
            print(f"✅ Historial cargado: {total_count} facturas")
            
        except Exception as e:
            error_msg = f"Error cargando historial:\n{str(e)}"
            messagebox.showerror("Error", error_msg)
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()
    
    def _build_filtered_query(self) -> str:
        """Construye query SQL con filtros aplicados"""
        
        # Obtener límite primero para aplicar TOP desde el inicio
        limit = self.limit_filter.get()
        top_clause = f"TOP ({limit})" if limit else "TOP (100)"
        
        # Query base con TOP
        query = f"""
            SELECT {top_clause}
                IT.LocalInvoiceId,
                IT.SiigoInvoiceNumber,
                IT.SentDate,
                IT.CustomerIdentification,
                IT.CUFE,
                IT.DianStatus,
                IT.PublicUrl,
                IT.Total
            FROM SiigoInvoiceTracking IT
            WHERE IT.SendStatus = 'Sent'
        """
        
        # Filtro por fecha desde
        date_from = self.date_from.get()
        if date_from:
            query += f"\n  AND IT.SentDate >= CONVERT(datetime, '{date_from}', 120)"
        
        # Filtro por fecha hasta
        date_to = self.date_to.get()
        if date_to:
            query += f"\n  AND IT.SentDate <= CONVERT(datetime, '{date_to} 23:59:59', 120)"
        
        # Filtro por estado DIAN
        status = self.status_filter.get()
        if status == "Aprobadas":
            query += "\n  AND IT.DianStatus = 'Accepted'"
        elif status == "Pendientes":
            query += "\n  AND (IT.DianStatus IS NULL OR IT.DianStatus NOT IN ('Accepted', 'Rejected'))"
        elif status == "Rechazadas":
            query += "\n  AND IT.DianStatus = 'Rejected'"
        
        # Filtro por cliente (con escape para prevenir SQL injection)
        client_search = self.client_search.get().strip()
        if client_search:
            # Escapar comillas simples
            client_search_safe = client_search.replace("'", "''")
            query += f"\n  AND IT.CustomerIdentification LIKE '%{client_search_safe}%'"
        
        # Ordenar (ahora SÍ se puede porque tenemos TOP)
        query += "\nORDER BY IT.SentDate DESC"
        
        return query
    
    def _update_stats(self, total, approved, pending, rejected, total_amount):
        """Actualiza estadísticas en el footer"""
        stats_text = (
            f"📊 Mostrando {total} facturas | "
            f"✓ Aprobadas: {approved} | "
            f"⏳ Pendientes: {pending} | "
            f"✗ Rechazadas: {rejected} | "
            f"💰 Total: ${total_amount:,.0f}"
        )
        self.stats_label.configure(text=stats_text)
    
    def _clear_filters(self):
        """Limpia todos los filtros"""
        default_from = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        self.date_from.delete(0, 'end')
        self.date_from.insert(0, default_from)
        
        self.date_to.delete(0, 'end')
        self.date_to.insert(0, datetime.now().strftime('%Y-%m-%d'))
        
        self.status_filter.set("Todos")
        self.limit_filter.set("100")
        
        self.client_search.delete(0, 'end')
        
        self.load_history()
    
    def _on_double_click(self, event):
        """Handler de doble click"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            column = self.tree.identify_column(event.x)
            if column == '#8':  # Columna URL
                self._open_url()
    
    def _show_context_menu(self, event):
        """Muestra menú contextual"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            item = self.tree.identify_row(event.y)
            if item:
                self.tree.selection_set(item)
                self.context_menu.post(event.x_root, event.y_root)
    
    def _copy_url(self):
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
            messagebox.showinfo("✓ Copiado", "URL copiada al portapapeles")
        else:
            messagebox.showwarning("Sin URL", "Esta factura no tiene URL disponible")
    
    def _open_url(self):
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
    
    def _show_details(self):
        """Muestra detalles completos de la factura seleccionada"""
        selection = self.tree.selection()
        if not selection:
            return
        
        values = self.tree.item(selection[0])['values']
        if not values:
            return
        
        # Construir mensaje con detalles
        details = f"""╔═══════════════════════════════════════╗
║     DETALLES DE FACTURA               ║
╚═══════════════════════════════════════╝

📄 Factura Local:  {values[0]}
🔖 Factura Siigo:  {values[1]}
📅 Fecha:          {values[2]}
👤 Cliente (NIT):  {values[3]}
💰 Total:          {values[4]}
🔐 Estado DIAN:    {values[6]}

🔗 URL Factura:
{self.url_data.get(values[0], 'No disponible')}

📋 CUFE Completo:
"""
        
        # Buscar CUFE completo en BD
        try:
            conn = SQLConnection()
            query = """
                SELECT CUFE 
                FROM SiigoInvoiceTracking 
                WHERE LocalInvoiceId = ?
            """
            result = conn.execute_query(query, (values[0],))
            if result and result[0].get('CUFE'):
                details += result[0]['CUFE']
            else:
                details += "No disponible"
        except Exception as e:
            details += f"Error consultando CUFE: {str(e)}"
        
        messagebox.showinfo("Detalles de Factura", details)
    
    @staticmethod
    def _format_datetime(dt_value) -> str:
        """Formatea datetime para mostrar"""
        if not dt_value:
            return ""
        
        if isinstance(dt_value, datetime):
            return dt_value.strftime('%Y-%m-%d %H:%M')
        
        return str(dt_value)[:16]