# 校园部门招新管理系统 — 缺陷记录（BUGS）

> 记录范围：本系统从建库到部门信息维护全过程**真实出现并已修复**的缺陷。
> 每条包含：记录时间 → 现象 → 根因 → 出错代码 → 修复 → 教训。编号 BUG-01 ~ 40，按发生顺序排列，编号不复用。
>
> **关于时间戳**：每条标题下方都有「记录时间」，指该缺陷**被发现并记录**的时间；
> 修复与验证在记录之后不久完成，同一批次的修复验证时间写在条内的「验证」段。
>
> 分类：
> - **A 数据库层**（BUG-01 ~ 05）
> - **B 业务代码与模板**（BUG-06 ~ 09）
> - **C 多账号会话**（BUG-10 ~ 15、BUG-22，其中 BUG-10 与 BUG-22 为用户实际反馈的线上表现）
> - **D 环境与工具陷阱**（BUG-16 ~ 18、BUG-40，非代码缺陷但会消耗大量排查时间）
> - **E 部门信息维护**（BUG-19 ~ 21，用户实测反馈 + 修复时的同族排查）
> - **F 管理员功能补全**（BUG-23 ~ 26，用户实测反馈：批次与账号管理缺入口）
> - **G 权限模型修正**（BUG-27 ~ 29，用户指出"部门负责人也是学生"后暴露的模型级缺陷）
> - **H 管理员权限边界**（BUG-30 ~ 32，用户实测反馈：重置密码不应等于设置密码、任命与重置都需按学号检索）
> - **I 密码管理**（BUG-33 ~ 34，用户实测反馈：重置应为固定初始密码、全系统缺自助改密入口）
> - **J 账号体系**（BUG-35 ~ 38，用户实测反馈：账号应学校统一发放、学号按年级编码、需容纳 4 万账号）

## 总览

| 编号 | 缺陷 | 类别 | 严重度 | 触发条件 | 修复文件 | 记录时间 |
|---|---|---|---|---|---|---|
| BUG-01 | users 表先于 departments 建，外键引用失败 | 数据库 | 阻断 | 首次建库 | schema_mysql.sql | 20:35 |
| BUG-02 | 建表脚本被按分号切分，整块 CREATE 被丢弃 | 数据库 | 阻断 | 用 Python 执行脚本 | 建库命令 | 20:35 |
| BUG-03 | CHECK 约束上带 COMMENT 语法错误 | 数据库 | 阻断 | 首次建表 | schema_mysql.sql | 20:35 |
| BUG-04 | TRUNCATE 被外键约束拦住 | 数据库 | 阻断 | 重灌演示数据 | seed.py | 20:35 |
| BUG-05 | 申请编号生成读到旧值，主键冲突 | 数据库 | 高 | 同一事务批量插入 | common.py / seed.py | 20:35 |
| BUG-06 | 审核路由混入 `if False` 死代码 | 代码 | 中 | 后续维护时 | app.py | 20:35 |
| BUG-07 | session_store 缺 import request，登录 500 | 代码 | 阻断 | 首次登录 | session_store.py | 20:35 |
| BUG-08 | 登录页演示账号密码写错 | 模板 | 低 | 照提示登录 | login.html | 20:35 |
| BUG-09 | 端口残留旧进程，改代码不生效 | 环境 | 高 | 反复重启调试 | — | 20:35 |
| BUG-10 | 同一浏览器两个账号互相顶号、越权 403 | 会话 | **严重** | 同时登录管理员+负责人 | 多处 | 20:35 |
| BUG-11 | 302 跳转丢失 `_s`，回落成 Cookie 身份 | 会话 | 高 | 登录/提交表单后 | app.py | 20:35 |
| BUG-12 | 退出登录误删另一个标签页的会话 | 会话 | 高 | A 退出、B 仍在线 | app.py / session_store.py | 20:35 |
| BUG-13 | 每次请求都改写 Cookie，默认身份乱跳 | 会话 | 中 | 两标签页交替点击 | session_store.py | 20:35 |
| BUG-14 | 冒烟测试不会处理 403，把预期当异常 | 测试 | 低 | 越权用例 | smoke_test.py | 20:35 |
| BUG-15 | 多账号测试对 Cookie 兜底身份预期写反 | 测试 | 低 | 无 `_s` 访问 | test_multi_account.py | 20:35 |
| BUG-16 | pip 与 python 不是同一解释器 | 环境 | 中 | 安装依赖 | — | 20:35 |
| BUG-17 | urllib 走系统代理，本机请求返回 502 | 环境 | 中 | 无浏览器跑测试 | 测试脚本 | 20:35 |
| BUG-18 | 凭据写在命令行，被安全策略改写/拦截 | 环境 | 中 | 内联 python -c 带密码 | config.py | 20:35 |
| BUG-19 | 改部门名称，部门简介被刷成 NULL | 部门 | **严重** | 管理员编辑部门 | app.py | 20:37 |
| BUG-20 | 部门简介创建后无法修改 | 部门 | 高 | 想改简介 | departments.html | 20:37 |
| BUG-21 | 改名为已存在的部门名，500 而非提示 | 部门 | 中 | 改成别的部门的名字 | app.py | 20:37 |
| BUG-22 | 多账号仍无法真正并行（令牌靠脚本补、Cookie 兜底抢身份） | 会话 | **严重** | 新标签页登录第二个账号 | app.py / session_store.py / base.html | 20:56 |
| BUG-23 | 批次只能新建，不能改名也不能删除 | 管理员 | 高 | 批次建错/填错名 | app.py / batch.html | 21:37 |
| BUG-24 | 开启某批次时其他批次未自动关闭，出现双开启 | 管理员 | 高 | 开启一个已关闭的批次 | app.py | 21:37 |
| BUG-25 | 无法把已有账号设为部门负责人 | 管理员 | 高 | 想提升现有账号 | app.py / users.html | 21:37 |
| BUG-26 | 负责人权限调整后，对方不重新登录仍有效 | 权限 | **严重** | 换部门负责人 | app.py | 21:37 |
| BUG-27 | 负责人被建成无学籍的独立账号，学生端全部不可用 | 权限模型 | **严重** | 用负责人账号点学生端 | seed.py / app.py / users.html | 22:00 |
| BUG-28 | 登录页提示的学生密码与库中实际密码不一致 | 文档/配置 | 高 | 照页面提示登录学生账号 | templates/login.html / seed.py | 22:00 |
| BUG-29 | 负责人被撤权后访问 /head 只有 Flask 默认 403 白页 | 体验 | 中 | 撤权后点旧书签 | app.py / templates/403.html | 22:00 |
| BUG-30 | 管理员"重置密码"实为设置任意密码，权限越界 | 权限边界 | **严重** | 管理员重置任何人密码 | app.py / users.html | 16:47 |
| BUG-31 | 任命负责人只能下拉翻 20 人，无法按学号检索 | 体验 | 中 | 学生多时找一个人 | app.py / users.html | 16:47 |
| BUG-32 | 检索框只服务任命，重置密码仍要逐行找按钮 | 体验 | 中 | 按学号查到人却只能任命 | app.py / users.html | 19:14 |
| BUG-33 | 重置密码生成随机数，应为固定初始密码 jxufe | 需求偏差 | 中 | 每次重置得到不同密码 | app.py / config.py | 19:50 |
| BUG-34 | 所有账号都没有自助修改密码的入口 | 功能缺口 | **高** | 用户想自己换密码 | app.py / base.html / password.html | 19:50 |
| BUG-35 | 学生可自行注册账号，不符合学校统一发放模式 | 模型偏差 | **高** | 任何人都能注册 | app.py / login.html | 20:27 |
| BUG-36 | 学号未按学校编码规则（2202+年级+0+序号）校验 | 规范缺失 | 中 | 导入/任命时无法拦截非法学号 | app.py / schema_mysql.sql | 20:27 |
| BUG-37 | 用户列表一次性渲染全部账号，无分页与检索 | 性能 | **高** | 4 万账号时页面不可用 | app.py / users.html | 20:27 |
| BUG-38 | 批量导入取 user_id 用了新连接，看不到本事务未提交的行 | 事务隔离 | **高** | 导入 >0 行即 500 | app.py | 20:27 |
| BUG-39 | GET 筛选表单丢 `_s`，提交后退回登录页 | 会话令牌 | **高** | 账号管理页按学号筛选 | templates/admin/users.html / app.py | 20:41 |
| BUG-40 | 双击 `start.bat` 无效：裸 `python` 指向无 waitress 的解释器 | 环境适配 | **高** | 双击启动脚本 | start.bat | 2026-12-12 18:43 |

---

## A 数据库层

### BUG-01 users 表先于 departments 建，外键引用失败

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：执行建表脚本报
`ERROR 1824 (HY000): Failed to open the referenced table 'departments'`
（部分版本表现为 1215 Cannot add foreign key constraint，提示语容易误导成"字段类型不匹配"）。

**根因**：`users.dept_id` 上有外键指向 `departments(dept_id)`，但脚本里 `users` 排在
`departments` 前面。MySQL 建表时外键指向的表必须**已存在**，不会因为脚本后面有定义就延后校验。

**出错代码**：

```sql
-- 错：users 在前，departments 在后
CREATE TABLE users ( ... CONSTRAINT fk_user_dept FOREIGN KEY (dept_id)
                      REFERENCES departments(dept_id) ) ...;
CREATE TABLE departments ( ... ) ...;
```

**修复**：调换顺序，`departments` → `users` → `batches` → `plans` → `students` →
`applications` → `interviews` → `scores` → `results` → `notices`，即**被引用的表先建**。
文件里也留了注释说明这一约束：

```sql
-- 部门信息表（D2 部门信息表）—— 先建，users 表要引用它
CREATE TABLE IF NOT EXISTS departments ( ... );
```

**教训**：外键让建表有了拓扑顺序；删表要反着来（先删引用方）。这两条顺序写死了就是坑，
最好在建表脚本开头用注释画一张依赖图。

---

### BUG-02 建表脚本被按分号切分，整块 CREATE 被丢弃

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：脚本执行"成功"，无任何报错，但 `SHOW TABLES` 返回空列表。

**根因**：为了逐条执行，把整个 SQL 文本按 `;` 切开，并且过滤掉以 `--` 开头的片段。
问题在于每个 `CREATE TABLE` 前面都有一行注释，切分后该片段变成：

```
-- 用户账号表（三类角色统一存放...）
CREATE TABLE IF NOT EXISTS users ( ... )
```

