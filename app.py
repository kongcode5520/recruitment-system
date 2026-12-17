# -*- coding: utf-8 -*-
"""校园部门招新管理系统 - Flask 主程序

运行：python app.py  →  浏览器打开 http://127.0.0.1:5000

角色路由划分（对应需求报告 FR-01~FR-12）：
- 学生   /student/...   浏览公告、报名、查进度、收通知、看公示
- 负责人 /head/...      计划管理、审核、面试安排、评分、录用决策
- 管理员 /admin/...     部门档案、批次、账号、统计报表
"""
import os
import re
import secrets
from datetime import datetime
from functools import wraps

import pymysql
from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)
from flask_compress import Compress

import common
from common import (ALLOWED_TRANSITIONS, STATUS_MAP, gen_app_id,
                    hash_password, notify, now_str, verify_password)
from config import INITIAL_PASSWORD, PHOTO_EXTS, SECRET_KEY, UPLOAD_DIR
from db import execute, get_conn, query
# FR-14 全局智能分配：Gale-Shapley 稳定匹配（可选模式，独立于按部门发布流程）
from matching import (Application, find_blocking_pairs, is_stable,
                      quota_violations, stable_match)
from session_store import MySqlSessionInterface

app = Flask(__name__)
app.secret_key = SECRET_KEY
# 会话存服务端（MySQL），同一浏览器多标签页可各自登录不同账号
app.session_interface = MySqlSessionInterface()
# 响应压缩：列表页约 40KB，gzip 后降到 8~10KB。
# 3M 带宽下相当于把管子扩了 4 倍，1000 人访问也不必升级带宽。
Compress(app)


# ---------- 模板链接自动携带会话令牌 ----------
# 身份只认 URL 里的 _s（Cookie 已退出身份判定）。如果某个链接忘了带 _s，那个标签页
# 就会被当成未登录——所以不能靠前端脚本去"事后补参数"：脚本没跑、链接是动态插入的、
# 用户复制了不带参数的地址，都会掉线。这里直接把模板里的 url_for 换掉，
# 让 _s 在**服务端渲染时**就写进每个链接和表单 action。
_NO_TOKEN_ENDPOINTS = {"static", "uploaded_file"}  # 静态资源、照片不需要令牌


@app.template_global(name="url_for")
def url_for_with_token(endpoint, **values):
    """模板专用的 url_for：自动追加本标签页的 _s。

    注意：模块级的 url_for 仍是 Flask 原生版本（路由里 redirect 用它生成裸地址，
    由 after_request 在 302 时补 _s）。只有模板环境里这个名字被替换。
    """
    url = url_for(endpoint, **values)          # 这里的 url_for 是模块级 = Flask 原生
    sid = session.get("_sid")
    if sid and endpoint not in _NO_TOKEN_ENDPOINTS and "_s=" not in url:
        url += ("&" if "?" in url else "?") + "_s=" + sid
    return url


@app.after_request
def carry_session_id(resp):
    """把本标签页的会话令牌带在跳转链接上。

    登录、提交表单后都是 302 跳转，若不带上 _s，跳转后的页面会回落到 Cookie
    里的"最后一次登录身份"，多账号场景下就会串号。这里统一给重定向的 Location
    追加 _s，页面里的链接由 base.html 的脚本负责追加。
    """
    if session.get("user_id") and not session.get("_sid"):
        session["_sid"] = secrets.token_hex(16)
    sid = session.get("_sid")
    if sid and 300 <= resp.status_code < 400:
        loc = resp.headers.get("Location", "")
        if loc and "_s=" not in loc:
            resp.headers["Location"] = loc + ("&" if "?" in loc else "?") + "_s=" + sid
    # 页面里到处嵌着本标签页的 _s 令牌，浏览器绝不能缓存复用旧页面：
    # 否则模板修复后用户点到的仍是缓存的旧表单（掉线点会"阴魂不散"），
    # 后退/前进时的 bfcache 也会复活旧页面。静态资源不受影响，正常缓存。
    if resp.mimetype == "text/html":
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- 模板过滤器 ----------
@app.template_filter("status_text")
def status_text(v):
    return STATUS_MAP.get(v, "未知")


@app.template_filter("dt")
def dt(v):
    """DATETIME → '11月05日 14:30' 的短格式，列表里更紧凑。"""
    if isinstance(v, datetime):
        return v.strftime("%m-%d %H:%M")
    return (v or "")[:16].replace("T", " ")


