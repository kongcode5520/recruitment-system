# -*- coding: utf-8 -*-
"""容量测试：批量导入 4 万个学生账号（23~26 级各 1 万），验证：

1. 导入能在可接受时间内完成（单事务 executemany）
2. 列表页分页正常、页 2 可用
3. 按学号检索在 4 万账号中精确定位
4. 结束后全部清理

运行：python test_capacity.py（耗时约十几秒）
"""
import re
import time

import app as m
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


def main():
    c = m.app.test_client()
    r = c.post("/login", data={"username": "admin", "password": "jxufe"})
    asid = re.search(r"_s=([0-9a-f]{32})", r.headers.get("Location", "")).group(1)

    base = query("SELECT COUNT(*) n FROM users", one=True)["n"]

    # 23~26 级各 1 万人：序号 10000~19999（5 位序号，学号共 11 位）
    lines = []
    for cohort in ("3", "4", "5", "6"):
        for serial in range(10000, 20000):
            sno = f"2202{cohort}0{serial}"
            lines.append(f"{sno} 学生{cohort}{serial} 男")
    body = "\n".join(lines)
    print(f"准备导入 {len(lines)} 行（{len(body) // 1024} KB）……")

    t0 = time.perf_counter()
    r = c.post(f"/admin/users?_s={asid}", data={"op": "import_students", "students": body},
               follow_redirects=True)
    dt = time.perf_counter() - t0
    t = text(r)
    check("导入请求正常返回", r.status_code == 200 and "导入完成" in t, f"HTTP {r.status_code}")
    check(f"4 万账号导入成功（耗时 {dt:.1f}s）", dt < 60 and "成功 40000" in t, t[:150])

    total = query("SELECT COUNT(*) n FROM users", one=True)["n"]
    check(f"账号总数达到 {base + 40000}", total == base + 40000, f"实际 {total}")
    check("单届 1 万序号 × 4 届 = 4 万，满足容量要求",
          query("SELECT COUNT(*) n FROM users WHERE role='student'", one=True)["n"] >= 40000)

    t0 = time.perf_counter()
    r = c.get(f"/admin/users?page=2&_s={asid}")
    dt2 = time.perf_counter() - t0
    check(f"第 2 页在 {dt2:.2f}s 内返回", r.status_code == 200 and dt2 < 3, f"HTTP {r.status_code}")
    check("第 2 页是分页数据而非全量", "第 2 / 8" in text(r) or "/ 8 页" in text(r),
          text(r)[max(0, text(r).find("第 2")):text(r).find("第 2") + 40])

    t0 = time.perf_counter()
    r = c.get(f"/admin/users?q=22025015000&_s={asid}")
    dt3 = time.perf_counter() - t0
    check(f"4 万账号中按学号检索精确命中（{dt3:.2f}s）",
          "22025015000" in text(r) and "学生515000" in text(r), "")

    # 清理
    t0 = time.perf_counter()
    for pref in ("2202301", "2202401", "2202501", "2202601"):
        execute("DELETE FROM students WHERE sno LIKE %s", (pref + "%",))
        execute("DELETE FROM users WHERE username LIKE %s", (pref + "%",))
    total = query("SELECT COUNT(*) n FROM users", one=True)["n"]
    check("清理后账号数恢复", total == base, f"实际 {total}（期望 {base}，清理耗时 {time.perf_counter()-t0:.1f}s）")

    print(f"\n合计 {ok + fail} 项：{ok} 通过，{fail} 失败")
    raise SystemExit(1 if fail else 0)


if __name__ == "__main__":
    main()
