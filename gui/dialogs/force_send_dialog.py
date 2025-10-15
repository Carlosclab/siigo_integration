#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Diálogo para envío forzado de facturas por NumeroD
Permite buscar, validar y enviar facturas individuales manualmente
"""

import customtkinter as ctk
from tkinter import messagebox
import threading
from typing import Optional, Dict, Callable
from configparser import ConfigParser


class ForceSendDialog(ctk.CTkToplevel):
    """
    Diálogo modal para envío forzado de una factura específica.
    
    Workflow:
    1. Ingreso de NumeroD
    2. Validación y preview de datos
    3. Confirmación y envío
    """
    
    def __init__(
        self, 
        parent,
        invoice_generator,
        on_success: Optional[Callable] = None
    ):
        super().__init__(parent)
        
        self.invoice_generator = invoice_generator
        self.on_success = on_success
        
        # Config
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        
        # State
        self.invoice_data: Optional[Dict] = None
        self.validation_result: Optional[Dict] = None
        
        # UI Setup
        self._setup_window()
        self._build_ui()
        
    def _setup_window(self):
        """Configuración inicial de la ventana"""
        self.title("🚀 Envío Forzado de Factura")
        self.geometry("700x670")
        self.resizable(False, False)
        
        # Modal
        self.transient(self.master)
        self.grab_set()
        
        # Centrar
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (700 // 2)
        y = (self.winfo_screenheight() // 2) - (650 // 2)
        self.geometry(f"+{x}+{y}")
        
    def _build_ui(self):
        """Construye la interfaz"""
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))
        
        ctk.CTkLabel(
            header,
            text="🚀 Envío Forzado de Factura",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w")
        
        ctk.CTkLabel(
            header,
            text="Enviar una factura específica directamente al API de Siigo",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        ).pack(anchor="w", pady=(5, 0))
        
        # === SECCIÓN 1: BÚSQUEDA ===
        search_frame = ctk.CTkFrame(self)
        search_frame.pack(fill="x", padx=20, pady=10)
        
        ctk.CTkLabel(
            search_frame,
            text="Número de Documento:",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        input_row = ctk.CTkFrame(search_frame, fg_color="transparent")
        input_row.pack(fill="x", padx=10, pady=(0, 10))
        
        self.numero_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Ej: V00140111",
            font=ctk.CTkFont(size=14),
            height=40
        )
        self.numero_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.numero_entry.bind("<Return>", lambda e: self._search_invoice())
        
        self.search_btn = ctk.CTkButton(
            input_row,
            text="🔍 Buscar",
            command=self._search_invoice,
            width=120,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold")
        )
        self.search_btn.pack(side="left")
        
        # === SECCIÓN 2: PREVIEW DE DATOS ===
        self.preview_frame = ctk.CTkFrame(self)
        self.preview_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        ctk.CTkLabel(
            self.preview_frame,
            text="📋 Datos de la Factura",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        # Textbox para mostrar info
        self.info_textbox = ctk.CTkTextbox(
            self.preview_frame,
            height=250,
            font=ctk.CTkFont(size=12),
            wrap="word"
        )
        self.info_textbox.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.info_textbox.configure(state="disabled")
        
        # Mostrar mensaje inicial
        self._show_initial_message()
        
        # === SECCIÓN 3: OPCIONES DE ENVÍO ===
        options_frame = ctk.CTkFrame(self)
        options_frame.pack(fill="x", padx=20, pady=10)
        
        self.force_checkbox = ctk.CTkCheckBox(
            options_frame,
            text="Forzar reenvío (incluso si ya fue enviada)",
            font=ctk.CTkFont(size=12)
        )
        self.force_checkbox.pack(anchor="w", padx=10, pady=10)
        self.force_checkbox.configure(state="disabled")
        
        self.auto_sync_checkbox = ctk.CTkCheckBox(
            options_frame,
            text="Auto-sincronizar clientes/productos faltantes",
            font=ctk.CTkFont(size=12)
        )
        self.auto_sync_checkbox.pack(anchor="w", padx=10, pady=(0, 10))
        self.auto_sync_checkbox.select()  # Activado por defecto
        self.auto_sync_checkbox.configure(state="disabled")
        
        # === FOOTER: BOTONES ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=20, pady=(0, 20))
        
        self.send_btn = ctk.CTkButton(
            footer,
            text="📤 Enviar a Siigo",
            command=self._send_invoice,
            fg_color="#28a745",
            hover_color="#218838",
            width=150,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            state="disabled"
        )
        self.send_btn.pack(side="right", padx=(10, 0))
        
        ctk.CTkButton(
            footer,
            text="Cancelar",
            command=self.destroy,
            fg_color="gray",
            hover_color="darkgray",
            width=120,
            height=40
        ).pack(side="right")
        
    def _show_initial_message(self):
        """Muestra mensaje inicial en el textbox"""
        self.info_textbox.configure(state="normal")
        self.info_textbox.delete("1.0", "end")
        self.info_textbox.insert("1.0", 
            "🔍 Ingresa el número de documento y presiona 'Buscar'\n\n"
            "Se validará:\n"
            "  • Existencia de la factura\n"
            "  • Cliente sincronizado\n"
            "  • Productos sincronizados\n"
            "  • Datos completos para el API\n\n"
            "Luego podrás revisar y confirmar el envío."
        )
        self.info_textbox.configure(state="disabled")
        
    def _search_invoice(self):
        """Busca y valida la factura"""
        numero_d = self.numero_entry.get().strip()
        
        if not numero_d:
            messagebox.showwarning("Advertencia", "Ingresa un número de documento")
            return
        
        # Deshabilitar controles
        self.search_btn.configure(state="disabled", text="🔍 Buscando...")
        self.send_btn.configure(state="disabled")
        
        def search():
            try:
                # 1. Validar existencia y obtener datos
                self.invoice_data = self.invoice_generator.get_invoice_data(numero_d)
                
                if not self.invoice_data:
                    self.after(0, lambda: self._show_error(
                        f"❌ Factura '{numero_d}' no encontrada en la base de datos"
                    ))
                    return
                
                # 2. Validar que esté lista (con auto-sync si está habilitado)
                auto_sync = self.auto_sync_checkbox.get() == 1
                self.validation_result = self.invoice_generator.validate_invoice_ready(
                    numero_d,
                    auto_sync=auto_sync
                )
                
                # 3. Mostrar resultado
                self.after(0, self._display_invoice_info)
                
            except Exception as e:
                import traceback
                error_msg = f"Error buscando factura:\n\n{str(e)}"
                print(traceback.format_exc())
                self.after(0, lambda: self._show_error(error_msg))
            
            finally:
                self.after(0, lambda: self.search_btn.configure(
                    state="normal",
                    text="🔍 Buscar"
                ))
        
        threading.Thread(target=search, daemon=True).start()
        
    def _display_invoice_info(self):
        """Muestra información de la factura validada"""
        if not self.invoice_data or not self.validation_result:
            return
        
        header = self.invoice_data['header']
        items = self.invoice_data['items']
        total = self.invoice_data['total']
        validation = self.validation_result
        
        # Construir mensaje
        info = "╔═══════════════════════════════════════════╗\n"
        info += "║        INFORMACIÓN DE LA FACTURA          ║\n"
        info += "╚═══════════════════════════════════════════╝\n\n"
        
        # Datos básicos
        info += f"📄 Documento: {self.invoice_data['invoice_number']}\n"
        info += f"📅 Fecha: {header['date']}\n"
        info += f"💰 Total: ${total:,.2f}\n\n"
        
        # Cliente
        info += "👤 CLIENTE:\n"
        info += f"  • Nombre: {header['customer_name']}\n"
        info += f"  • Identificación: {header['customer_identification']}\n"
        info += f"  • Tipo: {header['customer_person_type']}\n"
        info += f"  • Email: {header.get('customer_email', 'No registrado')}\n"
        info += f"  • Teléfono: {header.get('customer_phone', 'No registrado')}\n\n"
        
        # Items
        info += f"📦 ITEMS ({len(items)}):\n"
        for idx, item in enumerate(items[:5], 1):  # Mostrar máximo 5
            info += f"  {idx}. {item['code']} - Cant: {item['quantity']} - ${item['price']:,.2f}\n"
        
        if len(items) > 5:
            info += f"  ... y {len(items) - 5} más\n"
        
        info += "\n"
        
        # Validación
        info += "╔═══════════════════════════════════════════╗\n"
        info += "║           ESTADO DE VALIDACIÓN            ║\n"
        info += "╚═══════════════════════════════════════════╝\n\n"
        
        if validation['is_valid']:
            info += "✅ VALIDACIÓN EXITOSA\n"
            info += "   La factura está lista para enviar.\n\n"
        else:
            info += "⚠️ VALIDACIÓN CON ERRORES\n\n"
            for error in validation['errors']:
                info += f"   ❌ {error}\n"
            info += "\n"
        
        # Auto-sync realizado
        if validation.get('auto_synced'):
            info += "🔄 AUTO-SINCRONIZACIÓN REALIZADA:\n"
            for sync_msg in validation['auto_synced']:
                info += f"   ✅ {sync_msg}\n"
            info += "\n"
        
        # Advertencias
        if validation.get('warnings'):
            info += "⚠️ ADVERTENCIAS:\n"
            for warning in validation['warnings']:
                info += f"   • {warning}\n"
            info += "\n"
        
        # Mostrar en textbox
        self.info_textbox.configure(state="normal")
        self.info_textbox.delete("1.0", "end")
        self.info_textbox.insert("1.0", info)
        self.info_textbox.configure(state="disabled")
        
        # Habilitar controles
        self.force_checkbox.configure(state="normal")
        self.auto_sync_checkbox.configure(state="normal")
        
        # Habilitar botón enviar solo si es válida O si force está activado
        if validation['is_valid']:
            self.send_btn.configure(state="normal")
        else:
            # Si hay errores, solo permitir envío forzado
            self.force_checkbox.configure(
                command=lambda: self.send_btn.configure(
                    state="normal" if self.force_checkbox.get() == 1 else "disabled"
                )
            )
        
    def _show_error(self, message: str):
        """Muestra mensaje de error"""
        self.info_textbox.configure(state="normal")
        self.info_textbox.delete("1.0", "end")
        self.info_textbox.insert("1.0", message)
        self.info_textbox.configure(state="disabled")
        
        self.send_btn.configure(state="disabled")
        
    def _send_invoice(self):
        """Envía la factura al API"""
        if not self.invoice_data:
            return
        
        numero_d = self.invoice_data['invoice_number']
        force_send = self.force_checkbox.get() == 1
        
        # Confirmar
        debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
        mode_text = "🔧 DEBUG (solo JSON)" if debug_mode else "🚀 PRODUCCIÓN (enviar a Siigo)"
        
        confirm_msg = f"¿Enviar factura {numero_d}?\n\n"
        confirm_msg += f"Modo: {mode_text}\n"
        
        if force_send:
            confirm_msg += "\n⚠️ Envío FORZADO activado"
        
        if not messagebox.askyesno("Confirmar Envío", confirm_msg):
            return
        
        # Deshabilitar controles
        self.send_btn.configure(state="disabled", text="📤 Enviando...")
        self.search_btn.configure(state="disabled")
        self.force_checkbox.configure(state="disabled")
        
        def send():
            try:
                # Enviar factura
                result = self.invoice_generator.generate_invoice_json(
                    numero_d,
                    debug_mode=debug_mode,
                    auto_sync=self.auto_sync_checkbox.get() == 1
                )
                
                # Mostrar resultado
                if result['success']:
                    msg = f"✅ Factura {numero_d} procesada exitosamente\n\n"
                    
                    if debug_mode:
                        msg += f"📁 JSON guardado en:\n{result.get('file_path', 'N/A')}"
                    else:
                        msg += f"📄 Factura Siigo: {result.get('siigo_invoice_number', 'N/A')}\n"
                        msg += f"🔐 CUFE: {result.get('cufe', 'N/A')[:30]}..."
                    
                    self.after(0, lambda: messagebox.showinfo("Éxito", msg))
                    
                    # Callback de éxito
                    if self.on_success:
                        self.after(0, self.on_success)
                    
                    self.after(0, self.destroy)
                else:
                    error_msg = result.get('error', {}).get('message', 'Error desconocido')
                    self.after(0, lambda: messagebox.showerror(
                        "Error",
                        f"❌ Error enviando factura:\n\n{error_msg}"
                    ))
                    
                    # Re-habilitar controles
                    self.after(0, lambda: self.send_btn.configure(
                        state="normal",
                        text="📤 Enviar a Siigo"
                    ))
                    self.after(0, lambda: self.search_btn.configure(state="normal"))
                    self.after(0, lambda: self.force_checkbox.configure(state="normal"))
                
            except Exception as e:
                import traceback
                error_msg = f"Excepción no controlada:\n\n{str(e)}"
                print(traceback.format_exc())
                self.after(0, lambda: messagebox.showerror("Error", error_msg))
                
                # Re-habilitar controles
                self.after(0, lambda: self.send_btn.configure(
                    state="normal",
                    text="📤 Enviar a Siigo"
                ))
                self.after(0, lambda: self.search_btn.configure(state="normal"))
        
        threading.Thread(target=send, daemon=True).start()