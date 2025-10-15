#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estilos y configuración de tema centralizada
"""

import customtkinter as ctk
from tkinter import ttk


def init_theme():
    """Inicializa tema global de la aplicación"""
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


def get_treeview_style() -> ttk.Style:
    """
    Retorna estilo configurado para Treeview.
    Reutilizable en todos los componentes.
    """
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
    return style


# Paleta de colores común
class Colors:
    SUCCESS = "#28a745"
    SUCCESS_HOVER = "#218838"
    
    DANGER = "#dc3545"
    DANGER_HOVER = "#c82333"
    
    INFO = "#17a2b8"
    INFO_HOVER = "#117a8b"
    
    WARNING = "#ffc107"
    
    GRAY = "gray"
    DARK_BG = "#2b2b2b"


# Fuentes comunes
class Fonts:
    TITLE = ("", 20, "bold")
    SUBTITLE = ("", 16, "bold")
    NORMAL = ("", 14)
    SMALL = ("", 12)
    TINY = ("", 10)