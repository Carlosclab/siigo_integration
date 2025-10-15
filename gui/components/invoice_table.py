#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Componente: Tabla de facturas pendientes de envío
"""

import customtkinter as ctk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
from configparser import ConfigParser
from typing import Callable, List

from database.sql_connection import SQLConnection
from gui.utils.styles import Colors, get_treeview_style


class InvoiceTableFrame(ctk.CTkFrame):
    """
    Tab de facturas para enviar.
    
    Responsabilidades:
    - Mostrar facturas pendientes
    - Filtrar por fecha
    - Selección múltiple
    - Callbacks para envío masivo/individual
    
    Futuro: Agregar funcionalidad de descarte aquí
    """
    
    def __init__(
        self, 
        parent, 
        on_send_callback: Callable[[List[str]], None] = None,
        on_send_all_callback: Callable[[], None] = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        
        self.on_send_callback = on_send_callback
        self.on_send_all_callback = on_send_all_callback
        
        self._build_ui()
        self.load_invoices()
    
    def _build_ui(self):
        """Construye la interfaz del componente"""
        # Header con título y botones
        self._create_header()
        
        # Tabla de facturas
        self._create_table()
        
        # Footer con info de selección
        self._create_footer()
    
    def _create_header(self):
        """Header: Título, filtros y botones de acción"""
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 5))
        
        # Título
        ctk.CTkLabel(
            header, 
            text="📄 Facturas para Enviar",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")
        
        # Botón Enviar Todo
        ctk.CTkButton(
            header,
            text="📤 Enviar TODO el Lote",
            fg_color=Colors.DANGER,
            hover_color=Colors.DANGER_HOVER,
            width=150,
            command=self.on_send_all_callback
        ).pack(side="right", padx=(10, 0))
        
        # Filtros de fecha
        self._create_filters(header)
    
    def _create_filters(self, parent):
        """Panel de filtros por fecha"""
        filter_frame = ctk.CTkFrame(parent, fg_color="transparent")
        filter_frame.pack(side="right")
        
        ctk.CTkLabel(filter_frame, text="Desde:").pack(side="left", padx=(0, 5))
        
        self.date_from = ctk.CTkEntry(filter_frame, width=100)
        default_date = (datetime.now() - timedelta(days=11)).strftime('%Y-%m-%d')
        self.date_from.insert(0, default_date)
        self.date_from.pack(side="left", padx=(0, 10))
        
        ctk.CTkButton(
            filter_frame,
            text="Actualizar",
            width=80,
            command=self.load_invoices
        ).pack(side="left")
    
    def _create_table(self):
        """Tabla principal con facturas"""
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Scrollbar
        y_scroll = ctk.CTkScrollbar(table_frame, orientation="vertical")
        y_scroll.pack(side="right", fill="y")
        
        # Aplicar estilo
        get_treeview_style()
        
        # Treeview
        self.tree = ttk.Treeview(
            table_frame,
            columns=("numero", "fecha", "cliente", "total", "estado"),
            show="tree headings",
            selectmode="extended",
            yscrollcommand=y_scroll.set
        )
        
        # Configurar columnas
        self.tree.column("#0", width=0, stretch=False)
        self.tree.column("numero", width=120, anchor="center")
        self.tree.column("fecha", width=100, anchor="center")
        self.tree.column("cliente", width=350, anchor="w")
        self.tree.column("total", width=120, anchor="e")
        self.tree.column("estado", width=100, anchor="center")
        
        # Headers
        self.tree.heading("numero", text="Nro. Documento")
        self.tree.heading("fecha", text="Fecha")
        self.tree.heading("cliente", text="Cliente")
        self.tree.heading("total", text="Total")
        self.tree.heading("estado", text="Estado")
        
        y_scroll.configure(command=self.tree.yview)
        self.tree.pack(fill="both", expand=True)
        
        # Bind eventos
        self.tree.bind("<<TreeviewSelect>>", self._on_selection_changed)
    
    def _create_footer(self):
        """Footer con contador de selección"""
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=10, pady=(5, 10))
        
        self.info_label = ctk.CTkLabel(
            footer,
            text="0 facturas seleccionadas | 0 total",
            font=ctk.CTkFont(size=12)
        )
        self.info_label.pack(side="left")
    
    def _on_selection_changed(self, event):
        """Handler de cambio de selección"""
        self._update_footer_info()
    
    def _update_footer_info(self):
        """Actualiza contador de selección"""
        selected = len(self.tree.selection())
        total = len(self.tree.get_children())
        self.info_label.configure(
            text=f"{selected} facturas seleccionadas | {total} total"
        )
    
    def load_invoices(self):
        """
        Carga facturas desde BD.
        Query centralizado - fácil modificar para agregar columna 'Descartado'.
        """
        try:
            # Limpiar tabla
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            # Leer cutoff date
            config = ConfigParser()
            config.read('config.ini', encoding='utf-8')
            cutoff_date = config.get('App', 'cutoff_date', fallback='2025-10-01')
            
            # Validar fecha from
            date_from = self.date_from.get()
            if date_from < cutoff_date:
                date_from = cutoff_date
                self.date_from.delete(0, 'end')
                self.date_from.insert(0, cutoff_date)
            
            # Query SQL
            # TODO: Agregar columna 'Descartado' cuando implementes esa feature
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
                AND NumeroD NOT IN (SELECT DocumentoSaint FROM sigmasiigolog)
                ORDER BY F.FechaE DESC, F.NumeroD DESC
            """
            
            conn = SQLConnection()
            invoices = conn.execute_query(query)
            
            # Poblar tabla
            for inv in invoices:
                fecha_str = self._format_date(inv.get("FechaE"))
                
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
            
            self._update_footer_info()
            
        except Exception as e:
            messagebox.showerror("Error", f"Error cargando facturas:\n{str(e)}")
    
    @staticmethod
    def _format_date(date_value) -> str:
        """Formatea fecha para mostrar"""
        if not date_value:
            return ""
        
        if isinstance(date_value, datetime):
            return date_value.strftime('%Y-%m-%d')
        
        return str(date_value)[:10]
    
    # ========================================
    # Public API para MainWindow
    # ========================================
    
    def get_selected_invoices(self) -> List[str]:
        """Retorna números de facturas seleccionadas"""
        selected = []
        for item in self.tree.selection():
            values = self.tree.item(item)['values']
            if values:
                selected.append(values[0])
        return selected
    
    def get_all_invoices(self) -> List[str]:
        """Retorna todos los números de facturas en la tabla"""
        all_invoices = []
        for item in self.tree.get_children():
            values = self.tree.item(item)['values']
            if values:
                all_invoices.append(values[0])
        return all_invoices
    
    # ========================================
    # Placeholder para futura funcionalidad
    # ========================================
    
    def discard_selected(self):
        """
        TODO: Implementar descarte de facturas.
        
        Lógica propuesta:
        1. Obtener selected invoices
        2. UPDATE en BD: estado -> 'Descartado'
        3. Reload tabla
        """
        pass