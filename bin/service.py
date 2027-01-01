"""Manage only the local processes launched for this workspace."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / '.runtime'
RUN.mkdir(exist_ok=True)
os.chdir(ROOT)
HOME = Path.home()
os.environ['PATH'] += f':{HOME}/.local/bin:/opt/homebrew/bin:{HOME}/.nvm/versions/node/v24.14.0/bin'
COMFY = HOME / 'Documents/ComfyUI'
MAIN = HOME / 'ComfyUI-Installs/ComfyUI/ComfyUI/main.py'
PYTHON = COMFY / '.venv/bin/python'
LOCAL = 'http://127.0.0.1:8017'
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def identity(pid):
    result = subprocess.run(['/bin/ps', '-ww', '-p', str(pid), '-o', 'lstart=,command='],
                            capture_output=True, text=True)
    return result.stdout.strip()


def current(name):
    path = RUN / (name + '.pid')
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    pid = record['pid']
    if pid > 1 and identity(pid) == record['identity']:
        return record
    path.unlink()
    return None


def ready(url):
    try:
        with http.open(url, timeout=1) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def terminate(name):
    record = current(name)
    if not record:
        return
    pid = record['pid']
    if os.getpgid(pid) != pid:
        raise RuntimeError(f'{name} 进程组不匹配，已取消停止')
    # Each managed service owns a private session, including any inference children.
    for sig, seconds in [(signal.SIGTERM, 10), (signal.SIGKILL, 3)]:
        try:
            os.killpg(pid, sig)
            for _ in range(seconds * 10):
                time.sleep(.1)
                os.killpg(pid, 0)
        except ProcessLookupError:
            (RUN / (name + '.pid')).unlink(missing_ok=True)
            print(f'{name} 已停止')
            return
    raise RuntimeError(f'{name} 尚未退出，请检查 PID {pid}')


def launch(name, args, port, endpoint, created, env):
    if current(name):
        return
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('127.0.0.1', port))
        except OSError as exc:
            raise RuntimeError(f'端口 {port} 不可用，未操作占用进程') from exc
    print(f'正在启动 {name} …', flush=True)
    with open(name + '.log', 'ab') as log:
        proc = subprocess.Popen(args, env=env, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    # Wait for exec and record the process start time as well as the absolute command.
    fingerprint = identity(proc.pid)
    if not fingerprint or proc.poll() is not None:
        raise RuntimeError(f'{name} 启动失败，请检查 {name}.log')
    state = RUN / (name + '.pid')
    temp = state.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(pid=proc.pid, identity=fingerprint, port=port)))
    temp.replace(state)
    created.append(name)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        if ready(f'http://127.0.0.1:{port}{endpoint}'):
            return
        time.sleep(.5)
    raise RuntimeError(f'{name} 未就绪，请检查 {ROOT}/{name}.log')


def start():
    node = shutil.which('node')
    if not node:
        raise RuntimeError('未找到 Node.js')
    env = os.environ.copy()
    existing = current('server')
    port = existing['port'] if existing else int(env.get('PORT', '9077'))
    created = []
    try:
        if not env.get('COMFY_URL') and MAIN.is_file() and PYTHON.is_file():
            (RUN / 'custom_nodes').mkdir(exist_ok=True)
            for rel in ['models', 'custom_nodes/ComfyUI-GGUF']:
                link = RUN / rel
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(COMFY / rel)
            env.update(COMFY_DIR=str(RUN), COMFY_URL=LOCAL, PYTORCH_ENABLE_MPS_FALLBACK='1')
            launch('comfy', [PYTHON, MAIN, '--base-directory', RUN, '--port', '8017',
                             '--listen', '127.0.0.1', '--disable-auto-launch',
                             '--disable-all-custom-nodes', '--whitelist-custom-nodes',
                             'ComfyUI-GGUF'], 8017, '/system_stats', created, env)
        launch('server', [node, ROOT / 'server.mjs'], port, '/', created, env)
        url = f'http://127.0.0.1:{port}'
        if not ready(url + '/'):
            raise RuntimeError('工作台未响应，请运行 bin/reset.sh')
        print('工作台已运行', url)
    except BaseException:
        for name in reversed(created):
            terminate(name)
        raise


def stop():
    terminate('server')
    terminate('comfy')
    print('工作台已停止')


if __name__ == '__main__':
    try:
        with (RUN / 'service.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            action = sys.argv[1]
            if action in ('stop', 'reset'):
                stop()
            if action in ('start', 'reset'):
                start()
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