@app.template_filter("dtfull")
def dtfull(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    return (v or "")[:16].replace("T", " ")


# ---------- 登录与角色控制 ----------
# 部门负责人本身就是学生（有学号、有学籍），只是多了"管理本部门招新"的权限。
# 所以能力是包含关系而不是并列关系：负责人能做学生能做的一切，反之不成立。
# 这里用继承表表达，路由上写 @login_required("student") 就会自动放行负责人。
ROLE_INHERIT = {
    "student": {"student", "head"},
    "head": {"head"},
    "admin": {"admin"},   # 系统账号，无学籍，不继承学生能力
}


def login_required(*roles):
    """路由守卫：未登录跳登录页；角色不符返回 403。

    报告安全性要求2：角色权限严格隔离——学生仅能看本人数据，
    负责人仅能操作本部门数据。这个装饰器挡住第一层（路由级），
    各路由内部还要做第二层（数据归属级）校验，两层缺一不可。
    """
    allowed = set()
    for r in roles:
        allowed |= ROLE_INHERIT.get(r, {r})

    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login", next=request.path))
            if roles and session.get("role") not in allowed:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return deco


@app.errorhandler(403)
def forbidden(e):
    """权限不足页。

    负责人被撤销后，他浏览器里的负责人书签仍然指向 /head，直接 403 白页会让人
    以为系统坏了。这里统一给一个说明页，并提供回到学生端的入口——他仍然是个学生。
    """
    if not session.get("user_id"):
        return redirect(url_for("login"))
    msg = (getattr(e, "description", "") or "").strip()
    if not msg or msg.startswith("You don"):
        msg = "当前账号没有访问该页面的权限。"
    return render_template("403.html", msg=msg), 403


@app.before_request
def _refresh_identity():
    """每个请求从库里刷新 role / dept_id，不沿用登录那一刻的快照。

    管理员可能随时把某个学生提升为负责人、或撤销负责人权限。如果守卫读的是
    session 里的旧角色，被调整的人在自己的旧会话里还能继续操作原部门的招新，
    等于权限调整要等对方重新登录才生效——这是个真实的越权窗口（BUG-26）。
    代价是每个请求多一次主键查询，本系统量级完全可以接受。
    """
    uid = session.get("user_id")
    if not uid:
        return
    row = query("SELECT role, dept_id, real_name FROM users WHERE user_id=%s",
                (uid,), one=True)
    if not row:                     # 账号已被删除：让会话失效
        session.clear()
        return redirect(url_for("login"))
    session.update(role=row["role"], dept_id=row["dept_id"],
                   real_name=row["real_name"])


@app.route("/")
def index():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return redirect(url_for(f"{session['role']}_home"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = query("SELECT * FROM users WHERE username=%s", (username,), one=True)
        if user and verify_password(password, user["pwd_hash"], user["salt"]):
            # 关键：先清空旧会话再写入。这样第二个账号登录会拿到全新的 sid，
            # 不会覆盖另一个标签页正在使用的会话（多账号同时在线的前提）。
            session.clear()
            execute("DELETE FROM sessions WHERE expires_time < %s", (datetime.now(),))
            session.update(
                user_id=user["user_id"], username=user["username"],
                role=user["role"], real_name=user["real_name"],
                dept_id=user["dept_id"],
            )
            return redirect(url_for(f"{user['role']}_home"))
        flash("账号或密码错误", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    # 只销毁"本标签页"的会话：先取 sid 再清空——clear() 之后就拿不到 _sid 了，
    # 那样会退化成按 Cookie 删除，把别的标签页踢下线。
    sid = session.get("_sid")
    session.clear()
    if sid:
        execute("DELETE FROM sessions WHERE sid=%s", (sid,))
    resp = redirect(url_for("login"))
    if sid and request.cookies.get("sid") == sid:
        resp.delete_cookie("sid")
    return resp


@app.route("/password", methods=["GET", "POST"])
@login_required()
def change_password():
    """自助修改密码（FR 补充：所有角色都能改自己的密码）。

    三道校验：当前密码必须正确（防止别人趁已登录的机器偷改）、
    新密码最少 6 位、两次输入一致。改完旧密码立即失效。
    """
    if request.method == "POST":
        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        u = query("SELECT * FROM users WHERE user_id=%s",
                  (session["user_id"],), one=True)
        if not u or not verify_password(old, u["pwd_hash"], u["salt"]):
            flash("当前密码不正确", "error")
        elif len(new) < 6:
            flash("新密码至少 6 位", "error")
        elif new == old:
            flash("新密码不能与当前密码相同", "error")
        elif new != confirm:
            flash("两次输入的新密码不一致", "error")
        else:
            h, s = hash_password(new)
            execute("UPDATE users SET pwd_hash=%s, salt=%s WHERE user_id=%s",
                    (h, s, u["user_id"]))
            flash("密码已修改，下次登录请使用新密码", "success")
        return redirect(url_for("change_password"))
    return render_template("password.html")


# 学生账号不由本人注册：由学校统一发放（管理员在「账号管理」批量导入），
# 学号固定以 220250 开头。学籍档案随账号一起建立，详细信息由学生登录后
# 在「个人信息」页补充维护。


@app.route("/uploads/<path:name>")
def uploaded_file(name):
    return send_from_directory(UPLOAD_DIR, name)


# ============================================================
# 学生端
# ============================================================
@app.route("/student")
@login_required("student")
def student_home():
    """招新信息浏览（FR-04）：已发布批次内的各部门计划。"""
    plans = query(
        "SELECT p.*, d.dept_name, d.dept_type, d.intro, d.dept_id, b.batch_name, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id) AS applied "
        "FROM plans p JOIN departments d ON p.dept_id=d.dept_id "
        "JOIN batches b ON p.batch_id=b.batch_id "
        "WHERE p.status='已发布' AND b.status='开启' "
        "ORDER BY p.end_time")
    return render_template("student/home.html", plans=plans, now=datetime.now())


def _check_apply(conn, sno, plan, pref):
    """报名三重校验（处理要求1 / 加工2处理逻辑）。返回错误信息或 None。"""
    if not query("SELECT 1 FROM students WHERE sno=%s", (sno,), one=True):
        return "学号未注册学籍，无法报名"          # ① 学籍校验
    now = datetime.now()
    if not (plan["start_time"] <= now <= plan["end_time"]):
        return "当前不在该计划的报名时段内"        # ② 报名时段校验
    dup = query("SELECT 1 FROM applications WHERE sno=%s AND plan_id=%s",
                (sno, plan["plan_id"]), one=True)
    if dup:
        return "你已报名该计划，不可重复报名"      # ③ 重复报名校验
    # ④ 负责人不得报名自己负责的部门：否则审核环节会出现"自己审自己"，
    #    录用决策也失去了复核意义。报名别的部门不受影响（他首先是个学生）。
    me = query("SELECT role, dept_id FROM users WHERE user_id=%s",
               (session.get("user_id"),), one=True)
    if me and me["role"] == "head" and me["dept_id"] == plan["dept_id"]:
        return "你是该部门负责人，不能报名自己负责的部门"
    return None


@app.route("/student/apply", methods=["GET", "POST"])
@login_required("student")
def student_apply():
    """在线报名（FR-05）：支持第一/第二志愿（双志愿各生成一条申请）。"""
    plans = query(
        "SELECT p.*, d.dept_name, b.status AS batch_status "
        "FROM plans p JOIN departments d ON p.dept_id=d.dept_id "
        "JOIN batches b ON p.batch_id=b.batch_id "
        "WHERE p.status='已发布' AND b.status='开启' ORDER BY d.dept_id")
    if request.method == "POST":
        sno = session["username"]
        pref1 = request.form.get("pref1", "")
        pref2 = request.form.get("pref2", "")
        reason1 = request.form.get("reason1", "").strip()
        reason2 = request.form.get("reason2", "").strip()
        intro = request.form.get("intro", "").strip()
        if not pref1:
            flash("请至少选择第一志愿部门", "error")
        elif pref2 and pref2 == pref1:
            flash("第一志愿与第二志愿不能相同", "error")
        elif not intro:
            flash("请填写个人简介", "error")
        else:
            plan_map = {str(p["plan_id"]): p for p in plans}
            chosen = [(1, pref1, reason1)] + ([(2, pref2, reason2)] if pref2 else [])
            conn = get_conn()
            try:
                ok_ids = []
                for pref, pid, reason in chosen:
                    plan = plan_map.get(pid)
                    if not plan:
                        raise ValueError("所选招新计划不存在或已下架")
                    err = _check_apply(conn, sno, plan, pref)
                    if err:
                        raise ValueError(f"{'第一' if pref == 1 else '第二'}志愿：{err}")
                    app_id = gen_app_id(plan["dept_id"], conn=conn)
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO applications (app_id, sno, plan_id, preference, "
                            "reason, intro, submit_time, status) VALUES (%s,%s,%s,%s,%s,%s,%s,0)",
                            (app_id, sno, int(pid), pref, reason, intro, now_str()))
                    notify(conn, session["user_id"], "报名受理回执",
                           f"你的{'第一' if pref == 1 else '第二'}志愿报名已受理，"
                           f"申请编号 {app_id}，状态：待审核。")
                    ok_ids.append(app_id)
                conn.commit()
                flash("报名成功！受理回执编号：" + "、".join(ok_ids), "success")
                return redirect(url_for("student_my"))
            except ValueError as e:
                conn.rollback()
                flash(str(e), "error")
            except Exception:
                conn.rollback()
                flash("报名失败，请重试", "error")
            finally:
                conn.close()
    # 负责人来报名时，自己负责的部门不出现在可选列表里——当场拒绝不如不给他选，
    # 但他报别的部门完全正常（他首先是个学生）。
    my_dept = session.get("dept_id") if session.get("role") == "head" else None
    return render_template("student/apply.html", plans=plans, now=datetime.now(),
                           my_dept=my_dept)


@app.route("/student/my")
@login_required("student")
def student_my():
    """我的申请（FR-10）：状态、受理回执、面试安排、评分、录用结果。"""
    sno = session["username"]
    apps = query(
        "SELECT a.*, d.dept_name, d.dept_id, p.quota, r.conclusion, r.published_time "
        "FROM applications a "
        "JOIN plans p ON a.plan_id=p.plan_id "
        "JOIN departments d ON p.dept_id=d.dept_id "
        "LEFT JOIN results r ON r.app_id=a.app_id "
        "WHERE a.sno=%s ORDER BY a.submit_time DESC", (sno,))
    rows = query(
        "SELECT i.*, u.real_name AS interviewer_name, s.score, s.comment "
        "FROM interviews i "
        "JOIN applications a ON i.app_id=a.app_id "
        "JOIN users u ON u.user_id=i.interviewer "
        "LEFT JOIN scores s ON s.app_id=i.app_id AND s.round_no=i.round_no "
        "AND s.interviewer=i.interviewer "
        "WHERE a.sno=%s ORDER BY i.interview_time", (sno,))
    ivs = {}
    for r in rows:
        ivs.setdefault(r["app_id"], []).append(r)
    for a in apps:
        a["interviews"] = ivs.get(a["app_id"], [])
    return render_template("student/my.html", apps=apps)


@app.route("/student/notices", methods=["GET", "POST"])
@login_required("student")
def student_notices():
    """站内通知（FR-10 关键节点推送）。"""
    if request.method == "POST":  # 全部标记已读
        execute("UPDATE notices SET is_read=1 WHERE user_id=%s",
                (session["user_id"],))
    rows = query(
        "SELECT * FROM notices WHERE user_id=%s ORDER BY created_time DESC",
        (session["user_id"],))
    return render_template("student/notices.html", notices=rows)


@app.route("/student/publicity")
@login_required("student")
def student_publicity():
    """录用公示（FR-09/FR-10）。"""
    rows = query(
        "SELECT r.*, a.sno, a.status, st.name, st.class_name, d.dept_name "
        "FROM results r "
        "JOIN applications a ON r.app_id=a.app_id "
        "JOIN students st ON st.sno=a.sno "
        "JOIN plans p ON a.plan_id=p.plan_id "
        "JOIN departments d ON p.dept_id=d.dept_id "
        "WHERE r.conclusion='拟录用' ORDER BY r.published_time DESC, d.dept_id")
    return render_template("student/publicity.html", results=rows)


@app.route("/student/profile", methods=["GET", "POST"])
@login_required("student")
def student_profile():
    """个人信息维护。账号由学校统一发放（只带学号、姓名、班级），
    其余档案项由学生本人登录后补充；负责人同样可用（负责人本身是学生）。
    """
    sno = query("SELECT sno FROM students WHERE user_id=%s",
                (session["user_id"],), one=True)
    if not sno:
        abort(403, description="当前账号没有学籍档案")
    if request.method == "POST":
        gender = request.form.get("gender", "")
        if gender not in ("男", "女"):                      # 用户定义完整性
            flash("性别取值须为 男/女", "error")
            return redirect(url_for("student_profile"))
        birth = request.form.get("birth") or None
        if birth:
            try:
                datetime.strptime(birth, "%Y-%m-%d")
            except ValueError:
                flash("出生年月格式应为 YYYY-MM-DD", "error")
                return redirect(url_for("student_profile"))
        phone = request.form.get("phone") or None
        if phone and not (phone.isdigit() and len(phone) == 11):
            flash("联系电话应为 11 位数字", "error")
            return redirect(url_for("student_profile"))
        # 照片（可选上传，沿用原注册时的命名规则：学号.扩展名）
        photo_sql = ""
        params_extra: list = []
        file = request.files.get("photo")
        if file and file.filename:
            ext = os.path.splitext(file.filename)[1].lower()
            if ext not in PHOTO_EXTS:
                flash("照片仅支持 jpg/png 格式", "error")
                return redirect(url_for("student_profile"))
            photo_sql = ", photo=%s"
            params_extra = [f"{sno['sno']}{ext}"]
            file.save(os.path.join(UPLOAD_DIR, f"{sno['sno']}{ext}"))
        execute(
            "UPDATE students SET gender=%s, ethnicity=%s, birth=%s, hometown=%s, "
            "class_name=%s, qq=%s, phone=%s" + photo_sql + " WHERE sno=%s",
            (gender, request.form.get("ethnicity") or None, birth,
             request.form.get("hometown") or None,
             request.form.get("class_name") or None,
             request.form.get("qq") or None, phone,
             *params_extra, sno["sno"]))
        flash("个人信息已保存", "success")
        return redirect(url_for("student_profile"))
    row = query("SELECT * FROM students WHERE sno=%s", (sno["sno"],), one=True)
    return render_template("student/profile.html", stu=row)


# ============================================================
# 部门负责人端
# ============================================================
def get_head_dept():
    """负责人所属部门：每次从库里读，而不是用登录时存进 session 的旧值。

    管理员可以随时调整某人是哪个部门的负责人（见 /admin/users 的"设为负责人"）。
    如果这里读 session，被替换的人在自己的旧会话里还能继续操作原部门，
    等于权限调整要等对方重新登录才生效——那是个真实的越权窗口。
    """
    row = query("SELECT role, dept_id FROM users WHERE user_id=%s",
                (session.get("user_id"),), one=True)
    if not row or row["role"] != "head" or not row["dept_id"]:
        abort(403, description="当前账号未绑定部门")
    return row["dept_id"]


@app.route("/head")
@login_required("head")
def head_home():
    """负责人工作台：本部门各计划及各状态申请数量。"""
    dept_id = get_head_dept()
    plans = query(
        "SELECT p.*, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id) AS total, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id AND a.status=0) AS pending, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id AND a.status=1) AS passed, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id AND a.status=3) AS interview_wait, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id AND a.status=4) AS interviewed, "
        "  (SELECT COUNT(*) FROM applications a JOIN results r ON r.app_id=a.app_id "
        "     WHERE a.plan_id=p.plan_id AND r.conclusion='拟录用') AS admitted "
        "FROM plans p WHERE p.dept_id=%s ORDER BY p.plan_id DESC", (dept_id,))
    dept = query("SELECT * FROM departments WHERE dept_id=%s", (dept_id,), one=True)
    return render_template("head/home.html", plans=plans, dept=dept)


@app.route("/head/plans", methods=["GET", "POST"])
@login_required("head")
def head_plans():
    """招新计划管理（FR-03）：发布/修改本部门计划。"""
    dept_id = get_head_dept()
    if request.method == "POST":
        start = request.form.get("start_time", "").replace("T", " ")
        end = request.form.get("end_time", "").replace("T", " ")
        try:
            quota = int(request.form.get("quota", ""))
        except ValueError:
            quota = 0
        if not (start and end and 1 <= quota <= 50):
            flash("请完整填写时间窗口，计划人数须为 1~50", "error")
        elif end <= start:
            flash("报名截止时间必须晚于开始时间", "error")  # 用户定义完整性
        else:
            batch = query("SELECT batch_id FROM batches WHERE status='开启' "
                          "ORDER BY batch_id DESC LIMIT 1", one=True)
            if not batch:
                flash("当前没有开启的招新批次，请联系管理员", "error")
            else:
                execute(
                    "INSERT INTO plans (dept_id, batch_id, start_time, end_time, quota, status, created_by) "
                    "VALUES (%s,%s,%s,%s,%s,'已发布',%s)",
                    (dept_id, batch["batch_id"], start + ":00", end + ":00", quota,
                     session["user_id"]))
                flash("招新计划已发布", "success")
        return redirect(url_for("head_plans"))
    plans = query(
        "SELECT p.*, b.batch_name, "
        "  (SELECT COUNT(*) FROM applications a WHERE a.plan_id=p.plan_id) AS applied "
        "FROM plans p JOIN batches b ON p.batch_id=b.batch_id "
        "WHERE p.dept_id=%s ORDER BY p.plan_id DESC", (dept_id,))
    return render_template("head/plans.html", plans=plans)


@app.route("/head/plans/<int:plan_id>/status", methods=["POST"])
@login_required("head")
def head_plan_status(plan_id):
    """切换计划状态：已发布 ↔ 已停止（发布后停止报名入口展示）。"""
    dept_id = get_head_dept()
    plan = query("SELECT * FROM plans WHERE plan_id=%s AND dept_id=%s",
                 (plan_id, dept_id), one=True)
    if not plan:
        abort(404)
    new = "已停止" if plan["status"] == "已发布" else "已发布"
    execute("UPDATE plans SET status=%s WHERE plan_id=%s", (new, plan_id))
    flash(f"计划已{new}", "success")
    return redirect(url_for("head_plans"))


@app.route("/head/review/<int:plan_id>")
@login_required("head")
def head_review(plan_id):
    """报名审核页面（FR-06）：本部门该计划的申请列表。"""
    dept_id = get_head_dept()
    plan = query(
        "SELECT p.*, d.dept_name FROM plans p JOIN departments d ON d.dept_id=p.dept_id "
        "WHERE p.plan_id=%s AND p.dept_id=%s", (plan_id, dept_id), one=True)
    if not plan:
        abort(404)  # 不是本部门的计划，直接拒绝（数据归属校验）
    apps = query(
        "SELECT a.*, st.name, st.gender, st.class_name, st.phone, st.qq, st.photo, st.ethnicity "
        "FROM applications a JOIN students st ON st.sno=a.sno "
        "WHERE a.plan_id=%s ORDER BY a.preference, a.submit_time", (plan_id,))
    return render_template("head/review.html", plan=plan, apps=apps)


@app.route("/head/review", methods=["POST"])
@login_required("head")
def head_review_do():
    """执行审核（加工3处理逻辑）：通过/不通过，记录审核人与时间，已审核不可再改。"""
    dept_id = get_head_dept()
    app_id = request.form.get("app_id", "")
    action = request.form.get("action", "")
    reason = request.form.get("reason", "").strip()
    row = query(
        "SELECT a.*, p.dept_id FROM applications a JOIN plans p ON p.plan_id=a.plan_id "
        "WHERE a.app_id=%s", (app_id,), one=True)
    if not row or row["dept_id"] != dept_id:
        abort(404)
    if action not in ("1", "2"):
        flash("无效的审核操作", "error")
    elif row["status"] != 0:
        flash("该申请已审核，不允许再次修改审核结论", "error")  # 加工3逻辑④
    elif action == "2" and not reason:
        flash("不通过必须填写原因", "error")
    else:
        new_status = int(action)
        assert new_status in ALLOWED_TRANSITIONS[row["status"]]  # 状态流转白名单
        execute(
            "UPDATE applications SET status=%s, review_by=%s, review_time=%s, review_reason=%s "
            "WHERE app_id=%s",
            (new_status, session["user_id"], now_str(), reason if new_status == 2 else None, app_id))
        stu = query("SELECT user_id FROM students WHERE sno=%s", (row["sno"],), one=True)
        conn = get_conn()
        try:
            notify(conn, stu["user_id"], "审核结果通知",
                   ("恭喜，你的报名申请已通过审核，请关注面试安排。"
                    if new_status == 1 else
                    f"很遗憾，你的报名申请未通过审核：{reason}") + f"（申请编号 {app_id}）")
            conn.commit()
        finally:
            conn.close()
        flash("审核完成", "success")
    return redirect(url_for("head_review", plan_id=row["plan_id"]))


@app.route("/head/interview")
@login_required("head")
def head_interview():
    """面试组织（FR-07/FR-08）：安排面试 + 评分录入。"""
    dept_id = get_head_dept()
    # 审核通过待安排（含已面试可再安排下一轮的）
    to_schedule = query(
        "SELECT a.app_id, a.status, a.preference, a.reason, a.intro, "
        "  st.sno, st.name, st.gender, st.class_name, st.phone, st.qq, st.ethnicity, st.photo, "
        "  d.dept_name, "
        "  (SELECT MAX(i.round_no) FROM interviews i WHERE i.app_id=a.app_id) AS max_round "
        "FROM applications a "
        "JOIN plans p ON p.plan_id=a.plan_id JOIN departments d ON d.dept_id=p.dept_id "
        "JOIN students st ON st.sno=a.sno "
        "WHERE p.dept_id=%s AND a.status IN (1,4) ORDER BY d.dept_id, a.app_id", (dept_id,))
    # 已安排待评分（3）
    waiting_score = query(
        "SELECT i.*, a.sno, a.status, a.reason, a.intro, "
        "  st.name, st.gender, st.class_name, st.phone, st.qq, st.ethnicity, st.photo, "
        "  d.dept_name, u.real_name AS interviewer_name, "
        "  (SELECT COUNT(*) FROM scores s WHERE s.app_id=i.app_id AND s.round_no=i.round_no) AS scored "
        "FROM interviews i "
        "JOIN applications a ON a.app_id=i.app_id "
        "JOIN plans p ON p.plan_id=a.plan_id JOIN departments d ON d.dept_id=p.dept_id "
        "JOIN students st ON st.sno=a.sno "
        "JOIN users u ON u.user_id=i.interviewer "
        "WHERE p.dept_id=%s AND a.status=3 ORDER BY i.interview_time", (dept_id,))
    interviewers = query(
        "SELECT user_id, real_name FROM users "
        "WHERE role='head' AND dept_id=%s OR role='admin' ORDER BY role, real_name", (dept_id,))
    return render_template("head/interview.html", to_schedule=to_schedule,
                           waiting_score=waiting_score, interviewers=interviewers)


@app.route("/head/interview/schedule", methods=["POST"])
@login_required("head")
def head_interview_schedule():
    """安排面试（加工4逻辑①②）：状态 1→3（首轮）或 4→3（下一轮），轮次递增。"""
    dept_id = get_head_dept()
    app_id = request.form.get("app_id", "")
    iv_time = request.form.get("interview_time", "").replace("T", " ")
    location = request.form.get("location", "").strip()
    interviewer = request.form.get("interviewer", "")
    row = query(
        "SELECT a.*, p.dept_id FROM applications a JOIN plans p ON p.plan_id=a.plan_id "
        "WHERE a.app_id=%s", (app_id,), one=True)
    if not row or row["dept_id"] != dept_id:
        abort(404)
    if not (iv_time and location and interviewer):
        flash("请完整填写面试时间、地点与面试官", "error")
    elif row["status"] not in (1, 4):
        flash("只有『审核通过』或『已面试』的申请才能安排面试", "error")
    else:
        maxr = query("SELECT COALESCE(MAX(round_no),0) AS m FROM interviews WHERE app_id=%s",
                     (app_id,), one=True)["m"]
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO interviews (app_id, round_no, interview_time, location, interviewer, created_by) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (app_id, maxr + 1, iv_time + ":00", location, int(interviewer),
                     session["user_id"]))
                cur.execute("UPDATE applications SET status=3 WHERE app_id=%s", (app_id,))
            stu = query("SELECT user_id FROM students WHERE sno=%s", (row["sno"],), one=True)
            notify(conn, stu["user_id"], "面试安排通知",
                   f"你的第 {maxr + 1} 轮面试已安排：{iv_time}，地点 {location}。"
                   f"（申请编号 {app_id}）")
            conn.commit()
            flash("面试安排已生成并通知学生", "success")
        except Exception:
            conn.rollback()
            flash("安排失败，请重试", "error")
        finally:
            conn.close()
    return redirect(url_for("head_interview"))


@app.route("/head/interview/score", methods=["POST"])
@login_required("head")
def head_interview_score():
    """评分录入（FR-08 / 加工4逻辑③④）：0-100 分，同一面试官不可重复提交。"""
    dept_id = get_head_dept()
    app_id = request.form.get("app_id", "")
    round_no = request.form.get("round_no", "")
    try:
        score = int(request.form.get("score", ""))
    except ValueError:
        score = -1
    comment = request.form.get("comment", "").strip()
    row = query(
        "SELECT a.*, p.dept_id FROM applications a JOIN plans p ON p.plan_id=a.plan_id "
        "WHERE a.app_id=%s", (app_id,), one=True)
    iv = query("SELECT * FROM interviews WHERE app_id=%s AND round_no=%s",
               (app_id, round_no), one=True) if round_no.isdigit() else None
    if not row or row["dept_id"] != dept_id or not iv:
        abort(404)
    already = query("SELECT 1 FROM scores WHERE app_id=%s AND round_no=%s AND interviewer=%s",
                    (app_id, round_no, iv["interviewer"]), one=True)
    if not (0 <= score <= 100):
        flash("评分取值须为 0~100", "error")            # 用户定义完整性
    elif row["status"] != 3:
        flash("该申请当前状态不可评分", "error")
    elif already:
        flash("该轮评分已提交，不可重复提交覆盖", "error")  # 加工4逻辑④
    else:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO scores (app_id, round_no, interviewer, score, comment, score_time) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (app_id, round_no, iv["interviewer"], score, comment, now_str()))
                cur.execute("UPDATE applications SET status=4 WHERE app_id=%s", (app_id,))
            stu = query("SELECT user_id FROM students WHERE sno=%s", (row["sno"],), one=True)
            notify(conn, stu["user_id"], "面试评分已录入",
                   f"你的第 {round_no} 轮面试已结束，评分 {score} 分。请等待录用结果公示。")
            conn.commit()
            flash("评分已录入", "success")
        except Exception:
            conn.rollback()
            flash("评分失败，请重试", "error")
        finally:
            conn.close()
    return redirect(url_for("head_interview"))


@app.route("/head/recruit/<int:plan_id>")
@login_required("head")
def head_recruit(plan_id):
    """录用决策（FR-09 / 加工5）：按各轮平均分降序 + 名额匹配，预览拟录用名单。"""
    dept_id = get_head_dept()
    plan = query(
        "SELECT p.*, d.dept_name FROM plans p JOIN departments d ON d.dept_id=p.dept_id "
        "WHERE p.plan_id=%s AND p.dept_id=%s", (plan_id, dept_id), one=True)
    if not plan:
        abort(404)
    ranked = query(
        "SELECT a.app_id, a.sno, a.status, st.name, st.class_name, "
        "  ROUND(AVG(s.score),1) AS avg_score, COUNT(s.score_id) AS rounds "
        "FROM applications a "
        "JOIN students st ON st.sno=a.sno "
        "JOIN scores s ON s.app_id=a.app_id "
        "WHERE a.plan_id=%s AND a.status IN (4,5) "
        "GROUP BY a.app_id, a.sno, a.status, st.name, st.class_name "
        "ORDER BY avg_score DESC", (plan_id,))
    published = query(
        "SELECT COUNT(*) AS n FROM results r JOIN applications a ON a.app_id=r.app_id "
        "WHERE a.plan_id=%s", (plan_id,), one=True)["n"]
    admitted = query(
        "SELECT r.*, st.name, st.class_name FROM results r "
        "JOIN applications a ON a.app_id=r.app_id JOIN students st ON st.sno=a.sno "
        "WHERE a.plan_id=%s ORDER BY r.conclusion, r.result_id", (plan_id,))
    for i, r in enumerate(ranked):
        r["will_admit"] = (i < plan["quota"])   # 自高分向低分匹配名额
    return render_template("head/recruit.html", plan=plan, ranked=ranked,
                           published=bool(published), admitted=admitted)


@app.route("/head/recruit/<int:plan_id>/publish", methods=["POST"])
@login_required("head")
def head_recruit_publish(plan_id):
    """确认发布录用结果（加工5逻辑③④）：写入 D7、状态→5、发送录用通知。"""
    dept_id = get_head_dept()
    plan = query("SELECT * FROM plans WHERE plan_id=%s AND dept_id=%s",
                 (plan_id, dept_id), one=True)
    if not plan:
        abort(404)
    already = query(
        "SELECT COUNT(*) AS n FROM results r JOIN applications a ON a.app_id=r.app_id "
        "WHERE a.plan_id=%s", (plan_id,), one=True)["n"]
    if already:
        flash("该计划已发布过录用结果，不可重复发布", "error")
        return redirect(url_for("head_recruit", plan_id=plan_id))
    ranked = query(
        "SELECT a.app_id, a.sno, a.status, ROUND(AVG(s.score),1) AS avg_score "
        "FROM applications a JOIN scores s ON s.app_id=a.app_id "
        "WHERE a.plan_id=%s AND a.status=4 "
        "GROUP BY a.app_id, a.sno, a.status ORDER BY avg_score DESC", (plan_id,))
    if not ranked:
        flash("暂无已完成面试的申请，无法发布录用结果", "error")
        return redirect(url_for("head_recruit", plan_id=plan_id))
    conn = get_conn()
    try:
        n_admit = 0
        for i, r in enumerate(ranked):
            admit = i < plan["quota"]  # 名额约束：录用人数不得超过计划人数
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO results (app_id, conclusion, published_time, confirmed_by) "
                    "VALUES (%s,%s,%s,%s)",
                    (r["app_id"], "拟录用" if admit else "未录用", now_str(),
                     session["user_id"]))
                cur.execute("UPDATE applications SET status=5 WHERE app_id=%s",
                            (r["app_id"],))
            stu = query("SELECT user_id FROM students WHERE sno=%s", (r["sno"],), one=True)
            notify(conn, stu["user_id"], "录用结果通知",
                   (f"恭喜！你已被拟录用，综合评分 {r['avg_score']}。"
                    f"（申请编号 {r['app_id']}）"
                    if admit else
                    f"很遗憾，本次未录用。你的综合评分 {r['avg_score']}，感谢参与，欢迎明年再来。"))
            n_admit += admit
        conn.commit()
        assert n_admit <= plan["quota"]  # 一致性：不得超录
        flash(f"录用结果已公示：拟录用 {n_admit} 人，未录用 {len(ranked) - n_admit} 人",
              "success")
    except Exception:
        conn.rollback()
        flash("发布失败，请重试", "error")
    finally:
        conn.close()
    return redirect(url_for("head_recruit", plan_id=plan_id))


# ============================================================
# 管理员端
# ============================================================
@app.route("/admin")
@login_required("admin")
def admin_home():
    """统计报表（FR-11）：按部门统计报名、审核通过率、面试、录用。"""
    rows = query(
        "SELECT d.dept_id, d.dept_name, d.dept_type, "
        "  COUNT(a.app_id) AS applied, "
        "  SUM(a.status >= 1 AND a.status != 2) AS passed, "
        "  SUM(a.status >= 3) AS interviewed_n, "
        "  SUM(r.conclusion='拟录用') AS admitted "
        "FROM departments d "
        "LEFT JOIN plans p ON p.dept_id=d.dept_id "
        "LEFT JOIN applications a ON a.plan_id=p.plan_id "
        "LEFT JOIN results r ON r.app_id=a.app_id "
        "GROUP BY d.dept_id, d.dept_name, d.dept_type ORDER BY d.dept_id")
    for r in rows:
        r["pass_rate"] = (round(r["passed"] / r["applied"] * 100) if r["applied"] else 0)
    totals = query(
        "SELECT (SELECT COUNT(*) FROM students) AS students, "
        "  (SELECT COUNT(*) FROM applications) AS apps, "
        "  (SELECT COUNT(*) FROM results WHERE conclusion='拟录用') AS admitted, "
        "  (SELECT COUNT(*) FROM users WHERE role='head') AS heads", one=True)
    batch = query("SELECT * FROM batches ORDER BY batch_id DESC LIMIT 1", one=True)
    return render_template("admin/home.html", rows=rows, totals=totals, batch=batch)


@app.route("/admin/departments", methods=["GET", "POST"])
@login_required("admin")
def admin_departments():
    """部门信息维护（FR-02）。"""
    if request.method == "POST":
        dept_id = request.form.get("dept_id", "").strip().upper()
        dept_name = request.form.get("dept_name", "").strip()
        edit_id = request.form.get("edit_id", "").strip()
        if edit_id:  # 修改
            old = query("SELECT * FROM departments WHERE dept_id=%s", (edit_id,), one=True)
            dup = query("SELECT 1 FROM departments WHERE dept_name=%s AND dept_id<>%s",
                        (dept_name, edit_id), one=True) if dept_name else None
            if not old:
                flash("部门不存在", "error")
            elif not dept_name:
                flash("部门名称不能为空", "error")
            elif dup:
                flash(f"部门名称「{dept_name}」已被其他部门占用", "error")
            else:
                # 局部更新：只写"表单里真正提交了"的字段。
                # 早先这里写死 UPDATE ... intro=%s，参数取一个表单中并不存在的 intro，
                # 于是 get() 返回 None —— 管理员一改名字，简介就被刷成 NULL。
                values = {
                    "dept_name": dept_name,
                    "dept_type": request.form.get("dept_type"),
                    "intro": request.form.get("intro"),
                    "head_user_id": (int(request.form["head_user_id"])
                                     if request.form.get("head_user_id") else None),
                }
                sets = [f"{col}=%s" for col in values if col in request.form]
                params = [values[col] for col in values if col in request.form]
                if sets:  # 列名来自上面硬编码的白名单，非用户输入，不存在注入
                    execute(f"UPDATE departments SET {', '.join(sets)} WHERE dept_id=%s",
                            tuple(params + [edit_id]))
                    flash("部门信息已更新", "success")
        else:        # 新增
            if not (dept_id.startswith("D") and dept_id[1:].isdigit() and 1 <= int(dept_id[1:]) <= 999):
                flash("部门编号须为 D001~D999", "error")
            elif not dept_name:
                flash("请填写部门名称", "error")
            elif query("SELECT 1 FROM departments WHERE dept_id=%s", (dept_id,), one=True):
                flash("部门编号已存在", "error")
            else:
                execute(
                    "INSERT INTO departments (dept_id, dept_name, dept_type, intro, head_user_id) "
                    "VALUES (%s,%s,%s,%s,%s)",
                    (dept_id, dept_name, request.form.get("dept_type"),
                     request.form.get("intro"),
                     int(request.form["head_user_id"]) if request.form.get("head_user_id") else None))
                flash("部门已创建", "success")
        return redirect(url_for("admin_departments"))
    rows = query(
        "SELECT d.*, u.real_name AS head_name, "
        "  (SELECT COUNT(*) FROM plans p WHERE p.dept_id=d.dept_id) AS plan_n "
        "FROM departments d LEFT JOIN users u ON u.user_id=d.head_user_id "
        "ORDER BY d.dept_id")
    heads = query("SELECT user_id, real_name, dept_id FROM users WHERE role='head' "
                  "ORDER BY real_name")
    return render_template("admin/departments.html", rows=rows, heads=heads)


@app.route("/admin/users", methods=["GET", "POST"])
@login_required("admin")
def admin_users():
    """账号与权限管理（FR-12）。

    权限模型：部门负责人 = 学生 + 本部门管理权限。负责人必须有学籍档案，
    因为他们本身就是学生（用学号登录、能报名、能看公示）。因此这里不提供
    "凭空新建负责人账号"，只能从已有学生中任命；撤销时降回 student，
    不会出现"既不是学生也不是负责人"的中间状态。
    """
    if request.method == "POST":
        op = request.form.get("op", "")
        if op == "reset_pwd":
            # 管理员只有"重置"权限，没有"设置"权限：重置统一恢复为固定初始密码
            # jxufe（不取管理员提交的任何密码值）。与"设置任意密码"的区别在于
            # 初始密码是公开、可预期的，管理员没法借此留一个只有自己知道的暗门；
            # 本人登录后应立即在"修改密码"里换成自己的密码。
            sno = request.form.get("sno", "").strip()
            if sno:
                srow = query(
                    "SELECT u.user_id FROM students s "
                    "JOIN users u ON u.user_id=s.user_id WHERE s.sno=%s", (sno,), one=True)
                if not srow:
                    flash(f"学号 {sno} 不存在，请检查后重试", "error")
                    return redirect(url_for("admin_users"))
                uid = srow["user_id"]
            else:
                uid = int(request.form.get("user_id", "0"))
            u = query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True)
            if not u:
                flash("账号不存在", "error")
            else:
                h, s = hash_password(INITIAL_PASSWORD)
                execute("UPDATE users SET pwd_hash=%s, salt=%s WHERE user_id=%s",
                        (h, s, uid))
                who = f"{u['real_name']}（{sno}）" if sno else u["real_name"]
                flash(f"{who} 的密码已重置为初始密码 {INITIAL_PASSWORD}，"
                      f"请转告本人登录后在「修改密码」中尽快更换", "success")
        elif op == "set_head":
            # 任命某部门的负责人。一个人只能负责一个部门，一个部门也只能有一个
            # 负责人，所以 users.role/dept_id 与 departments.head_user_id 要一起改。
            # 支持两种定位方式：按学号检索（任命表单）或按 user_id（列表行内按钮）。
            sno = request.form.get("sno", "").strip()
            if sno:
                srow = query(
                    "SELECT s.user_id, s.sno, s.name FROM students s "
                    "JOIN users u ON u.user_id=s.user_id WHERE s.sno=%s", (sno,), one=True)
                if not srow:
                    flash(f"学号 {sno} 不存在，请检查后重试", "error")
                    return redirect(url_for("admin_users"))
                uid = srow["user_id"]
            else:
                uid = int(request.form.get("user_id", "0"))
            dept_id = request.form.get("dept_id", "").strip()
            u = query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True)
            dept = (query("SELECT * FROM departments WHERE dept_id=%s", (dept_id,), one=True)
                    if dept_id else None)
            stu = query("SELECT sno FROM students WHERE user_id=%s", (uid,), one=True)
            if not u:
                flash("账号不存在", "error")
            elif u["role"] == "admin":
                flash("管理员账号不能设为部门负责人", "error")
            elif not stu:
                # 关键校验：没有学籍就不能当负责人，否则他登录后进不了学生端，
                # 报名、公示、个人申请这些"学生基础功能"全都用不了。
                flash("该账号没有学籍档案，无法设为负责人——负责人须是已注册的学生", "error")
            elif not dept:
                flash("请选择要负责的部门", "error")
            else:
                prev = query(
                    "SELECT d.head_user_id, u.real_name FROM departments d "
                    "LEFT JOIN users u ON u.user_id=d.head_user_id WHERE d.dept_id=%s",
                    (dept_id,), one=True)
                prev_uid = prev["head_user_id"] if prev else None
                conn = get_conn()
                try:
                    # 1) 此人若原本负责别的部门，先解绑——不允许一人挂两个部门
                    execute("UPDATE departments SET head_user_id=NULL "
                            "WHERE head_user_id=%s AND dept_id<>%s", (uid, dept_id), conn=conn)
                    # 2) 原负责人降回普通学生：他本来就有学籍，撤销管理权限后
                    #    仍能正常报名、查申请、看公示，不存在"两头都用不了"
                    if prev_uid and prev_uid != uid:
                        execute("UPDATE users SET role='student', dept_id=NULL "
                                "WHERE user_id=%s", (prev_uid,), conn=conn)
                    # 3) 绑定新负责人
                    execute("UPDATE departments SET head_user_id=%s WHERE dept_id=%s",
                            (uid, dept_id), conn=conn)
                    execute("UPDATE users SET role='head', dept_id=%s WHERE user_id=%s",
                            (dept_id, uid), conn=conn)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
                msg = f"{u['real_name']}（{stu['sno']}）已设为「{dept['dept_name']}」负责人"
                if prev_uid and prev_uid != uid:
                    msg += f"；原负责人 {prev['real_name']} 已恢复为普通学生"
                flash(msg, "success")
        elif op == "demote":
            # 撤销负责人权限 → 恢复为学生。因为负责人本身是学生，这个方向永远安全。
            uid = int(request.form.get("user_id", "0"))
            u = query("SELECT * FROM users WHERE user_id=%s", (uid,), one=True)
            if not u or u["role"] != "head":
                flash("该账号当前不是部门负责人", "error")
            else:
                conn = get_conn()
                try:
                    execute("UPDATE departments SET head_user_id=NULL WHERE head_user_id=%s",
                            (uid,), conn=conn)
                    execute("UPDATE users SET role='student', dept_id=NULL WHERE user_id=%s",
                            (uid,), conn=conn)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
                flash(f"{u['real_name']} 的负责人权限已撤销，恢复为普通学生", "success")
        elif op == "import_students":
            # 学校统一发放账号：管理员粘贴名单批量导入，每行"学号 姓名 性别 班级(可选)"。
            # 学号编码规则：2202 + 年级末位(3~6，对应在校的23/24/25/26级) + 0 + 序号(4~5位)，
            # 如 2202504194。四届各 1 万~10 万序号，全系统容量远超 4 万。
            sno_re = re.compile(r"^2202[3-6]0\d{4,5}$")
            lines = [l.strip() for l in request.form.get("students", "").splitlines()
                     if l.strip()]
            if not lines:
                flash("请粘贴要导入的学生名单", "error")
                return redirect(url_for("admin_users"))
            seen, valid, bad = set(), [], []
            for i, ln in enumerate(lines, 1):
                parts = re.split(r"[,，;；\s]+", ln)
                sno = parts[0].strip() if parts else ""
                name = parts[1].strip() if len(parts) > 1 else ""
                gender = parts[2].strip() if len(parts) > 2 else ""
                cls = parts[3].strip() if len(parts) > 3 else None
                if not sno_re.match(sno):
                    bad.append(f"第{i}行 {sno or '(空)'}：学号格式")
                elif not name:
                    bad.append(f"第{i}行 {sno}：缺姓名")
                elif gender not in ("男", "女"):
                    bad.append(f"第{i}行 {sno}：性别须为男/女")
                elif sno in seen:
                    bad.append(f"第{i}行 {sno}：名单内重复")
                else:
                    seen.add(sno)
                    valid.append((sno, name, gender, cls))
            inserted, existed = 0, 0
            if valid:
                # 库里已有的学号跳过（重复导入是常态，不能报错中断）
                existing = set()
                for j in range(0, len(valid), 1000):
                    chunk = [r[0] for r in valid[j:j + 1000]]
                    fmt = ",".join(["%s"] * len(chunk))
                    existing |= {r["username"] for r in query(
                        f"SELECT username FROM users WHERE username IN ({fmt})", chunk)}
                todo = [r for r in valid if r[0] not in existing]
                existed = len(valid) - len(todo)
                if todo:
                    conn = get_conn()
                    try:
                        with conn.cursor() as cur:
                            cur.executemany(
                                "INSERT INTO users (username, pwd_hash, salt, role, real_name) "
                                "VALUES (%s,%s,%s,'student',%s)",
                                [(sno, *hash_password(INITIAL_PASSWORD), name)
                                 for sno, name, _, _ in todo])
                            # 取回 user_id 必须用同一连接：本事务未提交的行，
                            # 其它连接（db.query）是看不到的——回显隔离级别的基本功
                            ids = {}
                            for j in range(0, len(todo), 1000):
                                chunk = [r[0] for r in todo[j:j + 1000]]
                                fmt = ",".join(["%s"] * len(chunk))
                                cur.execute(
                                    "SELECT user_id, username FROM users "
                                    f"WHERE username IN ({fmt})", chunk)
                                ids.update({r["username"]: r["user_id"] for r in cur.fetchall()})
                            cur.executemany(
                                "INSERT INTO students (sno, user_id, name, gender, class_name) "
                                "VALUES (%s,%s,%s,%s,%s)",
                                [(sno, ids[sno], name, gender, cls)
                                 for sno, name, gender, cls in todo])
                        conn.commit()
                        inserted = len(todo)
                    except Exception:
                        conn.rollback()
                        raise
                    finally:
                        conn.close()
            msg = f"导入完成：成功 {inserted}，库中已存在跳过 {existed}，格式错误跳过 {len(bad)}"
            if bad:
                msg += "。问题行：" + "；".join(bad[:5]) + ("…" if len(bad) > 5 else "")
            flash(msg, "success" if inserted and not bad else ("error" if not inserted else "success"))
        return redirect(url_for("admin_users"))
    # 列表页支持检索 + 分页：全量在校生可达 4 万，一次性渲染所有用户既慢又不可用
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    per_page = 50
    conds, params = [], []
    if q:
        conds.append("(u.username LIKE %s OR u.real_name LIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    if role in ("student", "head", "admin"):
        conds.append("u.role=%s")
        params.append(role)
    wsql = ("WHERE " + " AND ".join(conds)) if conds else ""
    total = query(f"SELECT COUNT(*) AS n FROM users u {wsql}",
                  tuple(params), one=True)["n"]
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, pages)
    rows = query(
        "SELECT u.*, d.dept_name, s.sno "
        "FROM users u LEFT JOIN departments d ON d.dept_id=u.dept_id "
        "LEFT JOIN students s ON s.user_id=u.user_id "
        f"{wsql} ORDER BY FIELD(u.role,'admin','head','student'), u.username "
        "LIMIT %s OFFSET %s",
        tuple(params + [per_page, (page - 1) * per_page]))
    depts = query("SELECT dept_id, dept_name FROM departments ORDER BY dept_id")
    # 任命检索的提示列表只放一小批（datalist 塞 4 万项会拖垮页面）；
    # 输入完整学号时即使不在提示列表里，后端也会按学号精确查找
    candidates = query(
        "SELECT u.username AS sno, u.real_name, u.role, d.dept_name "
        "FROM users u JOIN students s ON s.user_id=u.user_id "
        "LEFT JOIN departments d ON d.dept_id=u.dept_id "
        "WHERE u.role<>'admin' ORDER BY u.username LIMIT 300")
    return render_template("admin/users.html", rows=rows, depts=depts,
                           candidates=candidates, total=total, page=page,
                           pages=pages, q=q, role_sel=role, per_page=per_page)


