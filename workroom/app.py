#!/usr/bin/env python3
import argparse
from pathlib import Path

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from workroom.web.actions import PortalActionsMixin
from workroom.admin.views import AdminViewsMixin
from workroom.web.api import PortalApiMixin
from workroom.core.auth import PortalAuthMixin
from workroom.files.views import FileViewsMixin
from workroom.web.http import PortalHttpMixin
from workroom.core.model import Portal
from workroom.core.settings import PORTAL_HOME
from workroom.web.router import PortalRouterMixin
from workroom.web.user_views import UserViewsMixin


class Handler(
    PortalRouterMixin,
    PortalApiMixin,
    PortalAuthMixin,
    PortalHttpMixin,
    PortalActionsMixin,
    AdminViewsMixin,
    UserViewsMixin,
    FileViewsMixin,
    BaseHTTPRequestHandler,
):
    server_version = "WorkroomPortal/0.1"


def main():
    parser = argparse.ArgumentParser(description="Workroom Portal 서버를 켠다.")
    parser.add_argument("--config", type=Path, default=PORTAL_HOME / "portal_config.json")
    args = parser.parse_args()
    if not args.config.exists():
        raise SystemExit(f"설정 파일이 없습니다: {args.config}\n먼저 python3 -m scripts.setup_workspaces 를 실행하세요.")
    portal = Portal(args.config)
    host = portal.config.get("bind", "127.0.0.1")
    port = int(portal.config.get("port", 8787))

    class Server(ThreadingHTTPServer):
        pass

    server = Server((host, port), Handler)
    server.portal = portal
    print(f"Workroom portal listening on {host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
