# -*- coding: utf-8 -*-
"""服务端会话：让同一浏览器的多个标签页可以各自登录不同账号。

背景：
    Flask 默认把 session 序列化后放在 Cookie 里。Cookie 是"按域名共享"的，
    所以同一个浏览器第二个账号登录时，新的 Cookie 会覆盖旧的——管理员标签页
    下一次请求就变成了负责人的身份，访问 /admin 报 403。

方案：
    1. 会话数据存 MySQL 的 sessions 表，Cookie 里只放一个 sid；
    2. 页面内所有链接/表单自动带上 `_s=<本标签页的 sid>`（见 base.html 的脚本），
       服务端优先按 `_s` 取会话，取不到才回落到 Cookie；
    3. 登录时清空旧会话、生成新 sid，因此两个标签页各自持有一份独立的会话。

这样同一设备上管理员（标签页A）与负责人（标签页B）可以同时在线，互不顶号。
"""
import json
import secrets
from datetime import datetime, timedelta

from flask import request
from flask.sessions import SecureCookieSession, SessionInterface

from db import execute, query

SESSION_HOURS = 8  # 会话有效期


class MySqlSessionInterface(SessionInterface):
    """把 Flask 的 session 落到 MySQL，并支持 URL 中的 _s 指定会话。

    会话**只**认 URL 里的 _s，不再从 Cookie 取身份。原因：Cookie 是按域名共享的，
    只要它参与"默认身份"判定，新开一个标签页就会自动变成"最后一次登录的账号"，
    多账号并行就不可能真正干净。现在新标签页没有 _s 就是未登录，各自登录各自的。
    """

    def open_session(self, app, request):
        sid = request.args.get("_s")
        sess = SecureCookieSession()
        sess["_sid"] = None
        if not sid:
            return sess          # 没有令牌 = 未登录，不去猜身份
        row = query(
            "SELECT data FROM sessions WHERE sid=%s AND expires_time>%s",
            (sid, datetime.now()), one=True)
        if row:
            try:
                sess.update(json.loads(row["data"]))
            except (ValueError, TypeError):
                pass
            sess["_sid"] = sid
        return sess

    def save_session(self, app, session, response):
        # 未登录：不做任何事。退出登录时由 logout 路由精确删除自己的会话记录。
        if not session.get("user_id"):
            return

        sid = session.get("_sid")
        if not sid:
            sid = secrets.token_hex(16)
            session["_sid"] = sid
        data = {k: v for k, v in session.items() if k != "_sid"}
        expires = datetime.now() + timedelta(hours=SESSION_HOURS)
        execute(
            "INSERT INTO sessions (sid, data, expires_time) VALUES (%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE data=VALUES(data), expires_time=VALUES(expires_time)",
            (sid, json.dumps(data, ensure_ascii=False, default=str), expires))
        # 不再写 sid Cookie：身份只跟在 URL 的 _s 上，一个标签页一个身份。
