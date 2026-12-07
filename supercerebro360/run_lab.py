"""Run the isolated Python core on loopback, without enabling cloud inference."""
import argparse
import os
from gateway import Gateway
from service import LabService
from providers import build_core


def make_gateway(db_path, credentials, *, factory=build_core):
    return Gateway(LabService(db_path, factory=factory, verified_free=()), credentials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='Dedicated laboratory SQLite file')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    credentials = {app: os.environ.get(var, '') for app, var in
                   [('ia360', 'SJM_IA360_TOKEN'), ('kairos360', 'SJM_KAIROS360_TOKEN')]}
    try:
        gateway = make_gateway(args.db, credentials)
        with gateway.server(args.port) as server:
            print('SJM lab listening on 127.0.0.1:%s; cloud disabled' % server.server_port, flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (ValueError, OSError) as exc:
        parser.exit(1, 'Laboratory startup failed: %s\n' % type(exc).__name__)


if __name__ == '__main__':
    main()
