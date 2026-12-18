import os
import time
from pathlib import Path
from uuid import uuid4

os.environ['FILEFLOW_STORAGE'] = str(Path('runtime/api-tests') / uuid4().hex)
os.environ['FILEFLOW_QUEUE'] = 'local'
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(os.environ['FILEFLOW_STORAGE']).resolve() / 'fileflow.db')
from fastapi.testclient import TestClient
from app.main import app


def test_upload_process_download():
    with TestClient(app) as client:
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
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
        import json
        query = dict(group=0, metric=1, field=0, op='count', term='')
        panel = client.post('/api/jobs/' + job['id'] + '/analysis', data={'dashboard': json.dumps(query)})
        assert panel.json()['points'] == [['001', 1]]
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
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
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
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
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
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
        for sep in [';', ',', '|', '\t']:
            content = ('id' + sep + 'name\n' + ('001' + sep + '"Ana, Maria"\n') * 12).encode()
            result = client.post('/api/preview', data={'operation': 'validate'},
                                 files={'file': ('a.csv', content)}).json()
            assert result['metrics']['rows'] == 12
            assert result['rows'] == [['001', 'Ana, Maria']] * 10


def test_private_folders_and_large_upload():
    credentials = {'username': 'teste.' + uuid4().hex, 'password': 'test-password-1234'}
    with TestClient(app) as client:
        assert client.get('/api/jobs').status_code == 401
        assert client.post('/api/register', data=credentials).is_success
        assert client.post('/api/folders', data={'name': 'Vendas'}).is_success
        payload = b'id;texto\n' + (b'1;' + b'x' * 10000 + b'\n') * 1100
        job = client.post('/api/jobs', data={'operation': 'validate', 'folder': 'Vendas'},
                          files={'file': ('big.csv', payload)}).json()
        url = '/api/jobs/' + job['id']
        assert client.get('/api/jobs').json()[0]['folder'] == 'Vendas'
        assert client.get(url + '/original').content == payload
        assert client.post(url + '/move', data={'folder': ''}).is_success
        assert client.post('/api/logout').is_success
        assert client.get(url).status_code == 401
        assert client.post('/api/register', data=dict(credentials, username='teste.' + uuid4().hex)).is_success
        assert client.get('/api/jobs').json() == []
        assert client.get('/api/profile').json()['folders'] == []
        for suffix in ['', '/original', '/download']:
            assert client.get(url + suffix).status_code == 404
        assert client.post(url + '/move').status_code == 404
        client.post('/api/logout')
        assert client.post('/api/login', data=credentials).is_success
        assert client.get('/api/jobs').json()[0]['folder'] == ''


def test_pdf_column_selection():
    from io import BytesIO
    from openpyxl import Workbook
    book = Workbook()
    book.active.append(['Código', 'Interno', 'Código'])
    book.active.append(['001', 'oculto', '002'])
    stream = BytesIO()
    book.save(stream)
    with TestClient(app) as client:
        client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'})
        def preview(columns):
            return client.post('/api/preview', data={'operation': 'xlsx_to_pdf', 'columns': columns},
                               files={'file': ('demo.xlsx', stream.getvalue())})
        result = preview('3,1').json()
        assert result['rows'] == [['001', '002']]
        assert result['headers'] == ['Código', 'Código']
        assert preview('4').status_code == 422
        assert len(preview('').json()['headers']) == 3


