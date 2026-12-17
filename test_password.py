# -*- coding: utf-8 -*-
"""自助修改密码测试（/password，所有角色）。

覆盖：未登录跳转、三道校验（旧密码/长度/一致性）、修改生效、
旧密码失效、三类角色都能改。运行后会复原被测账号的密码。
"""
import re

import app as m
from common import hash_password
from db import execute, query

ok = fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name}  {detail}")


def text(r):
    return r.get_data(as_text=True)


def sid_of(c, username, password):
    r = c.post("/login", data={"username": username, "password": password})
    mt = re.search(r"_s=([0-9a-f]{32})", r.headers.get("Location", ""))
    return mt.group(1) if mt else None


def restore_pwd(username, pwd):
    """把账号密码复原为 pwd。哈希依赖盐，所以哈希和盐要一起回写。"""
    h, s = hash_password(pwd)
    execute("UPDATE users SET pwd_hash=%s, salt=%s WHERE username=%s",
            (h, s, username))


def run_case(role_label, username, old_pwd, new_pwd):
    c = m.app.test_client()
    sid = sid_of(c, username, old_pwd)
    check(f"[{role_label}] 用旧密码登录拿到会话", bool(sid))
    if not sid:
        return

    r = c.get(f"/password?_s={sid}", follow_redirects=False)
    check(f"[{role_label}] 修改密码页可访问(200)", r.status_code == 200,
          f"HTTP {r.status_code}")
    html = text(c.get(f"/password?_s={sid}"))
    check(f"[{role_label}] 页面含三个密码输入框",
          html.count('type="password"') == 3)

    # 当前密码错误
    r = c.post(f"/password?_s={sid}", data={
        "old_password": "wrong-old", "new_password": new_pwd,
        "confirm_password": new_pwd}, follow_redirects=True)
    check(f"[{role_label}] 当前密码错误被拒", "当前密码不正确" in text(r), text(r)[:120])

    # 新密码太短
    r = c.post(f"/password?_s={sid}", data={
        "old_password": old_pwd, "new_password": "abc",
        "confirm_password": "abc"}, follow_redirects=True)
    check(f"[{role_label}] 新密码不足 6 位被拒", "至少 6 位" in text(r), text(r)[:120])

    # 两次不一致
    r = c.post(f"/password?_s={sid}", data={
        "old_password": old_pwd, "new_password": new_pwd,
        "confirm_password": new_pwd + "x"}, follow_redirects=True)
    check(f"[{role_label}] 两次输入不一致被拒", "不一致" in text(r), text(r)[:120])

    # 新密码与当前密码相同
    r = c.post(f"/password?_s={sid}", data={
        "old_password": old_pwd, "new_password": old_pwd,
        "confirm_password": old_pwd}, follow_redirects=True)
    check(f"[{role_label}] 新旧密码相同被拒", "不能与当前密码相同" in text(r), text(r)[:120])

    # 正确修改
    r = c.post(f"/password?_s={sid}", data={
        "old_password": old_pwd, "new_password": new_pwd,
        "confirm_password": new_pwd}, follow_redirects=True)
    check(f"[{role_label}] 修改成功", "密码已修改" in text(r), text(r)[:120])

    # 旧密码失效、新密码可登录
    c2 = m.app.test_client()
    r2 = c2.post("/login", data={"username": username, "password": old_pwd})
    check(f"[{role_label}] 旧密码已失效", "账号或密码错误" in text(r2), text(r2)[:120])
    c3 = m.app.test_client()
    r3 = c3.post("/login", data={"username": username, "password": new_pwd})
    check(f"[{role_label}] 新密码可登录",
          bool(re.search(r"_s=[0-9a-f]{32}", r3.headers.get("Location", ""))))

    restore_pwd(username, old_pwd)
    c4 = m.app.test_client()
    r4 = c4.post("/login", data={"username": username, "password": old_pwd})
    check(f"[{role_label}] 复原后旧密码恢复可登录", bool(sid_of(c4, username, old_pwd)))


def main():
    # 0. 未登录访问 /password 应跳登录页
    c = m.app.test_client()
    r = c.get("/password", follow_redirects=False)
    check("未登录访问 /password 跳登录页", r.status_code == 302 and "/login" in
          r.headers.get("Location", ""), f"HTTP {r.status_code}")

    run_case("学生", "2202500010", "jxufe", "my-new-99")
    run_case("负责人", "2202500001", "jxufe", "head-pw-1")
    run_case("管理员", "admin", "jxufe", "adm-pw-01")

    print(f"\n合计 {ok + fail} 项：{ok} 通过，{fail} 失败")
    raise SystemExit(1 if fail else 0)


if __name__ == "__main__":
    main()
