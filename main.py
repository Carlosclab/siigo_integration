#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Siigo Integration - Launcher principal
Ejecutar desde la raíz del proyecto: python main.py
"""

import sys
from pathlib import Path

# Asegurar que la raíz del proyecto está en sys.path
project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from gui.main_window import main

if __name__ == "__main__":
    main()