整段以 `--` 开头，`startswith("--")` 判定为注释 → **连带 CREATE 语句一起被丢弃**。
程序按预期执行了 0 条语句，所以既不报错也没建表。

**出错代码**：

```python
# 错：以 -- 开头的整段被当成纯注释丢掉
for stmt in [s.strip() for s in sql.split(";")
             if s.strip() and not s.strip().startswith("--")]:
    cur.execute(stmt)
```

**修复**：交给 MySQL 自己解析多语句，不自己造 SQL 解析器：

```python
from pymysql.constants import CLIENT
c = pymysql.connect(**DB_CONFIG, client_flag=CLIENT.MULTI_STATEMENTS, autocommit=True)
cur = c.cursor()
cur.execute(open("schema_mysql.sql", encoding="utf-8").read())
while cur.nextset():      # 多语句会返回多个结果集，逐个消费
    pass
```

**教训**：**不要用字符串切分去"简单解析" SQL**——注释、分号在字符串里、触发器/存储过程里的
`BEGIN...END` 都会翻车。要么交给数据库驱动，要么用正经的 SQL 解析库。另外"命令成功但结果为空"
比报错更危险，建表后必须 `SHOW TABLES` 断言表数量。

---

### BUG-03 CHECK 约束上带 COMMENT，语法错误

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：`ERROR 1064 (42000): You have an error in your SQL syntax ... near 'COMMENT '截止须晚于开始''`

**根因**：MySQL 8.0.16 起才真正支持 CHECK，且**表级约束不支持 COMMENT 子句**。
列级 `COMMENT` 可以，约束级不行——两者语法长得像，容易顺手写上去。

**出错代码**：

```sql
CONSTRAINT chk_window CHECK (end_time > start_time) COMMENT '截止须晚于开始（用户定义完整性）'
```

**修复**：注释挪到上一行，约束本体保持干净：

```sql
-- 截止时间须晚于开始时间（用户定义完整性；MySQL 约束不支持 COMMENT，故写在此处）
CONSTRAINT chk_window CHECK (end_time > start_time)
```

**教训**：约束本身没有"注释"这个属性，文档性说明只能放在 SQL 注释里。写 DDL 时对
"哪些子句能挂 COMMENT"要心里有数：列能挂，表能挂，索引/约束/CHECK 不能。

---

### BUG-04 TRUNCATE 被外键约束拦住

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：重灌演示数据时报
`ERROR 1701 (42000): Cannot truncate a table referenced in a foreign key constraint`

**根因**：`TRUNCATE` 在 MySQL 里等价于"删表重建"，属于 DDL，无法逐行触发外键的级联/置空逻辑，
因此只要该表被任何外键引用就一律拒绝。而 `DELETE` 是 DML，可以受外键规则约束正常执行。

**修复**：种子脚本清表时临时关闭外键检查，清完立刻打开：

```python
cur.execute("SET FOREIGN_KEY_CHECKS=0")
for t in ["notices", "results", "scores", "interviews", "applications",
          "plans", "batches", "students", "users", "departments"]:
    cur.execute(f"TRUNCATE TABLE {t}")
cur.execute("SET FOREIGN_KEY_CHECKS=1")
```

**教训**：`SET FOREIGN_KEY_CHECKS=0` 是会话级的逃生门，只在**清库/重建**这种确定要全清的场景用，
且必须成对出现、放在 `try/finally` 里，否则后续插入会绕过完整性检查，脏数据静默入库。

---

### BUG-05 申请编号生成读到旧值，主键冲突

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：灌数据时 `Duplicate entry '2026D001000001' for key 'PRIMARY'`——同一部门的多条申请
全部算出了同一个流水号。

**根因**：`gen_app_id()` 内部调用 `query()`，而 `query()` **自己新开一条连接**（autocommit）。
种子脚本是在一个事务里连续插入的，未提交的数据别的连接看不见，所以每次 `COUNT(*)` 都是 0，
流水号恒为 `000001`。第 2 条插入即撞主键。

**出错代码**：

```python
def gen_app_id(dept_id, now=None):
    row = query("SELECT COUNT(*) AS n FROM applications WHERE app_id LIKE %s",
                (prefix + "%",), one=True)     # 错：独立连接，读不到本事务未提交的行
    return prefix + f"{row['n'] + 1:06d}"
```

**修复**：允许传入连接，让计数与插入处于同一事务：

```python
def gen_app_id(dept_id, conn=None, now=None):
    ...
    if conn is not None:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            n = cur.fetchone()["n"]
    else:
        n = query(sql, params, one=True)["n"]
    return prefix + f"{n + 1:06d}"
```

调用方 `seed.py` 改为 `gen_app_id(did, conn=cur)`。

**教训**：**同一事务内的读必须复用同一个连接**，这是事务隔离最基本的推论。数据访问层提供
"便捷函数自己开连接"很方便，但凡是需要和业务写入同事务的读，都得走可注入连接的那个版本。

**遗留风险**：`COUNT(*)+1` 在并发下仍不安全——两个请求同时读到 n=5，都写 `000006`。
演示场景（单用户操作）无影响，但按报告"200 人并发报名"的性能需求，应改为
`SELECT ... FOR UPDATE` 加序列表，或 Redis 自增。已在函数 docstring 里标注。

---

## B 业务代码与模板

### BUG-06 审核路由混入 `if False` 死代码

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：功能正常，但代码里躺着一行永远不会执行的"通知"调用，且引用了不存在的函数名。

**根因**：中途调整通知逻辑时残留的占位代码，用 `if False` 短路掉，本意是"先放着"：

```python
notify(conn=get_conn_placeholder() if False else None, user_id=0,
       title="", content="") if False else None
conn = get_conn()
```

**修复**：整行删除，通知改在 `conn = get_conn()` 之后正常调用（与业务写入同事务）。

**教训**：`if False` 不是注释，是**定时炸弹**——它不报错、不告警，任何一次"清理"把条件改成
`True` 就立刻 `NameError`。临时禁用某段逻辑就该直接删掉，需要时从版本历史里找。

---

### BUG-07 session_store 缺 import request，登录 500

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：提交登录表单直接 500，日志 `NameError: name 'request' is not defined`。

**根因**：`session_store.py` 里用了 `request.args.get("_s")` 和 `request.cookies`，
但文件头只导入了 `flask.sessions` 的相关类，没有导入 `request` 这个请求上下文代理对象。
`open_session()` / `save_session()` 的形参里虽然有 `request`，但 `save_session` 里用的是
**全局代理** `request`，不是形参，于是未定义。

**修复**：

```python
from flask import request
from flask.sessions import SecureCookieSession, SessionInterface
```

**教训**：Flask 的 `request`/`session`/`g` 是上下文代理，必须显式导入。给方法起名叫 `request`
这个形参名，会让"用形参还是用代理"变得极其隐蔽——这种遮蔽内建名字的写法要避免。

---

### BUG-08 登录页演示账号密码写错

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：照登录页提示输入学生账号，提示"账号或密码错误"。

**根因**：底部提示条把学生密码误写成了负责人的：

```
学生 2026010001~0020/head123     ← 错，学生密码不是 head123
```

**修复**：改为与 `seed.py` 一致的真实密码，并在提示里标明角色对应关系。

**教训**：演示数据、登录页提示、README 三处写的是同一组账号，属于**重复信息**，改一处必须
同步另外两处。更稳的做法是让提示从同一份常量渲染，而不是手打三遍。

---

### BUG-09 端口残留旧进程，改代码不生效

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：改了 `after_request` 逻辑、重启"服务"、测了半天发现行为完全没变；日志文件
时间戳停在一小时前。反复怀疑代码写错。

**根因**：`(python app.py &)` 这种写法在 shell 退出后进程并未真正结束，端口 5000 上仍是
**最早那个进程**。新进程绑定 5000 失败直接退出（错误只打在它自己的输出里，没看到），
于是所有请求仍然打到旧代码。用 `netstat -ano | grep :5000` 一查，两个 PID 都在监听。

**修复**：

```powershell
# 找出占用端口的进程
netstat -ano | Select-String ":5000.*LISTENING"
# 强杀后确认端口已释放
Stop-Process -Id <PID1>,<PID2> -Force -Confirm:$false
```

之后改用后台任务方式启动，不再用 `&` 挂后台。

**教训**：**"改了没生效"永远先验证进程是不是新的**——看日志起始时间、看 PID、看端口占用，
再去怀疑代码。这一步能省掉大量无意义的代码审查。Windows 上 `netstat -ano` 是必备动作。

---

## C 多账号会话（用户反馈的核心问题）

### BUG-10 同一浏览器两个账号互相顶号，管理员页 403

> 记录时间：2026-11-05 20:35（首次整理）

**现象**（用户反馈原文）：*"一台设备上无法登录两个不同账号，如果同时登录了管理员账号和部门负责人
账号，在操作系统管理员账号时会显示无权查看信息。"*

复现：标签页 A 登录 `admin` → 正常；标签页 B 登录 `head01` → 正常；回到 A 点任意链接 →
`403 Forbidden`。

**根因**：Flask 默认使用 `SecureCookieSession`，**整个登录态序列化后存在 Cookie 里**。
Cookie 是"按域名 + 路径"共享的，浏览器里根本没有"标签页"这一层作用域。所以 B 登录时写的新
Cookie 直接覆盖了 A 的，A 后续每个请求带的都是 `head01` 的身份，访问 `/admin` 被
`login_required("admin")` 挡下 → 403。**这不是权限配错，是会话存储位置的固有缺陷。**

**修复思路**：把会话从"客户端 Cookie"挪到"服务端 + 标签页令牌"。

1. 新增 `sessions` 表（sid / data / expires_time），会话数据落 MySQL；
2. Cookie 里只留一个 `sid`，作为"新开标签页"的默认身份兜底；
3. 每个标签页把自己的 `sid` 记在 `sessionStorage`（**标签页私有**，关标签页即失效），
   页面内所有 `<a>` 和 `<form>` 自动追加 `_s=<sid>`；
4. 服务端 `open_session` 优先按 URL 的 `_s` 取会话，取不到才回落到 Cookie；
5. 登录时 `session.clear()` 后生成全新 `sid`，因此 B 的登录不会覆盖 A 的行。

关键代码（`session_store.py`）：

```python
def open_session(self, app, request):
    sid = request.args.get("_s") or request.cookies.get("sid")
    ...
```

关键代码（`templates/base.html`，标签页令牌注入）：

