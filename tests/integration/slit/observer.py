"""Independent CA observer process: no shared PyEpics PV/chid cache."""
import json
import subprocess
import sys
import threading
from pathlib import Path


def worker():
    from epics import PV
    from slit.rig import Client
    client = Client(PV)
    try:
        for line in sys.stdin:
            try:
                name = json.loads(line)
                if name is None:
                    break
                reply = {'value': float(client.get(name))}
            except Exception as error:
                reply = {'error': str(error)}
            print(json.dumps(reply), flush=True)
    finally:
        client.close()


class IsolatedObserver:
    def __init__(self):
        self.process = subprocess.Popen(
            [sys.executable, '-m', 'slit.observer'],
            cwd=str(Path(__file__).resolve().parents[1]),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, bufsize=1)

    def get(self, name):
        process = self.process
        if process is None or process.poll() is not None:
            raise RuntimeError('CA observer not running')
        process.stdin.write(json.dumps(name)+'\n')
        process.stdin.flush()
        # Bound the IPC wait as well as the underlying CA read.
        result = []
        reader = threading.Thread(target=lambda: result.append(process.stdout.readline()),
                                  daemon=True)
        reader.start()
        reader.join(5)
        if reader.is_alive():
            self.close()
            raise RuntimeError('CA observer reply timeout: '+name)
        if not result or not result[0]:
            raise RuntimeError('CA observer exited: '+name)
        reply = json.loads(result[0])
        if 'error' in reply:
            raise RuntimeError(reply['error'])
        return reply['value']

    def close(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            if process.poll() is None:
                try:
                    process.stdin.write('null\n')
                    process.stdin.flush()
                    process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(timeout=3)
        finally:
            process.stdin.close()
            process.stdout.close()


if __name__ == '__main__':
    worker()
