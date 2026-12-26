#!/usr/bin/env python3
import http.cookies

from workroom.core.scopes import is_private_client


class PortalAuthMixin:
    def current_session(self) -> dict | None:
        raw = self.headers.get("Cookie", "")
        cookies = http.cookies.SimpleCookie(raw)
        morsel = cookies.get("portal_session")
        if not morsel:
            return None
        return self.portal.unsign(morsel.value)

    def current_user(self) -> dict | None:
        payload = self.current_session()
        if not payload:
            return None
        user = self.portal.user(payload.get("u", ""))
        if user and user.get("disabled"):
            return None
        return user

    def require_user(self) -> dict | None:
        if not is_private_client(self.peer_ip()):
            self.send_html("접근 차단", "<div class='card'><h2>접근 차단</h2><p>내부 네트워크에서만 접속할 수 있습니다.</p></div>", 403)
            return None
        user = self.current_user()
        if not user:
            self.redirect("/login")
            return None
        return user