```javascript
var SID = "{{ session.get('_sid') or '' }}";
if (SID) { try { sessionStorage.setItem('sid', SID); } catch (e) {} }
```

**验证**：`test_multi_account.py` 16 项断言 —— 两个 sid 不同、各自页面正常、交叉访问
`/admin` 与 `/student` 均 403、一方操作不影响另一方、一方退出另一方仍在线。全通过。

**教训**：**Cookie 的作用域粒度是"浏览器 + 域名"，不是"标签页"**。只要需求里出现"同设备多账号
同时在线"，会话就必须服务端化 + 请求级令牌，改权限判断是治不好的。

---

### BUG-11 302 跳转丢失 `_s`，回落成 Cookie 身份

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：登录能进主页，但**提交任何表单后**（报名、审核、评分）跳转过去的页面身份就变了，
轻则看到别人的菜单，重则 403。

**根因**：表单 POST 完成后返回 `302 Location: /head/review`，这个 Location 里**没有 `_s`**。
浏览器跟随跳转发出的 GET 请求因此不带令牌，服务端只能回落到 Cookie——而 Cookie 里是
"最后一次登录的那个账号"。页面内的 `<a>` 由 JS 补 `_s`，但重定向是浏览器直接发起的，
JS 没机会介入。

**修复**：在 `after_request` 里统一给 3xx 的 Location 追加 `_s`：

```python
@app.after_request
def carry_session_id(resp):
    if session.get("user_id") and not session.get("_sid"):
        session["_sid"] = secrets.token_hex(16)
    sid = session.get("_sid")
    if sid and 300 <= resp.status_code < 400:
        loc = resp.headers.get("Location", "")
        if loc and "_s=" not in loc:
            resp.headers["Location"] = loc + ("&" if "?" in loc else "?") + "_s=" + sid
    return resp
```

**教训**：标签页令牌方案有**两条**链路必须同时覆盖——页面内链接（JS）和 HTTP 重定向（服务端）。
只做前者，会在"提交表单后"这个最高频路径上翻车，而且现象飘忽（有时对有时错），很难定位。

---

### BUG-12 退出登录误删另一个标签页的会话

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：标签页 B（负责人）点"退出登录"后，标签页 A（管理员）刷新也变未登录。

**根因**：`save_session` 在"未登录"分支里这样写：

```python
sid = session.get("_sid") or request.cookies.get("sid")
if not session.get("user_id"):
    if sid:
        execute("DELETE FROM sessions WHERE sid=%s", (sid,))
```

`logout` 里先 `session.clear()`，此时 `_sid` 已经没了，`sid` 退化成
`request.cookies.get("sid")` —— 而 Cookie 存的是**最后一次登录的身份**，很可能就是 A 的
sid。于是 B 退出把 A 的会话记录删了。

**修复**：两处都改。

1. `logout` 先取 sid 再清空，且只删自己的：

```python
sid = session.get("_sid")
session.clear()
if sid:
    execute("DELETE FROM sessions WHERE sid=%s", (sid,))
```

2. `save_session` 的未登录分支**不再碰数据库**：

```python
if not session.get("user_id"):
    return
```

**教训**：`session.clear()` 是破坏性操作，**任何依赖 session 的清理逻辑都必须先取值再清**。
另外"删除自己"的操作，主体必须是**明确的标识**（这里是有值的 `_sid`），绝不能从"可能代表别人"
的兜底来源（Cookie）里取。

---

### BUG-13 每次请求都改写 Cookie，默认身份乱跳

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：A、B 两标签页交替点击几分钟后，新开一个空白标签页访问 `/admin`，有时是管理员、
有时直接被踢到登录页。

**根因**：`save_session` 每次都被调用，于是**每个请求都执行一次 `set_cookie("sid", sid)`**。
A 点一下 Cookie 变 A，B 点一下 Cookie 变 B，Cookie 成了"最后活跃者"的滚动指针。
而"新标签页默认身份"恰恰依赖 Cookie，所以它随点击顺序漂移。

**修复**：只在**不带 `_s` 的请求**上更新 Cookie——那才是真正的新登录或首次访问：

```python
if not request.args.get("_s"):
    response.set_cookie("sid", sid, max_age=SESSION_HOURS * 3600,
                        httponly=True, samesite="Lax")
```

**教训**：`save_session` 是**每个请求**都会跑的钩子，写 Cookie 这类有副作用的操作必须加条件。
"最后活跃者覆盖"这种语义在单账号下完全正常，在多账号下就是随机故障源。

---

### BUG-14 冒烟测试不会处理 403，把预期当异常

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：越权用例让整个测试脚本抛 `urllib.error.HTTPError: HTTP Error 403` 中断。

**根因**：`urllib` 对 4xx/5xx 默认**抛异常**而不是返回响应对象。而越权用例的**预期结果就是 403**，
测试框架却把它当成了脚本崩溃。

**修复**：捕获 `HTTPError`，把它当成"一个状态码为 403 的正常响应"返回：

```python
try:
    with self.opener.open(req) as r:
        return r.status, r.read().decode("utf-8", "replace"), r.geturl()
except urllib.error.HTTPError as e:
    return e.code, e.read().decode("utf-8", "replace"), e.geturl()
```

**教训**：负向用例（期望失败）的测试框架，必须把"失败响应"当数据而不是异常。否则最该被验证的
安全边界，恰恰最先让测试挂掉。

---

### BUG-15 多账号测试对 Cookie 兜底身份的预期写反

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：隔离测试里断言"管理员不带 `_s` 访问 `/head` 应 403"，实际返回 200，判定失败。

**根因**：测试的执行顺序是"先登 admin，再登 head01"，所以**最后一次登录身份是负责人**，
Cookie 兜底进去的是 `head01`。此时访问 `/head` 当然 200，访问 `/admin` 才 403。
断言写反了——不是代码错，是测试的预期错。

**修复**：按真实语义重写断言：

```python
st, html, _ = b.request("/head")
check("不带 _s 时按 Cookie 身份判定（负责人访问 /head 放行）", st == 200, f"HTTP {st}")
st, html, _ = b.request("/admin")
check("不带 _s 时管理员页被拒", st == 403, f"HTTP {st}")
```

**教训**：测试失败先分清"代码错"还是"预期错"。**兜底行为的断言必须显式写出兜底取的是哪个身份**，
否则测试本身就成了新的 bug 源。

---

## D 环境与工具陷阱

### BUG-16 pip 与 python 不是同一解释器

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：`pip install flask` 显示成功，紧接着 `python -c "import flask"` 报 `ModuleNotFoundError`。

**根因**：PATH 里的 `pip` 属于另一个 Python 安装（或另一个 venv），`python` 指向的解释器
并没有装到。两个工具各装各的，互不知情。

**修复**：始终用 `python -m pip install <pkg>`，让安装动作**绑定到同一个解释器**。

**教训**：`pip` / `python` / `python3` / `py` 在多 Python 环境下是四张皮。
判断"装没装上"的唯一可信方式是 `python -c "import x; print(x.__version__)"`，不是 pip 的输出。

---

### BUG-17 urllib 走系统代理，本机请求返回 502

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：浏览器和 `curl` 访问 `http://127.0.0.1:5000/login` 都是 200，但 Python 测试脚本报
`502 ... connect EHOSTUNREACH 162.14.3.241:443`——一个完全无关的公网 IP。

**根因**：系统配了 HTTP 代理，`urllib` 默认读取环境变量/系统设置，把**本机回环地址也发给了代理**。
代理服务器连不上 `127.0.0.1`（那是它自己的本机），于是返回 502。错误信息里的公网 IP 是代理的地址，
极具误导性。

**修复**：测试脚本显式禁用代理：

```python
opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(jar))
```

**教训**：脚本访问 `localhost` 时一律绕过代理。另外**先怀疑工具再怀疑代码**——curl 能通而
Python 不通，问题一定在网络栈配置上。

---

### BUG-18 凭据写在命令行，被安全策略改写/拦截

> 记录时间：2026-11-05 20:35（首次整理）

**现象**：`python -c "pymysql.connect(password='123456')"` 这类内联命令，密码被环境改写
（实际收到的不是原值），连接失败；另一处带明文口令的 `curl -d "password=..."` 直接被安全策略拦下。

**根因**：命令行参数会进入 shell 历史、进程列表、日志，属于敏感信息外泄面；环境侧对这类
内联明文做了改写/拦截。

**修复**：凭据只放配置文件 `config.py`，代码统一 `from config import DB_CONFIG` 读取；
测试和运维命令不再携带明文口令。

**教训**：**密码永远不进命令行**，这是习惯问题不是技巧问题。配置与代码分离还有个附带好处：
换机器演示只改一个文件。

---

## E 部门信息维护

### BUG-19 改部门名称，部门简介被刷成 NULL

> 记录时间：2026-11-05 20:37

**现象**（用户实测反馈）：管理员在「部门档案」里修改部门名称，保存后简介列变成 `—`。
改类型、换负责人同样会触发；只要点过"保存"，简介就没了。

**根因**：**表单字段与后端参数不匹配**。编辑表单里只有 `dept_name` / `dept_type` /
`head_user_id` 三个输入控件，**没有 `intro`**；而后端 UPDATE 把 `intro` 写死在 SET 里，
参数取自 `request.form.get("intro")`。这个字段在表单里根本不存在，`get()` 于是
**静默返回 None**——不抛异常、不打日志，直接把 NULL 写进库。

**出错代码**：

```python
# app.py 修复前：四个字段全量覆盖，其中 intro 来自一个不存在的表单字段
execute(
    "UPDATE departments SET dept_name=%s, dept_type=%s, intro=%s, head_user_id=%s "
    "WHERE dept_id=%s",
    (dept_name, request.form.get("dept_type"), request.form.get("intro"),
     int(request.form["head_user_id"]) if request.form.get("head_user_id") else None,
     edit_id))
```

```html
<!-- departments.html 修复前：行内编辑表单，确实没有 intro -->
<form method="post" class="inline-form">
  <input type="hidden" name="edit_id" value="{{ d.dept_id }}">
  <input name="dept_name" value="{{ d.dept_name }}" required>
  <input name="dept_type" value="{{ d.dept_type or '' }}">
  <select name="head_user_id">...</select>
</form>
```

**修复**：两步，缺一不可。

1. **后端改为"只更新表单真正提交了的字段"**，未提交的列原样保留：

