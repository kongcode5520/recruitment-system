# -*- coding: utf-8 -*-
"""端到端冒烟测试：用真实 HTTP 请求走一遍三类角色的关键流程。

运行前先启动服务：python app.py
运行：python smoke_test.py
"""
import re
import sys
import urllib.parse
import urllib.request
import http.cookiejar

BASE = "http://127.0.0.1:5000"
ok_count = 0
fail_count = 0


class Client:
    """一个"标签页"：登录后自动把 _s 带到后续每个请求上。

    身份只认 URL 里的 _s（Cookie 不再参与判定），所以测试客户端必须像浏览器那样
    记住自己这一页的令牌——这正是真实用户点链接时发生的事。
    """

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        # 绕过系统代理：本机 127.0.0.1 不应走代理，否则会得到 502
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(self.jar))
        self.sid = None

    def _url(self, path):
        if self.sid and "_s=" not in path:
            return BASE + path + ("&" if "?" in path else "?") + "_s=" + self.sid
        return BASE + path

    def _remember(self, url):
        m = re.search(r"_s=([0-9a-f]{32})", url or "")
        if m:
            self.sid = m.group(1)

    def get(self, path):
        try:
            with self.opener.open(self._url(path)) as r:
                self._remember(r.geturl())
                return r.status, r.read().decode("utf-8", "replace"), r.geturl()
        except urllib.error.HTTPError as e:
            self._remember(e.geturl())
            # 403/404 也是"正常响应"，测试里要能拿到状态码
            return e.code, e.read().decode("utf-8", "replace"), e.geturl() or self._url(path)

    def post(self, path, data):
        body = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(self._url(path), data=body, method="POST")
        try:
            with self.opener.open(req) as r:
                self._remember(r.geturl())
                return r.status, r.read().decode("utf-8", "replace"), r.geturl()
        except urllib.error.HTTPError as e:
            self._remember(e.geturl())
            return e.code, e.read().decode("utf-8", "replace"), e.geturl() or self._url(path)


def check(name, cond, extra=""):
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [PASS] {name}")
    else:
        fail_count += 1
        print(f"  [FAIL] {name} {extra}")


def login(c, username, password):
    return c.post("/login", {"username": username, "password": password})


