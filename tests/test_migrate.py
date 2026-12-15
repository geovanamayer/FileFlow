import os

import pytest
from sqlalchemy import select

from app.migrate import Base, connect, transfer


def test_transfer():
    source = connect('sqlite://')
    target = connect(os.getenv('FILEFLOW_TEST_POSTGRES', 'sqlite://'))
    Base.metadata.create_all(source)
    tables = Base.metadata.tables
    with source.begin() as db:
        db.execute(tables['accounts'].insert(), dict(name='teste', salt='a', password_hash='b'))
        db.execute(tables['logins'].insert(), dict(owner='teste', digest='c', expires=1))
        db.execute(tables['jobs'].insert(), dict(id='1', filename='ação.csv', operation='validate',
                   separator=';', sheet='0', source='in', output='out', status='completed',
                   metrics={'linhas': 5}))
    assert transfer(source, target)['jobs'] == 1
    with target.connect() as db:
        assert not db.execute(select(tables['logins'])).first()
    with pytest.raises(ValueError, match='destino'):
        transfer(source, target)


def test_supabase_url():
    db = connect('postgresql://demo@abc.pooler.supabase.com:5432/postgres')
    assert db.url.query['sslmode'] == 'require'
    assert db.get_execution_options()['schema_translate_map'][None] == 'fileflow'
