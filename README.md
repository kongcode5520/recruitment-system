# 校园部门招新管理系统

依据《校园部门招新管理系统需求分析报告（调研版）》实现的可运行系统。
技术栈：Python 3 + Flask + MySQL 8（InnoDB / utf8mb4），服务端渲染页面，无前端构建步骤。

## 一、快速开始

### 环境要求（先补齐再运行）

- **Python 3**：建议 3.10 及以上（本机验证环境为 3.13），安装时勾选 “Add Python to PATH”。
- **MySQL 8**：需先安装并启动服务（Windows 下 `net start MySQL84`，服务名以本机为准），并知道 root 口令。
- **依赖**：Flask / Flask-Compress / PyMySQL / waitress 由 `requirements.txt` 统一管理，下一步用 pip 一次装齐，不用手动逐个装。
- 无需 Node.js、无需前端构建，页面是服务端渲染的。

### 运行步骤

```bash
cd 招新管理系统
python -m pip install -r requirements.txt   # 首次运行
python init_db.py                            # 首次运行：建库建表 + 灌演示数据
py -3 start.py                               # 启动（waitress 多线程），或双击 start.bat（脚本自动优先 py -3）
```

**首次运行前先改数据库密码，再建库，最后启动服务：**

1. 打开 `config.py`，把 `DB_CONFIG` 里的 `"password": "your_mysql_password"` 改成你自己 MySQL 的 root 口令。这一步不做，后面会报 `1045 Access denied`。若想连非本机数据库，同一处把 `host` / `port` / `user` 一并改掉。
2. 执行 `python init_db.py`：脚本会自动创建 `recruitment` 库、11 张表和全部演示数据（库表不存在时是 `IF NOT EXISTS`，重复执行不会删表，但会重新灌演示数据）。漏掉这步直接启动会报 `1049 Unknown database` 或 `1146 Table doesn't exist`。**不需要手动建库。**
3. 执行 `py -3 start.py` 启动。前提是 MySQL 服务已启动。

浏览器打开 <http://127.0.0.1:5000>。`start.py` 监听 `0.0.0.0`，同一局域网内
其他电脑可用 `http://<本机IP>:5000` 访问（首次运行 Windows 会弹防火墙提示，选允许）。

**为什么不直接用 `python app.py`**：Flask 内置服务器是单线程的，只要有一个慢请求
（网络差、上传照片、打开大列表）就会阻塞后面所有人。`start.py` 用 waitress 线程池
（16 线程）并发处理，`python app.py` 仅保留作本机调试。

**带宽与压缩**：已启用 gzip（Flask-Compress），账号管理页 80KB → 6.7KB（省 92%），
1~3M 带宽即可支撑数百人日常访问；页面统一带 `Cache-Control: no-store`，避免缓存
旧页面导致会话令牌错乱。

数据库连接配置在 `config.py`（默认 127.0.0.1:3306，root / 本机 MySQL 密码，库名 recruitment）。
若只想重置演示数据：`python seed.py`（会清空业务表后重建）。

## 二、演示账号

**权限模型：部门负责人本身就是学生**，只是多了"管理本部门招新"的权限。负责人用学号登录，
有完整学籍，既能进负责人工作台，也能用学生端报名其他部门、查看自己的申请与通知。
学生能力是基础能力，负责人继承它；管理员是独立的系统账号，无学籍。

**账号体系：学生账号由学校统一发放，不在系统内自行注册。**
学号编码规则：`2202 + 年级末位 + 0 + 序号`，在校为 23~26 级，即 23 级 220230xxxx、
24 级 220240xxxx、25 级 220250xxxx、26 级 220260xxxx（如 2202504194）。
序号 4~5 位（每届 1 万~10 万），全系统容量 4 万以上；管理员在「账号管理」粘贴名单批量导入，
初始密码统一为 `jxufe`，学生登录后在右上角「修改密码」自助更换，并在「个人信息」补充档案。

| 角色 | 账号 | 密码 | 说明 |
|---|---|---|---|
| 系统管理员 | `admin` | `jxufe` | 部门档案、批次、账号、统计报表（无学生端） |
| 部门负责人 | `2202500001`~`2202500004` | `jxufe` | 依次为宣传部、学习部、文艺部、体育部；同时是学生 |
| 学生 | `2202500005`~`2202500010`、`2202600001`~`2202600010` | `jxufe` | 25 级与 26 级各 10 人 |

演示数据已覆盖：待审核、审核通过、审核不通过、已安排面试、已面试五种状态，
以及一条已完成评分的宣传部申请（可直接去「录用决策」体验排名与名额匹配）。

用 `2026010001` 登录可以一次看到两套界面：右上角既进负责人工作台，也能点「我的申请」
看到自己作为学生报名文艺部的记录——这正是"负责人也是学生"的直观体现。

## 三、多账号同时登录（同一设备）

同一浏览器开多个标签页，可以分别登录管理员、负责人、学生，**互不顶号**：

