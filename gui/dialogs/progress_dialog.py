#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Progress Dialog - Barra de progreso thread-safe
"""

import customtkinter as ctk


class ProgressDialog(ctk.CTkToplevel):
    """
    Diálogo modal con progress bar para operaciones en lote.
    Thread-safe mediante self.after().
    """
    
    def __init__(self, parent, title: str = "Procesando", total: int = 0):
        super().__init__(parent)
        
        self.title(title)
        self.geometry("500x200")
        self.resizable(False, False)
        
        # Modal
        self.transient(parent)
        self.grab_set()
        
        # Centrar
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - 250
        y = (self.winfo_screenheight() // 2) - 100
        self.geometry(f"+{x}+{y}")
        
        self.total = total
        self.current = 0
        self.cancelled = False
        self._is_closing = False
        
        self._create_ui()
        self.protocol("WM_DELETE_WINDOW", self.cancel)
    
    def _create_ui(self):
        """Construye UI"""
        # Título
        self.title_label = ctk.CTkLabel(
            self,
            text="Iniciando...",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        self.title_label.pack(pady=(20, 10))
        
        # Status
        self.status_label = ctk.CTkLabel(
            self,
            text=f"0 / {self.total}",
            font=ctk.CTkFont(size=14)
        )
        self.status_label.pack(pady=5)
        
        # Progress bar
        self.progress_bar = ctk.CTkProgressBar(self, width=400)
        self.progress_bar.pack(pady=20)
        self.progress_bar.set(0)
        
        # Detalles
        self.detail_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="gray"
        )
        self.detail_label.pack(pady=5)
        
        # Botón cancelar
        self.cancel_btn = ctk.CTkButton(
            self,
            text="Cancelar",
            fg_color="#dc3545",
            hover_color="#c82333",
            width=120,
            command=self.cancel
        )
        self.cancel_btn.pack(pady=10)
    
    def update_progress(self, current: int, detail: str = ""):
        """Actualiza progreso (thread-safe)"""
        if self._is_closing:
            return
        
        def _update():
            if self._is_closing:
                return
            
            try:
                self.current = current
                progress = current / self.total if self.total > 0 else 0
                
                self.progress_bar.set(progress)
                self.status_label.configure(text=f"{current} / {self.total}")
                
                if detail:
                    self.detail_label.configure(text=f"Procesando: {detail}")
            except Exception as e:
                print(f"Error actualizando progreso: {e}")
        
        try:
            self.after(0, _update)
        except:
            pass
    
    def set_title(self, title: str):
        """Actualiza título (thread-safe)"""
        if self._is_closing:
            return
        
        def _set():
            if not self._is_closing:
                try:
                    self.title_label.configure(text=title)
                except:
                    pass
        
        try:
            self.after(0, _set)
        except:
            pass
    
    def cancel(self):
        """Marca como cancelado"""
        if self._is_closing:
            return
        
        self.cancelled = True
        try:
            self.cancel_btn.configure(state="disabled", text="Cancelando...")
        except:
            pass
    
    def is_cancelled(self) -> bool:
        """Verifica si fue cancelado"""
        return self.cancelled
    
    def close(self):
        """Cierra diálogo (thread-safe)"""
        if self._is_closing:
            return
        
        self._is_closing = True
        
        def _close():
            try:
                self.grab_release()
                self.destroy()
            except Exception as e:
                print(f"Error cerrando diálogo: {e}")
        
        try:
            self.after(100, _close)
        except:
            try:
                _close()
            except:
                pass