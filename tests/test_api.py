import os
import time
from pathlib import Path
from uuid import uuid4

os.environ['FILEFLOW_STORAGE'] = str(Path('runtime/api-tests') / uuid4().hex)
os.environ['FILEFLOW_QUEUE'] = 'local'
from fastapi.testclient import TestClient
from app.main import app


def test_upload_process_download():
    with TestClient(app) as client:
        response = client.post('/api/jobs', data={'operation': 'validate', 'separator': ';'},
                               files={'file': ('sales.csv', b'id;value\n001;10\n', 'text/csv')})
        assert response.status_code == 202
        job = response.json()
        for _ in range(100):
            job = client.get('/api/jobs/' + job['id']).json()
            if job['status'] in ('completed', 'failed'):
                break
            time.sleep(0.02)
        assert job['status'] == 'completed', job
        assert job['metrics']['rows'] == 1
        download = client.get(job['download_url'])
        assert download.status_code == 200
        assert download.content.startswith(b'PK')
        assert 'resultado.xlsx' in download.headers['content-disposition']
        from io import BytesIO
        from openpyxl import load_workbook
        workbook = load_workbook(BytesIO(download.content))
        assert workbook.sheetnames == ['Ocorrências', 'Resumo']
        workbook.close()


def test_rejects_incompatible_and_empty_files():
    with TestClient(app) as client:
        assert client.post('/api/jobs', data={'operation': 'xlsx_to_pdf'},
                           files={'file': ('bad.csv', b'a\n1')}).status_code == 422
        assert client.post('/api/jobs', data={'operation': 'csv_to_xlsx'},
                           files={'file': ('empty.csv', b'')}).status_code == 422
        assert client.get('/api/jobs/unknown/download').status_code == 404
