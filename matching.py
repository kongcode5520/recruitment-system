# -*- coding: utf-8 -*-
"""全局智能录用分配模块（FR-14 新增算法）。

背景
----
原录用逻辑（app.py 的 head_recruit_publish）由每个部门**各自独立**按平均分
取前 quota 名。由于一个学生可报两个志愿、产生两条申请，可能出现：
  · 同一学生被两个部门同时拟录用（重复占用名额、浪费指标）；
  · 部门之间互不协调，无法做到全局名额最优。

本模块用 **Gale–Shapley 延迟接受算法（学生提议版）** 一次性完成全局分配：
  · 学生端偏好 = 志愿顺序（第一志愿优先于第二志愿）；
  · 部门端偏好 = 该学生在**该部门申请**上的综合评分（高者优先，同分按学号）；
  · 部门容量 = 招新计划名额 quota。

算法性质
--------
1. 稳定（stable）：不存在"阻塞对"——即某学生更喜欢某部门、且该部门也更喜欢
   该学生（或该部门尚未招满），但两者未被匹配到一起的情况。
2. 每人至多一个部门：学生被某部门暂时接受后即退出市场，只有被拒才考虑下一志愿。
3. 每部门录用数 <= quota。
4. 学生最优（student-optimal）：在所有稳定匹配中，本算法结果对每个学生都不差于
   其他稳定匹配。

复杂度
------
设申请数 m（≈报名人数 × 志愿数，本系统 ≤ 2 倍），部门数 n。
每条申请最多被提议一次、被拒一次，故时间复杂度 O(m · n)，空间 O(m + n)。
本系统规模（m ≤ 3000，n ≤ 20）下为毫秒级。

本模块为纯算法实现，不依赖 Flask / 数据库，便于独立测试与答辩讲解。
"""
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Application:
    """一条报名申请（对应 applications 表的一行，且已具备有效面试评分）。"""
    app_id: str
    sno: str
    plan_id: int
    preference: int          # 志愿次序：1 第一志愿，2 第二志愿
    score: float             # 该申请的多轮综合评分（如 AVG(score)）

    def rank_key(self) -> Tuple[float, str]:
        """部门端排序键：分数高者优先；同分按学号升序，保证结果确定。"""
        return (-self.score, self.sno)


@dataclass
class MatchResult:
    """匹配结果。"""
    assignments: Dict[str, str] = field(default_factory=dict)   # sno -> app_id（录用的那条申请）
    by_plan: Dict[int, List[str]] = field(default_factory=dict)  # plan_id -> [app_id]
    rejected: List[str] = field(default_factory=list)            # 未录用的 app_id
    rounds: int = 0                                              # 提议轮数（复杂度佐证）


def stable_match(applications: List[Application],
                 quotas: Dict[int, int]) -> MatchResult:
    """执行 Gale–Shapley 学生提议式稳定匹配。

    参数
    ----
    applications : 所有"已面试且有效"的申请。同一学生可有多条（不同志愿）。
    quotas       : plan_id -> 名额上限。未列出的部门视为名额 0（不录用）。

    返回
    ----
    MatchResult，含分配结果、各部门录用名单、落选申请与迭代轮数。
    """
    # 按学生分组，组内按志愿次序升序（第一志愿先被考虑）
    by_student: Dict[str, List[Application]] = {}
    for app in applications:
        by_student.setdefault(app.sno, []).append(app)
    for sno in by_student:
        by_student[sno].sort(key=lambda a: (a.preference, a.plan_id))

    # 每个学生的"下一个要提议的志愿"游标
    next_idx: Dict[str, int] = {sno: 0 for sno in by_student}
    # 自由学生队列（尚未被任何部门暂时接受，或刚被拒绝）
    free = deque(by_student.keys())
    # 各部门当前暂时接受的申请（延迟接受）
    held: Dict[int, List[Application]] = {pid: [] for pid in quotas}
    rounds = 0

    while free:
        sno = free.popleft()
        prefs = by_student[sno]
        idx = next_idx[sno]
        if idx >= len(prefs):
            continue                      # 所有志愿已尝试完毕，彻底落选
        app = prefs[idx]
        next_idx[sno] += 1
        rounds += 1

        plan_id = app.plan_id
        quota = max(0, int(quotas.get(plan_id, 0)))
        bucket = held.setdefault(plan_id, [])
        bucket.append(app)
        # 部门按分数择优，只保留前 quota 名
        bucket.sort(key=lambda a: a.rank_key())
        rejected = bucket[quota:]
        held[plan_id] = bucket[:quota]
        # 被拒学生重新变为自由，继续考虑下一志愿
        for r in rejected:
            free.append(r.sno)

    result = MatchResult(rounds=rounds)
    for plan_id, apps in held.items():
        result.by_plan[plan_id] = [a.app_id for a in apps]
        for a in apps:
            result.assignments[a.sno] = a.app_id

    admitted_ids = set(result.assignments.values())
    result.rejected = [a.app_id for a in applications if a.app_id not in admitted_ids]
    return result


