"""Start the WORK panel and mission executor together on the local computer."""
import argparse
import os
import secrets
import subprocess
import sys
from pathlib import Path
from work01 import Worker
from planner import Planner
from local_planner import Console, make_proposer
from missions import Missions
from mission_planner import MissionPlanner, local_proposer
from work_panel import make_server


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True)
    p.add_argument('--port', type=int, default=8766)
    p.add_argument('--model', default='qwen3:0.6b')
    a = p.parse_args()
    token = os.environ.get('SJM_WORK_TOKEN') or secrets.token_urlsafe(32)
    worker = Worker(a.root)
    console = Console(worker, make_proposer(a.model))
    with make_server(worker, Planner(worker), console, token, a.port, missions=Missions(worker), mission_planner=MissionPlanner(worker,local_proposer(a.model))) as server:
        # Bind and validate first, so a port or token error cannot orphan a child.
        child = subprocess.Popen([sys.executable, str(Path(__file__).with_name('mission_service.py')),
                                  '--root', str(worker.root)])
        try:
            print(f'Panel local: http://127.0.0.1:{server.server_port}/', flush=True)
            if not os.environ.get('SJM_WORK_TOKEN'):
                print('Clave de esta sesión (no compartir): '+token, flush=True)
            server.timeout = 0.5
            while child.poll() is None:
                server.handle_request()
            return 1
        except KeyboardInterrupt:
            return 0
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == '__main__':
    sys.exit(main())
