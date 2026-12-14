import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Request, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import JSON, Column, DateTime, String, create_engine, select
from sqlalchemy.orm import declarative_base, sessionmaker

from app.converter import convert, prepare, SEPARATORS

ROOT = Path(__file__).resolve().parent
STORAGE = Path(os.environ.get('FILEFLOW_STORAGE', 'runtime')).resolve()
STORAGE.mkdir(parents=True, exist_ok=True)
engine = create_engine(os.environ.get('DATABASE_URL', 'sqlite:///' + str(STORAGE / 'fileflow.db')))
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()
pool = ThreadPoolExecutor(max_workers=2)
OPERATIONS = {'clean': (None, '.xlsx'), 'csv_to_xlsx': ('.csv', '.xlsx'), 'xlsx_to_csv': ('.xlsx', '.csv'),
              'xlsx_to_pdf': ('.xlsx', '.pdf'), 'validate': (None, '.xlsx')}
MAX_BYTES = 10 * 1024 * 1024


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
    Base.metadata.create_all(engine)
    if os.environ.get('FILEFLOW_QUEUE', 'local') == 'local':
        with Session() as session:
            interrupted = session.scalars(select(Job).where(Job.status.in_(['queued', 'processing']))).all()
            for job in interrupted:
                job.status = 'failed'
                job.error = 'Processamento interrompido pelo reinício do servidor. Envie novamente.'
            session.commit()
    yield


app = FastAPI(title='FileFlow', version='0.2.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')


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


@app.post('/api/preview')
@app.post('/api/jobs', status_code=202)
async def submit(request: Request, file: UploadFile = File(...), operation: str = Form(...),
                 separator: str = Form('auto'), sheet: int = Form(0),
                 trim: bool = Form(False), drop_empty: bool = Form(False),
                 deduplicate: bool = Form(False)):
    if operation not in OPERATIONS or separator not in (*SEPARATORS, 'auto') or sheet < 0:
        raise HTTPException(422, 'Operação, separador ou aba inválidos.')
    extension = Path(file.filename or '').suffix.lower()
    expected, output_extension = OPERATIONS[operation]
    if extension not in ('.csv', '.xlsx') or (expected and extension != expected):
        raise HTTPException(422, 'Arquivo incompatível com a operação escolhida.')
    identifier = uuid4().hex
    folder = STORAGE / identifier
    folder.mkdir()
    source, output = folder / ('source' + extension), folder / ('resultado' + output_extension)
    size = 0
    try:
        with source.open('wb') as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, 'Limite de upload: 10 MB.')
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
        job = Job(id=identifier, filename=(file.filename or 'arquivo')[:255], operation=operation,
                  separator=separator, sheet=str(sheet), source=str(source), output=str(output))
        session.add(job)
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
def list_jobs():
    with Session() as session:
        return [public(job) for job in session.scalars(select(Job).order_by(Job.created_at.desc()).limit(20))]


@app.get('/api/jobs/{identifier}')
def get_job(identifier: str):
    with Session() as session:
        job = session.get(Job, identifier)
        if not job:
            raise HTTPException(404, 'Processamento não encontrado.')
        return public(job)


@app.get('/api/jobs/{identifier}/download')
def download(identifier: str):
    with Session() as session:
        job = session.get(Job, identifier)
        if not job:
            raise HTTPException(404, 'Processamento não encontrado.')
        if job.status != 'completed':
            raise HTTPException(409, 'Resultado ainda não está disponível.')
        return FileResponse(job.output, filename=Path(job.output).name)
