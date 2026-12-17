# -*- coding: utf-8 -*-
"""管理员功能测试：批次重命名/删除 + 账号角色（设为部门负责人）。

对应本次新增能力：
    - 批次：重命名、删除（有计划时拒绝并提示）、开启时自动关闭其他批次
    - 账号：把已有账号设为某部门负责人、替换原负责人、管理员账号不可改

运行：python test_admin.py（会临时改数据，结束时自行复原）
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


def login_sid(c, username, password):
    r = c.post("/login", data={"username": username, "password": password})
    mt = re.search(r"_s=([0-9a-f]{32})", r.headers.get("Location", ""))
    return mt.group(1) if mt else None


def post(c, path, sid, data):
    return c.post(f"{path}?_s={sid}", data=data, follow_redirects=True)


def get(c, path, sid):
    return c.get(f"{path}?_s={sid}")


def text(r):
    return r.get_data(as_text=True)


def batch_by_name(name):
    return query("SELECT * FROM batches WHERE batch_name=%s", (name,), one=True)


def main():
    admin = m.app.test_client()
    asid = login_sid(admin, "admin", "jxufe")
    if not asid:
        print("管理员登录失败")
        return

    seed_batch = query("SELECT * FROM batches ORDER BY batch_id LIMIT 1", one=True)
    print(f"基准批次：{seed_batch['batch_name']}（{seed_batch['status']}）")

    print("1. 批次重命名")
    post(admin, "/admin/batch", asid, {"op": "create", "batch_name": "T-临时批次A"})
    post(admin, "/admin/batch", asid, {"op": "create", "batch_name": "T-临时批次B"})
    b = batch_by_name("T-临时批次B")
    check("新批次已创建", bool(b))
    post(admin, "/admin/batch", asid, {"op": "rename", "batch_id": b["batch_id"],
                                      "batch_name": "T-改名后"})
    check("名称已写入数据库", bool(batch_by_name("T-改名后")), "未找到新名称")
    check("旧名称已不存在", not batch_by_name("T-临时批次B"))
    r = post(admin, "/admin/batch", asid, {"op": "rename", "batch_id": b["batch_id"],
                                          "batch_name": "   "})
    check("空名称被拒绝", "不能为空" in text(r))
    post(admin, "/admin/batch", asid, {"op": "create", "batch_name": "T-重名验证"})
    r = post(admin, "/admin/batch", asid, {"op": "rename", "batch_id": b["batch_id"],
                                          "batch_name": "T-重名验证"})
    check("重名被拒绝", "已有同名批次" in text(r))

    print("2. 同一时间只有一个批次开启")
    a = batch_by_name("T-临时批次A")
    seed_now = query("SELECT status FROM batches WHERE batch_id=%s",
                     (seed_batch["batch_id"],), one=True)
    check("创建新批次后，原开启批次被自动关闭", seed_now["status"] == "关闭", seed_now["status"])
    post(admin, "/admin/batch", asid, {"op": "toggle", "batch_id": seed_batch["batch_id"]})
    a_now = query("SELECT status FROM batches WHERE batch_id=%s", (a["batch_id"],), one=True)
    check("开启另一批次时，前一个自动关闭", a_now["status"] == "关闭", a_now["status"])

    print("3. 删除批次")
    r = post(admin, "/admin/batch", asid, {"op": "delete", "batch_id": b["batch_id"]})
    check("空批次可删除", not batch_by_name("T-改名后"))
    check("删除后有成功提示", "已删除" in text(r))
    n_plan = query("SELECT COUNT(*) AS n FROM plans WHERE batch_id=%s",
                   (seed_batch["batch_id"],), one=True)["n"]
    r = post(admin, "/admin/batch", asid, {"op": "delete", "batch_id": seed_batch["batch_id"]})
    check(f"有 {n_plan} 个计划的批次被拒绝删除",
          "请先删除这些计划" in text(r), "提示语未出现")
    check("被拒后批次仍然存在",
          bool(query("SELECT 1 FROM batches WHERE batch_id=%s",
                     (seed_batch["batch_id"],), one=True)))

    print("4. 把已有账号设为部门负责人")
    stu = query("SELECT * FROM users WHERE role='student' ORDER BY user_id LIMIT 1", one=True)
    old_head = query("SELECT * FROM users WHERE role='head' AND dept_id='D001'", one=True)
    check("测试前置：存在可提升的学生账号与 D001 原负责人", bool(stu and old_head))
    head_client = m.app.test_client()
    hsid = login_sid(head_client, old_head["username"], "jxufe")
    check("原负责人可登录并进入工作台", bool(hsid))

    post(admin, "/admin/users", asid, {"op": "set_head", "user_id": stu["user_id"],
                                      "dept_id": "D001"})
    u = query("SELECT * FROM users WHERE user_id=%s", (stu["user_id"],), one=True)
    d = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("账号角色变为部门负责人", u["role"] == "head", u["role"])
    check("账号归属部门已写入", u["dept_id"] == "D001", u["dept_id"])
    check("部门负责人字段指向该账号", d["head_user_id"] == stu["user_id"], d["head_user_id"])
    prev = query("SELECT * FROM users WHERE user_id=%s", (old_head["user_id"],), one=True)
    check("原负责人已解除部门关联", prev["dept_id"] is None, prev["dept_id"])

    print("5. 权限调整即时生效（无需对方重新登录）")
    st, html, _ = 0, "", ""
    r = get(head_client, "/head", hsid)
    check("被替换者的旧会话立即失去本部门权限(403)", r.status_code == 403,
          f"HTTP {r.status_code}")

    print("6. 非法操作被拦")
    adm = query("SELECT * FROM users WHERE role='admin' LIMIT 1", one=True)
    r = post(admin, "/admin/users", asid, {"op": "set_head", "user_id": adm["user_id"],
                                          "dept_id": "D001"})
    check("管理员账号不能被设为本部门负责人", "不能设为部门负责人" in text(r))
    r = post(admin, "/admin/users", asid, {"op": "set_head", "user_id": stu["user_id"],
                                          "dept_id": ""})
    check("未选部门被拒绝", "请选择要负责的部门" in text(r))

    print("7. 按学号检索任命负责人")
    # 排除 stu 与 old_head：old_head 此刻刚被降级成 student，若被选中，
    # 复原段会把它再次降级，与第 4 节的复原自相矛盾
    other = query("SELECT u.*, s.sno FROM users u JOIN students s ON s.user_id=u.user_id "
                  "WHERE u.role='student' AND u.user_id NOT IN (%s,%s) ORDER BY u.user_id LIMIT 1",
                  (stu["user_id"], old_head["user_id"]), one=True)
    r = post(admin, "/admin/users", asid, {"op": "set_head", "sno": other["sno"],
                                          "dept_id": "D002"})
    check("按学号任命成功且提示姓名", "已设为「学习部」负责人" in text(r), text(r)[:150])
    u2 = query("SELECT * FROM users WHERE user_id=%s", (other["user_id"],), one=True)
    check("学号任命的角色落库正确", u2["role"] == "head" and u2["dept_id"] == "D002",
          f"{u2['role']}/{u2['dept_id']}")
    r = post(admin, "/admin/users", asid, {"op": "set_head", "sno": "9999999999",
                                          "dept_id": "D002"})
    check("不存在的学号被拒并提示", "学号 9999999999 不存在" in text(r), text(r)[:150])
    r = post(admin, "/admin/users", asid, {"op": "set_head", "sno": "", "user_id": adm["user_id"],
                                          "dept_id": "D002"})
    check("管理员账号经 user_id 路径仍被拦", "不能设为部门负责人" in text(r))

    print("8. 重置密码恢复为固定初始密码 jxufe，管理员不能指定")
    target = query("SELECT * FROM users WHERE username=%s", (other["sno"],), one=True)
    old_hash = target["pwd_hash"]
    old_salt = target["salt"]
    # 演示账号的初始密码已统一为 jxufe，和重置后的目标密码相同。
    # 所以先给被测账号临时换成一次性旧密码，才能验证"重置后旧密码失效"；
    # 否则旧密码与新密码相同，这条断言永远不成立。
    old_pwd = "old-pwd-admin"
    ph, ps = hash_password(old_pwd)
    execute("UPDATE users SET pwd_hash=%s, salt=%s WHERE user_id=%s",
            (ph, ps, target["user_id"]))
    r = post(admin, "/admin/users", asid, {"op": "reset_pwd", "user_id": target["user_id"],
                                          "new_password": "hacker123"})
    mt = re.search(r"密码已重置为初始密码 (\S+?)，", text(r))
    check("重置成功且提示为初始密码 jxufe", bool(mt) and mt.group(1) == "jxufe", text(r)[:150])
    check("管理员提交的自定义密码被忽略", "hacker123" not in mt.group(1) if mt else False)
    u3 = query("SELECT pwd_hash FROM users WHERE user_id=%s", (target["user_id"],), one=True)
    check("密码哈希已变更", u3["pwd_hash"] != old_hash)
    # 用初始密码应能登录
    c2 = m.app.test_client()
    r2 = c2.post("/login", data={"username": other["sno"], "password": "jxufe"})
    check("初始密码 jxufe 可登录", bool(re.search(r"_s=[0-9a-f]{32}", r2.headers.get("Location", ""))))
    # 管理员指定的密码与旧密码都应失效
    c3 = m.app.test_client()
    r3 = c3.post("/login", data={"username": other["sno"], "password": "hacker123"})
    check("管理员指定的密码未生效", "账号或密码错误" in text(r3))
    c3b = m.app.test_client()
    # 用重置前临时设置的一次性旧密码验证失效（不能用初始密码 jxufe）
    r3b = c3b.post("/login", data={"username": other["sno"], "password": old_pwd})
    check("旧密码已失效", "账号或密码错误" in text(r3b))

    print("8b. 按学号检索重置密码")
    # 与任命共用同一个检索框：只传 sno、不传 user_id，且 dept_id 为空（重置不需要部门）
    r = post(admin, "/admin/users", asid, {"op": "reset_pwd", "sno": other["sno"],
                                          "dept_id": "", "new_password": "hacker456"})
    check("按学号重置成功", "的密码已重置为初始密码 jxufe" in text(r), text(r)[:150])
    check("提示里带上了学号，便于核对", other["sno"] in text(r), text(r)[:150])
    check("学号重置同样忽略管理员指定的密码", "hacker456" not in text(r))
    c4 = m.app.test_client()
    r4 = c4.post("/login", data={"username": other["sno"], "password": "jxufe"})
    check("学号重置后的初始密码可登录",
          bool(re.search(r"_s=[0-9a-f]{32}", r4.headers.get("Location", ""))))
    r = post(admin, "/admin/users", asid, {"op": "reset_pwd", "sno": "9999999999",
                                          "dept_id": ""})
    check("不存在的学号重置被拒并提示", "学号 9999999999 不存在" in text(r), text(r)[:150])

    # ---------------- 复原 ----------------
    execute("UPDATE users SET role='head', dept_id='D001' WHERE user_id=%s",
            (old_head["user_id"],))
    execute("UPDATE departments SET head_user_id=%s WHERE dept_id='D001'",
            (old_head["user_id"],))
    execute("UPDATE users SET role='student', dept_id=NULL WHERE user_id=%s",
            (stu["user_id"],))
    # 第 7 节的学号任命与第 8 节的重置密码也要复原
    execute("UPDATE departments SET head_user_id=NULL WHERE head_user_id=%s",
            (other["user_id"],))
    # 重置分支会同时改哈希和盐，复原时也必须一起回写，否则账号登不上
    execute("UPDATE users SET role='student', dept_id=NULL, pwd_hash=%s, salt=%s WHERE user_id=%s",
            (old_hash, old_salt, other["user_id"]))
    execute("UPDATE batches SET status='关闭' WHERE batch_id<>%s", (seed_batch["batch_id"],))
    execute("UPDATE batches SET status='开启' WHERE batch_id=%s", (seed_batch["batch_id"],))
    for name in ("T-临时批次A", "T-重名验证"):
        execute("DELETE FROM batches WHERE batch_name=%s", (name,))
    u = query("SELECT * FROM users WHERE user_id=%s", (stu["user_id"],), one=True)
    d = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    b = query("SELECT status FROM batches WHERE batch_id=%s", (seed_batch["batch_id"],), one=True)
    check("测试数据已复原", u["role"] == "student" and d["head_user_id"] == old_head["user_id"]
          and b["status"] == "开启")

    print(f"\n合计 {ok + fail} 项：{ok} 通过，{fail} 失败")


if __name__ == "__main__":
    main()