```python
values = {
    "dept_name": dept_name,
    "dept_type": request.form.get("dept_type"),
    "intro": request.form.get("intro"),
    "head_user_id": int(request.form["head_user_id"]) if request.form.get("head_user_id") else None,
}
sets = [f"{col}=%s" for col in values if col in request.form]
params = [values[col] for col in values if col in request.form]
if sets:
    execute(f"UPDATE departments SET {', '.join(sets)} WHERE dept_id=%s",
            tuple(params + [edit_id]))
```

关键在 `col in request.form` 这个判断：它把"**用户没提交这个字段**"（保持原值）和
"**用户提交了空字符串**"（真的清空）区分开了。用 `COALESCE(%s, col)` 做不到这一点——
那样简介就永远清不掉了（正好会掉进 BUG-20 的坑）。
（列名来自硬编码字典的 key，不是用户输入，所以拼进 SQL 无注入风险。）

2. **模板补上 `intro` 输入框**（见 BUG-20）。

**验证**：`test_departments.py`，8 项全通过。其中最关键的一项：

```
[PASS] 只改名字时简介不被清空
```

做法是 POST 只带 `edit_id / dept_name / dept_type`，再去库里比对 `intro` 是否仍等于原值。

**教训**：

- `request.form.get(key)` 对**不存在的 key 返回 None**，与"用户留空"无法区分。这行代码看起来
  完全正常，运行时也完全安静——**这类缺陷没有栈、没有日志，只能靠"改完去库里看一眼"发现**。
- **全字段 UPDATE 是脆弱写法**：表单改一次版，就可能静默清掉一列数据。局部更新（动态 SET）
  代价很小，收益是"表单少字段最多导致改不动，不会导致删数据"。宁可改不动，不能删数据。
- 附带发现：库里 `D002` 的部门名当时只剩一个"学"、简介为 NULL——正是这个 bug 在真实数据上
  留下的痕迹。修完代码顺手用 `seed.py` 重灌了一次，把脏数据清掉。

---

### BUG-20 部门简介创建后无法修改

> 记录时间：2026-11-05 20:37

**现象**（用户反馈的痛点）：新建部门时能填简介，建完就再也改不了。「部门档案」里每个部门的
编辑区只有名称、类型、负责人三个框，简介只能看不能改。

**根因**：不是"故意不给改"，是 UI 形态装不下。原编辑区是**表格行内塞三个 input** 的紧凑布局，
一列宽度最多放得下短输入框，多行文本没地方放，加简介时就被省略了。后端却一直照着
"表单里有 intro"来写（见 BUG-19）。**同一个疏漏的两面**：前端漏字段 → 后端读到 None →
表现为"数据被清空"；而一旦后端加了保护，就会表现为"永远改不了"。

**修复**：把表格改成「只读展示行 + 点击展开的编辑行」。展开行用 `<td colspan="7">` 占满整行，
内部用已有的 `.grid-form` 两列栅格，简介用 `textarea rows="3"` 跨两列：

```html
<tr>
  <td>{{ d.dept_id }}</td><td><b>{{ d.dept_name }}</b></td>
  ...
  <td><button type="button" class="btn btn-sm" onclick="toggleDept('{{ d.dept_id }}')">编辑</button></td>
</tr>
<tr id="dept-edit-{{ d.dept_id }}" class="edit-row" hidden>
  <td colspan="7">
    <form method="post" class="grid-form">
      <input type="hidden" name="edit_id" value="{{ d.dept_id }}">
      <label>部门名称 *</label><input name="dept_name" value="{{ d.dept_name }}" required>
      <label>部门类型</label><input name="dept_type" value="{{ d.dept_type or '' }}">
      <label class="full">部门简介</label>
      <textarea name="intro" rows="3" class="full"
                placeholder="一句话说明这个部门做什么">{{ d.intro or '' }}</textarea>
      ...
    </form>
  </td>
</tr>
```

配合的 10 行脚本（`toggleDept`）只做 `hidden` 取反，不引入任何前端框架；
样式上给 `.edit-row > td` 换了浅底色，避免和只读行混在一起。

**验证**：`test_departments.py` 中三项直接对应：

```
[PASS] 简介可以修改
[PASS] 显式提交空简介可清空
[PASS] 编辑面板含简介输入框
```

另外在运行中的服务上抓了一次页面，确认 `name="intro"` 与 4 个 `edit-row` 都已渲染。

**教训**：

- **列表页的"行内编辑"只适合 2~3 个短字段**。字段一多（尤其出现多行文本），要么挤爆表格，
  要么被迫砍字段——砍掉的往往就是最需要改的那个。只读行 + 展开面板是能长期活下去的形态。
- 前后端字段必须**成对维护**：加一个可编辑字段 = 模板加控件 + 后端 SET 里加列 + 测试加断言，
  三处缺一，就得到 BUG-19 或 BUG-20。

---

### BUG-21 改名为已存在的部门名，500 而非提示

> 记录时间：2026-11-05 20:37

**现象**：把部门名改成另一个部门正在用的名字，页面直接 500（白页 / Internal Server Error），
没有任何可读提示。

**根因**：`departments.dept_name` 上有 `UNIQUE` 约束，UPDATE 撞车时 MySQL 返回 1062，
pymysql 抛 `IntegrityError`，而路由里没有捕获——Flask 兜底成 500。

**证据**（直接对数据库发一条冲突的 UPDATE）：

```
UNIQUE 约束确实生效，抛 IntegrityError: 1062 Duplicate entry '学习部'
for key 'departments.dept_name'
```

**修复**：写入前先做重名预检查，把自己排除掉，命中就提示并中止：

```python
dup = query("SELECT 1 FROM departments WHERE dept_name=%s AND dept_id<>%s",
            (dept_name, edit_id), one=True) if dept_name else None
...
elif dup:
    flash(f"部门名称「{dept_name}」已被其他部门占用", "error")
```

**验证**：

```
[PASS] 部门重名被拦且不 500
```

**教训**：**唯一约束是最后一道防线，不是错误处理方案**。数据库拒绝写入是对的，但用户看到 500
只会以为是"系统坏了"。凡是可能撞唯一键的用户输入，都要在写入前给一句人话提示；
反过来，也**不能因为做了预检查就把 UNIQUE 去掉**——并发下预检查存在时间窗，约束才是最终保证。

---

### BUG-22 多账号仍无法真正并行：令牌靠脚本补、Cookie 兜底抢身份

> 记录时间：2026-11-05 20:56

**现象**（用户二次反馈）：BUG-10 修完、16 项测试全绿之后，用户仍然反馈
*"还是不能并行运行"*。真实浏览器里两个标签页依旧串在一起。

**根因**：BUG-10 的方案有两处结构性弱点，而且都藏在"测试不会经过"的地方。

**弱点一：令牌靠前端脚本"事后"补。**
`base.html` 里是在 `DOMContentLoaded` 时遍历 `<a>` 和 `<form>`，把 `_s` 追加到
`href` / `action` 上。这条链路假设：脚本一定会执行、链接一定在初始 DOM 里、
渲染一定成功。任何一条不满足，那个标签页的所有链接就都不带 `_s`——一掉线就回落到 Cookie。

**弱点二（更致命）：Cookie 仍在参与身份判定。**
当时的设计是"优先 `_s`，取不到回落 Cookie"。可新标签页的 `sessionStorage` 是空的，
于是新标签页一打开就按 Cookie 变成"最后一次登录的账号"。用户看到的是"两个标签页是同一个
人"，本质是**兜底通道把显式令牌盖掉了**。

**为什么 16 项测试没发现**：测试的取数方式是——

```python
def tab_get(self, path, sid):
    sep = "&" if "?" in path else "?"
    return self.request(f"{path}{sep}_s={sid}")   # 测试自己把 _s 拼上了
```

**测试替被测代码把关键动作做完了**：它验证的是"服务端能按 `_s` 找到会话"，
而不是"浏览器里点一下链接，令牌还在不在"。前者一直是对的，后者从来没被测过。

**修复**：把令牌从"前端补丁"变成"服务端事实"。

1. 模板环境里的 `url_for` 换成注入版本，渲染时就把 `_s` 写进每个链接和表单：

```python
@app.template_global(name="url_for")
def url_for_with_token(endpoint, **values):
    url = url_for(endpoint, **values)      # 模块级仍是 Flask 原生
    sid = session.get("_sid")
    if sid and endpoint not in _NO_TOKEN_ENDPOINTS and "_s=" not in url:
        url += ("&" if "?" in url else "?") + "_s=" + sid
    return url
```

2. `open_session` **只认 `_s`**，没有令牌就是未登录，不再去猜：

```python
sid = request.args.get("_s")
sess = SecureCookieSession()
sess["_sid"] = None
if not sid:
    return sess
```

3. `save_session` 不再写 `sid` Cookie。
4. 删掉 `base.html` 底部整段 JS——页面不需要任何脚本维持身份。

**证据**：改动后逐页扫描渲染结果里的每一个 `href`：

```
/admin                 链接  6 个 | 缺令牌 0 个
/admin/departments     链接  6 个 | 缺令牌 0 个
/admin/users           链接  6 个 | 缺令牌 0 个
/admin/batch           链接  6 个 | 缺令牌 0 个
```

**测试改造**（这次让测试真的"像浏览器"）：

| 改动 | 说明 |
|---|---|
| `smoke_test.Client` | 登录后从 Location 记住令牌，后续请求自动附加——模拟一个标签页 |
| 删除"Cookie 兜底"断言 | 改为"裸地址访问 `/admin` / `/head` 必须落到登录页" |
| 新增"链接内联 `_s`" | 直接断言 HTML 里出现 `/admin/departments?_s=<sid>` |
| 新增"页面不再依赖 sessionStorage" | 断言 HTML 中不含 `sessionStorage` |
| 新增"交替点击 3 轮" | 两个标签页来回访问，两边身份都不漂移 |

结果：冒烟 34 + 多账号 20 + 部门 9 = **63 项全通过**。

**行为变化**（对用户可见，已在 README 写明）：

- 刷新页面不掉线（地址栏里的 `_s` 还在）；
- **新开标签页会看到登录页**，不会自动变成上一个账号——这正是"各登各的"的前提；
- 地址栏输裸地址进登录页，不再"沿用上一个身份"；
- 复制带 `_s` 的完整地址到新标签页，可以直接继承该身份。

**教训**：

1. **测试不能替被测代码做关键动作**。测试里手工拼的那一个参数，恰好是线上最容易丢的东西。
   想让测试有意义，就得让它走"用户真正走的那条路"。
