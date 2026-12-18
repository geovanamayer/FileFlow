import re
from app.avatar import thumbnail
from app.server_credentials import load_server_credentials
from app.security import limit_attempts, validate_password
from authlib.integrations.starlette_client import OAuth
from dotenv import load_dotenv
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import RedirectResponse
import hmac
import time
import hashlib
import secrets
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Request, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, Integer, JSON, Column, DateTime, String, select
from sqlalchemy.orm import declarative_base, sessionmaker

from app.converter import convert, prepare, SEPARATORS

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / '.env')
load_server_credentials()
STORAGE = Path(os.environ.get('FILEFLOW_STORAGE', 'runtime')).resolve()
STORAGE.mkdir(parents=True, exist_ok=True)
from app.database import connect, initialize
engine = connect(os.environ.get('DATABASE_URL', 'sqlite:///' + str(STORAGE / 'fileflow.db')))
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()
pool = ThreadPoolExecutor(max_workers=2)
OPERATIONS = {'clean': (None, '.xlsx'), 'csv_to_xlsx': ('.csv', '.xlsx'), 'xlsx_to_csv': ('.xlsx', '.csv'),
              'xlsx_to_pdf': ('.xlsx', '.pdf'), 'validate': (None, '.xlsx')}
class Job(Base):
    __tablename__ = 'jobs'
    id = Column(String, primary_key=True)
    filename = Column(String, nullable=False)
    operation = Column(String, nullable=False)
    status = Column(String, nullable=False, default='queued')
    separator = Column(String, nullable=False)
    sheet = Column(String, nullable=False)
    source = Column(String, nullable=False)
    output = Column(String, nullable=False)
    metrics = Column(JSON, default=dict)
    error = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Account(Base):
    __tablename__ = 'accounts'
    name = Column(String, primary_key=True)
    salt = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)


class EmailLogin(Base):
    __tablename__ = 'email_logins'
    email = Column(String, primary_key=True)
    owner = Column(String, unique=True, nullable=False)


class Identity(Base):
    __tablename__ = 'identities'
    owner = Column(String, primary_key=True)
    provider = Column(String, nullable=False)
    label = Column(String, nullable=False)


from app.mail import send_code
class SocialLogin(Base):
    __tablename__ = 'social_logins'
    subject = Column(String, primary_key=True)
    owner = Column(String, nullable=False, index=True)
    provider = Column(String, nullable=False)


class LinkRequest(Base):
    __tablename__ = 'link_requests'
    digest = Column(String, primary_key=True)
    subject = Column(String, nullable=False)
    email = Column(String, nullable=False)
    owner = Column(String, nullable=False)
    expires = Column(Integer, nullable=False)


class VerifiedEmail(Base):
    __tablename__ = 'verified_emails'
    owner = Column(String, primary_key=True)
    email = Column(String, nullable=False)


class Challenge(Base):
    __tablename__ = 'email_challenges'
    email = Column(String, primary_key=True)
    owner = Column(String, nullable=False)
    digest = Column(String, nullable=False)
    issued = Column(Integer, nullable=False)
    attempts = Column(Integer, nullable=False)


mail_key = (os.getenv('SESSION_SECRET') or secrets.token_hex(32)).encode()


def confirm_address(db, email, owner, code):
    now = int(time.time())
    def digest(value):
        return hmac.new(mail_key, repr((email, owner, value)).encode(), hashlib.sha256).hexdigest()

    if not code:
        check_address(email)
        prior = db.get(Challenge, email)
        if prior and prior.issued > now - 60:
            raise HTTPException(429, 'Aguarde um minuto antes de pedir outro código.')
        pin = f'{secrets.randbelow(1000000):06d}'
        db.merge(Challenge(email=email, owner=owner, digest=digest(pin), issued=now, attempts=5))
        db.flush()
        send_code(email, pin)
        db.commit()
        return JSONResponse({'pending': True, 'email': email}, 202)
    query = db.query(Challenge).filter(Challenge.email == email, Challenge.owner == owner,
                                       Challenge.issued > now - 600, Challenge.attempts > 0)
    if not query.filter(Challenge.digest == digest(code.strip())).delete(synchronize_session=False):
        query.update({Challenge.attempts: Challenge.attempts - 1}, synchronize_session=False)
        db.commit()
        raise HTTPException(422, 'Código inválido ou expirado. Confira o e-mail ou peça outro código.')
    db.merge(VerifiedEmail(owner=owner or email, email=email))


