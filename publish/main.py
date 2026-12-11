"""云端发布入口。

在线发布平台对 Python 项目默认执行 `python main.py`，而本项目原本的
入口是 run.py。这里补一层薄封装：复用 run.py 中已完成的建表、字段迁移与
分类播种，再按平台注入的 PORT 绑定 0.0.0.0 启动。

本机开发仍照旧在 PyCharm 里右键运行 run.py，不受影响。
"""
import os

from run import app  # noqa: F401  执行 run.py 顶层的 create_app / create_all

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        use_reloader=False,
        threaded=True,
    )
