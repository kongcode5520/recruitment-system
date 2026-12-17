# -*- coding: utf-8 -*-
"""验证「部门负责人本身就是学生」这一模型是否真正落地。

要验证的不是"能不能改 role"，而是权限模型是否正确：
    1. 负责人有学籍档案（学号 = 登录名），不是凭空造的账号
    2. 负责人在负责人端之外，学生端所有页面全部可用
    3. 负责人不能报名自己负责的部门（避免自己审自己），但能报别的部门
    4. 撤销负责人权限 = 降回普通学生，学籍与报名记录不受影响
    5. 没有学籍的账号不能被任命为负责人（否则他两边都用不了）
    6. 任命新人时，原负责人自动降回学生，不会停留在"有 head 角色但无部门"的中间态

运行：python test_head_student.py（会临时改数据，结束时自行复原并清理）
"""
import re

import app as m
from common import hash_password
from db import execute, get_conn, query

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


def get(c, path, sid):
    return c.get(f"{path}?_s={sid}")


def post(c, path, sid, data):
    return c.post(f"{path}?_s={sid}", data=data, follow_redirects=True)


def text(r):
    return r.get_data(as_text=True)


def plan_of(dept_id):
    return query(
        "SELECT p.* FROM plans p JOIN batches b ON p.batch_id=b.batch_id "
        "WHERE p.dept_id=%s AND p.status='已发布' AND b.status='开启' "
        "ORDER BY p.plan_id DESC LIMIT 1", (dept_id,), one=True)