class Avatar(Base):
    __tablename__ = 'avatars'
    owner = Column(String, primary_key=True)
    image = Column(String, nullable=False)


class ProfileName(Base):
    __tablename__ = 'profile_names'
    owner = Column(String, primary_key=True)
    label = Column(String, nullable=False)


def check_address(value):
    from email_validator import validate_email, EmailNotValidError
    try:
        result = validate_email(value, check_deliverability=True, timeout=4)
    except EmailNotValidError as exc:
        raise HTTPException(422, 'Confira o endereço e o domínio do e-mail.') from exc
    if not getattr(result, 'mx', None):
        raise HTTPException(422, 'Não foi possível consultar o domínio agora. Tente novamente.')


class Login(Base):
    __tablename__ = 'logins'
    digest = Column(String, primary_key=True)
    owner = Column(String, nullable=False)
    expires = Column(Integer, nullable=False)


class Folder(Base):
    __tablename__ = 'folders'
    owner = Column(String, primary_key=True)
    name = Column(String, primary_key=True)


class JobOwner(Base):
    __tablename__ = 'job_owners'
    job_id = Column(String, primary_key=True)
    owner = Column(String, nullable=False, index=True)
    folder = Column(String, default='')


def visible_jobs(request):
    return select(Job).join(JobOwner, JobOwner.job_id == Job.id).where(
        JobOwner.owner == request.state.owner)


def password_key(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                          n=131072, r=8, p=1, maxmem=256 * 1024 * 1024).hex()


def run_job(job_id):
    with Session() as session:
        job = session.get(Job, job_id)
        if not job or job.status == 'completed':
            return
        job.status = 'processing'
        session.commit()
        try:
            config = Path(job.source).with_name('options.json')
            options = json.loads(config.read_text()) if config.exists() else {}
            job.metrics = convert(Path(job.source), Path(job.output), job.operation, job.separator, int(job.sheet), options)
            job.status = 'completed'
        except Exception as exc:
            logging.exception('Importação %s falhou', job_id)
            job.status = 'failed'
            job.error = str(exc) if isinstance(exc, ValueError) else 'Não foi possível ler ou converter o arquivo. Confira o formato e o conteúdo.'
        session.commit()


@asynccontextmanager
async def lifespan(app):
    with engine.begin() as connection:
        initialize(connection, Base.metadata)
    if os.environ.get('FILEFLOW_QUEUE', 'local') == 'local':
        with Session() as session:
            interrupted = session.scalars(select(Job).where(Job.status.in_(['queued', 'processing']))).all()
            for job in interrupted:
                job.status = 'failed'
                job.error = 'Processamento interrompido pelo reinício do servidor. Envie novamente.'
            session.commit()
    yield


app = FastAPI(title='FileFlow', version='0.12.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')


origin = os.getenv('FILEFLOW_URL', 'http://127.0.0.1:8000').rstrip('/')
app.add_middleware(SessionMiddleware, secret_key=os.getenv('SESSION_SECRET') or secrets.token_hex(32),
                   session_cookie='flow_oidc', max_age=600, https_only=origin.startswith('https:'))
oauth = OAuth()
providers = {
    'google': 'https://accounts.google.com',
    'microsoft': 'https://login.microsoftonline.com/consumers/v2.0',
}
enabled = []
for provider, issuer in providers.items():
    client_id = os.getenv(provider.upper() + '_CLIENT_ID')
    secret = os.getenv(provider.upper() + '_CLIENT_SECRET')
    if client_id and secret:
        oauth.register(provider, client_id=client_id, client_secret=secret,
                       server_metadata_url=issuer + '/.well-known/openid-configuration',
                       client_kwargs={'scope': 'openid email profile', 'code_challenge_method': 'S256',
                                      'token_endpoint_auth_method': 'client_secret_post'})
        enabled.append(provider)



@app.get('/auth/providers')
def provider_list():
    return enabled


@app.get('/auth/link')
def link_details(request: Request):
    return {'email': request.session.get('link_email')}


@app.get('/auth/{provider}')
async def begin(provider: str, request: Request):
    if provider not in enabled:
        raise HTTPException(404, 'Provedor não configurado.')
    try:
        return await oauth.create_client(provider).authorize_redirect(request, f'{origin}/auth/{provider}/callback', prompt='select_account')
    except Exception:
        return RedirectResponse('/?login=failed', 303)


