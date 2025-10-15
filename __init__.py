# ============================================
# database/__init__.py
# ============================================
"""Módulo de conexión a base de datos."""
from .sql_connection import SQLConnection, get_pending_invoices

__all__ = ['SQLConnection', 'get_pending_invoices']


# ============================================
# gui/__init__.py
# ============================================
"""Módulo de interfaz gráfica."""
from .main_window import MainWindow

__all__ = ['MainWindow']


# ============================================
# models/__init__.py
# ============================================
"""Modelos de datos (para uso futuro)."""
__all__ = []