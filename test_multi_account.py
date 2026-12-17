# -*- coding: utf-8 -*-
"""多账号同设备登录验证：同一浏览器（同一 Cookie 容器）同时保持两个身份。

模拟场景：
  标签页 A 用管理员登录 → 标签页 A 后续请求都带 _s=<sidA>
  标签页 B 用负责人登录 → 标签页 B 后续请求都带 _s=<sidB>
  两个身份互不顶号。

运行前先启动服务：python app.py
"""
import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:5000"
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name} {extra}")


class Browser:
    """一个浏览器：共享 Cookie，但每个"标签页"各自记住自己的 sid。"""

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, path, data=None):
        url = BASE + path
        body = urllib.parse.urlencode(data).encode() if data else None
        req = urllib.request.Request(url, data=body, method="POST" if data else "GET")
        try:
            with self.opener.open(req) as r:
                return r.status, r.read().decode("utf-8", "replace"), r.geturl()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), url

    def login_in_tab(self, username, password):
        """登录并返回该标签页的 sid（从重定向 URL 的 _s 参数取）。"""
        st, html, final_url = self.request("/login", {"username": username,
                                                      "password": password})
        m = re.search(r"_s=([0-9a-f]{32})", final_url) or re.search(r"_s=([0-9a-f]{32})", html)
        return (m.group(1) if m else None), final_url

    def tab_get(self, path, sid):
        sep = "&" if "?" in path else "?"
        return self.request(f"{path}{sep}_s={sid}")

    def tab_post(self, path, sid, data):
        sep = "&" if "?" in path else "?"
        return self.request(f"{path}{sep}_s={sid}", data)


def main():
    b = Browser()

    print("1. 同一浏览器先后登录两个账号")
    sid_admin, url_a = b.login_in_tab("admin", "jxufe")
    check("管理员登录成功", "/admin" in url_a, url_a)
    check("重定向 URL 带有本标签页 sid", bool(sid_admin))

    sid_head, url_b = b.login_in_tab("2202500001", "jxufe")
    check("负责人登录成功（不被前一个账号影响）", "/head" in url_b, url_b)
    check("两个标签页拿到不同的 sid", sid_admin != sid_head)

    print("2. 两个身份同时在线，互不串号")
    st, html, _ = b.tab_get("/admin", sid_admin)
    check("管理员标签页仍可访问 /admin", st == 200 and "统计报表" in html, f"HTTP {st}")
    st, html, _ = b.tab_get("/head", sid_head)
    check("负责人标签页可访问 /head", st == 200 and "工作台" in html, f"HTTP {st}")
    st, html, _ = b.tab_get("/admin/departments", sid_admin)
    check("管理员标签页可管理各部门", st == 200 and "部门档案" in html, f"HTTP {st}")

    print("3. 身份隔离：拿错令牌不会越权")
    st, html, _ = b.tab_get("/admin", sid_head)
    check("负责人的会话访问 /admin 被拒(403)", st == 403, f"HTTP {st}")
    st, html, _ = b.tab_get("/student", sid_admin)
    check("管理员的会话访问 /student 被拒(403)", st == 403, f"HTTP {st}")

    print("3.5 令牌由服务端注入链接（不依赖前端脚本）")
    st, html, _ = b.tab_get("/admin", sid_admin)
    check("导航链接内联 _s", f"/admin/departments?_s={sid_admin}" in html,
          "未在 HTML 中找到带 _s 的链接")
    check("页面不再依赖 sessionStorage", "sessionStorage" not in html)
    st, html, _ = b.tab_get("/admin/departments", sid_admin)
    check("表单提交目标带 _s", f"_s={sid_admin}" in html)

    print("4. 新标签页（无 _s）不再继承任何身份")
    st, html, _ = b.request("/admin")
    check("裸地址访问受保护页 -> 跳登录页", st == 200 and ("登 录" in html or "登录" in html),
          f"HTTP {st}")
    st, html, _ = b.request("/head")
    check("另一个裸地址同样落到登录页", st == 200 and ("登 录" in html or "登录" in html),
          f"HTTP {st}")

    print("4.5 两个标签页交替点击，身份不漂移")
    stable = True
    for _ in range(3):
        s1, h1, _ = b.tab_get("/admin", sid_admin)
        s2, h2, _ = b.tab_get("/head", sid_head)
        stable = stable and s1 == 200 and "统计报表" in h1 and s2 == 200 and "工作台" in h2
    check("交替访问 3 轮，管理员与负责人各自稳定", stable)

    print("5. 两个标签页都能独立提交操作")
    # 负责人标签页：审核一条待审申请
    st, html, _ = b.tab_get("/head", sid_head)
    pid = re.search(r'/head/review/(\d+)', html).group(1)
    st, html, _ = b.tab_get(f"/head/review/{pid}", sid_head)
    app_id = re.search(r'name="app_id" value="(2026D001\d{6})"', html).group(1)
    st, html, _ = b.tab_post("/head/review", sid_head,
                             {"app_id": app_id, "action": "1", "reason": ""})
    check("负责人标签页提交审核成功", "审核完成" in html, f"HTTP {st}")
    st, html, _ = b.tab_get("/admin", sid_admin)
    check("管理员标签页未受影响，仍正常", st == 200 and "统计报表" in html)

    print("6. 退出登录只影响当前标签页")
    st, html, _ = b.tab_get("/logout", sid_head)
    check("负责人标签页退出后回到登录页", "登 录" in html or "登录" in html)
    st, html, _ = b.tab_get("/admin", sid_admin)
    check("管理员标签页依然在线", st == 200 and "统计报表" in html, f"HTTP {st}")
    st, html, _ = b.tab_get("/head", sid_head)
    check("已退出的会话失效，重定向到登录页", "登 录" in html or "登录" in html, f"HTTP {st}")

    print("-" * 46)
    print(f"通过 {ok} 项，失败 {fail} 项")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
