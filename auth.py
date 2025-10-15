"""
Módulo de autenticación OAuth 2.0 para Siigo API
Maneja obtención y renovación automática de tokens JWT
"""

import requests
import configparser
from datetime import datetime, timedelta
from typing import Optional


class SiigoAuth:
    """Gestor de autenticación con Siigo API"""
    
    # URL de autenticación de Siigo
    AUTH_URL = "https://api.siigo.com/auth"
    
    def __init__(self, config_path: str = "config.ini"):
        """
        Inicializa el gestor de autenticación
        
        Args:
            config_path: Ruta al archivo config.ini
        """
        self.config = configparser.ConfigParser()
        self.config.read(config_path, encoding='utf-8')
        
        # Leer credenciales de la sección [Siigo]
        self.username = self.config.get('Siigo', 'username')
        self.access_key = self.config.get('Siigo', 'access_key')
        self.partner_id = self.config.get('Siigo', 'partner_id')
        
        # Cache de token en memoria
        self._token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None
    
    def get_token(self) -> str:
        """
        Obtiene un token válido (renueva automáticamente si expiró)
        
        Returns:
            Token JWT válido
            
        Raises:
            Exception: Si falla la autenticación
        """
        # Si el token existe y es válido, retornarlo
        if self._is_token_valid():
            return self._token
        
        # Caso contrario, renovar
        return self._refresh_token()
    
    def _is_token_valid(self) -> bool:
        """Verifica si el token actual es válido"""
        if self._token is None or self._token_expiry is None:
            return False
        
        # Renovar 5 minutos antes de expirar
        return datetime.now() < (self._token_expiry - timedelta(minutes=5))
    
    def _refresh_token(self) -> str:
        """
        Solicita un nuevo token a la API de Siigo
        
        Returns:
            Token JWT recién generado
            
        Raises:
            Exception: Si la autenticación falla
        """
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        
        payload = {
            "username": self.username,
            "access_key": self.access_key
        }
        
        try:
            print(f"Solicitando token para: {self.username}")
            
            response = requests.post(
                self.AUTH_URL,
                json=payload,
                headers=headers,
                timeout=30
            )
            
            response.raise_for_status()
            
            # Parsear respuesta
            data = response.json()
            
            self._token = data['access_token']
            expires_in = data.get('expires_in', 86400)  # Default 24h
            
            # Calcular expiración
            self._token_expiry = datetime.now() + timedelta(seconds=expires_in)
            
            print(f"✓ Token obtenido exitosamente")
            print(f"  Expira: {self._token_expiry.strftime('%Y-%m-%d %H:%M:%S')}")
            
            return self._token
            
        except requests.exceptions.HTTPError as e:
            error_msg = f"Error HTTP {response.status_code}"
            try:
                error_data = response.json()
                error_msg += f": {error_data}"
            except:
                error_msg += f": {response.text}"
            raise Exception(f"Error al autenticar con Siigo: {error_msg}")
            
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error de conexión con Siigo: {str(e)}")
    
    def invalidate_token(self):
        """Invalida el token actual (forzará renovación en próxima llamada)"""
        self._token = None
        self._token_expiry = None
    
    def get_application_id(self) -> str:
        """Retorna el Partner-Id configurado"""
        return self.partner_id


# Instancia global para reutilizar
_auth_instance: Optional[SiigoAuth] = None


def get_token() -> str:
    """
    Función helper para obtener token fácilmente
    
    Returns:
        Token JWT válido
    """
    global _auth_instance
    
    if _auth_instance is None:
        _auth_instance = SiigoAuth()
    
    return _auth_instance.get_token()


def get_auth_headers() -> dict:
    """
    Obtiene headers completos para requests a Siigo API
    
    Returns:
        Dict con headers Authorization, Content-Type y Partner-Id
    """
    global _auth_instance
    
    if _auth_instance is None:
        _auth_instance = SiigoAuth()
    
    return {
        'Authorization': f'Bearer {get_token()}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Partner-Id': _auth_instance.get_application_id()  # Header correcto según documentación
    }


# Test standalone
if __name__ == "__main__":
    try:
        print("=== TEST DE AUTENTICACIÓN SIIGO ===\n")
        
        auth = SiigoAuth()
        token = auth.get_token()
        
        print(f"\n✓ Autenticación exitosa!")
        print(f"  Token (primeros 50 chars): {token[:50]}...")
        print(f"  Partner-Id: {auth.get_application_id()}")
        
        # Test de headers
        print(f"\n✓ Headers generados correctamente:")
        headers = get_auth_headers()
        for key, value in headers.items():
            if key == 'Authorization':
                print(f"  {key}: Bearer {value[7:50]}...")
            else:
                print(f"  {key}: {value}")
        
        print(f"\nNOTA: El header 'Partner-Id' es OBLIGATORIO en todas las peticiones a Siigo API")
                
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()