@app.get('/auth/{provider}/callback')
async def callback(provider: str, request: Request):
    if provider not in enabled:
        raise HTTPException(404)
    try:
        result = await oauth.create_client(provider).authorize_access_token(request)
        claims = result['userinfo']
        issuer = providers[provider] if provider == 'google' else 'https://login.microsoftonline.com/9188040d-6c67-4c5b-b112-36a304b66dad/v2.0'
        if claims.get('iss') != issuer or not claims.get('sub'):
            return RedirectResponse('/?login=failed', 303)
        key = provider + ':' + claims['iss'] + ':' + claims['sub']
    except Exception:
        return RedirectResponse('/?login=failed', 303)
    owner = 'external:' + hashlib.sha256(key.encode()).hexdigest()
    with Session() as db:
        link = db.get(SocialLogin, owner)
        if link:
            return start_session(db, link.owner, request, RedirectResponse('/?login=complete', 303))
        email = str(claims.get('email') or '').strip().casefold()
        trusted = provider == 'google' and claims.get('email_verified') is True and '@' in email
        alias = db.get(EmailLogin, email) if email else None
        existing = db.scalar(select(EmailLogin).where(EmailLogin.owner == owner))
        if existing and existing.email != email:
            return RedirectResponse('/?login=conflict', 303)
        if alias and alias.owner != owner:
            if not trusted or not db.get(Account, alias.owner):
                return RedirectResponse('/?login=conflict', 303)
            token = secrets.token_urlsafe(32)
            db.query(LinkRequest).filter(LinkRequest.expires <= time.time()).delete()
            db.add(LinkRequest(digest=hashlib.sha256(token.encode()).hexdigest(), subject=owner,
                               owner=alias.owner, email=email, expires=int(time.time()) + 300))
            db.commit()
            request.session['link_token'] = token
            request.session['link_email'] = email
            return RedirectResponse('/?login=link#perfil', 303)
        if email and not alias and db.get(Account, email):
            return RedirectResponse('/?login=conflict', 303)
        if not db.get(Identity, owner):
            db.add(Identity(owner=owner, provider=provider,
                            label=claims.get('name') or email or provider))
        if trusted and not alias and not db.scalar(select(EmailLogin).where(EmailLogin.owner == owner)):
            db.add(EmailLogin(owner=owner, email=email))
            db.merge(VerifiedEmail(owner=owner, email=email))
        return start_session(db, owner, request, RedirectResponse('/?login=complete', 303))


@app.post('/auth/link')
def link_google(request: Request, password: str = Form(...)):
    if request.headers.get('origin') != origin:
        raise HTTPException(403, 'Origem inválida.')
    token = request.session.get('link_token', '')
    digest = hashlib.sha256(token.encode()).hexdigest()
    with Session() as db:
        ticket = db.get(LinkRequest, digest, with_for_update=True)
        if not ticket or ticket.expires <= time.time():
            raise HTTPException(400, 'Confirmação expirada. Entre com Google novamente.')
        owner, subject = ticket.owner, ticket.subject
        limit_attempts(request, owner)
        account = db.get(Account, owner, with_for_update=True)
        alias = db.get(EmailLogin, ticket.email, with_for_update=True)
        if not account or not alias or alias.owner != owner or db.get(SocialLogin, subject):
            raise HTTPException(409, 'O cadastro mudou. Entre novamente.')
        if not hmac.compare_digest(account.password_hash, password_key(password, account.salt)):
            raise HTTPException(403, 'Confira sua senha do FileFlow.')
        # Keep the local account and its folder names. Merge matching folders.
        for folder in db.scalars(select(Folder).where(Folder.owner == subject)).all():
            db.merge(Folder(owner=owner, name=folder.name))
            db.delete(folder)
        db.query(JobOwner).filter_by(owner=subject).update({JobOwner.owner: owner})
        db.query(Login).filter(Login.owner.in_([subject, owner])).delete()
        db.add(SocialLogin(subject=subject, owner=owner, provider='google'))
        db.merge(VerifiedEmail(owner=owner, email=ticket.email))
        db.delete(ticket)
        request.session.pop('link_token', None)
        request.session.pop('link_email', None)
        return start_session(db, owner, request, JSONResponse({'ok': True}))


