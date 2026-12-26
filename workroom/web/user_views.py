#!/usr/bin/env python3
import html



class UserViewsMixin:
    def login_page(self, error: str = "", status: int = 200):
        if status == 200 and not error and self.current_user():
            self.redirect("/app")
            return
        error_html = f"""
              <div class="login-error" role="alert">
                {html.escape(error)}
              </div>
        """ if error else ""
        body = f"""
        <section class="login">
          <aside class="login-stage">
            <div class="login-brand">
              <div class="mark">W</div>
              <div class="name">
                <strong>Workroom Portal</strong>
                <span>에이전트 산출물 포털</span>
              </div>
            </div>

            <div class="login-headline">
              <span class="eyebrow">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/></svg>
                AI 에이전트 작업 포털
              </span>
              <h1>에이전트가 만든 파일을<br>한 곳에서 확인하고 정리하세요.</h1>
              <p>내 작업공간의 리서치, 개발 산출물, 요약 보고를 빠르게 열어보고 필요한 결과만 팀 공유공간으로 넘깁니다.</p>
            </div>

            <div class="login-footer">
              <span>© 2026 Workroom Portal</span>
            </div>
          </aside>

          <main class="login-form-area">
            <form class="login-card" method="post" action="/login">
              <div>
                <h2>다시 만나서 반가워요</h2>
                <p class="sub">관리자에게 받은 아이디와 비밀번호로 로그인하세요.</p>
              </div>

              <div class="login-fields">
                <div class="login-field">
                  <label for="username">아이디</label>
                  <div class="input-wrap">
                    <svg class="left" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 21a8 8 0 0 0-16 0"/><circle cx="12" cy="7" r="4"/></svg>
                    <input id="username" name="username" autocomplete="username" placeholder="예: user1" required>
                  </div>
                </div>

                <div class="login-field">
                  <label for="password">비밀번호</label>
                  <div class="input-wrap">
                    <svg class="left" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>
                    <input id="password" name="password" type="password" autocomplete="current-password" placeholder="••••••••" required>
                  </div>
                </div>
              </div>

              <div class="login-row">
                <label>
                  <input type="checkbox" name="remember" checked>
                  로그인 상태 유지
                </label>
              </div>

              {error_html}

              <button type="submit" class="login-submit">
                로그인
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>
              </button>

              <div class="login-meta" id="login-help" aria-label="로그인 도움말">
                <div class="row">
                  <strong>로그인이 안 되나요?</strong>
                  <span>관리자에게 문의</span>
                </div>
                <p>비밀번호가 기억나지 않으면 관리자에게 아이디와 현재 접속 주소를 보내 초기화를 요청하세요.</p>
                <p>초기화된 임시 비밀번호는 관리자에게서 1:1로 전달받고, 로그인 후 새 비밀번호로 변경합니다.</p>
                <p>실패가 반복되면 보안을 위해 10분간 로그인이 제한됩니다.</p>
              </div>
            </form>
          </main>
        </section>
        """
        self.send_html("로그인", body, status=status)
