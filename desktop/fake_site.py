# The fake job site from tests/test_radar.py on a free port, for test_collector.mjs.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
import test_radar as T  # noqa: E402

srv = T.Server(("127.0.0.1", 0), T.Handler)
print("READY", srv.server_address[1], flush=True)
srv.serve_forever()