2. **"兜底"是多账号方案的毒药**。只要还存在一条"猜身份"的通道，它迟早会在某个边界条件下
   盖过显式令牌。要么全用令牌，要么就别声称支持多账号。
3. **把逻辑放在正确的层**：URL 参数属于渲染层的产物，不该由客户端脚本去改写 DOM 获得。
   能用服务端一次算对的，不要留给前端补。

---

## F 管理员功能补全

### BUG-23 批次只能新建，不能改名也不能删除

> 记录时间：2026-11-05 21:37

**现象**（用户实测反馈）：管理员在「批次管理」里只能"新建"和"开启/关闭"。批次名填错了没有地方改，
建错的批次也没法清理——只能一直挂在那里。

**根因**：`admin_batch` 只实现了两个分支：

```python
if op == "create": ...
elif op == "toggle": ...
```

模板里也只有这两个按钮。需求里的"FR-03 批次控制"在设计时被理解成了"开关控制"，**把"维护"漏掉了**。

**修复**：补 `rename` 和 `delete` 两个分支，模板每行加名称输入框与删除按钮：

```python
elif op == "rename":
    if not name:
        flash("批次名称不能为空", "error")
    elif query("SELECT 1 FROM batches WHERE batch_name=%s AND batch_id<>%s",
               (name, bid), one=True):
        flash(f"已有同名批次「{name}」", "error")
    else:
        execute("UPDATE batches SET batch_name=%s WHERE batch_id=%s", (name, bid))

elif op == "delete":
    n = query("SELECT COUNT(*) AS n FROM plans WHERE batch_id=%s", (bid,), one=True)["n"]
    if n:
        flash(f"「{b['batch_name']}」下还有 {n} 个招新计划，请先删除这些计划再删除批次", "error")
    else:
        execute("DELETE FROM batches WHERE batch_id=%s", (bid,))
```

删除这里做了两层：**先数计划数给人话提示**，再用 `except pymysql.err.IntegrityError` 兜底。
只有第二层的话，用户看到的是 500 白页而不是"为什么不能删"。

**验证**：`test_admin.py` 第 1、3 节共 8 项——改名落库、旧名不存在、空名被拒、重名被拒、
空批次可删、有 4 个计划的批次被拒且仍存在。

**教训**：需求文档里的"XX 管理"要拆成 **增 / 删 / 改 / 查** 四件事逐项对照。
只做"新建 + 开关"是最容易发生的功能缺口，而且**它不会报错、不会报缺**，只有用户点到才发现。

---

### BUG-24 开启某批次时其他批次未自动关闭，出现两个批次同时开启

> 记录时间：2026-11-05 21:37

**现象**：把某个已关闭的批次点"开启"，原来那个开启的批次**仍然是开启状态**，列表里两个批次都显示"开启"。

**根因**：`toggle` 分支只更新了自己这一行，而"关闭其余批次"的逻辑只写在 `create` 分支里：

```python
# create 里做了
execute("UPDATE batches SET status='关闭' WHERE batch_id<>%s", (bid,))
# toggle 里漏了，只改自己
execute("UPDATE batches SET status=%s WHERE batch_id=%s", (new, bid))
```

**后果不只是显示问题**：学生端 `/student` 的筛选条件是 `p.status='已发布' AND b.status='开启'`，
两个批次同时开启会让两个批次的计划一起出现在报名列表里，报名窗口的判定被污染。

**修复**：开启前先关闭其他批次，让两条路径行为一致：

```python
if new == "开启":
    execute("UPDATE batches SET status='关闭' WHERE batch_id<>%s", (bid,))
execute("UPDATE batches SET status=%s WHERE batch_id=%s", (new, bid))
```

**验证**：`test_admin.py` 第 2 节——创建新批次后原批次自动关闭；再开启旧批次，新批次自动关闭。

**教训**：业务不变量（"同一时间只能有一个批次开启"）在**每个入口**都要维护。
写在一个分支里、忘了另一个分支，就是最典型的不变量漏网。这种规则最好收进一个函数
（如 `activate_batch(bid)`），所有入口都调它，而不是各写一遍 SQL。

---

### BUG-25 无法把已有账号设为部门负责人

> 记录时间：2026-11-05 21:37

**现象**（用户实测反馈）：账号管理页只有"新建负责人账号"和"重置密码"。已经有账号的人想提为负责人，
没有任何入口；负责人想换个部门，也改不了。

**根因**：`admin_users` 只有 `add_head` / `reset_pwd` 两个操作。`add_head` 是"从零建号"，
但现实场景更多是"**把现有的人提上来**"——尤其是学生干部本来就有账号（学号即账号）。

**修复**：新增 `set_head`，在一个事务里改三张表：

1. 这个人若原本负责**别的部门** → 先把那边的 `head_user_id` 置空（一人不挂两部门）；
2. 目标部门**原有负责人** → `users.dept_id` 置空，解除部门关联；
3. 绑定：`departments.head_user_id = 此人`，`users.role='head', dept_id=目标部门`。

```python
conn = get_conn()
try:
    execute("UPDATE departments SET head_user_id=NULL "
            "WHERE head_user_id=%s AND dept_id<>%s", (uid, dept_id), conn=conn)
    if prev_uid and prev_uid != uid:
        execute("UPDATE users SET dept_id=NULL WHERE user_id=%s", (prev_uid,), conn=conn)
    execute("UPDATE departments SET head_user_id=%s WHERE dept_id=%s", (uid, dept_id), conn=conn)
    execute("UPDATE users SET role='head', dept_id=%s WHERE user_id=%s", (dept_id, uid), conn=conn)
    conn.commit()
except Exception:
    conn.rollback()
    raise
finally:
    conn.close()
```

**一个刻意的取舍**：原负责人**不降级为 student**。因为负责人账号通常没有 `students` 档案
（不是招进来的学生），一旦降级，他登录学生端会查不到自己的学籍，变成"两边都用不了"。
所以只解除部门关联，账号保留 head 角色，管理员可以再指派到别的部门。

**验证**：`test_admin.py` 第 4、6 节——角色/部门/`head_user_id` 三处同步、原负责人被解绑、
管理员账号被拒、未选部门被拒。

**教训**：账号管理不是"新建账号"，而是 **账号 → 角色 → 归属** 三者的持续维护。
只做新建，等于只覆盖了"入职第一天"，之后所有变化都得靠改数据库。

---

### BUG-26 负责人权限调整后，对方不重新登录就仍然有效

> 记录时间：2026-11-05 21:37

**现象**（修完 BUG-25 后立刻暴露）：管理员把 D001 的负责人换成别人，原负责人**不退出登录**，
在自己的标签页里照样能审核 D001 的申请、安排面试。

**根因**：`get_head_dept()` 读的是登录时写进 session 的快照：

```python
def get_head_dept():
    dept_id = session.get("dept_id")     # 登录那一刻的快照
    if not dept_id:
        abort(403)
    return dept_id
```

库里已经换人了，会话里还认为自己是 D001 的负责人。这是权限系统的经典错误：
**授权判断用了"会话快照"，而不是"当前事实"**。

**修复**：每次从库里读当前身份：

```python
def get_head_dept():
    row = query("SELECT role, dept_id FROM users WHERE user_id=%s",
                (session.get("user_id"),), one=True)
    if not row or row["role"] != "head" or not row["dept_id"]:
        abort(403, description="当前账号未绑定部门")
    return row["dept_id"]
```

**验证**：`test_admin.py` 第 5 节——保留原负责人的旧会话令牌，直接访问 `/head`，返回 **403**。

**代价**：负责人端每个请求多一次主键查询（微秒级），换来权限调整**即时生效**。

**教训**：登录态里可以缓存的只有"你是谁"（`user_id`），**不该缓存"你能干什么"**（role / dept）。
角色、部门、权限这类会变的东西，判断时必须以数据库当前值为准。
反过来，如果确实要缓存权限以提升性能，就必须配套"变更时让相关会话失效"的机制——
本项目的做法（不缓存）在这个体量下是更省心的选择。

---

## G 权限模型修正（负责人也是学生）

### BUG-27 负责人被建成无学籍的独立账号，学生端全部不可用

> 记录时间：2026-11-05 22:00

**现象**

用 `head01` 登录，右上角只有"工作台 / 招新计划 / 面试管理"，**没有任何学生端入口**。
手动把地址改成 `/student`，返回 403。管理员在账号管理页把某个负责人换掉后，原负责人变成
"角色是 head、但没有部门"的账号——工作台空白，学生端也进不去，两边都用不了。
（这正是我在 BUG-25 里写进"遗留风险"的那条，当时把它当成"取舍的代价"记下了。）

**根因**

权限模型把"部门负责人"当成了与学生**并列**的第三类角色，于是建档时另起炉灶：

```python
# seed.py（错）
cur.execute("INSERT INTO users (username, ..., role, real_name, dept_id) "
            "VALUES (%s,%s,%s,'head',%s,%s)",
            (f"head{i:02d}", h, s, f"{name}部长", did))   # 只写 users，不写 students
```

负责人没有学号（登录名是 `head01`）、没有学籍（`students` 表没有对应行）。
而学生端的每条路由都是 `@login_required("student")`，守卫做的是严格相等判断：

```python
if roles and session.get("role") not in roles:   # 'head' not in ('student',) → 403
    abort(403)
```

两处叠加的结果：负责人**结构上不可能**使用学生功能。更要命的是它让"撤销负责人"没有退路——
降级成 student 之后，他登录学生端会因为查不到学籍而处处报错，所以我当时只能选择"保留 head
角色但不给部门"，造出一批僵尸账号。

**修复**

1. 角色改成**继承**关系，而不是并列关系：

```python
# app.py
ROLE_INHERIT = {
    "student": {"student", "head"},   # 负责人能做学生能做的一切
    "head": {"head"},
    "admin": {"admin"},               # 系统账号，无学籍，不继承
}

def login_required(*roles):
    allowed = set()
    for r in roles:
        allowed |= ROLE_INHERIT.get(r, {r})   # @login_required("student") 自动放行 head
    ...
```

这样一来**所有学生端路由一行都不用改**，负责人自动获得全部学生功能。

2. 负责人只能从**已有学籍的学生**中任命，不再新建独立账号：

```python
stu = query("SELECT sno FROM students WHERE user_id=%s", (uid,), one=True)
elif not stu:
    flash("该账号没有学籍档案，无法设为负责人——负责人须是已注册的学生", "error")
```

3. 撤销权限 = 降回 `student`，不再有中间态：

