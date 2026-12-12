import os
from celery import Celery

celery = Celery('fileflow', broker=os.environ.get('REDIS_URL', 'redis://localhost:6379/0'))
celery.conf.update(task_serializer='json', accept_content=['json'], worker_prefetch_multiplier=1)


@celery.task(name='fileflow.process_file')
def process_file(identifier):
    from app.main import run_job
    run_job(identifier)
