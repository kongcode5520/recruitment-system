# -*- coding: utf-8 -*-
"""全局配置：数据库连接、上传目录等。"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------- 数据库配置（MySQL） ----------
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "your_mysql_password",
    "database": "recruitment",
    "charset": "utf8mb4",
}

# 照片上传目录
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 会话密钥（Flask 签名用，演示环境固定即可）
SECRET_KEY = "recruitment-demo-2026"

# 上传照片允许的扩展名
PHOTO_EXTS = {".jpg", ".jpeg", ".png"}

# 管理员"重置密码"统一恢复到的初始密码（用户要求固定值，而非随机数）。
# 重置后由管理员转告本人；本人应尽快登录并自行修改密码。
INITIAL_PASSWORD = "jxufe"
