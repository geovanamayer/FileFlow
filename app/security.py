from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException


_buckets = OrderedDict()
_lock = Lock()


def limit_attempts(request, identifier):
    """Janela local por IP e por identificador. Para múltiplas réplicas, usar Redis."""
    ip = request.client.host if request.client else 'unknown'
    with _lock:
        now = monotonic()
        for key, maximum in [(('ip', ip), 60), (('account', identifier[:254]), 10)]:
            events = _buckets.setdefault(key, deque())
            _buckets.move_to_end(key)
            if len(_buckets) > 10000:
                _buckets.popitem(last=False)
            while events and events[0] <= now - 60:
                events.popleft()
            if len(events) >= maximum:
                raise HTTPException(429, 'Muitas tentativas. Aguarde um minuto.', headers={'Retry-After': '60'})
            events.append(now)


def validate_password(name, password):
    value = password.strip().casefold()
    if len(password.strip()) < 8:
        raise HTTPException(422, 'Crie uma senha com pelo menos 8 caracteres.')
    if (value in {name, name.split('@')[0], '123456789012345', '1234567890123456',
                  'senha123', 'password', 'password1', 'password123', 'qwertyui', 'qwerty123',
                  '12345678', '123456789', '1234567890', '87654321', 'abcdefgh',
                  'abc12345', 'admin123', 'fileflow', 'fileflow123', 'password123456789', 'senha1234567890', 'qwertyuiopasdfgh'}
            or len(set(value)) < 4 or value in (value + value)[1:-1]):
        raise HTTPException(422, 'Senha fácil de adivinhar. Use uma frase única.')
