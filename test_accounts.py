# -*- coding: utf-8 -*-
"""账号体系测试：学校统一发放账号（无自助注册）+ 批量导入 + 检索分页 + 个人信息。

运行：python test_accounts.py（导入的测试账号在结束时清理）
"""
import re

import app as m
from db import execute, query

ok = fail = 0

# 测试专用学号段：序号 9xxxx，与演示数据（0001~0020）和容量测试（1xxxx~2xxxx）不重叠
T1, T2, T3 = "22025090001", "22026090001", "22023090001"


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


def post(c, path, sid, data):
    return c.post(f"{path}?_s={sid}", data=data, follow_redirects=True)


def get(c, path, sid, follow=True):
    # path 可能自带查询参数，_s 必须用 & 追加
    sep = "&" if "?" in path else "?"
    return c.get(f"{path}{sep}_s={sid}", follow_redirects=follow)


def cleanup():
    execute("DELETE FROM students WHERE sno IN (%s,%s,%s,%s,%s,%s)",
            (T1, T2, T3, "22024090001", "22027090001", "22025090002"))
    execute("DELETE FROM users WHERE username IN (%s,%s,%s,%s,%s,%s)",
            (T1, T2, T3, "22024090001", "22027090001", "22025090002"))


def main():
    cleanup()
    admin = m.app.test_client()
    asid = sid_of(admin, "admin", "jxufe")

    print("1. 自助注册已移除")
    r = admin.get("/register?_s=" + asid)
    check("访问 /register 返回 404", r.status_code == 404, f"HTTP {r.status_code}")
    html = text(admin.get(f"/login?_s={asid}"))
    check("登录页不再提供注册链接", "register" not in html and "统一发放" in html)
    check("登录页提示初始密码重置方式", "jxufe" in html)

    print("2. 批量导入")
    lines = [
        f"{T1} 测试甲 男 软件2509班",
        f"{T2} 测试乙 女",                # 班级可选
        f"{T3} 测试丙 男 物联网2301班",   # 23 级
        f"{T1} 测试重复 男 软件2509班",   # 名单内重复
        "22027090001 越级 男 软件2701班", # 27 级：不在 23~26
        "99025090003 赵六 男 软件2501班", # 前缀不对
        "2202509 男 软件2501班",          # 序号太短
        "22025090005 钱七",               # 缺性别
    ]
    r = post(admin, "/admin/users", asid, {"op": "import_students",
                                          "students": "\n".join(lines)})
    t = text(r)
    check("导入汇总提示成功数", "成功 3" in t, t[:200])
    check("格式错误跳过计入", "格式错误跳过 5" in t, t[:200])
    check("名单内重复被识别", "名单内重复" in t)
    check("越级学号(27级)被拒", "22027090001" in t)
    check("错误前缀被拒", "99025090003" in t)
    check("缺性别被拒", "22025090005" in t)
    row = query("SELECT s.sno, u.real_name, s.class_name FROM students s "
                "JOIN users u ON u.user_id=s.user_id WHERE s.sno=%s", (T1,), one=True)
    check("合法账号建立学籍（含班级）", bool(row) and row["class_name"] == "软件2509班",
          str(row))
    check("无班级的账号学籍班级为空", query(
        "SELECT class_name FROM students WHERE sno=%s", (T2,), one=True)["class_name"] is None)

    # 第二次导入：库里已有的 T1 应跳过，新学号正常插入
    r = post(admin, "/admin/users", asid, {
        "op": "import_students",
        "students": "22025090002 王五 男 软件2501班\n"
                    f"{T1} 测试甲 男 软件2509班"})
    t = text(r)
    check("库中已存在跳过计入", "已存在跳过 1" in t, t[:200])
    check("重复导入时新账号仍能插入", "成功 1" in t, t[:200])

    # 导入的账号用初始密码可登录，并能看到个人信息页
    c2 = m.app.test_client()
    sid2 = sid_of(c2, T1, "jxufe")
    check("导入账号用初始密码 jxufe 可登录", bool(sid2))
    r = c2.get(f"/student/profile?_s={sid2}")
    check("新账号可打开个人信息页", r.status_code == 200 and "统一发放" in text(r))
    check("学号与姓名来自学校导入", T1 in text(r) and "测试甲" in text(r))

    print("3. 个人信息维护")
    r = post(c2, "/student/profile", sid2, {"gender": "其他"})
    check("性别非法被拒", "性别取值须为 男/女" in text(r))
    r = post(c2, "/student/profile", sid2, {"gender": "男", "phone": "123"})
    check("电话不足 11 位被拒", "11 位数字" in text(r))
    r = post(c2, "/student/profile", sid2, {"gender": "男", "birth": "2007/03/05"})
    check("出生年月格式错误被拒", "YYYY-MM-DD" in text(r))
    r = post(c2, "/student/profile", sid2, {
        "gender": "男", "ethnicity": "汉族", "birth": "2007-03-05",
        "hometown": "江西南昌", "class_name": "软件2509班",
        "qq": "10001", "phone": "13900000000"})
    check("完整信息保存成功", "个人信息已保存" in text(r))
    row = query("SELECT ethnicity, birth, hometown, qq, phone FROM students WHERE sno=%s",
                (T1,), one=True)
    check("信息落库正确", row["ethnicity"] == "汉族" and row["qq"] == "10001"
          and row["phone"] == "13900000000", str(row))
    # 负责人（本身是学生）同样可维护
    h = m.app.test_client()
    hsid = sid_of(h, "2202500001", "jxufe")
    r = h.get(f"/student/profile?_s={hsid}")
    check("负责人可访问个人信息页", r.status_code == 200)

    print("4. 检索与分页")
    r = get(admin, "/admin/users?q=测试甲", asid)
    t = text(r)
    check("按姓名检索命中", "测试甲" in t and T1 in t)
    check("检索结果不含他人", "测试乙" not in t or "共 1 个账号" in t, f"共 {t.count('测试')} 个")
    r = get(admin, "/admin/users?q=22025090001", asid)
    check("按学号检索命中", "测试甲" in text(r))
    r = get(admin, "/admin/users?role=admin", asid)
    t = text(r)
    check("角色筛选后总数为管理员数", "共 1 个账号" in t, t[t.find("用户列表"):t.find("用户列表") + 120])
    check("筛选结果不含学生行", "部门负责人</td>" not in t and "设为负责人" not in t)
    r = get(admin, "/admin/users?page=999", asid)
    check("页码越界不报错且落在有效页", r.status_code == 200 and "admin" in text(r),
          f"HTTP {r.status_code}")

    print("5. 学号校验规则一致性")
    check("检索框 pattern 与导入规则一致",
          "2202[3-6]0" in text(admin.get(f"/admin/users?_s={asid}")))

    cleanup()
    print(f"\n合计 {ok + fail} 项：{ok} 通过，{fail} 失败")
    raise SystemExit(1 if fail else 0)


if __name__ == "__main__":
    main()
