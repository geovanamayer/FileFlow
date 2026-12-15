from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


def connect(url):
    parsed = make_url(url)
    if parsed.get_backend_name() in ('postgres', 'postgresql'):
        parsed = parsed.set(drivername='postgresql+psycopg')
        if parsed.host and parsed.host.endswith(('.supabase.co', '.supabase.com')):
            parsed = parsed.update_query_dict({'sslmode': 'require'})
        return create_engine(parsed, pool_pre_ping=True, hide_parameters=True,
                             execution_options={'schema_translate_map': {None: 'fileflow'}})
    return create_engine(parsed)


def initialize(connection, metadata):
    if connection.dialect.name == 'postgresql':
        connection.exec_driver_sql('CREATE SCHEMA IF NOT EXISTS fileflow')
        connection.exec_driver_sql('REVOKE ALL ON SCHEMA fileflow FROM PUBLIC')
    metadata.create_all(connection)
