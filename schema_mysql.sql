-- =============================================================
-- 校园部门招新管理系统 - MySQL 建表脚本（对应需求报告数据字典 D1~D7）
-- 执行方式：mysql -uroot -p < schema_mysql.sql
-- 库：recruitment（utf8mb4）
-- =============================================================
CREATE DATABASE IF NOT EXISTS recruitment DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE recruitment;

-- 部门信息表（D2 部门信息表）—— 先建，users 表要引用它
CREATE TABLE IF NOT EXISTS departments (
  dept_id      CHAR(4)     PRIMARY KEY COMMENT '部门编号 D001~D999',
  dept_name    VARCHAR(30) NOT NULL UNIQUE,
  dept_type    VARCHAR(20) NULL COMMENT '部门类型',
  intro        VARCHAR(500) NULL COMMENT '部门简介',
  head_user_id INT         NULL COMMENT '负责人'
) COMMENT 'D2 部门信息表';

-- 用户账号表（三类角色统一存放，学生用学号登录，负责人/管理员用账号登录）
-- 密码不存明文：存 sha256(salt + password) 摘要 + 随机盐（对应报告安全性要求1）
CREATE TABLE IF NOT EXISTS users (
  user_id   INT AUTO_INCREMENT PRIMARY KEY,
  username  VARCHAR(20)  NOT NULL UNIQUE COMMENT '登录名：学生=学号',
  pwd_hash  CHAR(64)     NOT NULL COMMENT 'sha256 摘要',
  salt      CHAR(16)     NOT NULL COMMENT '随机盐',
  role      ENUM('student','head','admin') NOT NULL COMMENT '角色',
  real_name VARCHAR(20)  NOT NULL COMMENT '姓名',
  dept_id   CHAR(4)      NULL COMMENT '负责人所属部门',
  CONSTRAINT fk_user_dept FOREIGN KEY (dept_id) REFERENCES departments(dept_id)
) COMMENT '用户账号表';

-- 学生信息表（D1 学生信息表，字段依据附录A纸质报名表）
-- 学号由学校统一编码：2202 + 年级末位(3~6，对应23~26级) + 0 + 序号(4~5位)，
-- 如 2202504194。四届在校生各 1 万~10 万序号，满足"同时容纳 4 万账号"。
CREATE TABLE IF NOT EXISTS students (
  sno        VARCHAR(11) PRIMARY KEY COMMENT '学号 220230~220260 开头',
  user_id    INT         NOT NULL UNIQUE,
  name       VARCHAR(20) NOT NULL,
  gender     ENUM('男','女') NOT NULL COMMENT '性别限于男/女（用户定义完整性）',
  ethnicity  VARCHAR(20)  NULL COMMENT '民族',
  birth      DATE         NULL COMMENT '出生年月',
  hometown   VARCHAR(50)  NULL COMMENT '籍贯',
  class_name VARCHAR(30)  NULL COMMENT '班级',
  qq         VARCHAR(15)  NULL,
  phone      VARCHAR(15)  NULL,
  photo      VARCHAR(200) NULL COMMENT '证件照文件名',
  CONSTRAINT fk_stu_user FOREIGN KEY (user_id) REFERENCES users(user_id)
) COMMENT 'D1 学生信息表';

-- 招新批次表（管理员控制批次开启/关闭，FR-03）
CREATE TABLE IF NOT EXISTS batches (
  batch_id   INT AUTO_INCREMENT PRIMARY KEY,
  batch_name VARCHAR(50) NOT NULL,
  status     ENUM('开启','关闭') NOT NULL DEFAULT '开启'
) COMMENT '招新批次表';

-- 招新计划表（D3 招新计划表）
CREATE TABLE IF NOT EXISTS plans (
  plan_id    INT AUTO_INCREMENT PRIMARY KEY,
  dept_id    CHAR(4) NOT NULL,
  batch_id   INT     NOT NULL,
  start_time DATETIME NOT NULL COMMENT '报名开始时间',
  end_time   DATETIME NOT NULL COMMENT '报名截止时间',
  quota      INT NOT NULL COMMENT '计划人数 1~50',
  status     ENUM('草稿','已发布','已停止') NOT NULL DEFAULT '草稿',
  created_by INT NULL,
  CONSTRAINT fk_plan_dept  FOREIGN KEY (dept_id)  REFERENCES departments(dept_id),
  CONSTRAINT fk_plan_batch FOREIGN KEY (batch_id) REFERENCES batches(batch_id),
  CONSTRAINT chk_quota  CHECK (quota BETWEEN 1 AND 50),
  CONSTRAINT chk_window CHECK (end_time > start_time) -- 截止须晚于开始（用户定义完整性）
) COMMENT 'D3 招新计划表';

