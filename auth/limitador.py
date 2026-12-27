"""
Limitador de intentos en memoria (ventana deslizante) para frenar la fuerza
bruta en los logins. Es por proceso: en Render free hay una sola instancia,
así que alcanza. Si algún día hay varias, hay que moverlo a la base de datos.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class LimitadorIntentos:
    def __init__(self, maximo: int, ventana_segundos: int):
        self.maximo = maximo
        self.ventana = ventana_segundos
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _limpiar(self, clave: str, ahora: float) -> deque:
        cola = self._eventos[clave]
        while cola and ahora - cola[0] > self.ventana:
            cola.popleft()
        return cola

    def verificar(self, clave: str) -> None:
        """Lanza 429 si la clave ya agotó sus intentos fallidos."""
        ahora = time.monotonic()
        with self._lock:
            cola = self._limpiar(clave, ahora)
            if len(cola) >= self.maximo:
                espera = int(self.ventana - (ahora - cola[0])) + 1
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Demasiados intentos. Espera unos minutos e inténtalo de nuevo.",
                    headers={"Retry-After": str(espera)},
                )

    def registrar_fallo(self, clave: str) -> None:
        with self._lock:
            self._limpiar(clave, time.monotonic()).append(time.monotonic())

    def limpiar(self, clave: str) -> None:
        with self._lock:
            self._eventos.pop(clave, None)


def ip_cliente(request: Request) -> str:
    adelante = request.headers.get("x-forwarded-for")  # Render pone la IP real aquí
    if adelante:
        return adelante.split(",")[0].strip()
    return request.client.host if request.client else "desconocida"


# 8 fallos por correo+IP cada 10 minutos; 30 por IP (cubre probar muchos correos)
limite_por_cuenta = LimitadorIntentos(maximo=8, ventana_segundos=600)
limite_por_ip = LimitadorIntentos(maximo=30, ventana_segundos=600)
