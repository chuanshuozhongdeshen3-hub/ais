"""在独立临时库上运行六组浏览器测试。仅访问本机应用和模拟服务。"""
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import app


def run(suite):
    with tempfile.TemporaryDirectory() as temp:
        app.DB = Path(temp) / "ledger.sqlite"
        app.storage.init(app.DB)
        with app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/"
                subprocess.run(["node", "tests/browser/run.cjs", suite, url], cwd=ROOT, check=True)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    app.Handler.log_message = lambda *args: None
    for suite_name in ("harness", "studies", "agent", "regression", "quality", "assurance"):
        run(suite_name)
