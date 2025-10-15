#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ventana principal - Orquestador de componentes
"""

import sys
from pathlib import Path

# Fix imports: Asegurar que la raíz esté en sys.path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import customtkinter as ctk
from tkinter import messagebox
import threading
from configparser import ConfigParser

from invoice_generator import InvoiceJSONGenerator
from gui.utils.styles import init_theme
from gui.components.sidebar import Sidebar
from gui.components.invoice_table import InvoiceTableFrame
from gui.components.error_viewer import ErrorViewerFrame
from gui.components.historial import HistorialFrame
from gui.components.config_panel import ConfigFrame
from gui.dialogs.progress_dialog import ProgressDialog


class MainWindow(ctk.CTk):
    """Ventana principal - Orquestador"""
    
    def __init__(self):
        super().__init__()
        
        init_theme()
        
        self.title("Siigo Integration - Facturación Electrónica DIAN")
        self.geometry("1400x900")
        
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        
        self.json_generator = InvoiceJSONGenerator()
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        
        self._build_ui()
        self._check_connections()
    
    def _build_ui(self):
        """Ensambla componentes"""
        # Sidebar
        self.sidebar = Sidebar(
            self,
            on_send_click=self.send_invoices,
            on_sync_click=self.sync_data,
            on_config_click=self.open_config,
            on_force_send_click=self.open_force_send_dialog  # NUEVO
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        
        # Área principal con tabs
        self.main_area = ctk.CTkTabview(self, width=850)
        self.main_area.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        
        # Tabs
        self.main_area.add("Enviar Facturas")
        self.main_area.add("Errores")
        self.main_area.add("Historial")
        
        # Componentes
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
    
    def _check_connections(self):
        """Verifica conexiones al inicio"""
        try:
            from database.sql_connection import SQLConnection
            conn = SQLConnection()
            conn.execute_query("SELECT 1")
            self.sidebar.update_connection_status(True)
        except Exception as e:
            self.sidebar.update_connection_status(False, str(e))
    
    # ========================================
    # Handlers
    # ========================================
    
    def send_invoices(self):
        """Envía facturas seleccionadas"""
        selected = self.invoice_table.get_selected_invoices()
        if not selected:
            messagebox.showwarning("Advertencia", "Selecciona al menos una factura")
            return
        self._process_invoices(selected)
    
    def send_all_invoices(self):
        """Envía todas las facturas"""
        all_invoices = self.invoice_table.get_all_invoices()
        if not all_invoices:
            messagebox.showinfo("Info", "No hay facturas pendientes")
            return
        
        self.config.read('config.ini', encoding='utf-8')
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        mode_text = "DEBUG" if debug_mode else "PRODUCCIÓN"
        
        confirm = messagebox.askyesno(
            "⚠️ CONFIRMAR",
            f"¿Procesar {len(all_invoices)} facturas?\nModo: {mode_text}"
        )
        
        if confirm:
            self._process_invoices(all_invoices)
    
    def retry_failed_invoices(self, invoice_numbers):
        """Reintenta facturas fallidas"""
        if not invoice_numbers:
            return
        
        confirm = messagebox.askyesno(
            "Reintentar",
            f"¿Reintentar {len(invoice_numbers)} factura(s)?"
        )
        
        if confirm:
            self._process_invoices(invoice_numbers)
    
    def update_invoice_statuses(self):
        """Actualiza estado DIAN de facturas enviadas"""
        confirm = messagebox.askyesno(
            "Actualizar Estados",
            "¿Consultar el estado actual de todas las facturas\n"
            "enviadas a Siigo?\n\n"
            "Este proceso puede tardar varios segundos."
        )
        
        if not confirm:
            return
        
        # Obtener total de facturas a actualizar
        try:
            from database.sql_connection import SQLConnection
            conn = SQLConnection()
            count_query = """
                SELECT COUNT(*) as total 
                FROM SiigoInvoiceTracking 
                WHERE SendStatus = 'Sent'
                AND SiigoInvoiceId IS NOT NULL
            """
            result = conn.execute_query(count_query)
            total = result[0]['total'] if result else 0
        except Exception as e:
            messagebox.showerror("Error", f"Error consultando facturas:\n{str(e)}")
            return
        
        if total == 0:
            messagebox.showinfo("Info", "No hay facturas enviadas para actualizar")
            return
        
        # Crear progress dialog
        from gui.dialogs.progress_dialog import ProgressDialog
        progress = ProgressDialog(
            self,
            title="Actualizando Estados DIAN",
            total=total
        )
        
        def update():
            try:
                print("\n🔄 Iniciando actualización de estados DIAN...")
                
                # Callback de progreso
                def progress_callback(current, invoice_num):
                    if progress.is_cancelled():
                        return False
                    progress.update_progress(current, detail=invoice_num)
                    return True
                
                # Ejecutar actualización
                result = self.json_generator.update_invoice_statuses_with_progress(progress_callback)
                
                # Construir mensaje de resultado
                msg = f"✅ Actualización completada\n\n"
                msg += f"📊 Total consultadas: {result['total']}\n"
                msg += f"✓ Actualizadas: {result['updated']}\n"
                msg += f"✗ Errores: {result['errors']}\n\n"
                
                if result['updated'] > 0:
                    msg += "💡 Los cambios se verán reflejados al recargar el historial"
                
                if progress.is_cancelled():
                    msg = f"⚠️ ACTUALIZACIÓN CANCELADA\n\n{msg}"
                
                # Cerrar progress
                progress.close()
                
                # Mostrar resultado
                self.after(300, lambda: messagebox.showinfo("Estados Actualizados", msg))
                
                # Recargar historial automáticamente
                self.after(400, self.historial.load_history)
            
            except Exception as e:
                import traceback
                print(f"❌ Error en actualización DIAN:")
                print(traceback.format_exc())
                progress.close()
                self.after(300, lambda: messagebox.showerror(
                    "Error", 
                    f"Error actualizando estados:\n\n{str(e)}"
                ))
        
        # Ejecutar en thread
        import threading
        threading.Thread(target=update, daemon=True).start()
    
    def sync_data(self):
        """Sincronización manual"""
        messagebox.showinfo("Info", "El sistema auto-sincroniza automáticamente")
    
    def open_config(self):
        """Abre ventana de configuración"""
        config_window = ctk.CTkToplevel(self)
        config_window.title("Configuración")
        config_window.geometry("900x750")
        
        config_frame = ConfigFrame(
            config_window,
            on_save_callback=self._on_config_saved
        )
        config_frame.pack(fill="both", expand=True, padx=10, pady=10)
    
    def open_force_send_dialog(self):
        """Abre diálogo de envío forzado"""
        from gui.dialogs.force_send_dialog import ForceSendDialog
        
        dialog = ForceSendDialog(
            self,
            invoice_generator=self.json_generator,
            on_success=self._on_force_send_success
        )
    
    def _on_config_saved(self):
        """Callback al guardar config"""
        self.config.read('config.ini', encoding='utf-8')
        self.sidebar.update_status()
    
    def _on_force_send_success(self):
        """Callback cuando envío forzado es exitoso"""
        # Recargar tablas
        self.invoice_table.load_invoices()
        self.error_viewer.load_errors()
        self.historial.load_history()
    
    # ========================================
    # Procesamiento (threading)
    # ========================================
    
    def _process_invoices(self, invoice_numbers):
        """Procesa lote en thread separado"""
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
                if hasattr(self.json_generator, 'auto_sync_enabled'):
                    self.json_generator.auto_sync_enabled = auto_sync
                
                success_count = 0
                failed_count = 0
                
                for idx, invoice_num in enumerate(invoice_numbers, 1):
                    if progress.is_cancelled():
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
                
                msg = f"✅ Exitosas: {success_count}\n❌ Fallidas: {failed_count}"
                
                if progress.is_cancelled():
                    msg = f"⚠️ CANCELADO\n\n{msg}"
                
                progress.close()
                
                self.after(300, lambda: messagebox.showinfo("Resultado", msg))
                self.after(400, self.invoice_table.load_invoices)
                self.after(400, self.error_viewer.load_errors)
                self.after(400, self.historial.load_history)
                
            except Exception as e:
                import traceback
                print(traceback.format_exc())
                progress.close()
                self.after(300, lambda: messagebox.showerror("Error", str(e)))
        
        threading.Thread(target=process, daemon=True).start()


def main():
    """Punto de entrada"""
    app = MainWindow()
    app.mainloop()


if __name__ == "__main__":
    main()