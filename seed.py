# -*- coding: utf-8 -*-
"""演示数据初始化：python seed.py

会清空业务表后重建演示数据，覆盖全流程各状态，便于演示所有页面。
注意：只用于演示环境，正式使用请清空后由管理员手工建档。
"""
import random
from datetime import datetime, timedelta

from db import get_conn
from common import hash_password, gen_app_id, notify, now_str

random.seed(2026)  # 固定随机种子，保证每次生成的数据一致

NAMES = [
    "张伟", "王芳", "李娜", "刘洋", "陈静", "杨帆", "赵磊", "黄敏", "周杰", "吴倩",
    "徐鹏", "孙悦", "马超", "朱琳", "胡军", "郭婷", "林浩", "何雪", "高翔", "罗丹",
]

DEPTS = [
    ("D001", "宣传部", "职能部门", "负责海报设计、公众号运营与活动宣传，适合有设计、文案特长的同学。", 5),
    ("D002", "学习部", "职能部门", "组织学风建设、学科竞赛与学习经验分享会，营造良好学习氛围。", 4),
    ("D003", "文艺部", "活动部门", "承办迎新晚会、十佳歌手等文艺活动，舞台与幕后都欢迎你。", 6),
    ("D004", "体育部", "活动部门", "组织院运会、篮球赛等体育赛事，热爱运动的同学不要错过。", 5),
]

# 每个演示学生的 (第一志愿部门, 第二志愿部门或None)
# 前 4 位同时是部门负责人（0001→D001、0002→D002、0003→D003、0004→D004），
# 所以他们只报"别的部门"——负责人不能报名自己负责的部门，否则会自己审自己。
STU_PREFS = [
    ("D002", "D003"), ("D003", "D004"), ("D004", "D001"), ("D001", "D002"),
    ("D001", None), ("D001", None), ("D001", None), ("D001", None), ("D001", None),
    ("D002", None), ("D002", None), ("D002", "D003"),
    ("D003", None), ("D003", None), ("D003", None), ("D003", None),
    ("D004", None), ("D004", None), ("D004", None), ("D004", None),
]


