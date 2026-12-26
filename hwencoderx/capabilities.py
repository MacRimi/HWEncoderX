"""Capability outcomes describe the installed GPU/driver/encoder path, not a brand."""
def supported(reason, **extra):
    return {'state': 'supported', 'reason': reason, **extra}


def failure(exc):
    message = str(exc)
    lower = message.lower()
    if any(x in lower for x in ('out of memory', 'cannot allocate memory', 'vram')):
        return {'state': 'unavailable', 'reason': 'Memoria GPU insuficiente para la prueba; vuelve a comprobar cuando quede libre.'}
    if any(x in lower for x in ('permission denied', 'operation not permitted', 'access denied')):
        return {'state': 'unavailable', 'reason': 'El proceso no tiene acceso al dispositivo GPU.'}
    if any(x in lower for x in ('timeout', 'timed out', 'tiempo de espera')):
        return {'state': 'unavailable', 'reason': 'La comprobación no terminó a tiempo; repítela.'}
    if 'patrón' in lower:
        return {'state': 'not_tested', 'reason': 'Patrón de comprobación ausente o inválido; revisa el paquete de la aplicación.'}
    if 'metadatos hdr' in lower or 'mastering_display' in lower or 'content_light' in lower:
        return {'state': 'failed', 'reason': 'El motor instalado pierde o modifica los metadatos HDR estáticos.'}
    if any(x in lower for x in ('driver', 'libcuda', 'libnvidia', 'libmfx', 'libvpl')):
        return {'state': 'failed', 'reason': 'El controlador o runtime instalado no permite completar esta ruta.'}
    if 'varias gpu' in lower:
        return {'state': 'not_tested', 'reason': 'Falta una selección Vulkan inequívoca para este dispositivo.'}
    return {'state': 'failed', 'reason': 'No supera la codificación/verificación con el motor y controlador instalados.', 'detail': message[-600:]}
