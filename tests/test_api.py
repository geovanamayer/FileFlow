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


def test_clean_preview_matches_download():
    from io import BytesIO
    from openpyxl import load_workbook
    content = b'id|name\n001| Ana \n001|Ana\n|\n002|\n'
    data = dict(operation='clean', trim=True, drop_empty=True, deduplicate=True)
    with TestClient(app) as client:
        def upload(endpoint):
            return client.post('/api/' + endpoint, data=data, files={'file': ('a.csv', content)}).json()
        preview = upload('preview')
        assert preview['rows'] == [['001', 'Ana'], ['002', '']]
        assert preview['metrics']['separator'] == '|'
        job = upload('jobs')
        for _ in range(100):
            job = client.get('/api/jobs/' + job['id']).json()
            if job['download_url']:
                break
            time.sleep(.03)
        assert job['metrics'] == preview['metrics']
        book = load_workbook(BytesIO(client.get(job['download_url']).content))
        assert list(book.active.values) == [('id', 'name'), ('001', 'Ana'), ('002', None)]
        book.close()


def test_preview_limit_and_quoted_csv():
    with TestClient(app) as client:
        for sep in [';', ',', '|', '\t']:
            content = ('id' + sep + 'name\n' + ('001' + sep + '"Ana, Maria"\n') * 12).encode()
            result = client.post('/api/preview', data={'operation': 'validate'},
                                 files={'file': ('a.csv', content)}).json()
            assert result['metrics']['rows'] == 12
            assert result['rows'] == [['001', 'Ana, Maria']] * 10