@app.middleware("http")
async def session_guard(request: Request, call_next):
    path = request.url.path
    if path.startswith('/api/'):
        if request.method != 'GET' and request.headers.get('sec-fetch-site') == 'cross-site':
            return JSONResponse({'detail': 'Origem inválida.'}, 403)
        if path not in ('/api/register', '/api/login'):
            key = hashlib.sha256(request.cookies.get('flow', '').encode()).hexdigest()
            with Session() as db:
                login = db.get(Login, key)
                if not login or login.expires <= time.time():
                    return JSONResponse({'detail': 'Entre na sua conta.'}, 401)
                request.state.owner = login.owner
                request.state.key = key
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@app.post('/api/register')
@app.post('/api/login')
def login(request: Request, code: str = Form(''), username: str = Form(...), password: str = Form(...)):
    name = username.strip().casefold()
    limit_attempts(request, name)
    if name.startswith('external:') or not 3 <= len(name) <= (254 if '@' in name else 64) or not 8 <= len(password) <= 256:
        raise HTTPException(422, 'Use 3 a 64 caracteres no usuário e 8 a 256 na senha.')
    with Session() as db:
        if request.url.path == '/api/register':
            if db.get(EmailLogin, name) or db.get(Account, name):
                raise HTTPException(409, 'Usuário ou e-mail já cadastrado.')
            if '@' not in name and not re.fullmatch(r'[^_\W]+[.][^_\W]+', name):
                raise HTTPException(422, 'Use nome.sobrenome, com letras ou números e um ponto.')
            validate_password(name, password)
            if '@' in name:
                pending = confirm_address(db, name, '', code)
                if pending:
                    return pending
                db.add(EmailLogin(email=name, owner=name))
            salt = secrets.token_hex(16)
            db.add(Account(name=name, salt=salt, password_hash=password_key(password, salt)))
        else:
            lookup = select(Account)
            if '@' in name:
                lookup = lookup.outerjoin(EmailLogin, EmailLogin.owner == Account.name).where(
                    (EmailLogin.email == name) | ((EmailLogin.owner.is_(None)) & (Account.name == name)))
            else:
                lookup = lookup.where(Account.name == name)
            account = db.scalar(lookup)
            candidate = password_key(password, account.salt if account else '00' * 16)
            if not account or not hmac.compare_digest(account.password_hash, candidate):
                raise HTTPException(401, 'Usuário ou senha inválidos.')
            name = account.name
            return start_session(db, name, request, JSONResponse({'username': name, 'profile': profile_data(db, name)}))
        return start_session(db, name, request, JSONResponse({'username': name}))


def start_session(db, name, request, response):
    old = request.cookies.get('flow')
    if old:
        db.query(Login).filter_by(digest=hashlib.sha256(old.encode()).hexdigest()).delete()
    token = secrets.token_urlsafe(32)
    db.add(Login(digest=hashlib.sha256(token.encode()).hexdigest(), owner=name,
                 expires=int(time.time()) + 86400))
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, 'Usuário já cadastrado.')
    response.set_cookie('flow', token, httponly=True, secure=request.url.scheme == 'https',
                        samesite='lax', max_age=86400)
    return response


@app.post('/api/logout')
def logout(request: Request):
    with Session() as db:
        db.delete(db.get(Login, request.state.key))
        db.commit()
    response = JSONResponse({'ok': True})
    cache.forget(request.state.key)
    response.delete_cookie('flow')
    return response


@app.get('/api/profile')
def profile(request: Request):
    with Session() as db:
        return profile_data(db, request.state.owner)


def profile_data(db, owner):
    # Aggregate collections separately so folders never duplicate the avatar.
    def field(model, column):
        return select(column).where(model.owner == owner).scalar_subquery()

    aggregate = func.json_agg if db.get_bind().dialect.name == 'postgresql' else func.json_group_array
    row = db.execute(select(
        field(Identity, Identity.provider).label('provider'),
        field(Identity, Identity.label).label('social_name'),
        field(EmailLogin, EmailLogin.email).label('email'),
        field(VerifiedEmail, VerifiedEmail.email).label('verified_email'),
        field(ProfileName, ProfileName.label).label('display_name'),
        field(Avatar, Avatar.image).label('avatar'),
        field(Folder, aggregate(Folder.name)).label('folders'),
        field(SocialLogin, aggregate(SocialLogin.provider)).label('linked')
    )).one()

    def items(value):
        return sorted(json.loads(value) if isinstance(value, str) else value or [])

    email = row.email or (owner if '@' in owner else None)
    return {'avatar': row.avatar, 'linked': items(row.linked),
            'handle': owner if not row.provider and '@' not in owner else None,
            'verified': bool(row.email and row.verified_email == row.email),
            'username': row.display_name or row.social_name or (email if '@' in owner else owner),
            'folders': items(row.folders), 'provider': row.provider or 'local', 'email': email}