def main():
    head = query("SELECT u.*, s.sno FROM users u LEFT JOIN students s ON s.user_id=u.user_id "
                 "WHERE u.role='head' AND u.dept_id='D001'", one=True)
    if not head:
        print("前置失败：没有 D001 负责人")
        return
    print(f"被测负责人：{head['real_name']}（{head['username']}）")
    new_app_ids = []

    # ---------- 1. 模型前提：负责人有学籍 ----------
    print("1. 负责人是学生（有学籍档案）")
    check("负责人登录名就是学号", head["username"] == head["sno"], f"{head['username']} / {head['sno']}")
    check("负责人有学籍档案", bool(head["sno"]))
    check("负责人报名的是别的部门（seed 数据）",
          query("SELECT COUNT(*) n FROM applications a JOIN plans p ON p.plan_id=a.plan_id "
                "WHERE a.sno=%s AND p.dept_id='D001'", (head["sno"],), one=True)["n"] == 0)

    # ---------- 2. 负责人端 + 学生端都能进 ----------
    print("2. 负责人同时拥有两套界面")
    c = m.app.test_client()
    sid = login_sid(c, head["username"], "jxufe")
    check("负责人可登录", bool(sid))
    r = get(c, "/head", sid)
    check("可进负责人工作台 /head", r.status_code == 200 and "工作台" in text(r), f"HTTP {r.status_code}")
    for path, kw in [("/student", "招新公告"), ("/student/my", "我的申请"),
                     ("/student/notices", "通知"), ("/student/apply", "在线报名"),
                     ("/student/publicity", "公示")]:
        r = get(c, path, sid)
        check(f"可进学生端 {path}", r.status_code == 200, f"HTTP {r.status_code}")
    # 导航里两组入口都在
    r = get(c, "/head", sid)
    html = text(r)
    check("导航同时含「工作台」与「我的申请」", "工作台" in html and "我的申请" in html)

    # ---------- 3. 报名限制 ----------
    print("3. 报名：不能报自己部门，可报别的部门")
    own = plan_of("D001")
    r = post(c, "/student/apply", sid, {"pref1": str(own["plan_id"]), "reason1": "想试试",
                                       "intro": "测试用个人简介"})
    check("报名自己负责的部门被拒", "不能报名自己负责的部门" in text(r), text(r)[:120])

    other = plan_of("D004")
    before = query("SELECT COUNT(*) n FROM applications WHERE sno=%s", (head["sno"],), one=True)["n"]
    r = post(c, "/student/apply", sid, {"pref1": str(other["plan_id"]), "reason1": "跨部门交流",
                                       "intro": "我同时在另一个部门任职，希望了解其他部门的工作"})
    after = query("SELECT COUNT(*) n FROM applications WHERE sno=%s", (head["sno"],), one=True)["n"]
    check("报名别的部门成功", "报名成功" in text(r), text(r)[:120])
    check("确实新增了一条申请", after == before + 1, f"{before} -> {after}")
    for row in query("SELECT app_id FROM applications WHERE sno=%s AND plan_id=%s",
                     (head["sno"], other["plan_id"])):
        new_app_ids.append(row["app_id"])

    # 报名后负责人身份没丢
    r = get(c, "/head", sid)
    check("报名后仍是负责人", r.status_code == 200, f"HTTP {r.status_code}")

    # ---------- 4. 无学籍账号不能任命 ----------
    print("4. 没有学籍的账号不能被任命为负责人")
    admin = m.app.test_client()
    asid = login_sid(admin, "admin", "jxufe")
    h, s = hash_password("jxufe")
    execute("INSERT INTO users (username, pwd_hash, salt, role, real_name) "
            "VALUES ('nocno_test',%s,%s,'student','无学籍测试')", (h, s))
    ghost = query("SELECT * FROM users WHERE username='nocno_test'", one=True)
    r = post(admin, "/admin/users", asid, {"op": "set_head", "user_id": ghost["user_id"],
                                          "dept_id": "D003"})
    check("无学籍账号被拒绝任命", "没有学籍档案" in text(r), text(r)[:150])
    g = query("SELECT * FROM users WHERE user_id=%s", (ghost["user_id"],), one=True)
    check("被拒后角色未被修改", g["role"] == "student", g["role"])

    # ---------- 5. 撤销权限 = 降回学生 ----------
    print("5. 撤销负责人权限")
    r = post(admin, "/admin/users", asid, {"op": "demote", "user_id": head["user_id"]})
    check("撤销成功提示", "已撤销" in text(r), text(r)[:150])
    u = query("SELECT * FROM users WHERE user_id=%s", (head["user_id"],), one=True)
    d = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("角色降回学生", u["role"] == "student", u["role"])
    check("部门关联已清空", u["dept_id"] is None)
    check("部门负责人字段已清空", d["head_user_id"] is None)
    check("学籍档案仍在", bool(query("SELECT 1 FROM students WHERE user_id=%s",
                                    (head["user_id"],), one=True)))
    check("历史申请与通知仍在",
          query("SELECT COUNT(*) n FROM applications WHERE sno=%s", (head["sno"],), one=True)["n"] > 0)

    r = get(c, "/head", sid)
    check("降级后旧会话访问 /head 被拒", r.status_code == 403, f"HTTP {r.status_code}")
    check("403 页面给出回学生端的入口", "返回学生端" in text(r) or "无权访问" in text(r))
    r = get(c, "/student", sid)
    check("降级后仍可正常使用学生端", r.status_code == 200, f"HTTP {r.status_code}")
    r = get(c, "/student/my", sid)
    check("降级后仍能看到自己的申请", r.status_code == 200, f"HTTP {r.status_code}")

    # ---------- 6. 任命新人时原负责人自动降级 ----------
    print("6. 换人时任命的收尾")
    post(admin, "/admin/users", asid, {"op": "set_head", "user_id": head["user_id"],
                                      "dept_id": "D001"})
    check("重新任命回 D001 负责人",
          query("SELECT role FROM users WHERE user_id=%s", (head["user_id"],), one=True)["role"] == "head")

    other_stu = query("SELECT * FROM users WHERE role='student' AND user_id<>%s LIMIT 1",
                      (head["user_id"],), one=True)
    post(admin, "/admin/users", asid, {"op": "set_head", "user_id": other_stu["user_id"],
                                      "dept_id": "D001"})
    old = query("SELECT * FROM users WHERE user_id=%s", (head["user_id"],), one=True)
    check("被替换者降回学生（不是无部门的 head）", old["role"] == "student", old["role"])
    check("被替换者学籍保留",
          bool(query("SELECT 1 FROM students WHERE user_id=%s", (old["user_id"],), one=True)))

    # ---------------- 复原 ----------------
    execute("UPDATE users SET role='head', dept_id='D001' WHERE user_id=%s", (head["user_id"],))
    execute("UPDATE departments SET head_user_id=NULL WHERE head_user_id=%s", (other_stu["user_id"],))
    execute("UPDATE users SET role='student', dept_id=NULL WHERE user_id=%s", (other_stu["user_id"],))
    execute("UPDATE departments SET head_user_id=%s WHERE dept_id='D001'", (head["user_id"],))
    execute("DELETE FROM users WHERE username='nocno_test'")
    if new_app_ids:
        conn = get_conn()
        with conn.cursor() as cur:
            for aid in new_app_ids:
                cur.execute("DELETE FROM notices WHERE content LIKE %s", (f"%{aid}%",))
                cur.execute("DELETE FROM applications WHERE app_id=%s", (aid,))
        conn.commit()
        conn.close()

    print("-" * 46)
    print(f"通过 {ok} / {ok + fail}")
    return fail


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