1. 标签页 A 打开 http://127.0.0.1:5000 登录 `admin`；
2. 标签页 B 同地址打开 → 会看到登录页（不会自动变成 A 的身份）→ 登录 `head01`；
3. 回到标签页 A，仍然是管理员身份，可以正常管理；标签页 B 是负责人身份。

实现方式：

- 登录态存 MySQL 的 `sessions` 表，**身份只认 URL 里的 `_s` 令牌**，不使用 Cookie；
- 令牌由**服务端在渲染时注入**到每个链接与表单 action（`app.py` 里对模板环境替换了 `url_for`），
  页面不依赖任何前端脚本；
- 302 跳转（登录、提交表单）由 `after_request` 补 `_s`，保证跳转后不掉身份；
- 登录时生成新令牌，第二个账号不会覆盖第一个；退出登录只销毁当前标签页的会话。

使用要点：

- **刷新页面不会掉线**（地址栏里的 `_s` 还在）；
- **新开标签页必须重新登录**——这是有意的：它拿不到别人的令牌，也就不会串号；
- 直接在地址栏输入裸地址（如 `/admin`）会进登录页，而不是"沿用上一个账号"；
- 想复制某个标签页的身份，把带 `_s=...` 的完整地址复制到新标签页即可。
- 令牌出现在 URL 里，会留在浏览器历史与服务器日志中，**仅适合内网/教学环境**；公网部署应改为
  子域名或独立路径承载会话。

## 四、目录结构

```
招新管理系统/
├── app.py              # 全部路由：三类角色的页面与业务操作
├── db.py               # 数据库访问层（参数化查询、事务）
├── common.py           # 密码哈希、申请编号生成、状态字典、通知
├── session_store.py    # 服务端会话（支持多标签页多账号同时在线）
├── config.py           # 数据库连接等配置
├── schema_mysql.sql    # 建表脚本（D1~D7 + 用户/批次/通知/会话，含主键/外键/CHECK）
├── init_db.py          # 建库建表 + 调用 seed.py
├── seed.py             # 演示数据
├── smoke_test.py       # 端到端冒烟测试（38 项，含面试页查看简历）
├── test_multi_account.py  # 多账号同时在线测试（20 项）
├── test_departments.py  # 部门信息维护测试（9 项：简介不被改名冲掉、可修改、重名拦截）
├── test_admin.py       # 管理员功能测试（36 项：批次管理、按学号任命/重置为初始密码 jxufe）
├── test_password.py    # 自助修改密码测试（34 项：三道校验、旧密码失效、三角色通用）
├── test_head_student.py # 负责人即学生模型测试（30 项：双端可用、报名限制、撤权降级）
├── test_accounts.py    # 账号体系测试（29 项：无自助注册、批量导入、检索分页、个人信息）
├── test_capacity.py    # 容量测试（8 项：导入 4 万账号、分页/检索性能、清理复原）
├── BUGS.md             # 缺陷记录：38 条真实 bug（含记录时间/现象/根因/出错代码/修复/教训）
├── templates/          # Jinja2 模板（student/ head/ admin/ 三组）
├── static/style.css    # 样式
└── uploads/            # 学生证件照
```

## 四、功能与需求报告对照

| 报告条目 | 实现位置 |
|---|---|
| FR-01 登录 | `/login` 登录（账号由学校批量导入，`/register` 已移除）；`/password` 自助改密；`/student/profile` 个人信息维护；密码 sha256+盐存储 |
| FR-02 部门维护 | `/admin/departments` 增改、指定负责人 |
| FR-03 计划管理 / 批次控制 | `/head/plans` 发布/停止；`/admin/batch` 批次新建/改名/删除/开启关闭（同时只开一个；批次下有计划时不可删） |
| FR-04 招新信息浏览 | `/student` 仅显示"已发布 + 批次开启"的计划与倒计时状态 |
| FR-05 在线报名（双志愿） | `/student/apply`，第一/第二志愿各生成一条申请，返回受理回执编号 |
| FR-06 报名审核 | `/head/review/<plan_id>`，不通过必须填原因，已审核不可改 |
| FR-07 面试安排 | `/head/interview`，多轮次递增，学生收到面试通知 |
| FR-08 评分录入 | 同上页，0~100 校验，同一面试官同轮不可重复提交 |
| FR-09 录用决策 | `/head/recruit/<plan_id>` 按平均分排名 → 名额匹配 → 确认公示 |
| FR-10 结果查询与通知 | `/student/my` `/student/publicity` `/student/notices` |
| FR-11 统计报表 | `/admin` 按部门统计报名数、通过率、面试人数、录用数 |
| FR-12 账号权限 | `/admin/users` **一个检索框按学号完成任命 / 调整部门 / 撤销权限 / 重置密码**（重置统一恢复为初始密码 `jxufe`，管理员不可指定）；所有角色可在右上角「修改密码」自助改密 |
| **FR-14 全局智能分配（算法）** | `/admin/auto-match` 管理员触发的全局稳定匹配：解决双志愿重复录用，保证每人至多一部门、名额不超、匹配稳定；**可选模式**，不影响 FR-09 按部门发布 |

