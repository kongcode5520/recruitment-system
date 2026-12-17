# -*- coding: utf-8 -*-
"""生产模式启动：waitress 多线程服务器。

为什么不用 `python app.py`：
    Flask 内置服务器（werkzeug）是**单线程**的。只要有一个人请求很慢
    （网络差、上传照片、打开 4 万人的账号列表），后面所有人的请求都得排队，
    一个人就能把全站拖住。waitress 用线程池并发处理，慢请求不再阻塞他人。

线程数怎么定：
    页面平均响应约 0.2 秒，16 个线程理论上限约 80 请求/秒；
    本系统"最多 100 人/分钟"（约 1.7 请求/秒）的负载下余量极大，
    即使突发也远不会排队。

用法：
    双击 start.bat，或命令行 python start.py
    浏览器访问 http://127.0.0.1:5000
局域网访问：
    host 用 0.0.0.0 表示监听所有网卡，同网段同学可通过
    http://<本机IP>:5000 访问（首次运行 Windows 会弹防火墙提示，选允许）。
"""
from waitress import serve

from app import app

if __name__ == "__main__":
    print("招新管理系统启动中……")
    print("本机访问：http://127.0.0.1:5000")
    print("按 Ctrl+C 停止服务")
    serve(app, host="0.0.0.0", port=5000, threads=16)
