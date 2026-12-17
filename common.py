# -*- coding: utf-8 -*-
"""公共工具：密码哈希、申请编号生成、状态字典。"""
import hashlib
import secrets
from datetime import datetime

from db import get_conn, query

# 申请状态（需求报告数据字典"申请状态"词条）
STATUS_MAP = {
    0: "待审核",
    1: "审核通过",
    2: "审核不通过",
    3: "已安排面试",
    4: "已面试",
    5: "已出结果",
}

# 允许的状态流转（处理要求2：单向流转，不允许跳过或逆序）
# 0→1/2 审核；1→3 安排面试；3→4 录评分；4→3 再安排下一轮；4→5 发布录用结果
ALLOWED_TRANSITIONS = {
    0: {1, 2},
    1: {3},
    3: {4},
    4: {3, 5},
}


def hash_password(password: str, salt: str = None):
    """sha256(salt+password)。返回 (hash, salt)。密码不落明文。"""
    salt = salt or secrets.token_hex(8)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return digest, salt


def verify_password(password: str, pwd_hash: str, salt: str) -> bool:
    return hash_password(password, salt)[0] == pwd_hash


def gen_app_id(dept_id: str, conn=None, now=None) -> str:
    """生成申请编号：前4位年份 + 部门编号(4位) + 当批流水号(6位)，共14位。

    流水号按"同部门同年已生成数量"递增。conn 传入时在同一事务内计数，
    保证同一事务内连续生成的编号不重复。演示场景并发低，用 COUNT 即可；
    若真要扛报名高峰（报告性能需求：200人并发），应换成数据库序列表加
    行锁（SELECT ... FOR UPDATE）或 Redis 自增，避免两个请求读到同一个 COUNT。
    """
    now = now or datetime.now()
    prefix = f"{now.year}{dept_id}"        # 例：2026D001，共8位
    sql = "SELECT COUNT(*) AS n FROM applications WHERE app_id LIKE %s"
    params = (prefix + "%",)
    if conn is not None:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            n = cur.fetchone()["n"]
    else:
        n = query(sql, params, one=True)["n"]
    return prefix + f"{n + 1:06d}"  # 补零到6位


def now_str() -> str:
    """统一的当前时间字符串，格式与 DATETIME 一致。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def notify(conn, user_id: int, title: str, content: str):
    """写一条站内通知。conn 由调用方传入，与业务写入同事务。"""
    from db import execute
    execute(
        "INSERT INTO notices (user_id, title, content, created_time) VALUES (%s,%s,%s,%s)",
        (user_id, title, content, now_str()),
        conn=conn,
    )