def main():
    conn = get_conn()
    cur = conn.cursor()

    # 1. 清空业务表（先临时关闭外键检查，TRUNCATE 才能执行；结束前恢复）
    cur.execute("SET FOREIGN_KEY_CHECKS=0")
    for t in ["notices", "results", "scores", "interviews", "applications",
              "plans", "batches", "students", "users", "departments", "sessions"]:
        cur.execute(f"TRUNCATE TABLE {t}")
    cur.execute("SET FOREIGN_KEY_CHECKS=1")

    # 2. 部门
    for did, name, dtype, intro, _ in DEPTS:
        cur.execute(
            "INSERT INTO departments (dept_id, dept_name, dept_type, intro) VALUES (%s,%s,%s,%s)",
            (did, name, dtype, intro))

    # 3. 管理员
    h, s = hash_password("jxufe")
    cur.execute(
        "INSERT INTO users (username, pwd_hash, salt, role, real_name) VALUES (%s,%s,%s,'admin',%s)",
        ("admin", h, s, "系统管理员"))
    admin_id = cur.lastrowid

    # 4. 学生（学校统一发放的账号：25 级 2202500001~010，26 级 2202600001~010，密码 jxufe）
    #    负责人也是学生，所以所有人先按学生建档（含学籍），再提升其中几位——
    #    这样负责人的学号、班级、报名记录、通知都齐全，学生端功能对他同样可用。
    stu_ids = {}   # sno -> user_id
    stus = {}      # sno -> dict
    ethnicities = ["汉族", "汉族", "汉族", "壮族", "回族", "苗族"]
    hometowns = ["江西南昌", "江西赣州", "江西九江", "湖南长沙", "广东广州", "浙江杭州"]
    classes_25 = ["软件2501班", "软件2502班", "物联网2501班", "大数据2501班"]
    classes_26 = ["软件2601班", "软件2602班", "物联网2601班", "大数据2601班"]
    for i, name in enumerate(NAMES, 1):
        cohort25 = i <= 10
        sno = f"220250{i:04d}" if cohort25 else f"220260{i - 10:04d}"
        cls = (classes_25 if cohort25 else classes_26)[i % 4]
        gender = "男" if i % 2 == 1 else "女"
        h, s = hash_password("jxufe")
        # 演示证件照只给 2202500001，文件落在 uploads/2202500001.png；
        # 其余学生 photo 为 NULL，模板不会渲染 img 标签。
        photo = "2202500001.png" if sno == "2202500001" else None
        cur.execute(
            "INSERT INTO users (username, pwd_hash, salt, role, real_name) VALUES (%s,%s,%s,'student',%s)",
            (sno, h, s, name))
        uid = cur.lastrowid
        cur.execute(
            "INSERT INTO students (sno, user_id, name, gender, ethnicity, birth, hometown, class_name, qq, phone, photo) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (sno, uid, name, gender, random.choice(ethnicities),
             f"200{7 + i % 2}-0{1 + i % 9}-1{i % 9}",
             random.choice(hometowns), cls,
             f"1000{i:05d}", f"138{i:08d}", photo))
        stu_ids[sno] = uid
        stus[sno] = {"name": name, "gender": gender}

    # 5. 部门负责人：从学生中任命前 4 位，角色升为 head 并绑定部门，学籍保持不变
    head_ids = {}
    for i, (did, name, _, _, _) in enumerate(DEPTS):
        sno = f"220250{i + 1:04d}"
        head_ids[did] = stu_ids[sno]
        cur.execute("UPDATE users SET role='head', dept_id=%s WHERE user_id=%s",
                    (did, stu_ids[sno]))
        cur.execute("UPDATE departments SET head_user_id=%s WHERE dept_id=%s",
                    (stu_ids[sno], did))

    # 6. 批次与招新计划（当前时间在报名窗口内，便于直接演示报名）
    cur.execute("INSERT INTO batches (batch_name, status) VALUES (%s,'开启')",
                ("2026年秋季招新",))
    batch_id = cur.lastrowid
    start = datetime.now() - timedelta(days=3)
    end = datetime.now() + timedelta(days=5)
    plan_ids = {}
    for did, _, _, _, quota in DEPTS:
        cur.execute(
            "INSERT INTO plans (dept_id, batch_id, start_time, end_time, quota, status, created_by) "
            "VALUES (%s,%s,%s,%s,%s,'已发布',%s)",
            (did, batch_id, start, end, quota, head_ids[did]))
        plan_ids[did] = cur.lastrowid

    # 7. 报名申请（走与线上相同的编号生成逻辑）
    apps = []  # (app_id, sno, did, pref)
    for i, (sno, (d1, d2)) in enumerate(zip(list(stu_ids), STU_PREFS)):
        for pref, did in [(1, d1), (2, d2)]:
            if not did:
                continue
            app_id = gen_app_id(did, conn=conn)
            submit = start + timedelta(hours=6 + i * 2 + pref)
            cur.execute(
                "INSERT INTO applications (app_id, sno, plan_id, preference, reason, intro, submit_time, status) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,0)",
                (app_id, sno, plan_ids[did], pref,
                 f"我对{did}的工作内容很感兴趣，希望在大学锻炼相关能力。",
                 f"我是{stus[sno]['name']}，{cls}学生，性格开朗，责任心强，期待加入。",
                 submit))
            apps.append((app_id, sno, did, pref))
            notify(conn, stu_ids[sno], "报名受理回执",
                   f"你提交的报名申请已受理，申请编号 {app_id}，当前状态：待审核。")

    conn.commit()

    # 8. 推进部分申请到后续状态，保证演示数据覆盖全流程：
    #    - D001：前3条通过并安排面试+已评分(4)，1条不通过(2)，1条安排了面试(3)，其余待审核
    #    - D002：前2条通过并安排面试(3)
    d1_apps = [a for a in apps if a[2] == "D001" and a[3] == 1]
    d1_head = head_ids["D001"]
    for idx, (app_id, sno, did, pref) in enumerate(d1_apps):
        if idx < 3:  # 审核通过 → 已安排面试 → 已面试
            t1 = now_str()
            cur.execute(
                "UPDATE applications SET status=1, review_by=%s, review_time=%s WHERE app_id=%s",
                (d1_head, t1, app_id))
            iv_time = datetime.now() + timedelta(days=1, hours=idx)
            cur.execute(
                "INSERT INTO interviews (app_id, round_no, interview_time, location, interviewer, created_by) "
                "VALUES (%s,1,%s,%s,%s,%s)",
                (app_id, iv_time, "大学生活动中心30{}".format(idx + 1), d1_head, d1_head))
            cur.execute("UPDATE applications SET status=3 WHERE app_id=%s", (app_id,))
            cur.execute(
                "INSERT INTO scores (app_id, round_no, interviewer, score, comment, score_time) "
                "VALUES (%s,1,%s,%s,%s,%s)",
                (app_id, d1_head, [88, 92, 76][idx], "表达清晰，与岗位匹配度较高", now_str()))
            cur.execute("UPDATE applications SET status=4 WHERE app_id=%s", (app_id,))
            notify(conn, stu_ids[sno], "面试评分已录入",
                   f"你的第一轮面试已结束，请稍候录用结果公示。申请编号 {app_id}。")
        elif idx == 3:  # 审核不通过
            cur.execute(
                "UPDATE applications SET status=2, review_by=%s, review_time=%s, review_reason=%s "
                "WHERE app_id=%s",
                (d1_head, now_str(), "报名材料填写不完整，建议补充特长说明后再报其他部门", app_id))
            notify(conn, stu_ids[sno], "审核结果通知",
                   f"很遗憾，你的报名申请未通过审核：报名材料填写不完整。申请编号 {app_id}。")
        elif idx == 4:  # 审核通过且已安排面试（待面试）
            cur.execute(
                "UPDATE applications SET status=1, review_by=%s, review_time=%s WHERE app_id=%s",
                (d1_head, now_str(), app_id))
            cur.execute(
                "INSERT INTO interviews (app_id, round_no, interview_time, location, interviewer, created_by) "
                "VALUES (%s,1,%s,%s,%s,%s)",
                (app_id, datetime.now() + timedelta(days=2, hours=3),
                 "大学生活动中心305", d1_head, d1_head))
            cur.execute("UPDATE applications SET status=3 WHERE app_id=%s", (app_id,))
            notify(conn, stu_ids[sno], "面试安排通知",
                   f"你的面试已安排：请于 {iv_time:%m月%d日 %H:%M} 前往面试地点，申请编号 {app_id}。")
        # 其余保持待审核

    d2_apps = [a for a in apps if a[2] == "D002" and a[3] == 1]
    d2_head = head_ids["D002"]
    for idx, (app_id, sno, did, pref) in enumerate(d2_apps[:2]):
        cur.execute(
            "UPDATE applications SET status=1, review_by=%s, review_time=%s WHERE app_id=%s",
            (d2_head, now_str(), app_id))
        cur.execute(
            "INSERT INTO interviews (app_id, round_no, interview_time, location, interviewer, created_by) "
            "VALUES (%s,1,%s,%s,%s,%s)",
            (app_id, datetime.now() + timedelta(days=1, hours=5 + idx),
             "教学楼A栋201", d2_head, d2_head))
        cur.execute("UPDATE applications SET status=3 WHERE app_id=%s", (app_id,))
        notify(conn, stu_ids[sno], "面试安排通知",
               f"你的面试已安排，请按时到场，申请编号 {app_id}。")

    conn.commit()
    conn.close()

    # 汇总
    print("演示数据初始化完成！")
    print("-" * 46)
    print("管理员 1 个 / 学生 20 个（其中 4 个兼任部门负责人，用学号登录）")
    print("账号与初始口令见 README.md「演示账号」一节")
    print("-" * 46)
    print(f"共生成 {len(apps)} 条报名申请（含待审核/通过/不通过/已安排面试/已面试各状态）")


if __name__ == "__main__":
    main()
