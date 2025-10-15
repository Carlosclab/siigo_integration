#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Componentes principales de la UI
"""

from .invoice_table import InvoiceTableFrame
from .error_viewer import ErrorViewerFrame
from .historial import HistorialFrame
from .config_panel import ConfigFrame
from .sidebar import Sidebar

__all__ = [
    'InvoiceTableFrame',
    'ErrorViewerFrame',
    'HistorialFrame',
    'ConfigFrame',
    'Sidebar',
]