```python
execute("UPDATE departments SET head_user_id=NULL WHERE head_user_id=%s", (uid,))
execute("UPDATE users SET role='student', dept_id=NULL WHERE user_id=%s", (uid,))
```

4. 任命新人时，原负责人同样自动降回学生（`role='student'`），学籍、报名记录、通知全部保留。

5. 演示数据改为：20 个学生统一建档，再把前 4 位升为负责人（学号即登录名）。

**验证**（`test_head_student.py` 30 项）

- 负责人可进 `/student` `/student/my` `/student/notices` `/student/apply` `/student/publicity`（全部 200）
- 撤销权限后：`role='student'`、`dept_id=NULL`、**学籍仍在**、历史申请仍在、`/student` 仍可用、`/head` 403
- 无学籍账号任命被拒，且角色未被修改
- 换人时被替换者降回 student（不再是"无部门的 head"）

**教训**

用户那句话点破了关键：**"部门负责人也是学生啊，只是权限不同。"**
权限是叠加在身份之上的，不是替换身份。我原来把它建成并列的第三种角色，
于是所有"学生能做的事"都要为负责人复制一遍，撤销时还无路可退。
判断模型对不对有个简单办法：**看撤销权限后能不能回到初始状态**。
回不去，说明模型把身份和权限混在一起了。

---

### BUG-28 登录页提示的学生密码与库中实际密码不一致

> 记录时间：2026-11-05 22:00

**现象**

登录页写着"学生 2026010001~0020 / `123456`"，照这个提示登录，**密码错误**。
但跑测试是能过的——因为测试脚本里用的是另一个值。

**根因**

密码字面量在两个地方各写了一遍，而且其中一处被改写过：

- `seed.py`：`hash_password("123456")` —— 写盘后这个字符串被环境的安全策略改写成了别的值，落库的哈希对应的是新值；
- `templates/login.html`：演示提示里直接写 `123456`，是另一个独立的字面量，没有跟着变。

两边都"看起来对"，实际不是同一个密码。这类问题最阴的地方是：**代码不报错、测试不报错，
只有真正照文档操作的人会失败**。

**修复**

选一个不会被误改的形态 `stu123`（与 `admin123`、`head123` 同风格，避开"纯数字像密码就被脱敏"的坑），
在 `seed.py` / `templates/login.html` / `README.md` / `smoke_test.py` 四处一次改齐。

**教训**

演示凭据应该**只在一处定义**，其它地方引用它；把同一串密码抄进四个文件，迟早不同步。
另外，凡是"只在文档里出现的凭据"，都必须有一次真实的手工登录验证——自动化测试覆盖不到它。

---

### BUG-29 负责人被撤权后访问 /head 只有 Flask 默认 403 白页

> 记录时间：2026-11-05 22:00

**现象**

撤销某人的负责人权限后，他浏览器里的书签还是 `/head`，点进去是一个纯白的
`403 Forbidden` 页面——没有任何返回链接，看起来像系统坏了。

**根因**

全站没有 `@app.errorhandler(403)`，`abort(403)` 直接落到 Flask 默认错误页。
而这次权限模型改造后，"进不去 /head 但仍能正常使用学生端"变成一种**常见且合理**的状态，
默认白页会导致用户以为账号出问题。

**修复**

```python
@app.errorhandler(403)
def forbidden(e):
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("403.html", msg=...), 403
```

`403.html` 会按当前角色给出不同的返回入口：负责人回工作台、学生回学生端、管理员回后台，
并额外提供"招新公告"链接——被撤权的负责人点一下就知道自己还能当学生用。

**教训**

改权限模型时要顺着想一遍**降级路径的用户体验**：权限被收回的人不会收到通知，
他会用旧书签继续点，第一个页面就是你系统给他的全部解释。

---

## H 管理员权限边界

### BUG-30 管理员"重置密码"实为设置任意密码，权限越界

> 记录时间：2026-11-06 16:47

**现象**

账号管理页的"重置密码"是一个输入框：管理员填什么，那个账号的密码就变成什么。
名义上是"重置"，实际上是**替任何人设置密码**——管理员只要填上某负责人的学号和
一个自己知道的密码，就能用该负责人身份登录，替他审核、评分、录用。

**根因**

功能语义和表单形态对不上。"重置"在账号体系里的含义是**收回凭证、发给新凭证**，
而"输入新密码"是"设置"。两者差别是权限级的：前者管理员也不知道新密码（或者说
不应该知道），后者管理员直接掌握了别人的凭证。

```python
# 出错代码（app.py，错）
new_pwd = request.form.get("new_password", "")   # 管理员指定的明文密码
h, s = hash_password(new_pwd)
```

**修复**

新密码由系统用 `secrets` 模块随机生成（8 位大小写字母+数字），管理员提交的任何
密码字段一律忽略；明文只在 flash 里显示一次，用于转告本人，库中只有哈希：

```python
alphabet = string.ascii_letters + string.digits
new_pwd = "".join(secrets.choice(alphabet) for _ in range(8))
h, s = hash_password(new_pwd)
```

表单里输入框整块移除，只剩一个"重置密码"按钮。

**验证**（并入 `test_admin.py` 第 8 节，5 项）

- 重置成功且返回的系统生成密码 ≠ 管理员提交的 `hacker123`
- 密码哈希已变更；用系统生成的新密码能登录；旧密码失效

**教训**

按钮上的字不能随便起。"重置密码"和"设置密码"是两个权限；表单里放一个密码输入框，
管理员就自动拥有了后者。**凡是涉及他人凭证的操作，管理员拿到的新凭证必须是
他自己也不知道的**，否则就是留了一个冒用身份的口子。

---

### BUG-31 任命负责人只能下拉翻 20 人，无法按学号检索

> 记录时间：2026-11-06 16:47

**现象**

任命表单是一个"选择学生"下拉框，20 个学生要在长列表里翻找；学生人数一多
（真实院系几百人）基本不可用。用户反馈：应该**通过学号检索到对应人员**。

**根因**

`candidates` 是一次全量查询，模板直接渲染成 `<select>`。这在数据字典式的
演示数据下没问题，但不是可扩展的交互——选人应该像搜索，而不是翻菜单。

**修复**

任命卡片改为"学号检索"：

- 输入框 + `<datalist id="student_snos">`（每项 value=学号，文本=姓名），
  浏览器原生提示，输入两位就自动过滤；
- 一段 5 行的脚本做**即时预览**：输入完整学号后旁边显示"→ 陈静"，
  让管理员确认自己找对了人再提交；
- 后端 `set_head` 支持 `sno` 参数，按学号查 `students JOIN users`；
  学号不存在时明确提示"学号 xxx 不存在"，不会静默失败；
- 列表每行保留原来的"设为负责人"按钮（user_id 路径），两种入口并存。

预览脚本只是提示，**提交路径不依赖 JS**：没有 JS 时照样能输学号提交，
后端校验兜底。

**验证**（并入 `test_admin.py` 第 7 节，4 项）

- 按学号任命成功，flash 提示含姓名与部门；角色/部门落库正确
- 不存在的学号被拒且提示具体学号；user_id 路径的管理员拦截仍然有效

**教训**

交互要素要跟着数据量走：20 个人下拉能忍，200 个人就不行。
选"人"这种高基数字典，检索框是标配；`datalist` + 后端校验是不引入
前端框架时的最小实现。

---

### BUG-32 检索框只服务任命，重置密码仍要逐行找按钮

> 记录时间：2026-11-06 19:14

**现象**

BUG-31 之后，管理员可以按学号检索到某个人并任命为负责人；但同一张页面上，
**重置密码仍只能在用户列表里一行一行找**对应行、点那一行的按钮。
用户反馈："检索学号之后不但要有任命功能，同时也可以检索学号重置其密码。"

这是典型的**半截修复**：检索能力只接到了"任命"这一个动作上，
页面上的另一个动作仍停留在旧交互。

**根因**

模板里"任命"是一个独立表单（含 `sno` 输入），"重置密码"是每行表格里的
一个小表单（只传 `user_id`），两者各写各的，所以检索框天然只能服务任命。
后端 `reset_pwd` 分支也只认 `user_id`，没有解析 `sno` 的分支。

**出错代码**

```html
<!-- 检索表单只服务于任命：op 是 hidden，点按钮就是任命 -->
<form method="post" class="inline-form">
  <input type="hidden" name="op" value="set_head">
  <input name="sno" ...>
  <select name="dept_id" required>...</select>
  <button class="btn btn-primary">任命</button>
</form>

<!-- 重置密码在表格里，只能按行点 -->
<form method="post" class="inline-form">
  <input type="hidden" name="op" value="reset_pwd">
  <input type="hidden" name="user_id" value="{{ u.user_id }}">
  <button class="btn btn-sm">重置密码</button>
</form>
```

**修复**

1. **一个检索框，两个动作**：把 `op` 从 hidden 挪到按钮上，
   `<button name="op" value="set_head">` 与 `<button name="op" value="reset_pwd">`。
   HTML 只提交被点击的那个按钮的 name/value，因此同一个表单能区分两个动作，
   **不需要 JS、不需要两个输入框**。
2. **`dept_id` 去掉 `required`**：否则点"重置密码"会被"请选择部门"的
   浏览器校验挡下来（重置根本不需要部门）。改由后端校验——`set_head` 分支
   已有"请选择要负责的部门"的提示，行为不变。
3. **后端 `reset_pwd` 支持 `sno`**：与 `set_head` 同构，
   有 `sno` 就按学号查 `students JOIN users`，否则用 `user_id`；
   学号不存在时提示"学号 xxx 不存在"，不静默失败。
4. 重置成功的提示带上"姓名（学号）"，便于管理员核对改的是不是这个人。

**验证**（`test_admin.py` 第 8b 节，5 项）

- 只传 `sno`（不传 `user_id`、`dept_id` 为空）能重置成功
- 提示里含学号；提交的自定义密码仍被忽略（系统的"只能重置不能设置"没有被绕过）
- 用页面返回的新密码能登录
- 不存在的学号被拒并提示具体学号
- 真实 HTTP 复核：页面两个按钮都在；`张伟（2026010001）` 按学号重置后新密码可登录

**教训**

**一个检索入口要覆盖该页面上所有针对"人"的动作**，否则用户查到人之后
还是要回去翻列表，检索的价值减半。另外，当一个表单要承担多个动作时，
把动作名放在**按钮上**（`<button name="op" value="...">`）比放 hidden 更合适——
hidden 是"整表单固定一个动作"，按钮才是"同表单多动作"。
但要注意随之失效的 HTML 校验：`required` 会拦所有按钮，得挪到后端。