def test_email_alias_preserves_folders(monkeypatch):
    inbox = {}
    monkeypatch.setattr('app.main.send_code', lambda address, pin: inbox.update({address: pin}))
    monkeypatch.setattr('app.main.check_address', lambda value: None)
    name = 'teste.' + uuid4().hex
    email = name + '@example.com'
    with TestClient(app) as client:
        client.post('/api/register', data=dict(username=name, password='Ponte vento lua 123'))
        client.post('/api/folders', data=dict(name='Vendas'))
        assert client.post('/api/profile/email', data=dict(email=email, password='incorrect')).status_code == 403
        body = dict(email=email, password='Ponte vento lua 123')
        assert client.post('/api/profile/email', data=body).status_code == 202
        assert client.get('/api/profile').json()['email'] is None
        assert client.post('/api/profile/email', data=dict(body,code=inbox[email])).status_code == 200
        for identifier in [email.upper(), name]:
            client.post('/api/logout')
            assert client.post('/api/login', data=dict(username=identifier, password='Ponte vento lua 123')).is_success
            assert client.get('/api/profile').json()['folders'] == ['Vendas']
        assert client.post('/api/register', data=dict(username=email, password='different')).status_code == 409
        assert client.get('/auth/unknown').status_code == 404


def test_correct_email_and_name(monkeypatch):
    inbox = {}
    monkeypatch.setattr('app.main.send_code', lambda address, pin: inbox.update({address: pin}))
    from email_validator import EmailUndeliverableError
    from types import SimpleNamespace
    def lookup(value, **kwargs):
        if value.endswith('.cpom'):
            raise EmailUndeliverableError('invalid')
        return SimpleNamespace(mx=[(10, 'mail')])
    monkeypatch.setattr('email_validator.validate_email', lookup)
    with TestClient(app) as client:
        name = 'teste.' + uuid4().hex
        old = name + '@gmail.com'
        new = name + '2@gmail.com'
        def auth(action, address):
            return client.post('/api/' + action, data=dict(username=address, password='Ponte vento lua 123'))
        assert auth('register', name+'@gmail.cpom').status_code == 422
        assert auth('register', old).status_code == 202
        assert client.get('/api/profile').status_code == 401
        assert auth('register', old).status_code == 429
        body = dict(username=old,password='Ponte vento lua 123')
        assert client.post('/api/register',data=dict(body,code='bad')).status_code == 422
        assert client.post('/api/register',data=dict(body,code=inbox[old])).status_code == 200
        client.post('/api/folders', data={'name':'Pedidos'})
        assert 'gmailSetup' not in client.get('/').text
        assert client.post('/api/profile/gmail').status_code == 404
        assert client.get('/api/profile').json()['verified']
        same = client.post('/api/profile/email', data=dict(email=old, password='Ponte vento lua 123'))
        assert same.status_code == 422 and 'já está confirmado' in same.json()['detail']
        edit = dict(display_name='Teste',email=new,password='Ponte vento lua 123')
        assert client.post('/api/profile/email',data=edit).status_code == 202
        assert client.get('/api/profile').json()['email'] == old
        edit.update(code=inbox[new])
        assert client.post('/api/profile/email',data=edit).status_code == 200
        assert client.get('/api/profile').json()['verified']
        assert client.post('/api/profile/email',data=edit).status_code == 422
        client.post('/api/logout')
        assert auth('login',old).status_code == 401
        assert auth('login',new).is_success
        profile = client.get('/api/profile').json()
        assert (profile['email'],profile['username'],profile['folders']) == (new,'Teste',['Pedidos'])


def test_expired_and_unconfigured(monkeypatch):
    from app.main import Session, Challenge
    monkeypatch.setattr('app.main.check_address', lambda address: None)
    monkeypatch.delenv('SMTP_HOST', raising=False)
    address = uuid4().hex + '@example.com'
    body = dict(username=address, password='Ponte vento lua 123')
    with TestClient(app) as client:
        assert client.post('/api/register', data=body).status_code == 503
        inbox = []
        monkeypatch.setattr('app.main.send_code', lambda address, code: inbox.append(code))
        assert client.post('/api/register', data=body).status_code == 202
        with Session() as db:
            db.get(Challenge,address).issued -= 601
            db.commit()
        assert client.post('/api/register',data=dict(body,code=inbox[-1])).status_code == 422
        assert client.post('/api/register',data=body).status_code == 202
        for _ in range(5):
            assert client.post('/api/register',data=dict(body,code='bad')).status_code == 422
        assert client.post('/api/register',data=dict(body,code=inbox[-1])).status_code == 422