@app.route("/admin/batch", methods=["GET", "POST"])
@login_required("admin")
def admin_batch():
    """批次控制（FR-03）：开启/关闭招新批次。"""
    if request.method == "POST":
        op = request.form.get("op", "")
        if op == "create":
            name = request.form.get("batch_name", "").strip()
            if name:
                execute("INSERT INTO batches (batch_name, status) VALUES (%s,'开启')", (name,))
                # 同一时间只保持一个批次开启
                bid = query("SELECT batch_id FROM batches ORDER BY batch_id DESC LIMIT 1",
                            one=True)["batch_id"]
                execute("UPDATE batches SET status='关闭' WHERE batch_id<>%s", (bid,))
                flash("批次已创建并开启，其余批次自动关闭", "success")
            else:
                flash("请填写批次名称", "error")
        elif op == "toggle":
            bid = int(request.form.get("batch_id", "0"))
            b = query("SELECT * FROM batches WHERE batch_id=%s", (bid,), one=True)
            if b:
                new = "关闭" if b["status"] == "开启" else "开启"
                if new == "开启":
                    # 业务规则：同一时间只允许一个批次开启（旧代码漏了这一步）
                    execute("UPDATE batches SET status='关闭' WHERE batch_id<>%s", (bid,))
                execute("UPDATE batches SET status=%s WHERE batch_id=%s", (new, bid))
                flash(f"批次「{b['batch_name']}」已{new}", "success")
        elif op == "rename":
            bid = int(request.form.get("batch_id", "0"))
            name = request.form.get("batch_name", "").strip()
            if not query("SELECT 1 FROM batches WHERE batch_id=%s", (bid,), one=True):
                flash("批次不存在", "error")
            elif not name:
                flash("批次名称不能为空", "error")
            elif query("SELECT 1 FROM batches WHERE batch_name=%s AND batch_id<>%s",
                       (name, bid), one=True):
                flash(f"已有同名批次「{name}」", "error")
            else:
                execute("UPDATE batches SET batch_name=%s WHERE batch_id=%s", (name, bid))
                flash("批次名称已更新", "success")
        elif op == "delete":
            bid = int(request.form.get("batch_id", "0"))
            b = query("SELECT * FROM batches WHERE batch_id=%s", (bid,), one=True)
            if not b:
                flash("批次不存在", "error")
            else:
                n = query("SELECT COUNT(*) AS n FROM plans WHERE batch_id=%s",
                          (bid,), one=True)["n"]
                if n:
                    # 外键 RESTRICT 会拦住删除，但直接让它抛 1451 用户只会看到 500，
                    # 所以先给出人话提示：先删计划，再删批次。
                    flash(f"「{b['batch_name']}」下还有 {n} 个招新计划，"
                          f"请先删除这些计划再删除批次", "error")
                else:
                    try:
                        execute("DELETE FROM batches WHERE batch_id=%s", (bid,))
                        flash(f"批次「{b['batch_name']}」已删除", "success")
                    except pymysql.err.IntegrityError:
                        flash("该批次仍被其他数据引用，无法删除", "error")
        return redirect(url_for("admin_batch"))
    rows = query(
        "SELECT b.*, "
        "  (SELECT COUNT(*) FROM plans p WHERE p.batch_id=b.batch_id) AS plan_n "
        "FROM batches b ORDER BY b.batch_id DESC")
    return render_template("admin/batch.html", rows=rows)


