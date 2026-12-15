"""Credenciais locais do servidor Windows. Nenhum endpoint HTTP."""
import ctypes
import json
import os
import re
import secrets
import smtplib
import ssl
from getpass import getpass
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parent.parent
KEYS = {
    'google': ('GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET'),
    'microsoft': ('MICROSOFT_CLIENT_ID', 'MICROSOFT_CLIENT_SECRET'),
    'gmail': ('SMTP_USER', 'SMTP_PASSWORD'),
}
CONSOLES = {
    'google': 'https://console.cloud.google.com/auth/clients',
    'microsoft': 'https://entra.microsoft.com/',
    'gmail': 'https://myaccount.google.com/apppasswords',
}


class Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.c_void_p)]


def crypt(data, decrypt=False):
    api = ctypes.windll.crypt32
    operation = api.CryptUnprotectData if decrypt else api.CryptProtectData
    buf = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buf))
    result = Blob()
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def store_path():
    return Path(os.environ.get('FILEFLOW_STORAGE', 'runtime')).resolve() / 'server.dpapi'


def read_store():
    path = store_path()
    if os.name != 'nt' or not path.is_file():
        return {}
    return json.loads(crypt(path.read_bytes(), True))


def save_store(data):
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.' + secrets.token_hex(8) + '.tmp')
    temp.write_bytes(crypt(json.dumps(data).encode()))
    temp.replace(path)


def load_server_credentials():
    data = read_store()
    for service, keys in KEYS.items():
        if service in data:
            identifier, secret = data[service]
            os.environ.update({keys[0]: identifier, keys[1]: secret})
            if service == 'gmail':
                os.environ.update(MAIL_PROVIDER='gmail', SMTP_PORT='465', SMTP_FROM=identifier)
    if data.get('session') and not os.getenv('SESSION_SECRET'):
        os.environ['SESSION_SECRET'] = data['session']


def validate(service, identifier, secret):
    if not secret or not identifier or any(c.isspace() for c in identifier + secret):
        raise ValueError
    if service == 'gmail':
        if not re.fullmatch(r'[a-zA-Z0-9.]+@gmail[.]com', identifier) or len(secret) != 16:
            raise ValueError
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=12,
                              context=ssl.create_default_context()) as smtp:
            smtp.login(identifier, secret)
    elif service == 'google':
        if not re.fullmatch(r'[a-zA-Z0-9_-]+[.]apps[.]googleusercontent[.]com', identifier):
            raise ValueError
    elif service == 'microsoft':
        UUID(identifier)
    else:
        raise ValueError


def configure():
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    data = read_store()
    origin = os.getenv('FILEFLOW_URL', 'http://127.0.0.1:8000').rstrip('/')
    while True:
        print('FileFlow | Configuração local do servidor')
        for i, (service, keys) in enumerate(KEYS.items(), 1):
            saved = service in data or all(os.getenv(k) for k in keys)
            print(i, service, 'credenciais salvas' if saved else 'pendente')
        choice = input('Escolha 1, 2 ou 3. Enter para sair: ').strip()
        if not choice:
            return
        if choice not in ('1', '2', '3'):
            continue
        service = list(KEYS)[int(choice)-1]
        print(CONSOLES[service])
        if service != 'gmail':
            print('Aplicativo Web. URL de retorno:', origin + '/auth/' + service + '/callback')
            if service == 'microsoft':
                print('Use contas pessoais Microsoft. Cadastre o retorno HTTP de 127.0.0.1 pelo manifesto.')
        else:
            print('Use uma senha de aplicativo do Google, nunca a senha normal.')
        identifier = input('Gmail remetente: ' if service == 'gmail' else 'ID do cliente: ').strip()
        if not identifier:
            continue
        secret = getpass('Senha de aplicativo: ' if service == 'gmail' else 'Valor do segredo do cliente: ').strip()
        if service == 'gmail':
            secret = secret.replace(' ', '')
        try:
            validate(service, identifier, secret)
        except ValueError:
            print('Formato inválido. Nenhuma alteração.')
            continue
        except OSError:
            print('Falha ao conectar ou autenticar no Gmail. Nenhuma alteração.')
            continue
        data[service] = [identifier, secret]
        data.setdefault('session', secrets.token_hex(32))
        save_store(data)
        print('SMTP autenticado.' if service == 'gmail' else 'Formato aceito. Login real ainda precisa ser testado.')
        print('Salvo. Reinicie o servidor para aplicar.')


if __name__ == '__main__':
    configure()