def find_blocking_pairs(applications: List[Application],
                        quotas: Dict[int, int],
                        result: MatchResult) -> List[Tuple[str, int]]:
    """找出所有"阻塞对" (学号, 部门)。返回空列表即匹配稳定。

    阻塞对定义：学生 s 与部门 d 满足——
      (1) s 未被 d 录用；
      (2) s 相比其当前录用部门，更偏好 d（未被录用则任何志愿都算更偏好）；
      (3) d 愿意接纳 s：d 尚未招满，或 s 的部门排序优于 d 已录用者中最差的一个。
    """
    # 索引：application (sno, plan_id) -> app
    app_index = {(a.sno, a.plan_id): a for a in applications}
    # 学生偏好序：plan_id -> preference（越小越偏好）
    pref_of: Dict[str, Dict[int, int]] = {}
    for a in applications:
        pref_of.setdefault(a.sno, {})[a.plan_id] = a.preference
    # 学生当前被录用的部门
    admitted_app = {a.app_id: a for a in applications if a.app_id in set(result.assignments.values())}
    sno_to_plan = {a.sno: a.plan_id for a in admitted_app.values()}
    # 各部门已录用申请（按部门排序键，最差者在末尾）
    held_apps: Dict[int, List[Application]] = {pid: [] for pid in quotas}
    for a in admitted_app.values():
        held_apps.setdefault(a.plan_id, []).append(a)
    for pid in held_apps:
        held_apps[pid].sort(key=lambda a: a.rank_key())

    blocking: List[Tuple[str, int]] = []
    for (sno, plan_id), app in app_index.items():
        if sno_to_plan.get(sno) == plan_id:
            continue                                   # 已匹配到一起
        current_plan = sno_to_plan.get(sno)
        # 条件 (2)：是否更偏好 d
        if current_plan is not None:
            if pref_of[sno][plan_id] >= pref_of[sno].get(current_plan, 99):
                continue
        # 条件 (3)：部门是否愿意接纳
        admitted = held_apps.get(plan_id, [])
        quota = max(0, int(quotas.get(plan_id, 0)))
        willing = len(admitted) < quota
        if not willing and admitted:
            worst = admitted[-1]
            willing = app.rank_key() < worst.rank_key()
        if willing:
            blocking.append((sno, plan_id))
    return blocking


def is_stable(applications: List[Application],
              quotas: Dict[int, int],
              result: MatchResult) -> bool:
    """判定匹配是否稳定（阻塞对数为 0）。"""
    return len(find_blocking_pairs(applications, quotas, result)) == 0


def quota_violations(result: MatchResult, quotas: Dict[int, int]) -> List[Tuple[int, int, int]]:
    """返回名额超限的部门 [(plan_id, 录用数, quota)]，无超限则空。"""
    bad = []
    for pid, app_ids in result.by_plan.items():
        q = max(0, int(quotas.get(pid, 0)))
        if len(app_ids) > q:
            bad.append((pid, len(app_ids), q))
    return bad