# ============================================================
# 全局智能录用分配（FR-14 / 算法加分点）
# 说明：这是**可选模式**。原有 /head/recruit/<id>/publish 按部门各自发布录用
# 完全保留不动；本入口由管理员在统计页触发，一次性对所有"已面试且尚未被任何
# 部门录用"的申请做全局稳定匹配，避免一个学生被两个部门重复录用、名额浪费。
# ============================================================
def _collect_match_pool():
    """收集匹配池：已面试(status>=4)、未被发布过录用结果、且已有评分的申请。"""
    pool = query(
        "SELECT a.app_id, a.sno, a.plan_id, a.preference, "
        "  ROUND(AVG(s.score), 2) AS avg_score "
        "FROM applications a "
        "JOIN scores s ON s.app_id = a.app_id "
        "WHERE a.status >= 4 "
        "  AND NOT EXISTS (SELECT 1 FROM results r WHERE r.app_id = a.app_id) "
        "GROUP BY a.app_id, a.sno, a.plan_id, a.preference "
        "HAVING COUNT(s.score_id) > 0")
    quotas = {}
    dept_names = {}
    for row in query(
            "SELECT p.plan_id, p.quota, d.dept_name FROM plans p "
            "JOIN departments d ON d.dept_id = p.dept_id "
            "WHERE p.status IN ('已发布','已停止')"):
        quotas[row["plan_id"]] = row["quota"]
        dept_names[row["plan_id"]] = row["dept_name"]
    apps = [Application(a["app_id"], a["sno"], a["plan_id"],
                        a["preference"], float(a["avg_score"])) for a in pool]
    return apps, quotas, dept_names


