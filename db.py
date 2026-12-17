# -*- coding: utf-8 -*-
"""数据库访问层：统一封装 MySQL 连接与查询。

设计说明：
- 所有 SQL 使用 %s 占位符，参数一律走参数化查询（防 SQL 注入，这是
  "用户输入永远不可信"在数据库层面的落地）。
- query() 只读，execute() 写入并提交。写操作涉及多张表时调用方需
  传入 conn 手动控制事务（见 app.py 中报名、录用等函数）。
"""
import pymysql
from pymysql.cursors import DictCursor
from config import DB_CONFIG


def get_conn(with_db=True):
    """获取数据库连接；返回 DictCursor 版本，取出的行是字典，可读性更好。"""
    cfg = dict(DB_CONFIG)
    if not with_db:
        cfg.pop("database")
    return pymysql.connect(
        **cfg,
        autocommit=False,
        cursorclass=DictCursor,
    )


def query(sql, params=None, one=False):
    """执行 SELECT，返回 list[dict]；one=True 时返回单条 dict 或 None。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            rows = cur.fetchall()
        return (rows[0] if rows else None) if one else rows
    finally:
        conn.close()


def execute(sql, params=None, conn=None):
    """执行 INSERT/UPDATE/DELETE。

    conn=None 时：独立事务，自动提交，返回 lastrowid。
    conn=xxx 时：加入调用方的事务，不提交、不关闭，由调用方统一管理——
    这是为了让"多表写入"保持原子性（要么全成功，要么全回滚）。
    """
    own = conn is None
    if own:
        conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            affected = cur.rowcount
            last_id = cur.lastrowid
        if own:
            conn.commit()
        return last_id, affected
    except Exception:
        if own:
            conn.rollback()
        raise
    finally:
        if own:
            conn.close()