@app.post('/api/profile/email')
def update_profile(request: Request, code: str = Form(''), email: str = Form(''), password: str = Form(''),
                   display_name: str = Form('')):
    owner = request.state.owner
    email = email.strip().casefold()
    label = display_name.strip()
    if len(label) > 80 or not (label or email):
        raise HTTPException(422, 'Informe um nome de até 80 caracteres ou um e-mail.')
    with Session() as db:
        alias = db.scalar(select(EmailLogin).where(EmailLogin.owner == owner))
        if email:
            limit_attempts(request, owner)
            user = db.get(Account, owner)
            if not user or not hmac.compare_digest(user.password_hash, password_key(password, user.salt)):
                raise HTTPException(403, 'Confirme a senha atual para trocar o e-mail.')
            other = db.get(EmailLogin, email)
            if other and other.owner != owner:
                raise HTTPException(409, 'E-mail já cadastrado.')
            if db.get(Account, email) and email != owner:
                raise HTTPException(409, 'E-mail já cadastrado.')
            verified = db.get(VerifiedEmail, owner)
            if alias and alias.email == email and verified and verified.email == email:
                raise HTTPException(422, 'Este e-mail já está confirmado.')
            pending = confirm_address(db, email, owner, code)
            if pending:
                return pending
            if alias:
                alias.email = email
            else:
                db.add(EmailLogin(email=email, owner=owner))
        if label:
            db.merge(ProfileName(owner=owner, label=label))
        try:
            db.commit()
        except IntegrityError:
            raise HTTPException(409, 'E-mail já cadastrado.')
        return {'ok': True}


@app.post('/api/profile/avatar')
def update_avatar(request: Request, photo: UploadFile = File(...)):
    image = thumbnail(photo.file)
    with Session() as db:
        db.merge(Avatar(owner=request.state.owner, image=image))
        db.commit()
    return {'avatar': image}


@app.delete('/api/profile/avatar')
def remove_avatar(request: Request):
    with Session() as db:
        db.query(Avatar).filter_by(owner=request.state.owner).delete()
        db.commit()
    return {'avatar': None}


@app.post('/api/folders/rename')
def rename_folder(request: Request, current: str = Form(...), name: str = Form(...)):
    owner = request.state.owner
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise HTTPException(422, 'Use de 1 a 80 caracteres.')
    with Session() as db:
        folder = db.get(Folder, (owner, current), with_for_update=True)
        if not folder:
            raise HTTPException(404, 'Pasta não encontrada.')
        if current != name:
            if db.get(Folder, (owner, name)):
                raise HTTPException(409, 'Já existe uma pasta com esse nome.')
            db.query(JobOwner).filter_by(owner=owner, folder=current).update({JobOwner.folder: name})
            folder.name = name
            try:
                db.commit()
            except IntegrityError:
                raise HTTPException(409, 'Já existe uma pasta com esse nome.')
    return {'name': name}


@app.post('/api/folders')
def create_folder(request: Request, name: str = Form(...)):
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise HTTPException(422, 'Use de 1 a 80 caracteres.')
    with Session() as db:
        db.add(Folder(owner=request.state.owner, name=name))
        try:
            db.commit()
        except IntegrityError:
            raise HTTPException(409, 'Pasta já existente.')
    return {'name': name}


@app.post('/api/jobs/{identifier}/move')
def move(identifier: str, request: Request, folder: str = Form('')):
    with Session() as db:
        item = db.get(JobOwner, identifier)
        if not item or item.owner != request.state.owner:
            raise HTTPException(404, 'Arquivo não encontrado.')
        if folder and not db.get(Folder, (request.state.owner, folder), with_for_update=True):
            raise HTTPException(404, 'Pasta não encontrada.')
        item.folder = folder
        db.commit()
    return {'folder': folder}