@app.route("/admin/auto-match")
@login_required("admin")
def admin_auto_match():
    """全局智能分配预览（FR-14）：运行算法并展示拟录用名单、稳定性断言。"""
    apps, quotas, dept_names = _collect_match_pool()
    result = stable_match(apps, quotas)
    blocking = find_blocking_pairs(apps, quotas, result)
    over = quota_violations(result, quotas)
    # 组装展示数据：按部门列出拟录用申请
    app_by_id = {a.app_id: a for a in apps}
    plan_rows = []
    for pid in sorted(quotas):
        members = [app_by_id[aid] for aid in result.by_plan.get(pid, [])]
        members.sort(key=lambda a: a.rank_key())
        plan_rows.append({
            "plan_id": pid, "dept_name": dept_names.get(pid, pid),
            "quota": quotas[pid], "admitted": len(members),
            "members": members,
        })
    # 每人至多一部门（结果中 app_id 唯一即成立，这里再显式核对学号）
    snos = list(result.assignments.keys())
    unique_students = len(snos) == len(set(snos))
    return render_template(
        "admin/auto_match.html",
        plan_rows=plan_rows, total_apps=len(apps),
        assigned=len(result.assignments), rejected=len(result.rejected),
        rounds=result.rounds, stable=(len(blocking) == 0),
        blocking=blocking, over_quota=over, unique_students=unique_students)