def test_normal_account_and_duplicates():
    name = 'teste.' + uuid4().hex
    with TestClient(app) as client:
        def register(user, password):
            return client.post('/api/register', data=dict(username=user, password=password))
        assert register(name, 'a' * 16).status_code == 422
        assert register(name, 'casa e jardim 589').is_success
        assert 'setup' not in client.get('/api/profile').json()
        assert client.post('/api/settings/google').status_code == 404
        assert register(' ' + name.upper(), 'casa e jardim 589').status_code == 409
        assert 'adminSetup' not in client.get('/').text
        assert client.post('/api/login', data=dict(username=name,password='incorreta')).status_code == 401


def test_social_collision(monkeypatch):
    from app import main
    from unittest.mock import AsyncMock
    name = 'pessoa.' + uuid4().hex
    email = name + '@gmail.com'
    password = 'vento e sol da tarde 91'
    claims = dict(iss=main.providers['google'], sub=uuid4().hex, email=email.upper(), email_verified=True)
    provider = AsyncMock()
    provider.authorize_access_token.return_value = {'userinfo': claims}
    monkeypatch.setattr(main, 'enabled', ['google'])
    monkeypatch.setattr(main.oauth, 'create_client', lambda key: provider)
    with TestClient(app, base_url=main.origin, follow_redirects=False) as client:
        assert client.post('/api/register', data=dict(username='semponto', password=password)).status_code == 422
        assert client.post('/api/register', data=dict(username=name,password=password)).is_success
        with main.Session() as db:
            db.add(main.EmailLogin(email=email,owner=name))
            db.add(main.Folder(owner=name,name='Pedidos'))
            db.commit()
        client.post('/api/logout')
        callback = '/auth/google/callback'
        assert 'login=link' in client.get(callback).headers['location']
        assert client.get('/auth/link').json() == {'email': email}
        assert client.get('/api/profile').status_code == 401
        def link(value):
            return client.post('/auth/link',data=dict(password=value),headers={'origin':main.origin})
        assert link('incorreta').status_code == 403
        assert link(password).is_success
        assert link(password).status_code == 400
        client.post('/api/logout')
        success = client.get(callback)
        assert success.status_code == 303 and success.headers['location'] == '/?login=complete'
        profile = client.get('/api/profile').json()
        assert profile['verified'] and profile['linked'] == ['google']
        assert profile['folders'] == ['Pedidos']


def test_folder_rename_and_private_photo():
    from PIL import Image
    from io import BytesIO
    from base64 import b64decode
    with TestClient(app) as client:
        def register():
            assert client.post('/api/register', data=dict(username='teste.'+uuid4().hex,password='Ponte vento lua 123')).is_success
        register()
        for name in ('Teste', 'Vendas'):
            assert client.post('/api/folders',data={'name':name}).is_success
        res = client.post('/api/jobs',data={'operation':'validate','folder':'Teste','separator':';'},
                          files={'file':('base.csv',b'id;produto\n1;abc','text/csv')})
        assert res.status_code == 202
        def rename(current, name):
            return client.post('/api/folders/rename', data=dict(current=current,name=name))
        assert rename('Teste','Vendas').status_code == 409
        assert rename('Teste','  Compras  ').is_success
        assert client.get('/api/jobs').json()[0]['folder'] == 'Compras'
        uri = '/api/profile/avatar'
        assert client.post(uri,files={'photo':('bad.jpg',b'abc')}).status_code == 422
        buf = BytesIO()
        Image.new('RGB',(300,400),'blue').save(buf,'PNG')
        result = client.post(uri, files={'photo':('ok.png',buf.getvalue())}).json()['avatar']
        assert Image.open(BytesIO(b64decode(result.split(',')[1]))).size == (256,256)
        assert client.get('/api/profile').json()['avatar'] == result
        assert client.delete(uri).is_success
        assert client.get('/api/profile').json()['avatar'] is None
        register()
        assert rename('Compras','Nova').status_code == 404


