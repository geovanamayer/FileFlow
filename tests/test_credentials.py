import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from app import server_credentials as config


def test_settings_validation():
    with pytest.raises(ValueError):
        config.validate('google', 'invalid', 'secret')
    config.validate('google', 'test.apps.googleusercontent.com', 'secret')
    config.validate('microsoft', str(uuid4()), 'secret')
    with patch.object(config.smtplib, 'SMTP_SSL') as smtp:
        config.validate('gmail', 'test@gmail.com', 'abcdefghijklmnop')
        smtp.return_value.__enter__.return_value.login.assert_called_once()


@pytest.mark.skipif(os.name != 'nt', reason='DPAPI do Windows')
def test_encrypted_store():
    path = Path('runtime') / uuid4().hex
    with patch.dict(os.environ, FILEFLOW_STORAGE=str(path)):
        config.save_store({'google': ['demo', 'credential-example']})
        assert b'credential-example' not in config.store_path().read_bytes()
        config.load_server_credentials()
        assert os.environ['GOOGLE_CLIENT_SECRET'] == 'credential-example'
        config.store_path().unlink()
        path.rmdir()
