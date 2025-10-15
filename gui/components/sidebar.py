#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sidebar - Barra lateral de navegación y acciones rápidas
"""

import customtkinter as ctk
from configparser import ConfigParser
from typing import Optional, Callable


class Sidebar(ctk.CTkFrame):
    """
    Barra lateral con:
    - Branding
    - Botones de acción
    - Estado de configuración
    - Indicador de conexión
    """
    
    def __init__(
        self,
        parent,
        on_send_click: Callable,
        on_sync_click: Callable,
        on_config_click: Callable,
        on_force_send_click: Optional[Callable] = None,
        **kwargs
    ):
        super().__init__(parent, width=200, corner_radius=0, **kwargs)
        
        # Callbacks
        self.on_send_click = on_send_click
        self.on_sync_click = on_sync_click
        self.on_config_click = on_config_click
        self.on_force_send_click = on_force_send_click
        
        # Config
        self.config = ConfigParser()
        self.config.read('config.ini', encoding='utf-8')
        
        # Grid configuration
        self.grid_rowconfigure(10, weight=1)  # Spacer elástico
        
        # Build UI
        self._build_header()
        self._build_action_buttons()
        self._build_status_panel()
        self._build_config_button()
        self._build_connection_status()
    
    def _build_header(self):
        """Header con logo y nombre de empresa"""
        # Logo/Título
        ctk.CTkLabel(
            self,
            text="📊 Siigo Integration",
            font=ctk.CTkFont(size=18, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=(20, 10))
        
        # Nombre de empresa/sede
        sede = self.config.get('App', 'sede', fallback='Be Green')
        ctk.CTkLabel(
            self,
            text=sede,
            font=ctk.CTkFont(size=14),
            text_color="gray"
        ).grid(row=1, column=0, padx=20, pady=(0, 20))
    
    def _build_action_buttons(self):
        """Botones de acción principales"""
        # Botón principal: Enviar a Siigo
        ctk.CTkButton(
            self,
            text="📤 Enviar a Siigo",
            font=ctk.CTkFont(size=14),
            height=40,
            fg_color="#28a745",
            hover_color="#218838",
            command=self.on_send_click
        ).grid(row=2, column=0, padx=20, pady=10)
        
        # Botón: Sincronizar
        ctk.CTkButton(
            self,
            text="🔄 Sincronizar",
            font=ctk.CTkFont(size=14),
            height=40,
            command=self.on_sync_click
        ).grid(row=3, column=0, padx=20, pady=10)
        
        # Botón: Envío Forzado (nuevo)
        if self.on_force_send_click:
            ctk.CTkButton(
                self,
                text="🚀 Envío Forzado",
                font=ctk.CTkFont(size=14),
                height=40,
                fg_color="#dc3545",
                hover_color="#c82333",
                command=self.on_force_send_click
            ).grid(row=4, column=0, padx=20, pady=10)
    
    def _build_status_panel(self):
        """Panel de estado de configuración actual"""
        status_frame = ctk.CTkFrame(self)
        status_frame.grid(row=5, column=0, padx=20, pady=20, sticky="ew")
        
        # Header del panel
        ctk.CTkLabel(
            status_frame,
            text="Estado actual:",
            font=ctk.CTkFont(size=12, weight="bold")
        ).pack(anchor="w", padx=10, pady=(10, 5))
        
        # Labels de estado (se actualizarán dinámicamente)
        self.status_config_label = ctk.CTkLabel(
            status_frame,
            text="Cargando...",
            font=ctk.CTkFont(size=10),
            text_color="gray",
            justify="left"
        )
        self.status_config_label.pack(anchor="w", padx=10, pady=5)
        
        # Hint de configuración
        ctk.CTkLabel(
            status_frame,
            text="Cambiar en ⚙️ Configuración",
            font=ctk.CTkFont(size=9),
            text_color="gray"
        ).pack(anchor="w", padx=10, pady=(0, 10))
        
        # Actualizar estado inicial
        self.update_status()
    
    def _build_config_button(self):
        """Botón de configuración (abajo del sidebar)"""
        # Spacer
        ctk.CTkLabel(self, text="").grid(row=6, column=0, pady=10)
        
        # Botón Config
        ctk.CTkButton(
            self,
            text="⚙️ Configuración",
            fg_color="transparent",
            border_width=2,
            text_color=("gray10", "#DCE4EE"),
            command=self.on_config_click
        ).grid(row=7, column=0, padx=20, pady=10)
    
    def _build_connection_status(self):
        """Indicador de conexión (footer)"""
        status_footer = ctk.CTkFrame(self, fg_color="transparent")
        status_footer.grid(row=11, column=0, padx=20, pady=20, sticky="s")
        
        # Indicador de conexión
        self.connection_label = ctk.CTkLabel(
            status_footer,
            text="● Conectado",
            font=ctk.CTkFont(size=12),
            text_color="#28a745"
        )
        self.connection_label.pack()
        
        # Última sincronización
        self.sync_label = ctk.CTkLabel(
            status_footer,
            text="Últ. sync: Ahora",
            font=ctk.CTkFont(size=10),
            text_color="gray"
        )
        self.sync_label.pack()
    
    # ========================================
    # Métodos públicos para actualizar estado
    # ========================================
    
    def update_status(self):
        """Actualiza el panel de estado de configuración"""
        try:
            self.config.read('config.ini', encoding='utf-8')
            
            debug_mode = self.config.getboolean('App', 'debug_mode', fallback=True)
            auto_sync = self.config.getboolean('App', 'auto_sync', fallback=True)
            
            # Construir texto de estado
            debug_status = "🔧 Modo DEBUG" if debug_mode else "🚀 Modo PRODUCCIÓN"
            auto_sync_status = "✓ Auto-Sync activado" if auto_sync else "✗ Auto-Sync desactivado"
            
            status_text = f"{debug_status}\n{auto_sync_status}"
            
            # Actualizar label
            self.status_config_label.configure(text=status_text)
            
        except Exception as e:
            print(f"Error actualizando estado del sidebar: {e}")
            self.status_config_label.configure(text="⚠️ Error de config")
    
    def update_connection_status(self, connected: bool, error: str = ""):
        """
        Actualiza el indicador de conexión
        
        Args:
            connected: True si hay conexión, False si no
            error: Mensaje de error (opcional)
        """
        if connected:
            self.connection_label.configure(
                text="● Conectado",
                text_color="#28a745"
            )
            self.sync_label.configure(text="Últ. sync: Ahora")
        else:
            self.connection_label.configure(
                text="● Desconectado",
                text_color="#dc3545"
            )
            error_short = error[:20] + "..." if len(error) > 20 else error
            self.sync_label.configure(text=f"Error: {error_short}")
    
    def update_sync_time(self, time_text: str = "Ahora"):
        """
        Actualiza el texto de última sincronización
        
        Args:
            time_text: Texto a mostrar (ej: "Ahora", "Hace 5 min")
        """
        self.sync_label.configure(text=f"Últ. sync: {time_text}")


# ========================================
# Testing standalone
# ========================================

if __name__ == "__main__":
    """Test del sidebar de forma aislada"""
    
    def dummy_callback():
        print("Botón presionado")
    
    # Crear ventana de prueba
    root = ctk.CTk()
    root.title("Test Sidebar")
    root.geometry("250x800")
    
    # Crear sidebar
    sidebar = Sidebar(
        root,
        on_send_click=lambda: print("📤 Enviar"),
        on_sync_click=lambda: print("🔄 Sincronizar"),
        on_config_click=lambda: print("⚙️ Configuración"),
        on_force_send_click=lambda: print("🚀 Envío Forzado")
    )
    sidebar.pack(fill="both", expand=True)
    
    # Simular cambios de estado
    def test_states():
        import time
        time.sleep(2)
        print("Probando estado desconectado...")
        sidebar.update_connection_status(False, "Error de conexión a BD")
        
        time.sleep(3)
        print("Probando estado conectado...")
        sidebar.update_connection_status(True)
    
    import threading
    threading.Thread(target=test_states, daemon=True).start()
    
    root.mainloop()