@app.route("/admin/auto-match/publish", methods=["POST"])
@login_required("admin")
def admin_auto_match_publish():
    """确认发布全局分配结果：写 D7、状态→5、发通知（事务 + 幂等保护）。"""
    apps, quotas, dept_names = _collect_match_pool()
    result = stable_match(apps, quotas)
    if not apps:
        flash("匹配池为空：没有已面试且未录用的申请", "error")
        return redirect(url_for("admin_auto_match"))
    # 发布前重新校验三大性质，任一不满足即拒绝发布
    blocking = find_blocking_pairs(apps, quotas, result)
    if blocking or quota_violations(result, quotas):
        flash("算法自检未通过（存在阻塞对或名额超限），已阻止发布", "error")
        return redirect(url_for("admin_auto_match"))
    app_by_id = {a.app_id: a for a in apps}
    conn = get_conn()
    try:
        n_admit = 0
        for sno, app_id in result.assignments.items():
            a = app_by_id[app_id]
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO results (app_id, conclusion, published_time, confirmed_by) "
                    "VALUES (%s,%s,%s,%s)",
                    (app_id, "拟录用", now_str(), session["user_id"]))
                cur.execute("UPDATE applications SET status=5 WHERE app_id=%s", (app_id,))
            stu = query("SELECT user_id FROM students WHERE sno=%s", (sno,), one=True)
            if stu:
                notify(conn, stu["user_id"], "录用结果通知（全局智能分配）",
                       f"你已被「{dept_names.get(a.plan_id, a.plan_id)}」拟录用，"
                       f"综合评分 {a.score}（第 {a.preference} 志愿，申请 {app_id}）。")
            n_admit += 1
        # 落选申请也写入"未录用"并置终态，保证每条申请都有明确结论
        for app_id in result.rejected:
            a = app_by_id[app_id]
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO results (app_id, conclusion, published_time, confirmed_by) "
                    "VALUES (%s,%s,%s,%s)",
                    (app_id, "未录用", now_str(), session["user_id"]))
                cur.execute("UPDATE applications SET status=5 WHERE app_id=%s", (app_id,))
            stu = query("SELECT user_id FROM students WHERE sno=%s", (a.sno,), one=True)
            if stu:
                notify(conn, stu["user_id"], "录用结果通知（全局智能分配）",
                       f"本次未被录用。你的综合评分 {a.score}，感谢参与，欢迎明年再来。")
        conn.commit()
        flash(f"全局智能分配完成：拟录用 {n_admit} 人、未录用 {len(result.rejected)} 人，"
              f"阻塞对 0，名额无超限", "success")
    except Exception:
        conn.rollback()
        flash("发布失败，已回滚，请重试", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_auto_match"))


if __name__ == "__main__":
    # 仅供本机调试。正式使用请运行 start.py（waitress 多线程）——
    # Flask 内置服务器是单线程的，一个慢请求会阻塞后面所有人。
    app.run(debug=False, host="127.0.0.1", port=5000)
