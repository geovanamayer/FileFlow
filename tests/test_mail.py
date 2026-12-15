from unittest.mock import patch
from app.mail import send_code


def test_gmail_to_outlook(monkeypatch):
    monkeypatch.setenv('MAIL_PROVIDER', 'gmail')
    monkeypatch.setenv('SMTP_PORT', '587')
    monkeypatch.setenv('SMTP_USER', 'demo@gmail.com')
    monkeypatch.setenv('SMTP_PASSWORD', 'mock')
    with patch('app.mail.smtplib.SMTP') as smtp:
        send_code('demo@outlook.com', '001234')
        smtp.assert_called_once_with('smtp.gmail.com', 587, timeout=12)
        server = smtp.return_value
        server.starttls.assert_called_once()
        msg = server.send_message.call_args.args[0]
        assert msg['To'] == 'demo@outlook.com'
        assert '001234' in msg.get_content()


def test_outlook_to_gmail(monkeypatch):
    monkeypatch.setenv('MAIL_PROVIDER', 'outlook')
    for key in ('CLIENT_ID', 'CLIENT_SECRET', 'REFRESH_TOKEN'):
        monkeypatch.setenv('OUTLOOK_' + key, 'mock')
    with patch('app.mail.httpx.post') as post:
        post.return_value.json.return_value = {'access_token': 'mock'}
        send_code('demo@gmail.com', '012345')
        msg = post.call_args.kwargs['json']['message']
        assert msg['toRecipients'][0]['emailAddress']['address'] == 'demo@gmail.com'
        assert '012345' in msg['body']['content']