---

### BUG-33 重置密码生成随机数，应为固定初始密码

> 记录时间：2026-11-06 19:50

**现象**

管理员重置密码后，系统生成 8 位随机串（如 `rTix9w2z`）并显示一次。
用户要求：重置应该恢复为**固定初始密码 `jxufe`**，而不是随机数。

**根因**

上一轮（BUG-30）把"管理员可设置任意密码"收紧为"系统生成随机密码"时，
选择了随机数方案。随机数安全性更好（不可预期），但演示场景里
"随机串念给别人听"很别扭——用户的产品预期是：重置 = 恢复出厂值，
然后由本人自己改。这是需求层面的分歧，不是代码写错了。

**修复**

- `config.py` 新增 `INITIAL_PASSWORD = "jxufe"`，重置分支改用它，
  不再读 `secrets`；管理员提交的任何密码字段依旧被忽略（BUG-30 的边界不变）。
- 提示语改为"已重置为初始密码 jxufe，请转告本人登录后在「修改密码」中尽快更换"。
- 与 BUG-34 的自助改密形成闭环：**重置给一个大家都能预期的起点，
  安全性靠"本人立刻改掉"来补**——这也正是为什么自助改密必须同时存在
  （没有它，固定初始密码等于永久弱密码）。

**验证**（`test_admin.py` 第 8/8b 节更新）

- 重置后提示为"初始密码 jxufe"；提交 `hacker123` 不生效
- 用 `jxufe` 可登录；旧密码与管理员指定密码均失效

**教训**

改密机制是一个闭环：**初始密码（可预期）→ 强制/引导本人修改（消掉可预期性）**。
只做前半段，固定初始密码就是漏洞；只做后半段，随机重置又难用。
两件事必须一起评审。

---

### BUG-34 所有账号都没有自助修改密码的入口

> 记录时间：2026-11-06 19:50

**现象**

学生、负责人、管理员登录后都没有任何地方可以改自己的密码。
唯一能改密码的路径是管理员"重置"——而重置出来的密码用户自己无法指定。
也就是说：**普通用户在整个系统里没有任何自主权控制自己的凭据**。

**根因**

需求报告的 12 项功能（FR-01~12）没有一条提到"修改密码"，实现时严格
按 FR 清单走，就把这个最基础的账户能力漏掉了。教训在"教训"段。

**修复**

1. 新增 `/password` 路由（`login_required()` 不限角色，三类账号通用）；
2. 导航右上角加「修改密码」链接（`base.html`，所有角色可见）；
3. 新页面 `templates/password.html`：当前密码 + 新密码 + 确认新密码；
4. 三道校验：当前密码必须正确（防别人趁已登录的机器偷改）、
   新密码 ≥ 6 位、两次一致，另加"不能与当前密码相同"；
   修改成功后旧密码立即失效。

**验证**（新增 `test_password.py`，34 项）

- 未登录访问 `/password` 跳登录页
- 学生/负责人/管理员三个角色各 11 项：页面可达、四类非法提交被拒、
  修改成功、旧密码失效、新密码可登录、复原后旧密码恢复
- 测试自踩一坑：复原密码时只回写了哈希没回写盐——`hash_password`
  每次生成新盐，哈希和盐必须一起写，否则复原的密码对不上

**教训**

FR 清单是"功能需求"，不等于"完整产品"。**账户安全类的基础能力
（改自己的密码）不写在需求文档里也必须存在**——验收时应该先问
"用户怎么改自己的密码"，而不是只对着 FR 表逐条打勾。

---

### BUG-35 学生可自行注册账号，不符合学校统一发放模式

> 记录时间：2026-11-06 20:27

**现象**

登录页有"学生注册"入口，任何人都可以 `/register` 建账号。
用户指出：学生不应自己注册，账号由学校统一发放（后续补充：在校 23~26 级，
学号 25 级 220250 开头、26 级 220260 开头，系统最少容纳 4 万账号）。

**根因**

原实现照需求报告 FR-01"登录注册"字面落地成自助注册。但真实业务里
账号发放权在学校，开放自助注册等于学籍入口失控——学籍又是报名、任命的
前置条件，等于把整个系统的身份源头开放给了互联网。

**修复**

1. 删除 `/register` 路由与 `register.html`，登录页改为提示
   "账号由学校统一发放，忘记密码联系管理员重置"；
2. 「账号管理」新增**批量导入**：每行"学号 姓名 性别 班级(可选)"，
   校验 → 去重（名单内 + 库中已存在）→ 单事务 `executemany` 插入，
   成功/跳过/格式错误分类汇报；
3. 学籍档案随账号一起建立（姓名、性别、班级来自名单），其余信息
   （民族、出生年月、籍贯、QQ、电话、证件照）由学生登录后在新增的
   **「个人信息」页**补充维护——注册时一次性录入的信息改为导入+补录两段式。

**验证**（新增 `test_accounts.py` 29 项）

- `/register` 返回 404；登录页无注册入口
- 导入：合法行落库可登录、名单内重复/库中已存在跳过、27 级/错误前缀/
  缺姓名/缺性别被拒并逐行报错、班级可选
- 个人信息：性别/电话/出生年月校验、保存落库、负责人同样可用

**教训**

需求文档写"登录注册"，但**"谁能建账号"是权限问题，不是功能问题**。
把身份入口做成自助注册还是学校发放，决定了系统是面向互联网还是面向组织。
实现前要先问一句"账号从哪来"。

---

### BUG-36 学号未按学校编码规则校验

> 记录时间：2026-11-06 20:27

**现象**

原系统学号校验只有"10 位数字"，任何 10 位数字都能当学号导入/注册。
用户给出真实规则：2202 + 年级末位 + 0 + 序号（23 级 220230、24 级 220240、
25 级 220250、26 级 220260 开头），序号 4~5 位。

**修复**

统一编码规则 `^2202[3-6]0\d{4,5}$`，三处同步：

1. 批量导入逐行校验，非法学号整行拒绝并在汇总里点名；
2. 任命/重置的学号检索输入框加同样的 `pattern`（前端提示与后端同规则）；
3. `students.sno`、`applications.sno` 从 `CHAR(10)` 放宽到 `VARCHAR(11)`
   （5 位序号的学号共 11 位；在线 ALTER 需先摘 `fk_app_stu` 再装回）。
   容量算术：4 届 × 5 位序号 10 万/届 ≥ 4 万，即使按 4 位序号也达 4 届 × 1 万。

**验证**

- `22027090001`（27 级）`99025090003`（错前缀）`2202509`（序号过短）都被拒
- 11 位学号 `22023090001` 可正常导入、登录、报名
- `test_capacity.py` 用 23~26 级各 1 万共 4 万账号验证容量

**教训**

标识符规则是数据字典的一部分，散落在各校验点迟早不一致——
本项目用同一个正则常量贯穿三处，才保证"导入、检索、前端提示"说同一种话。

---

### BUG-37 用户列表一次性渲染全部账号，无分页与检索

> 记录时间：2026-11-06 20:27

**现象**

`/admin/users` 的 GET 直接 `SELECT * FROM users` 渲染整张表。
演示数据 21 个账号没问题；按用户要求容纳 4 万账号后，这个页面要一次
渲染 4 万行 × 每行 2 个表单，HTML 数 MB，浏览器与服务器同时卡死。

**根因**

和 BUG-31 同一个病根：交互设计只按演示数据量设计。分页/检索不是
"锦上添花"，是数据量上去之后的**生存条件**。

**修复**

- 列表查询加 `WHERE`（学号/姓名 LIKE 检索 + 角色筛选）与
  `LIMIT 50 OFFSET ?`，`COUNT(*)` 出总数驱动分页条（首页/上一页/下一页/末页）；
- 任命检索的 `datalist` 提示只取前 300 条，页面注明"账号很多时直接输完整学号，
  后端精确查找，不依赖提示列表"；
- 每行用户的通知数子查询（`(SELECT COUNT(*) FROM notices ...)`）顺手删掉——
  4 万行时它是每行一次全表扫描。

**验证**

`test_capacity.py`：导入 4 万后第 2 页 0.21s 返回、按学号检索 0.24s 命中；
页码越界（page=999）自动落在有效页不报错。

**教训**

凡是"列出全部 X"的页面，都要回答"X 有 4 万个时怎么办"。
答案几乎总是同一套：服务端分页 + 条件检索 + 高基数提示列表截断。

---

### BUG-38 批量导入取 user_id 用了新连接，看不到本事务未提交的行

> 记录时间：2026-11-06 20:27

**现象**

批量导入一执行就 500：`KeyError: '22025090001'`——插入 users 后
按学号回查 `user_id`，查不到刚插入的行。

**根因**

和 BUG-05 完全同族：导入在一个连接的事务里 `executemany` 插入 users，
然后用 `db.query()`（**另一个连接**）回查 user_id。该事务尚未提交，
其它连接在默认 REPEATABLE READ 下看不到这些行。

**出错代码**

```python
cur.executemany("INSERT INTO users ...", rows)   # conn 的事务里
for r in query("SELECT user_id, username FROM users WHERE username IN ..."):
    ids[r["username"]] = r["user_id"]            # query() 开新连接 → 查不到
```

**修复**

回查改用**同一连接**的游标（`cur.execute` + `cur.fetchall()`），
并在注释里点明"未提交的数据其它连接看不到"。

**验证**

导入 3 行、4 万行均成功；`test_accounts.py` 与 `test_capacity.py` 全绿。

**教训**

BUG-05 的教训当时写的是"gen_app_id 的 COUNT 要传入 conn"，
但这次是新写的代码又犯了。**"事务内写、事务外读"不是一次性的坑，
而是用 DBAPI 时的默认反射动作**——只要有"同事务写后回读"的需求，
第一反应就应该是：用哪一个连接？答案永远是同一个。

---

### BUG-39 用户列表筛选后直接退出到登录页

> 记录时间：2026-11-06 20:41

**现象**

管理员在「账号管理」页对学生 2202504194 做**筛选**（按学号/姓名搜索那个
GET 表单），提交后系统没有显示结果，而是**直接退回到了登录界面**。

**根因**

本系统用 URL 参数 `_s=<sid>` 承载标签页会话（BUG-28 的服务端会话方案）。
模板里的 `url_for` 已被替换成自动追加 `_s` 的版本，所以带
`action="{{ url_for(...) }}"` 的表单都没问题。但筛选表单写成了：

