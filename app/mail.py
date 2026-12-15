import os
import httpx
import smtplib
import ssl
from email.message import EmailMessage

from fastapi import HTTPException


def send_outlook(address, body):
    credentials = {key: os.getenv('OUTLOOK_' + key.upper())
                   for key in ('client_id', 'client_secret', 'refresh_token')}
    if not all(credentials.values()):
        raise HTTPException(503, 'Remetente Outlook ainda não configurado.')
    try:
        token = httpx.post('https://login.microsoftonline.com/common/oauth2/v2.0/token',
                           data={**credentials, 'grant_type': 'refresh_token'}, timeout=12)
        token.raise_for_status()
        response = httpx.post('https://graph.microsoft.com/v1.0/me/sendMail',
                              headers={'Authorization': 'Bearer ' + token.json()['access_token']},
                              json={'message': {
                                  'subject': 'Confirme seu e-mail no FileFlow',
                                  'body': {'contentType': 'Text', 'content': body},
                                  'toRecipients': [{'emailAddress': {'address': address}}]
                              }, 'saveToSentItems': False}, timeout=12)
        response.raise_for_status()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, 'Não foi possível enviar pelo Outlook. Tente novamente.') from exc


def send_code(address, code):
    body = (f'Seu código do FileFlow é {code}. Ele vale por 10 minutos. '
            'Digite-o somente no FileFlow. Se não solicitou, ignore esta mensagem.')
    provider = os.getenv('MAIL_PROVIDER', 'smtp').lower()
    if provider == 'outlook':
        return send_outlook(address, body)
    host = 'smtp.gmail.com' if provider == 'gmail' else os.getenv('SMTP_HOST')
    user = os.getenv('SMTP_USER')
    password = os.getenv('SMTP_PASSWORD')
    if not (host and user and password):
        raise HTTPException(503, 'Envio de e-mail ainda não configurado. Nenhuma alteração foi feita.')
    try:
        port = int(os.getenv('SMTP_PORT') or 587)
        message = EmailMessage()
        message['From'] = os.getenv('SMTP_FROM') or user
        message['To'] = address
        message['Subject'] = 'Confirme seu e-mail no FileFlow'
        message.set_content(body)
        context = ssl.create_default_context()
        server = (smtplib.SMTP_SSL(host, port, context=context, timeout=12)
                  if port == 465 else smtplib.SMTP(host, port, timeout=12))
        with server:
            if port != 465:
                server.starttls(context=context)
            server.login(user, password)
            server.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        raise HTTPException(503, 'Falha ao enviar o código. Tente novamente mais tarde.') from exc
