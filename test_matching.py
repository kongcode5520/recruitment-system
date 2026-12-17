# -*- coding: utf-8 -*-
"""稳定匹配算法单元测试（FR-14 全局智能分配）。

运行：python test_matching.py
不依赖 Flask / 数据库，纯算法验证。覆盖：
  1. 一人被两部门同时录取的冲突 → 最终每人至多一个部门
  2. 两人竞争一个名额 → 高分者得，稳定性成立
  3. 名额硬约束 → 任何部门录用数不超 quota
  4. 志愿优先 → 能进第一志愿就不去第二志愿
  5. 稳定性断言 → 阻塞对数为 0
  6. 确定性 → 同输入多次运行结果一致
"""
from matching import (Application, stable_match, is_stable,
                      find_blocking_pairs, quota_violations)

ok = fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name}  {detail}")


def A(app_id, sno, plan_id, pref, score):
    return Application(app_id, sno, plan_id, pref, score)


def test_one_student_two_offers():
    """核心场景：学生 S1 被部门 10、20 同时高分录取，最终只能去一个。"""
    apps = [
        A("A01", "S1", 10, 1, 95),   # S1 第一志愿部门10，高分
        A("A02", "S1", 20, 2, 90),   # S1 第二志愿部门20，也高分
        A("A03", "S2", 10, 1, 80),   # S2 第一志愿部门10
        A("A04", "S3", 20, 1, 70),   # S3 第一志愿部门20
    ]
    quotas = {10: 1, 20: 1}
    r = stable_match(apps, quotas)
    assigned_plans = {sno: 10 if aid == "A01" else 20 if aid == "A02"
                      else 10 if aid == "A03" else 20
                      for sno, aid in r.assignments.items()}
    check("每人至多一个部门：S1 只占一个名额",
          sum(1 for aid in r.assignments.values() if aid in ("A01", "A02")) == 1,
          f"S1 录用申请={[a for a in r.assignments.values() if a in ('A01','A02')]}")
    check("S1 去第一志愿部门10（志愿优先）", r.assignments.get("S1") == "A01",
          f"实际 {r.assignments.get('S1')}")
    check("部门10 名额被占后 S2 落选", "S2" not in r.assignments)
    check("部门20 由 S3 补位", r.assignments.get("S3") == "A04",
          f"实际 {r.assignments.get('S3')}")
    check("稳定性：阻塞对数为0", is_stable(apps, quotas, r),
          f"阻塞对={find_blocking_pairs(apps, quotas, r)}")
    check("名额约束满足", not quota_violations(r, quotas))


def test_two_compete_one_slot():
    """两人竞争一个名额：高分者得，且结果稳定。"""
    apps = [
        A("B01", "S1", 10, 1, 88),
        A("B02", "S2", 10, 1, 92),   # S2 分更高
    ]
    quotas = {10: 1}
    r = stable_match(apps, quotas)
    check("高分者 S2 获得名额", r.assignments.get("S2") == "B02",
          f"实际 {r.assignments}")
    check("低分者 S1 落选", "S1" not in r.assignments)
    check("仅录用 1 人", len(r.assignments) == 1)
    check("稳定性成立", is_stable(apps, quotas, r))


def test_quota_hard_limit():
    """名额硬约束：5 人竞争 2 个名额，恰好录 2 人。"""
    apps = [A(f"C{i:02d}", f"S{i}", 10, 1, 60 + i) for i in range(5)]
    quotas = {10: 2}
    r = stable_match(apps, quotas)
    check("录用数精确等于名额", len(r.by_plan[10]) == 2, f"实际 {r.by_plan[10]}")
    check("无名额超限", not quota_violations(r, quotas))
    check("录用的是分数最高的两人",
          set(r.by_plan[10]) == {"C04", "C03"}, f"实际 {r.by_plan[10]}")
    check("稳定性成立", is_stable(apps, quotas, r))


def test_preference_over_score():
    """志愿优先于绝对分数：学生第一志愿能进，就不去分数更高的第二志愿部门。"""
    apps = [
        A("D01", "S1", 10, 1, 70),   # 第一志愿部门10，分数一般
        A("D02", "S1", 20, 2, 99),   # 第二志愿部门20，分数很高
        A("D03", "S2", 10, 1, 60),
    ]
    quotas = {10: 1, 20: 1}
    r = stable_match(apps, quotas)
    check("S1 进第一志愿部门10（而非高分的第二志愿）",
          r.assignments.get("S1") == "D01", f"实际 {r.assignments.get('S1')}")
    check("部门20 空置（无人提议成功）", 20 not in r.by_plan or not r.by_plan[20])
    check("稳定性成立", is_stable(apps, quotas, r),
          f"阻塞对={find_blocking_pairs(apps, quotas, r)}")


def test_determinism():
    """确定性：同一输入重复运行结果一致。"""
    apps = [
        A("E01", "S1", 10, 1, 85), A("E02", "S1", 20, 2, 80),
        A("E03", "S2", 10, 1, 83), A("E04", "S2", 20, 2, 88),
        A("E05", "S3", 20, 1, 90),
    ]
    quotas = {10: 1, 20: 2}
    r1 = stable_match(apps, quotas)
    r2 = stable_match(list(reversed(apps)), quotas)  # 输入顺序打乱
    check("打乱输入顺序结果不变", r1.assignments == r2.assignments,
          f"r1={r1.assignments} r2={r2.assignments}")
    check("稳定性成立", is_stable(apps, quotas, r1))


def test_score_tie_broken_by_sno():
    """同分打破平局：按学号升序，结果确定且稳定。"""
    apps = [
        A("F01", "S2", 10, 1, 90),
        A("F02", "S1", 10, 1, 90),   # 与 S2 同分，学号更小
    ]
    quotas = {10: 1}
    r = stable_match(apps, quotas)
    check("同分时学号小者 S1 获得名额", r.assignments.get("S1") == "F02",
          f"实际 {r.assignments}")
    check("稳定性成立", is_stable(apps, quotas, r))


def main():
    print("=" * 60)
    print("稳定匹配算法单元测试（Gale-Shapley 学生提议版）")
    print("=" * 60)
    for fn in (test_one_student_two_offers, test_two_compete_one_slot,
               test_quota_hard_limit, test_preference_over_score,
               test_determinism, test_score_tie_broken_by_sno):
        print(f"\n[{fn.__name__}]")
        fn()
    print("\n" + "=" * 60)
    print(f"结果：{ok} 通过 / {fail} 失败")
    print("=" * 60)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
