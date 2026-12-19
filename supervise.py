"""Keeps agent.py running: restarts it after a crash, passes on Railway's stop signal, and stays down when asked."""
import signal
import subprocess
import sys
import time

child = None
leaving = False


def stop(*_):
    global leaving
    leaving = True
    if child and child.poll() is None:
        child.terminate()


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
wait = 10
while True:
    started = time.time()
    child = subprocess.Popen([sys.executable, "-u", "/app/agent.py"])
    if leaving:
        child.terminate()
    code = child.wait()
    if leaving or code == 42:      # Railway is stopping us, or !shutdown
        sys.exit(0)
    if code == 43:                 # wrong settings: trying again would not help, the message above says what to fix
        sys.exit(1)
    wait = 10 if time.time() - started > 300 else min(wait * 2, 300)
    print(f"agent stopped (exit {code}); starting again in {wait}s", flush=True)
    for _ in range(wait):
        if leaving:
            sys.exit(0)
        time.sleep(1)
