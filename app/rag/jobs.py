"""Single-process maintenance jobs with persisted status and bounded admission."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Lock,local
from uuid import uuid4

from ..config import settings
from .ingestion import write_json,read_json

_executor=None
_lock=Lock()
_active=set()
_current=local()


class MaintenanceBusy(Exception):
    pass


def report_progress(**progress):
    path=getattr(_current,'path',None)
    if path:
        value=read_json(path);value['progress']=progress;write_json(path,value)


def get_job(identity):
    if len(identity)!=32 or any(c not in '0123456789abcdef' for c in identity):raise KeyError(identity)
    path=settings.data_dir/'jobs'/(identity+'.json')
    if not path.exists():raise KeyError(identity)
    return read_json(path)


def submit(kind, callback):
    global _executor
    with _lock:
        if len(_active)>=4:raise MaintenanceBusy('Maintenance queue is full')
        identity=uuid4().hex;_active.add(identity)
        if _executor is None:_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='graph-maintenance')
        executor=_executor
    path=settings.data_dir/'jobs'/(identity+'.json')
    write_json(path,{'id':identity,'kind':kind,'status':'queued'})
    def work():
        _current.path=path
        write_json(path,{'id':identity,'kind':kind,'status':'running'})
        try:
            result=callback()
            state=result.get('status') if isinstance(result,dict) else None
            write_json(path,{'id':identity,'kind':kind,'status':'awaiting_approval' if state=='awaiting_approval' else 'succeeded','result':result})
        except Exception as exc:
            # No provider bodies, prompts, credentials or uploaded content in errors.
            write_json(path,{'id':identity,'kind':kind,'status':'failed','error_type':type(exc).__name__,
                            'detail':'Operation failed; check/recover staging before retrying.'})
        finally:
            _current.path=None
            with _lock:_active.discard(identity)
    executor.submit(work)
    return {'id':identity,'kind':kind,'status':'queued'}


def interrupt_old_jobs():
    for path in (settings.data_dir/'jobs').glob('*.json'):
        state=read_json(path)
        if state['status'] in {'queued','running'}:
            state.update(status='interrupted',detail='Server restarted; retry the operation.')
            write_json(path,state)


def shutdown_jobs():
    global _executor
    with _lock:executor=_executor;_executor=None
    if executor:executor.shutdown(wait=True)
