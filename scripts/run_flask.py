"""Start the JunqiaoAI Flask app for the local watchdog / scheduled task."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app  # noqa: E402

if __name__ == "__main__":
    app.app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
