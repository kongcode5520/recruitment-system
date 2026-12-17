# -*- coding: utf-8 -*-
"""部门信息维护回归测试（BUG-19 / BUG-20 / BUG-21）。

覆盖点：
    1. 只提交部分字段（如只改名字）时，未提交的简介必须保持原值；
    2. 简介本身可以修改（原先编辑表单里根本没有这个输入框）；
    3. 显式提交空字符串时，简介可以被清空（不是被"保护"到改不掉）；
    4. 部门重名时给出提示，而不是 500；
    5. 编辑面板确实渲染出了简介输入框。

注意：身份只认 URL 里的 _s，登录后所有请求都要带上自己的令牌。
"""
import re

import app as m
from db import query

ok = fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name}  {detail}")


def main():
    c = m.app.test_client()
    r = c.post("/login", data={"username": "admin", "password": "jxufe"})
    loc = r.headers.get("Location", "")
    mt = re.search(r"_s=([0-9a-f]{32})", loc)
    if not mt:
        print(f"登录失败，未拿到会话令牌（Location={loc!r}）")
        return
    sid = mt.group(1)

    def post(path, data):
        return c.post(f"{path}?_s={sid}", data=data, follow_redirects=True)

    def get(path):
        return c.get(f"{path}?_s={sid}")

    before = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    if not before:
        print("部门 D001 不存在，请先执行 python seed.py")
        return
    print(f"基准：{before['dept_name']} | 简介 {(before['intro'] or '')[:20]}...")

    # 1) 只改名字和类型，表单里不带 intro
    post("/admin/departments", {"edit_id": "D001", "dept_name": "宣传部（改名测试）",
                                "dept_type": "活动部门"})
    row = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("只改名字时简介不被清空", row["intro"] == before["intro"], f"实际={row['intro']!r}")
    check("名字确实改掉了", row["dept_name"] == "宣传部（改名测试）", row["dept_name"])

    # 2) 修改简介
    post("/admin/departments", {"edit_id": "D001", "dept_name": "宣传部（改名测试）",
                                "dept_type": "活动部门",
                                "intro": "负责全校宣传海报、活动摄影与新媒体运营"})
    row = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("简介可以修改", "新媒体" in (row["intro"] or ""), repr(row["intro"]))

    # 3) 显式清空简介
    post("/admin/departments", {"edit_id": "D001", "dept_name": "宣传部（改名测试）",
                                "intro": ""})
    row = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("显式提交空简介可清空", row["intro"] in (None, ""), repr(row["intro"]))

    # 4) 重名
    r = post("/admin/departments", {"edit_id": "D001", "dept_name": "学习部"})
    txt = r.get_data(as_text=True)
    check("部门重名被拦且不 500", r.status_code == 200 and "已被其他部门占用" in txt,
          f"HTTP {r.status_code}")

    # 5) 页面渲染
    html = get("/admin/departments").get_data(as_text=True)
    check("编辑面板含简介输入框", 'name="intro"' in html)
    check("每个部门都有展开式编辑行", html.count('class="edit-row"') >= 4,
          f"count={html.count('class=\"edit-row\"')}")
    check("链接自带会话令牌", f"_s={sid}" in html)

    # 恢复
    post("/admin/departments", {"edit_id": "D001", "dept_name": before["dept_name"],
                                "dept_type": before["dept_type"] or "",
                                "intro": before["intro"] or ""})
    row = query("SELECT * FROM departments WHERE dept_id='D001'", one=True)
    check("测试后数据已复原", row["dept_name"] == before["dept_name"]
          and (row["intro"] or "") == (before["intro"] or ""))

    print(f"\n合计 {ok + fail} 项：{ok} 通过，{fail} 失败")


if __name__ == "__main__":
    main()
