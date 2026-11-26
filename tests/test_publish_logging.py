"""The publish command logs this package's diagnostics to the journal (O69's
photo preflight lines are INFO) and never a request URL (a Bot API URL
carries the bot token)."""
from __future__ import annotations

import subprocess
import sys

SCRIPT = """
import logging
from cyberalertx.tools.publish import setup_logging
setup_logging()
logging.getLogger("cyberalertx.publish.destinations").info("telegram photo {\\"stage\\": \\"preflight\\"}")
logging.getLogger("httpx").info("HTTP Request: POST https://api.telegram.org/bot123:SECRET/sendPhoto")
logging.getLogger("urllib3").info("an unrelated library line")
"""


def test_publish_logs_package_info_and_never_request_urls() -> None:
    out = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=60, check=True)
    assert 'telegram photo {"stage": "preflight"}' in out.stderr
    assert "SECRET" not in out.stderr and "api.telegram.org" not in out.stderr
    assert "unrelated library" not in out.stderr
