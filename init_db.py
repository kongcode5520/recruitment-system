# -*- coding: utf-8 -*-
"""一键初始化：建库建表 + 灌演示数据。

用法：python init_db.py
"""
import pymysql
from pymysql.constants import CLIENT

from config import DB_CONFIG, BASE_DIR
import os


def create_schema():
    # 1. 建库（若不存在）
    conn = pymysql.connect(**{k: v for k, v in DB_CONFIG.items() if k != "database"},
                           autocommit=True)
    with conn.cursor() as cur:
        cur.execute(
            "CREATE DATABASE IF NOT EXISTS recruitment "
            "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    conn.close()

    # 2. 执行建表脚本（多语句模式一次性执行，脚本内的 -- 注释由 MySQL 自行处理）
    sql_path = os.path.join(BASE_DIR, "schema_mysql.sql")
    with open(sql_path, encoding="utf-8") as f:
        sql = f.read()
    conn = pymysql.connect(**DB_CONFIG, client_flag=CLIENT.MULTI_STATEMENTS,
                           autocommit=True)
    with conn.cursor() as cur:
        cur.execute(sql)
        while cur.nextset():
            pass
    conn.close()
    print("建库建表完成：recruitment")


if __name__ == "__main__":
    create_schema()
    import seed
    seed.main()
