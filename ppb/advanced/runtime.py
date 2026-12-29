"""Bound local work and publish files only after a successful operation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore


@contextmanager
def atomic_output(output):
    """Keep an existing output intact if a renderer fails or is interrupted."""
    target = Path(output).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.ppb-', dir=target.parent) as folder:
        candidate = Path(folder) / target.name
        yield candidate
        os.replace(candidate, target)


def tool_path(name):
    """Resolve an executable consistently for checks and actual jobs."""
    if name in ('ffmpeg', 'ffprobe', 'ffplay') and (folder := os.getenv('PPB_FFMPEG_DIR')):
        name = str(Path(folder).expanduser().resolve() / (name + ('.exe' if os.name == 'nt' else '')))
    return shutil.which(name)


def missing_tool(name):
    return f'Install {name} and add it to PATH, or set PPB_FFMPEG_DIR to the FFmpeg bin directory.'


def tool(name, *args, timeout=180, data=None):
    binary = tool_path(name)
    if not binary:
        raise RuntimeError(missing_tool(name) if name in ('ffmpeg', 'ffprobe', 'ffplay') else f'Install {name} and put it on PATH')
    result = subprocess.run([binary, *map(str, args)], input=data, capture_output=True,
                            check=False, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{name}: {result.stderr.decode(errors="replace")[-2000:].strip()}')
    return result.stdout


class Resources:
    """Per-process limits; code that owns a pool also owns draining it."""
    def __init__(self, workers=2, queue=4):
        if type(workers) is not int or not 1 <= workers <= 4:
            raise ValueError('workers must be 1–4')
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='ppb')
        self.slots = BoundedSemaphore(workers + queue)
        self.speech = BoundedSemaphore(1)
        self.video = BoundedSemaphore(1)

    def submit(self, fn, *args):
        if not self.slots.acquire(blocking=False):
            raise RuntimeError('Job queue full; retry after a job finishes')
        try:
            future = self.executor.submit(fn, *args)
        except BaseException:
            self.slots.release()
            raise
        future.add_done_callback(lambda _: self.slots.release())
        return future

    def close(self):
        self.executor.shutdown(wait=True, cancel_futures=True)