## 五、关键约束的落地方式（对应报告第四章）

1. **报名三重校验**：`app.py::_check_apply` — 学籍存在 / 处于报名窗口 / 未重复报名（另有数据库唯一约束 `uk_sno_plan` 兜底）；第四条"负责人不得报自己负责的部门"防止自己审自己。
2. **状态单向流转**：`common.py::ALLOWED_TRANSITIONS` 白名单，任何更新前先校验；`apps.status` 另有 `CHECK (status BETWEEN 0 AND 5)`。
3. **评分约束**：接口层 0~100 校验 + `CHECK (score BETWEEN 0 AND 100)`，唯一键 `uk_score` 防重复提交。
4. **不得超录**：录用发布时按 `quota` 截断，并在事务提交前断言 `拟录用人数 <= 名额`。
5. **密码安全**：只存 `sha256(salt+password)`，不存明文；登录比对摘要。
6. **可追溯**：申请的 `review_by/review_time`、结果的 `confirmed_by`、评分的 `interviewer/score_time` 全程留痕。
7. **角色隔离**：路由级 `login_required(role)` + 数据级归属校验（负责人只能操作 `dept_id` 等于本部门的计划/申请）。
   角色之间是**继承**关系（`ROLE_INHERIT`）：`student` 允许 `student` 与 `head`，因此负责人天然拥有全部学生功能；
   `admin` 不继承学生能力。角色每次请求从库里读取，权限调整即时生效。

## 六、数据库表与数据字典对应

| 数据存储 | 表名 |
|---|---|
| D1 学生信息表 | `students` |
| D2 部门信息表 | `departments` |
| D3 招新计划表 | `plans` |
| D4 报名申请表 | `applications` |
| D5 面试安排表 | `interviews` |
| D6 面试评分表 | `scores` |
| D7 录用结果表 | `results` |
| 补充：账号 / 批次 / 通知 / 会话 | `users` / `batches` / `notices` / `sessions` |

### FR-14 稳定匹配算法（加分项）

针对"双志愿学生被两个部门重复录用"的真实缺陷，引入 **Gale–Shapley 延迟接受算法**
（2012 年诺贝尔经济学奖成果）做全局一次性分配：学生按志愿顺序提议、部门按综合评分择优。

- 算法实现：`matching.py`（纯函数，无外部依赖）
- 单元测试：`python test_matching.py`（21 项断言，含稳定性 / 名额 / 志愿优先验证）
- 设计文档：`docs/FR14-稳定匹配算法设计说明.md`、`docs/需求变更单-CR-001.md`、`docs/ADR-001-录用分配算法选型.md`
- 使用：管理员导航「智能分配」→ 预览算法自检（阻塞对=0、名额无超限）→ 确认发布

## 七、自测

```bash
python start.py            # 另开一个终端（或 python app.py 调试）
python smoke_test.py      # 38 项：三角色全流程 + 越权校验 + 面试页查看简历
python test_multi_account.py  # 20 项：同一浏览器双账号同时在线、互不串号
python test_departments.py    # 9 项：部门改名不丢简介、简介可改、重名拦截
python test_admin.py          # 36 项：批次改名/删除、按学号任命与重置为初始密码
python test_password.py       # 34 项：自助修改密码的三道校验与生效验证
python test_head_student.py   # 30 项：负责人同时有学生端、不能报自己部门、撤权降回学生
python test_accounts.py       # 29 项：学校统一发账号、批量导入校验、检索分页、个人信息
python test_capacity.py       # 8 项：4 万账号导入与分页/检索性能（约 15 秒）
```

## 八、常见问题

- **启动报 1049 Unknown database / 1146 Table doesn't exist**：首次运行漏了建库这步，先执行 `python init_db.py`（自动建库建表并灌演示数据），再启动服务。
- **启动报 1045 Access denied**：`config.py` 里 `DB_CONFIG["password"]` 还是占位符 `your_mysql_password`，没改成自己 MySQL 的 root 口令（改完需重跑一次 `init_db.py` 或重启服务）。
- **启动报 2003 Can't connect**：MySQL 服务未启动，`net start MySQL84`。
- **中文乱码**：库与连接均为 `utf8mb4`；Windows 下终端输出建议 `set PYTHONUTF8=1`。
- **双击 `start.bat` 闪退 / 报 `ModuleNotFoundError: waitress`**：脚本已改为优先用 `py -3`（指向装好依赖的解释器）。若仍失败，在窗口里执行 `py -3 -m pip install -r requirements.txt`；不要裸用 `python`，本机 `python` 可能指向未装依赖的内置解释器。
- **想清空重来**：`python seed.py`（只重建演示数据），或 `python init_db.py`（重建库表）。
