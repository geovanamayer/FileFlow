"""Transferência inicial. Execute com o servidor e os workers parados."""
import os
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from uuid import uuid4

from dotenv import set_key
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.database import connect, initialize
from app.main import Base, ROOT, STORAGE, engine


def records(db, table):
    rows = db.execute(select(table).order_by(*table.primary_key.columns)).mappings()
    for row in rows:
        yield {key: value.replace(tzinfo=timezone.utc)
               if isinstance(value, datetime) and value.tzinfo is None else value
               for key, value in row.items()}


def transfer(source, target):
    counts = {}
    with source.connect() as src, target.begin() as dst:
        src.exec_driver_sql('BEGIN')
        initialize(dst, Base.metadata)
        for table in Base.metadata.sorted_tables:
            if dst.execute(select(table).limit(1)).first():
                raise ValueError('O destino já contém registros. Migração cancelada.')
            if table.name in ('logins', 'email_challenges'):
                continue
            rows = list(records(src, table))
            if table.name == 'jobs' and any(r['status'] in ('queued', 'processing') for r in rows):
                raise ValueError('Aguarde o fim dos processamentos.')
            if rows:
                dst.execute(table.insert(), rows)
            if list(records(dst, table)) != rows:
                raise ValueError('Divergência nos dados. Transação cancelada.')
            counts[table.name] = len(rows)
    return counts


def status(message):
    (STORAGE / 'migration-status.txt').write_text(message, encoding='utf8')
    print(message)


def migrate():
    status('Iniciando verificação local.')
    if engine.dialect.name != 'sqlite' or not Path(engine.url.database).is_file():
        raise ValueError('É necessário um banco SQLite de origem existente.')
    print('Simulação local:', transfer(engine, connect('sqlite://')))
    if input('Servidor parado? Digite MIGRAR para continuar: ').strip().upper() != 'MIGRAR':
        status('Cancelado antes da transferência. Para confirmar, digite MIGRAR.')
        return
    uri = os.getenv('SUPABASE_MIGRATION_URI') or getpass('URI do Supabase (Session pooler, porta 5432): ').strip()
    url = make_url(uri)
    if (url.drivername not in ('postgres', 'postgresql') or not url.host
            or not url.host.endswith(('.pooler.supabase.com', '.supabase.co'))
            or url.port not in (None, 5432) or url.query or not url.username):
        raise ValueError('Confira a URI do Supabase sem parâmetros extras.')
    if not url.password or url.password.startswith('['):
        status('Aguardando senha do banco. Nada aparece enquanto você digita.')
        url = url.set(password=getpass('Senha do banco: '))
    if not url.password:
        status('Senha vazia. Execute novamente e cole a senha do banco.')
        return
    target = connect(url)
    backup = STORAGE / ('backup-' + uuid4().hex + '.db')
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(engine.url.database)) as src, closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
    print('Backup local:', backup)
    status('Backup criado. Conectando ao PostgreSQL.')
    snapshot = connect(engine.url.set(database=str(backup)))
    print('Dados conferidos:', transfer(snapshot, target))
    print('Cópia concluída. Salvando conexão local…')
    set_key(str(ROOT.parent / '.env'), 'DATABASE_URL', target.url.render_as_string(hide_password=False))
    status('Migração concluída. Inicie o FileFlow e entre novamente.')


if __name__ == '__main__':
    try:
        migrate()
    except Exception as exc:
        status('Falha: ' + type(exc).__name__ + '. Confira a origem, a conexão e se o destino está vazio.')
        raise SystemExit(1) from None
