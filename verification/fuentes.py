"""Evidencia N4 de fuentes: hashes y disponibilidad de lo que se consumió.

Cada función devuelve un diccionario de evidencia destinado al campo ``fuentes``
del manifiesto. Nunca lanzan por errores de red o de archivo: la excepción se
convierte en el campo ``error``. Un URL inalcanzable no bloquea la publicación
(design §5.7), solo queda registrado.
"""

import hashlib
import os
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone

FORMATO_UTC = "%Y-%m-%dT%H:%M:%SZ"
BLOQUE = 1 << 20  # 1 MiB por lectura al hashear archivos


def _ahora_utc() -> str:
    """Instante actual en UTC con formato ISO 8601 terminado en ``Z``."""
    return datetime.now(timezone.utc).strftime(FORMATO_UTC)


def _leer_url(url: str, timeout: int) -> bytes:
    """Descarga ``url`` y devuelve su cuerpo en bytes."""
    with urllib.request.urlopen(url, timeout=timeout) as respuesta:
        return respuesta.read()


def evidencia_url(
    url: str,
    fetcher: Callable[[str], bytes] | None = None,
    timeout: int = 60,
) -> dict:
    """Evidencia de una fuente descargada por URL.

    Si ``fetcher`` se omite se descarga con :func:`urllib.request.urlopen`
    usando ``timeout`` segundos. Devuelve ``url``, ``http`` (200), ``sha256``,
    ``bytes`` y ``obtenido_en``; ante cualquier excepción devuelve ``url``,
    ``error`` y ``obtenido_en`` sin lanzar.
    """
    obtenido_en = _ahora_utc()
    try:
        data = fetcher(url) if fetcher is not None else _leer_url(url, timeout)
    except Exception as e:  # noqa: BLE001 - toda falla de red es evidencia, no error
        return {"url": url, "error": f"{type(e).__name__}: {e}", "obtenido_en": obtenido_en}
    return {
        "url": url,
        "http": 200,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "obtenido_en": obtenido_en,
    }


def evidencia_contenido(url: str, data: bytes) -> dict:
    """Evidencia de una fuente ya obtenida en memoria.

    Registra ``url`` de procedencia, ``sha256``, ``bytes`` y ``obtenido_en``;
    no realiza ninguna petición.
    """
    return {
        "url": url,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "obtenido_en": _ahora_utc(),
    }


def evidencia_local(path: str) -> dict:
    """Evidencia de un archivo local (por ejemplo un PDF consumido en disco).

    Registra solo el nombre del archivo, nunca la ruta absoluta. Devuelve
    ``archivo``, ``sha256``, ``bytes`` y ``obtenido_en``; si el archivo no se
    puede leer devuelve ``archivo``, ``error`` y ``obtenido_en`` sin lanzar.
    """
    archivo = os.path.basename(path)
    obtenido_en = _ahora_utc()
    try:
        digest = hashlib.sha256()
        total = 0
        with open(path, "rb") as f:
            for bloque in iter(lambda: f.read(BLOQUE), b""):
                digest.update(bloque)
                total += len(bloque)
    except Exception as e:  # noqa: BLE001 - una fuente ilegible es evidencia, no error
        # OSError incluye la ruta en su mensaje: se conserva solo el motivo para
        # no persistir rutas del usuario en el manifiesto.
        if isinstance(e, OSError):
            mensaje = f"{type(e).__name__}: {e.strerror or 'error de archivo'}"
        else:
            mensaje = f"{type(e).__name__}: {e}"
        return {"archivo": archivo, "error": mensaje, "obtenido_en": obtenido_en}
    return {
        "archivo": archivo,
        "sha256": digest.hexdigest(),
        "bytes": total,
        "obtenido_en": obtenido_en,
    }