def test_registration_password_boundaries():
    name = 'teste.' + uuid4().hex
    with TestClient(app) as client:
        def register(password):
            return client.post('/api/register', data=dict(username=name, password=password))
        assert register('L7#qR2p').status_code == 422
        assert register('12345678').status_code == 422
        assert register('L7#qR2px').is_success
        assert client.post('/api/login', data=dict(username=name, password='L7#qR2px')).is_success


def test_analysis_csv():
    with TestClient(app) as client:
        files = {'file': ('demo.csv', Path('examples/analise.csv').read_bytes())}
        assert client.post('/api/analysis', files=files).status_code == 401
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
        data = client.post('/api/analysis', files=files).json()
        assert data['duplicates'] == data['missing'] == 1
        assert data['fill'] == 95
        code, value, date, store = data['columns']
        assert code['type'] == 'Identificador'
        assert value['stats']['outliers'] == 1
        assert value['stats']['median'] == 2
        assert value['stats']['mean'] == 21.6
        assert date['first'] == '2026-12-10'
        assert store['unique'] == 2
        import json
        query = dict(group=2, metric=1, field=3, op='sum', term='sUL')
        def panel():
            return client.post('/api/analysis', files=files, data={'dashboard': json.dumps(query)})
        assert panel().json()['points'] == [['2026-12-11', 4]]
        query.update(term='', op='mean')
        assert panel().json()['total'] == 21.6
        query.update(group=3, field=-1, op='sum', smart=True, term='0002')
        assert panel().json()['total'] == 4
        query.update(term='', pdf=True)
        download = panel()
        assert download.content.startswith(b'%PDF')
        assert download.content.count(b'/Type /Page\n') == 2
        query.update(pdf=False, group=2)
        assert panel().json()['charts'] == ['line', 'bar']
        query.update(dateIndex=2, start='2026-12-11', end='2026-12-12')
        assert panel().json()['total'] == 7
        query.update(end='2026-12-10')
        assert panel().status_code == 422
        query.update(group=-1)
        assert panel().status_code == 422