-- 报名申请表（D4 报名申请表，核心存储；支持双志愿：每志愿一条记录）
CREATE TABLE IF NOT EXISTS applications (
  app_id        CHAR(14) PRIMARY KEY COMMENT '申请编号：年份4+部门4+流水6',
  sno           VARCHAR(11) NOT NULL COMMENT '学号',
  plan_id       INT      NOT NULL,
  preference    INT NOT NULL COMMENT '志愿次序 1/2',
  reason        VARCHAR(300) NULL COMMENT '选择该部门的原因',
  intro         VARCHAR(500) NULL COMMENT '个人简介',
  submit_time   DATETIME NOT NULL,
  status        TINYINT NOT NULL DEFAULT 0 COMMENT '0待审核 1通过 2不通过 3已安排面试 4已面试 5终态',
  review_by     INT NULL COMMENT '审核人',
  review_time   DATETIME NULL,
  review_reason VARCHAR(200) NULL COMMENT '不通过原因',
  CONSTRAINT uk_sno_plan UNIQUE (sno, plan_id) COMMENT '防止重复报名',
  CONSTRAINT fk_app_stu  FOREIGN KEY (sno)     REFERENCES students(sno),
  CONSTRAINT fk_app_plan FOREIGN KEY (plan_id) REFERENCES plans(plan_id),
  CONSTRAINT chk_pref   CHECK (preference IN (1, 2)),
  CONSTRAINT chk_status CHECK (status BETWEEN 0 AND 5)
) COMMENT 'D4 报名申请表';

-- 面试安排表（D5 面试安排表；同一申请可多轮，轮次递增）
CREATE TABLE IF NOT EXISTS interviews (
  interview_id  INT AUTO_INCREMENT PRIMARY KEY,
  app_id        CHAR(14) NOT NULL,
  round_no      INT NOT NULL COMMENT '面试轮次，第1轮=1',
  interview_time DATETIME NOT NULL,
  location      VARCHAR(50) NOT NULL,
  interviewer   INT NOT NULL COMMENT '面试官 users.user_id',
  created_by    INT NULL,
  CONSTRAINT uk_interview UNIQUE (app_id, round_no, interviewer),
  CONSTRAINT fk_iv_app FOREIGN KEY (app_id) REFERENCES applications(app_id)
) COMMENT 'D5 面试安排表';

-- 面试评分表（D6 面试评分表；评分0~100，同一面试官不可重复提交）
CREATE TABLE IF NOT EXISTS scores (
  score_id    INT AUTO_INCREMENT PRIMARY KEY,
  app_id      CHAR(14) NOT NULL,
  round_no    INT NOT NULL,
  interviewer INT NOT NULL,
  score       INT NOT NULL COMMENT '百分制 0~100',
  comment     VARCHAR(300) NULL COMMENT '评语',
  score_time  DATETIME NOT NULL,
  CONSTRAINT uk_score UNIQUE (app_id, round_no, interviewer),
  CONSTRAINT fk_sc_app FOREIGN KEY (app_id) REFERENCES applications(app_id),
  CONSTRAINT chk_score CHECK (score BETWEEN 0 AND 100)
) COMMENT 'D6 面试评分表';

-- 录用结果表（D7 录用结果表）
CREATE TABLE IF NOT EXISTS results (
  result_id      INT AUTO_INCREMENT PRIMARY KEY,
  app_id         CHAR(14) NOT NULL UNIQUE,
  conclusion     ENUM('拟录用','未录用') NOT NULL,
  published_time DATETIME NOT NULL COMMENT '公示时间',
  confirmed_by   INT COMMENT '确认人（可追溯）',
  CONSTRAINT fk_rs_app FOREIGN KEY (app_id) REFERENCES applications(app_id)
) COMMENT 'D7 录用结果表';

-- 会话表（服务端会话，支持同一浏览器多标签页各自登录不同账号）
-- Flask 默认把登录态放在 Cookie 里，Cookie 按域名共享，第二个账号登录会覆盖第一个；
-- 改存服务端后，每个标签页用自己的 sid（通过 URL 的 _s 参数携带）互不干扰。
CREATE TABLE IF NOT EXISTS sessions (
  sid          CHAR(32) PRIMARY KEY COMMENT '会话令牌',
  data         TEXT NOT NULL COMMENT '会话数据（JSON）',
  expires_time DATETIME NOT NULL COMMENT '过期时间'
) COMMENT '会话表';

-- 消息通知表（FR-10 关键节点推送：报名回执/审核结论/面试安排/录用通知）
CREATE TABLE IF NOT EXISTS notices (
  notice_id    INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT NOT NULL,
  title        VARCHAR(100) NOT NULL,
  content      VARCHAR(500) NOT NULL,
  created_time DATETIME NOT NULL,
  is_read      TINYINT DEFAULT 0,
  CONSTRAINT fk_nt_user FOREIGN KEY (user_id) REFERENCES users(user_id)
) COMMENT '消息通知表';
