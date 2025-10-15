"""
Módulo de conexión a SQL Server usando pyodbc.
Soporta Windows Authentication y SQL Authentication.
"""
import pyodbc
from typing import Optional, List, Tuple, Dict, Any
from configparser import ConfigParser
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SQLConnection:
    """Gestor de conexión a SQL Server."""
    
    def __init__(self, config_path: str = "config.ini"):
        self.config_path = Path(config_path)
        self.connection: Optional[pyodbc.Connection] = None
        self._load_config()
    
    def _load_config(self) -> None:
        """Carga configuración desde config.ini."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config file not found: {self.config_path}")
        
        config = ConfigParser()
        config.read(self.config_path)
        
        self.server = config.get('Database', 'server')
        self.database = config.get('Database', 'database')
        self.username = config.get('Database', 'username', fallback=None)
        self.password = config.get('Database', 'password', fallback=None)
        self.use_windows_auth = config.getboolean('Database', 'use_windows_auth', fallback=True)
    
    def connect(self) -> pyodbc.Connection:
        """Establece conexión a SQL Server."""
        try:
            if self.use_windows_auth:
                # Windows Authentication
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.server};"
                    f"DATABASE={self.database};"
                    f"Trusted_Connection=yes;"
                )
            else:
                # SQL Authentication
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.server};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                )
            
            self.connection = pyodbc.connect(conn_str, timeout=10)
            logger.info(f"✓ Connected to {self.server}/{self.database}")
            return self.connection
        
        except pyodbc.Error as e:
            logger.error(f"✗ Connection failed: {e}")
            raise
    
    def healthcheck(self) -> bool:
        """Verifica que la conexión esté activa."""
        try:
            if not self.connection:
                self.connect()
            
            cursor = self.connection.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            return True
        
        except Exception as e:
            logger.error(f"Healthcheck failed: {e}")
            return False
    
    def execute_query(self, query: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]:
        """
        Ejecuta query SELECT y retorna resultados como lista de diccionarios.
        
        CAMBIO CRÍTICO: Ahora retorna List[Dict] en lugar de List[pyodbc.Row]
        para que funcione con .get() en la interfaz.
        """
        if not self.connection:
            self.connect()
        
        cursor = self.connection.cursor()
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            # Obtener nombres de columnas
            columns = [column[0] for column in cursor.description]
            
            # Convertir pyodbc.Row a dict
            results = []
            for row in cursor.fetchall():
                row_dict = dict(zip(columns, row))
                results.append(row_dict)
            
            return results
        
        finally:
            cursor.close()
    
    def execute_non_query(self, query: str, params: Optional[Tuple] = None) -> int:
        """Ejecuta INSERT/UPDATE/DELETE y retorna filas afectadas."""
        if not self.connection:
            self.connect()
        
        cursor = self.connection.cursor()
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            self.connection.commit()
            return cursor.rowcount
        
        except Exception as e:
            self.connection.rollback()
            logger.error(f"Query execution failed: {e}")
            raise
        
        finally:
            cursor.close()
    
    def close(self) -> None:
        """Cierra la conexión."""
        if self.connection:
            self.connection.close()
            logger.info("Connection closed")
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# ============================================
# Queries específicas del negocio
# ============================================

def get_pending_invoices(conn: SQLConnection, days: int = 7, limit: int = 100) -> List[dict]:
    """
    Obtiene facturas pendientes de envío a Siigo.
    
    Returns:
        Lista de diccionarios con estructura:
        {
            'NumeroD': str,
            'FechaE': datetime,
            'Cliente': str,
            'Identificacion': str,
            'MtoTotal': float,
            'CodClie': str
        }
    """
    query = """
    SELECT TOP (?)
        F.NumeroD,
        F.FechaE,
        C.Descrip AS Cliente,
        C.ID3 AS Identificacion,
        F.MtoTotal,
        F.CodClie
    FROM SAFACT F
    INNER JOIN SACLIE C ON F.CodClie = C.codClie
    WHERE F.FechaE >= DATEADD(DAY, -?, GETDATE())
      AND F.NumeroD LIKE 'V%'
      AND NOT EXISTS (
          SELECT 1 FROM SiigoInvoiceTracking 
          WHERE LocalInvoiceId = F.NumeroD 
            AND SendStatus = 'Sent'
      )
    ORDER BY F.FechaE DESC, F.NumeroD DESC;
    """
    
    rows = conn.execute_query(query, (limit, days))
    
    # Ya son diccionarios, solo necesitamos convertir tipos
    return [
        {
            'NumeroD': row['NumeroD'],
            'FechaE': row['FechaE'],
            'Cliente': row['Cliente'],
            'Identificacion': row['Identificacion'],
            'MtoTotal': float(row['MtoTotal']) if row['MtoTotal'] else 0.0,
            'CodClie': row['CodClie']
        }
        for row in rows
    ]


def test_connection() -> None:
    """Test de conexión standalone."""
    try:
        with SQLConnection() as conn:
            if conn.healthcheck():
                print("✓ Connection successful")
                
                # Test query
                invoices = get_pending_invoices(conn, days=7, limit=5)
                print(f"✓ Found {len(invoices)} pending invoices")
                
                if invoices:
                    print("\nSample invoice:")
                    invoice = invoices[0]
                    for key, value in invoice.items():
                        print(f"  {key}: {value}")
            else:
                print("✗ Healthcheck failed")
    
    except Exception as e:
        print(f"✗ Test failed: {e}")


if __name__ == "__main__":
    test_connection()