@app.get('/', include_in_schema=False)
def index():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/health')
def health():
    return {'status': 'ok'}


def public(job):
    return {'id': job.id, 'filename': job.filename, 'operation': job.operation,
            'status': job.status, 'metrics': job.metrics, 'error': job.error,
            'created_at': job.created_at,
            'download_url': f'/api/jobs/{job.id}/download' if job.status == 'completed' else None}


from app.analysis import analyze, summarize
from app import analysis_cache as cache


@app.post('/api/analysis/query')
def query_table(request: Request, token: str = Form(...), dashboard: str = Form(...)):
    table = cache.lookup(request.state.key, token)
    if not table:
        raise HTTPException(410, 'Análise expirada.')
    headers, rows = table
    return summarize(rows, headers, dashboard)


@app.post('/api/analysis')
def analyze_upload(request: Request, file: UploadFile = File(...), separator: str = Form('auto'),
                   sheet: int = Form(0, ge=0), header: int = Form(0, ge=0), dashboard: str = Form(''),
                   folder: str = Form('')):
    from tempfile import NamedTemporaryFile
    from shutil import copyfileobj
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in ('.csv', '.xlsx', '.xlsm') or separator not in (*SEPARATORS, 'auto'):
        raise HTTPException(422, 'Envie CSV, XLSX ou XLSM com separador válido.')
    if folder and not dashboard:
        with Session() as db:
            if not db.get(Folder, (request.state.owner, folder)):
                raise HTTPException(404, 'Pasta não encontrada.')
        identifier = uuid4().hex
        directory = STORAGE / identifier
        directory.mkdir()
        source, output = directory / ('source' + suffix), directory / 'resumo.pdf'
        try:
            with source.open('wb') as stream:
                copyfileobj(file.file, stream, length=1024*1024)
            data = analyze(source, separator, sheet, header, summary_path=output, session_key=request.state.key)
            with Session.begin() as db:
                if not db.get(Folder, (request.state.owner, folder), with_for_update=True):
                    raise HTTPException(404, 'Pasta não encontrada.')
                db.add(Job(id=identifier, filename=Path(file.filename).name, operation='analysis',
                           status='completed', separator=separator, sheet=str(sheet),
                           source=str(source), output=str(output),
                           metrics=dict(rows=data['rows'], columns=len(data['columns']), header_row=data['header'])))
                db.flush()
                db.add(JobOwner(job_id=identifier, owner=request.state.owner, folder=folder))
        except Exception:
            source.unlink(missing_ok=True)
            output.unlink(missing_ok=True)
            directory.rmdir()
            raise
        return dict(data, saved_id=identifier, folder=folder)
    with NamedTemporaryFile(dir=STORAGE, suffix=suffix, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            copyfileobj(file.file, tmp, length=1024*1024)
            tmp.close()
            return analyze(path, separator, sheet, header, dashboard, session_key=request.state.key)
        finally:
            tmp.close()
            path.unlink(missing_ok=True)


@app.get('/api/jobs/{identifier}/analysis')
@app.post('/api/jobs/{identifier}/analysis')
def analyze_original(identifier: str, request: Request, dashboard: str = Form('')):
    with Session() as db:
        job = db.scalar(visible_jobs(request).where(Job.id == identifier))
        if not job or not Path(job.source).is_file():
            raise HTTPException(404, 'Arquivo original indisponível.')
        path, separator, sheet = Path(job.source), job.separator, int(job.sheet)
        header = (job.metrics or {}).get('header_row', 0)
    return analyze(path, separator, sheet, header, dashboard, session_key=request.state.key)


@app.post('/api/preview')
@app.post('/api/jobs', status_code=202)
async def submit(request: Request, file: UploadFile = File(...), operation: str = Form(...),
                 separator: str = Form('auto'), sheet: int = Form(0),
                 columns: str = Form(''), header: int = Form(0), folder: str = Form(''), trim: bool = Form(False), drop_empty: bool = Form(False),
                 deduplicate: bool = Form(False)):
    if operation not in OPERATIONS or separator not in (*SEPARATORS, 'auto') or sheet < 0:
        raise HTTPException(422, 'Operação, separador ou aba inválidos.')
    extension = Path(file.filename or '').suffix.lower()
    expected, output_extension = OPERATIONS[operation]
    kind = '.xlsx' if extension == '.xlsm' else extension
    if kind not in ('.csv', '.xlsx') or (expected and kind != expected):
        raise HTTPException(422, 'Arquivo incompatível com a operação escolhida.')
    if folder:
        with Session() as db:
            if not db.get(Folder, (request.state.owner, folder)):
                raise HTTPException(404, 'Pasta não encontrada.')
    selected = None
    if operation == 'xlsx_to_pdf' and columns:
        try:
            selected = sorted({int(v) - 1 for v in columns.split(',')})
            if selected[0] < 0 or selected[-1] >= 100:
                raise ValueError
        except ValueError:
            raise HTTPException(422, 'Seleção de colunas inválida.')
    identifier = uuid4().hex
    destination = folder
    folder = STORAGE / identifier
    folder.mkdir()
    source, output = folder / ('source' + extension), folder / ('resultado' + output_extension)
    size = 0
    try:
        with source.open('wb') as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                stream.write(chunk)
        if size == 0:
            raise HTTPException(422, 'O arquivo está vazio.')
    except Exception:
        source.unlink(missing_ok=True)
        folder.rmdir()
        raise
    finally:
        await file.close()
    options = dict(trim=trim, drop_empty=drop_empty, deduplicate=deduplicate) if operation == 'clean' else {}
    if operation == 'xlsx_to_pdf':
        options = dict(pdf=True, header=header, columns=selected)
    if request.url.path.endswith('/preview'):
        from starlette.concurrency import run_in_threadpool
        try:
            headers, rows, metrics = await run_in_threadpool(prepare, source, separator, sheet, options)
            return {'headers': headers, 'rows': rows[:10], 'metrics': metrics}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(422, 'Confira o formato do arquivo e o separador.') from exc
        finally:
            source.unlink(missing_ok=True)
            folder.rmdir()
    if options:
        (folder / 'options.json').write_text(json.dumps(options))
    with Session() as session:
        if destination and not session.get(Folder, (request.state.owner, destination), with_for_update=True):
            raise HTTPException(409, 'A pasta mudou. Atualize a página e tente novamente.')
        job = Job(id=identifier, filename=(file.filename or 'arquivo')[:255], operation=operation,
                  separator=separator, sheet=str(sheet), source=str(source), output=str(output))
        session.add(job)
        if request.state.owner:
            session.add(JobOwner(job_id=identifier, owner=request.state.owner, folder=destination))
        session.commit()
        response = public(job)
    if os.environ.get('FILEFLOW_QUEUE', 'local') == 'celery':
        try:
            from app.worker import process_file
            process_file.delay(identifier)
        except Exception:
            with Session() as session:
                job = session.get(Job, identifier)
                job.status, job.error = 'failed', 'Fila indisponível. Tente novamente.'
                session.commit()
            raise HTTPException(503, 'Fila indisponível. Tente novamente.')
    else:
        pool.submit(run_job, identifier)
    return response


@app.get('/api/jobs')
def list_jobs(request: Request):
    with Session() as session:
        query = visible_jobs(request).add_columns(JobOwner.folder).order_by(Job.created_at.desc())
        return [dict(public(job), folder=folder) for job, folder in session.execute(query)]


@app.get('/api/jobs/{identifier}/original')
def original(identifier: str, request: Request):
    with Session() as db:
        job = db.scalar(visible_jobs(request).where(Job.id == identifier))
        if not job:
            raise HTTPException(404, 'Arquivo não encontrado.')
        return FileResponse(job.source, filename=Path(job.filename).name, media_type='application/octet-stream')


@app.get('/api/jobs/{identifier}')
def get_job(identifier: str, request: Request):
    with Session() as session:
        job = session.scalar(visible_jobs(request).where(Job.id == identifier))
        if not job:
            raise HTTPException(404, 'Processamento não encontrado.')
        return public(job)


@app.get('/api/jobs/{identifier}/download')
def download(identifier: str, request: Request):
    with Session() as session:
        job = session.scalar(visible_jobs(request).where(Job.id == identifier))
        if not job:
            raise HTTPException(404, 'Processamento não encontrado.')
        if job.status != 'completed':
            raise HTTPException(409, 'Resultado ainda não está disponível.')
        return FileResponse(job.output, filename=Path(job.output).name, media_type='application/pdf' if job.operation == 'analysis' else None)