def test_analysis_excel():
    from io import BytesIO
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.create_sheet()
    sheet.append(['produto', 'valor'])
    sheet.append(['Caderno', 9.5])
    stream = BytesIO()
    book.save(stream)
    with TestClient(app) as client:
        assert client.post('/api/register', data={'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success
        response = client.post('/api/analysis', data={'sheet': 1}, files={'file': ('demo.xlsx', stream.getvalue())})
        assert response.json()['columns'][1]['stats']['mean'] == 9.5


def test_filtered_overview():
    from app.analysis import summarize
    import json
    rows = [['Sul', '001', 'A'], ['Sul', '001', '#N/A'], ['Norte', '002', 'B']]
    query = dict(group=0, metric=1, field=0, op='count', term='Sul', smart=True)
    def run():
        return summarize(rows, ['CLUSTER', 'COD PRODUTO', 'CAT'], json.dumps(query))
    data = run()['overview']
    assert [n for _, n in data['cards']] == [2, 1, 1, 1]
    assert data['panels'][1]['items'] == [['A', 1]]
    query.update(summaryPdf=True)
    assert run().body.count(b'/Type /Page\n') == 1

    colors = ['#304578', '#004477', '#33AACD', '#5555FF', '#773388', '#004557']
    query.update(colors=colors)
    assert run().body.startswith(b'%PDF')
    import pytest
    from fastapi import HTTPException
    query.update(colors=['invalid']*6)
    with pytest.raises(HTTPException) as err:
        run()
    assert err.value.status_code == 422


def test_optional_pdf_details():
    from app.analysis import summarize
    import json
    rows = [[f'P{i}'] for i in range(15)]
    query = dict(group=0, metric=0, field=-1, term='', op='count', smart=True)
    for kind in ['summaryPdf', 'pdf']:
        def pages(details):
            opts = {**query, kind: True, 'details': details}
            response = summarize(rows, ['PRODUTORES'], json.dumps(opts))
            return response.body.count(b'/Type /Page\n')
        assert pages(True) == pages(False) + 1


def test_store_period():
    from app.analysis import summarize, store_options
    import json
    rows = [['2026-03-01', '01', '3', ''], ['2026-03-01', '010', '0', ''], ['2026-04-01', '01', '2', '']]
    headers = ['Data', 'Loja', '1037', '1050']
    options = store_options(headers, rows)
    assert options[-1]['disabled']
    for store in (options[0], options[2]):
        q = dict(group=1, field=-1, metric=2, term='', op='count', smart=True, store=store,
                 dateIndex=0, start='2026-03-01', end='2026-03-31')
        data = summarize(rows, headers, json.dumps(q))
        assert data['points'] == [('01', 1)]
        assert data['overview']['cards'][0][1] == 1
        for key in ['summaryPdf', 'pdf']:
            assert summarize(rows, headers, json.dumps({**q, key: True})).body.startswith(b'%PDF')


def test_interactive_report():
    import json
    from app.analysis import summarize
    rows = [['01', '2026-02-01', '2', '</script>', 'private'], ['02', '2026-05-01', '9', 'B', 'private']]
    query = dict(group=0, metric=2, field=-1, term='', op='sum', interactive=True,
                 dateIndex=1, fields=[3], store=dict(index=0, value='01'))
    html = summarize(rows, ['Loja','Data','Valor','Produto','Outra'], json.dumps(query)).body.decode()
    assert html.count('</script>') == 1
    assert 'private' not in html
    data = json.loads(html.split('const data=')[1].split(';\n')[0])
    assert data['fields'] == ['Loja','Produto']
    assert len(data['rows']) == 2 and data['store'] == 0


def test_analysis_destination():
    with TestClient(app) as client:
        def register():
            assert client.post('/api/register',data=dict(username='teste.'+uuid4().hex,password='Ponte vento lua 123')).is_success
        register()
        files = {'file': ('lojas.csv', Path('examples/lojas.csv').read_bytes())}
        assert client.post('/api/analysis',files=files).is_success
        assert client.get('/api/jobs').json() == []
        assert client.post('/api/folders',data=dict(name='Muffato')).is_success
        data = client.post('/api/analysis',data=dict(folder='Muffato'),files=files).json()
        url = '/api/jobs/'+data['saved_id']
        assert client.get(url+'/original').content == files['file'][1]
        assert client.get(url+'/download').content.startswith(b'%PDF')
        assert client.get(url+'/analysis').json()['rows'] == 4
        assert [j['folder'] for j in client.get('/api/jobs').json()] == ['Muffato']
        client.post('/api/logout')
        register()
        assert client.post('/api/analysis',files=files,data=dict(folder='Muffato')).status_code == 404
        assert client.get(url+'/original').status_code == 404
        assert client.get(url+'/download').status_code == 404


def test_reuse_analysis_without_upload():
    import json
    with TestClient(app) as client:
        def register():
            assert client.post('/api/register', data={
                'username': 'teste.' + uuid4().hex, 'password': 'Ponte vento lua 123'}).is_success

        register()
        files = {'file': ('data.csv', b'Loja;Valor\nA;10\nB;20\n', 'text/csv')}
        report = client.post('/api/analysis', files=files, data={'separator': ';'}).json()
        query = dict(group=0, metric=1, field=0, op='sum', term='B')
        form = {'token': report['analysis_token'], 'dashboard': json.dumps(query)}
        route = '/api/analysis/query'
        assert client.post(route, data=form).json()['points'] == [['B', 20]]
        form['dashboard'] = json.dumps(dict(query, pdf=True))
        assert client.post(route, data=form).content.startswith(b'%PDF')
        client.cookies.clear()
        register()
        assert client.post(route, data=form).status_code == 410