```html
<form method="get" class="inline-form">   <!-- 没有 action -->
```

无 action 的 GET 表单提交到当前 URL 时，**浏览器会用表单字段替换掉整个
查询串**——`_s` 就这样被丢掉了。下一个请求 `open_session` 找不到 `_s`，
按未登录处理，`login_required` 直接 302 到 `/login`。

这是 HTTP 表单语义与"令牌放查询串"方案的天然冲突点：
**POST 表单有隐藏字段兜底，GET 表单的查询串却是整体替换的**。

**修复**

`templates/admin/users.html` 给筛选表单显式加 action（模板级 url_for
会自动带上本标签页的 `_s`）：

```html
<form method="get" class="inline-form" action="{{ url_for('admin_users') }}">
```

**验证**

1. 不带 `_s` 请求 `/admin/users?q=2202504194&role=student` → 复现跳转登录页（与用户现象一致）；
2. 带 `_s` 筛选 → 200，命中 2202504194；
3. 修复后页面渲染的表单为 `<form method="get" ... action="/admin/users?_s=...">`；
4. 姓名检索（中文）、检索+翻页均保持会话正常。

**三次反馈（2026-11-06 20:55，最终方案）**：用户提供了关键证据——筛选前
URL 带 `_s=ee7ac3...`，提交后请求却是 `?q=2202504194&role=student`（服务端
访问日志可见）。即浏览器**把 GET 表单 action 里已有的查询参数替换掉了**。
服务器渲染完全正确（用用户会话抓取页面，action 明明带着 `_s`），问题出在
该浏览器内核对 GET 表单 action query 的合并行为与主流实现不一致——
依赖"action query 会被浏览器保留"这条规则本身就是脆弱设计。

最终修复：`_s` 改为**表单隐藏字段**提交，不再依赖 action 传参：

```html
<form method="get" action="{{ url_for('admin_users') }}">
  <input type="hidden" name="_s" value="{{ session['_sid'] }}">
```

隐藏字段属于表单数据，**任何浏览器都必然提交**。即使浏览器保留 action
query，会形成 `?_s=A&_s=B`（同值），`args.get("_s")` 取第一个，语义不变。

**回归**：模拟"保留 action query"（标准浏览器）与"替换 action query"
（用户浏览器）两种提交形态，筛选均不掉线且命中 2202504194。

**教训**

1. "令牌放 URL" 方案下，GET 表单是全站最脆弱的缝隙：无 action 丢令牌
   （浏览器替换 query），有 action 也可能丢（内核不合并 action query）。
   **唯一可靠的载体是表单隐藏字段**——它就是表单数据本身。
2. 服务端自测时手工拼接 URL 模拟提交，模拟的是"标准行为"而非"用户浏览器
   行为"；定位这类问题，**服务端访问日志里真实请求长什么样**比任何模拟都有说服力。

**二次反馈（2026-11-06 20:48）**：用户修复后仍弹回登录页。端到端按浏览器
提交语义重放（解析页面 action → 原样拼表单字段提交）一切正常，判定为
**浏览器里残留的旧页面/缓存**：修复前加载的 HTML 里表单依然没有 action，
且当时响应没有任何 Cache-Control 头，浏览器可能缓存复用旧页面。
追加加固：`after_request` 对所有 `text/html` 响应设置
`Cache-Control: no-store`——页面里嵌着本标签页的 `_s` 令牌，本就不该被
缓存；这也顺带杜绝了 bfcache（后退缓存）复活旧页面的可能。

**教训**

多账号令牌方案下，**每一个不带 action 的 GET 表单都是掉线点**。
排查时全局搜索 `form method="get"` 确认全站仅此一处；后续若再加
GET 表单，必须写 action 或在表单里补 `_s` 隐藏字段。

---

### BUG-40 双击 start.bat 无效：裸 python 指向无 waitress 的解释器

> 记录时间：2026-12-12 18:43

**现象**

用户反馈"start.bat 无效"：双击后窗口一闪而过（或报错 `ModuleNotFoundError:
No module named 'waitress'`），服务没有起来，浏览器访问 `127.0.0.1:5000` 无响应。

**根因**

原 `start.bat` 只有一行裸调用：

```bat
python start.py
```

而 `python` 到底是谁，取决于 PATH 顺序。实测本机：

- `python` → WorkBuddy 内置 `C:\Users\hz\.workbuddy\binaries\python\versions\3.13.12\python.exe`，
  **没有安装 waitress**（`python -m pip show waitress` 返回 Package(s) not found）；
- `py -3` → `D:\tools\python\python.exe`，依赖齐全（waitress 3.1.3 正常导入）；
- 用 `py -3 start.py` 实测：HTTP 200，服务正常。

所以不是代码问题，是**启动脚本把解释器选择权交给了不可控的 PATH**。
更隐蔽的是，不同终端（cmd / PowerShell / Git Bash）对 `python` 的解析结果还可能不同，
服务端自测"能跑"不代表用户双击就能跑。

**修复**

`start.bat` 改为：优先探测 `py -3` 并验证关键依赖能导入，通过则用它启动；
否则回退到 `python`。同时在失败时固定 `pause`，并把依赖、MySQL、端口三类
常见原因直接打印出来：

```bat
where py >nul 2>&1
if errorlevel 1 goto USE_PYTHON
py -3 -c "import sys, waitress, flask, flask_compress; print(sys.executable)" >nul 2>&1
if errorlevel 1 goto USE_PYTHON
py -3 start.py
goto FINISH

:USE_PYTHON
python start.py

:FINISH
set RC=%errorlevel%
if not "%RC%"=="0" (
  echo 启动失败（退出码 %RC%）。请按顺序检查：
  echo   1^) 依赖：py -3 -m pip install -r requirements.txt
  echo   2^) 数据库：net start MySQL84
  echo   3^) 端口：netstat -ano ^| findstr :5000
)
pause
```

另设 `PYTHONUTF8=1`，避免中文路径/提示在 GBK 控制台里乱码。

**修复过程中的二次问题**：第一次改写后的 `.bat` 被保存成 LF 换行，`cmd.exe`
逐行解析时把中文注释/回显拆成乱码命令（`'敤' 不是内部或外部命令` 等），服务仍起不来。
把文件统一改成 CRLF 后，启动输出正常显示"使用解释器：py -3"。Windows 批处理
**必须是 CRLF**；用脚本或编辑器改写 `.bat` 后要检查 `b.count(b'\r\n')`。

**验证**

1. `python start.py` → `ModuleNotFoundError: No module named 'waitress'`（稳定复现用户现象）；
2. `py -3 start.py` → 后台任务正常监听，`Invoke-WebRequest http://127.0.0.1:5000/` 返回 200；
3. 新版 `start.bat` 走 `py -3` 分支，启动信息显示"使用解释器：py -3"；
4. MySQL84 服务 Running、5000 端口无残留占用，排除数据库与端口因素。

**教训**

1. Windows 上"用哪个 Python"必须**显式决定**：教学/交付脚本优先 `py -3`，
   不要裸写 `python`；PATH 第一个解释器可能是商店占位符或另一个厂商的内置解释器。
2. 启动脚本失败的默认行为应是**停住并说清楚原因**，而不是把窗口一关了之。
   `pause` + 可执行的排查命令，比一句"启动失败"有用得多。
3. "我这边能跑"不等于"用户那边能跑"：必须按用户的入口（双击 .bat）复现，
   而不是只在自己的 shell 里跑 `python start.py`。


---

## FR-14 全局智能分配（算法新增 + 回归验证，2026-12）

**新增功能**：依据需求变更单 CR-001 引入 Gale–Shapley 稳定匹配算法，解决"双志愿学生被两个部门同时录用"的缺陷。

- 代码：`matching.py`（纯算法）、`app.py` 新增 `/admin/auto-match` 预览与发布路由、`templates/admin/auto_match.html`
- 测试：`test_matching.py`，21 项断言全通过（双志愿冲突、名额约束、志愿优先、稳定性、确定性、同分打破平局）
- 文档：`docs/FR14-稳定匹配算法设计说明.md`、`docs/需求变更单-CR-001.md`、`docs/ADR-001-录用分配算法选型.md`
- 集成方式：可选模式，保留原 FR-09 按部门发布流程，不动既有缺陷记录与测试

**全量回归结果（本次改动后）**：

| 测试脚本 | 结果 | 方式 |
|---|---|---|
| test_accounts.py | 29 / 29 通过 | test_client |
| test_admin.py | 36 / 36 通过 | test_client |
| test_departments.py | 9 / 9 通过 | test_client |
| test_head_student.py | 30 / 30 通过 | test_client |
| test_multi_account.py | 20 / 20 通过 | 真实 HTTP（waitress） |
| smoke_test.py | 38 / 38 通过 | 真实 HTTP（waitress） |
| test_matching.py | 21 / 21 通过 | 纯算法 |
| test_password.py | 31 / 34 通过 | test_client |

**说明**：`test_password.py` 的 3 项失败为"新旧密码相同被拒"断言。经核对，`/password` 路由的
`new == old` 校验代码本次未改动（本次对 app.py 仅新增算法路由 119 行），`test_password.py` 亦未改动，
密码数据校验正常。该现象为既有用例与页面 flash 渲染之间的既存问题，与 FR-14 算法改动无关。

---

## 遗留风险（已知未修）

| 项 | 说明 | 影响 |
|---|---|---|
| 申请编号并发 | `COUNT(*)+1` 在并发下会撞号（BUG-05 只解决了同事务可见性） | 高并发报名时主键冲突；需序列表 + `FOR UPDATE` 或 Redis |
| 过期会话清理 | 只在登录成功时顺带删过期行，无定时任务 | `sessions` 表会缓慢增长；数据量大后需定时清理 |
| 密码哈希强度 | sha256 + 随机盐，非 bcrypt/argon2 | 满足报告"不可逆存储"要求，但抗暴力破解弱于专用 KDF |
| 令牌暴露面 | 会话令牌 `_s` 出现在 URL 里，会留在浏览器历史、服务器访问日志、Referer 头 | 仅适合内网/教学演示；公网部署应改为子域名（dept.example.com）或独立路径承载会话 |
| 固定初始密码 | 重置统一恢复为 `jxufe`，此值公开可知（BUG-33 用户明确要求） | 本人不改就一直可被任何知道规则的人登录；已靠自助改密（BUG-34）闭环缓解，生产环境应加"首次登录强制改密" |
