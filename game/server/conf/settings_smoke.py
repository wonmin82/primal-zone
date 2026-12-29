"""Quick/Full 실제 서버 전용 설정. dev.py가 만든 격리 환경에서만 로드한다."""

import os
import sys

from server.conf.smoke_support import owned_run, require_smoke, smoke_timings

_run, _content = owned_run()
if _content != "normal":
    from world.content_selection import select_isolated

    select_isolated(_content)

from server.conf import secret_settings  # noqa: E402
from server.conf.settings import *  # noqa: E402,F403

if hasattr(secret_settings, "DATABASES"):
    raise RuntimeError("smoke DB 설정 덮어쓰기는 허용되지 않습니다.")
PRIMAL_SMOKE = True
PRIMAL_SMOKE_CONTENT = _content
PRIMAL_SMOKE_RUN_DIR = str(_run)
PRIMAL_SMOKE_MODE = os.environ["PRIMAL_SMOKE_MODE"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(_run / "evennia-smoke.sqlite3"),
        # 재시작 시 Portal과 Server의 SQLite read→write 승격 경합을 직렬화한다.
        "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE"},
    }
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
NEW_ACCOUNT_REGISTRATION_ENABLED = False
WEBSERVER_INTERFACES = ["127.0.0.1"]
WEBSOCKET_CLIENT_INTERFACE = "127.0.0.1"
WEBSERVER_PORTS = [(int(os.environ["PRIMAL_SMOKE_HTTP"]), int(os.environ["PRIMAL_SMOKE_INTERNAL"]))]
WEBSOCKET_CLIENT_PORT = int(os.environ["PRIMAL_SMOKE_WS"])
WEBSOCKET_CLIENT_URL = f"ws://127.0.0.1:{WEBSOCKET_CLIENT_PORT}"
AMP_PORT = int(os.environ["PRIMAL_SMOKE_AMP"])
AMP_HOST = AMP_INTERFACE = "127.0.0.1"
SSH_ENABLED = SSL_ENABLED = TELNET_ENABLED = False

for _key, _value in smoke_timings(PRIMAL_SMOKE_MODE).items():
    globals()["PRIMAL_" + _key] = _value

# 초기화/fixture와 동일한 DB guard를 설정 로드 시에도 적용한다.

require_smoke(sys.modules[__name__])


def _guard_connection(event, args):
    if event == "sqlite3.connect":
        require_smoke(sys.modules[__name__])
        if str(args[0]) != str(_run / "evennia-smoke.sqlite3"):
            raise RuntimeError("실제 SQLite 연결이 smoke 소유 경로와 다릅니다.")


sys.addaudithook(_guard_connection)

# 운영 hook을 위임하고 Full에만 실제 death 생성 관측을 설치한다.
AT_SERVER_STARTSTOP_MODULE = "server.conf.smoke_startstop"