def main():
    print("1. 登录页与鉴权")
    c0 = Client()
    st, html, _ = c0.get("/login")
    check("登录页可访问", st == 200 and "校园部门招新管理系统" in html)
    st, html, url = c0.get("/student")
    check("未登录访问学生页被重定向到登录页", "/login" in url)

    print("2. 学生流程：登录 → 报名 → 查状态 → 通知")
    stu = Client()
    st, html, url = login(stu, "2202500005", "jxufe")
    check("学生登录成功进入学生首页", "/student" in url and "招新公告" in html)
    st, html, _ = stu.get("/student")
    check("公告页展示已发布计划", "宣传部" in html and "报名中" in html)
    # 取一个没报过的计划：D003 文艺部（学号 2202500005 只报了 D001）
    plan_ids = re.findall(r'<option value="(\d+)">([^（]+)（', html_page := stu.get("/student/apply")[1])
    d003_plan = None
    for pid, name in plan_ids:
        if "文艺部" in name:
            d003_plan = pid
    check("报名页可选计划", bool(d003_plan))
    st, html, url = stu.post("/student/apply", {
        "pref1": d003_plan, "reason1": "喜欢舞台与活动策划", "pref2": "",
        "intro": "性格开朗，有主持经验，希望能加入文艺部。"})
    check("报名提交成功并跳转我的申请", "我的申请" in url or "/student/my" in url, url)
    st, html, _ = stu.get("/student/my")
    check("我的申请显示受理回执编号", "申请编号（受理回执）" in html and "2026D003" in html)
    check("我的申请显示面试安排", "面试时间" in html or "第 1 轮" in html or "待审核" in html)
    st, html, _ = stu.get("/student/notices")
    check("通知页有报名回执消息", "报名受理回执" in html)
    # 重复报名校验
    st, html, _ = stu.post("/student/apply", {
        "pref1": d003_plan, "reason1": "再报一次", "pref2": "",
        "intro": "重复报名应被拒绝"})
    check("重复报名被拒绝并提示", "已报名该计划" in html)

    print("3. 负责人流程：工作台 → 审核 → 安排面试 → 评分")
    head = Client()
    st, html, url = login(head, "2202500001", "jxufe")
    check("负责人登录进入工作台", "/head" in url and "工作台" in html)
    st, html, _ = head.get("/head")
    check("工作台显示本部门计划统计", "宣传部" in html and "待审核" in html)
    # 找到 D001 的计划 id：从审核页链接里取
    pid = re.search(r'/head/review/(\d+)', html).group(1)
    st, html, _ = head.get(f"/head/review/{pid}")
    check("审核页展示申请列表", st == 200 and "选择该部门的原因" in html)
    app_id = re.search(r'name="app_id" value="(2026D001\d{6})"', html)
    check("审核页存在待审申请", bool(app_id))
    if app_id:
        st, html, _ = head.post("/head/review", {
            "app_id": app_id.group(1), "action": "1", "reason": ""})
        check("审核通过成功", "审核完成" in html)
        st, html, _ = head.post("/head/review", {
            "app_id": app_id.group(1), "action": "2", "reason": "改主意"})
        check("已审核不可再次修改结论", "不允许再次修改" in html)

    st, html, _ = head.get("/head/interview")
    check("面试页展示待安排列表", "待安排面试" in html)
    check("面试页提供查看简历入口", "查看简历" in html)
    check("面试页可见报名理由与简介",
          "报名理由" in html and "个人简介" in html
          and "我对D001的工作内容很感兴趣" in html)
    sched = re.search(r'name="app_id" value="(2026D001\d{6})"', html)
    if sched:
        st, html, _ = head.post("/head/interview/schedule", {
            "app_id": sched.group(1), "interview_time": "2026-11-08T14:00",
            "location": "大活301", "interviewer": "2"})
        check("面试安排生成成功", "已生成并通知学生" in html)
    st, html, _ = head.get("/head/interview")
    check("已安排面试仍可查看简历", "查看简历" in html)
    score_form = re.search(
        r'name="app_id" value="(2026D001\d{6})">\s*<input type="hidden" name="round_no" value="(\d+)"',
        html)
    check("出现评分录入表单", bool(score_form))
    if score_form:
        st, html, _ = head.post("/head/interview/score", {
            "app_id": score_form.group(1), "round_no": score_form.group(2),
            "score": "101", "comment": "越界测试"})
        check("评分越界被拒绝", "0~100" in html)
        st, html, _ = head.post("/head/interview/score", {
            "app_id": score_form.group(1), "round_no": score_form.group(2),
            "score": "85", "comment": "表达清晰"})
        check("评分录入成功", "评分已录入" in html)

    print("4. 负责人流程：录用决策 + 公示")
    st, html, _ = head.get(f"/head/recruit/{pid}")
    check("录用决策页显示排名", "拟录用名单预览" in html and "平均分" in html)
    st, html, _ = head.post(f"/head/recruit/{pid}/publish", {})
    check("录用结果发布成功", "录用结果已公示" in html)
    st, html, _ = head.post(f"/head/recruit/{pid}/publish", {})
    check("重复发布被拒绝", "不可重复发布" in html)

    print("5. 学生查看录用结果与公示")
    st, html, _ = stu.get("/student/my")
    check("学生申请状态变为已出结果", "已出结果" in html)
    st, html, _ = stu.get("/student/publicity")
    check("公示页出现拟录用名单", "拟录用" in html or "宣传部" in html)
    st, html, _ = stu.get("/student/notices")
    check("学生收到录用结果通知", "录用结果通知" in html)

    print("6. 管理员流程：报表 / 部门 / 账号 / 批次")
    adm = Client()
    st, html, url = login(adm, "admin", "jxufe")
    check("管理员登录进入报表页", "/admin" in url and "统计报表" in html)
    check("报表含通过率与拟录用列", "通过率" in html and "拟录用" in html)
    st, html, _ = adm.get("/admin/departments")
    check("部门管理页可访问", "部门档案" in html and "D001" in html)
    st, html, _ = adm.get("/admin/users")
    check("账号管理页列出用户", "用户列表" in html and "2202500001" in html)
    st, html, _ = adm.get("/admin/batch")
    check("批次管理页显示当前批次", "2026年秋季招新" in html)

    print("7. 角色越权校验")
    st, html, url = stu.get("/admin")
    check("学生访问管理员页被拒(403)", st == 403, f"HTTP {st} {url}")
    # 负责人本身就是学生，学生端对他不是"越权"，而是他本来就有的功能
    st, html, url = head.get("/student")
    check("负责人可正常访问学生端", st == 200 and "招新公告" in html, f"HTTP {st}")
    st, html, url = head.get("/admin")
    check("负责人访问管理员页被拒(403)", st == 403, f"HTTP {st} {url}")

    print("-" * 46)
    print(f"通过 {ok_count} 项，失败 {fail_count} 项")
    sys.exit(1 if fail_count else 0)


if __name__ == "__main__":
    main()
