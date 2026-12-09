"""Start the WORK panel and mission executor together on the local computer."""
import argparse
import os
import secrets
import sys
import threading
from pathlib import Path
from work01 import Worker
from planner import Planner
from local_planner import Console, make_proposer
from missions import Missions
from mission_planner import MissionPlanner, local_proposer
from bound_inputs import local_bound_proposer
from local_chat import make_chat
from work_panel import make_server
from supervisor import Supervisor
from execution_lock import execution_lock, Busy


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True)
    p.add_argument('--port', type=int, default=8766)
    p.add_argument('--model', default='qwen3:0.6b')
    p.add_argument('--stop-on-stdin-eof', action='store_true', help='opt-in managed launch: close stdin to stop cleanly')
    a = p.parse_args()
    root = Path(a.root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    try:
        with execution_lock(root,name='launcher'):
            return launch(a)
    except Busy:
        print('Ya existe otro lanzador para esta carpeta.',file=sys.stderr)
        return 2


def launch(a):
    token = os.environ.get('SJM_WORK_TOKEN') or secrets.token_urlsafe(32)
    worker = Worker(a.root)
    console = Console(worker, make_proposer(a.model))
    with make_server(worker, Planner(worker), console, token, a.port, missions=Missions(worker), mission_planner=MissionPlanner(worker,local_proposer(a.model),local_bound_proposer(a.model)),chat=make_chat(a.model)) as server:
        # Bind and validate first, so a port or token error cannot orphan a child.
        supervisor = Supervisor([sys.executable, str(Path(__file__).with_name('mission_service.py')),
                                 '--root', str(worker.root)])
        try:
            print(f'Panel local: http://127.0.0.1:{server.server_port}/', flush=True)
            if not os.environ.get('SJM_WORK_TOKEN'):
                print('Clave de esta sesión (no compartir): '+token, flush=True)
            stop = threading.Event()
            if a.stop_on_stdin_eof:
                def watch_stdin():
                    try:
                        while sys.stdin.read(4096): pass
                    finally:
                        stop.set()
                threading.Thread(target=watch_stdin, daemon=True).start()
            server.timeout = 0.5
            while not stop.is_set() and supervisor.tick():
                server.handle_request()
            if stop.is_set():
                return 0
            print('Ejecutor detenido: límite de reinicios alcanzado.', flush=True)
            return 1
        except KeyboardInterrupt:
            return 0
        finally:
            supervisor.close()


if __name__ == '__main__':
    sys.exit(main())
