"""Private, server-side provider configuration shared by the API and workers."""
import json
import os
import tempfile


def load(data):
    path = data / 'providers.json'
    if not path.exists():
        return {}
    values = json.loads(path.read_text())
    if not isinstance(values, dict):
        raise ValueError('Configuración de proveedores no válida')
    return values


def save(engine, key, value):
    with engine.lock:
        values = {**engine.providers, key: value}
        with tempfile.NamedTemporaryFile(mode='w', dir=engine.data, delete=False) as handle:
            temporary = handle.name
            json.dump(values, handle)
        try:
            os.replace(temporary, engine.data / 'providers.json')
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        engine.providers = values
