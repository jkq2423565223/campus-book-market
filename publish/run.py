import os
import socket

from app import create_app
from app.extensions import db
from app.models import Category
from sqlalchemy import text

app = create_app()

# 首次启动自动建表（确保已先用 Navicat/SQL 创建 campus_book_db 库）
with app.app_context():
    db.create_all()
    # SQLite 不支持通过 create_all 给已有表加列，这里手动补齐管理员字段（已存在则忽略）
    try:
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE user ADD COLUMN is_admin BOOLEAN DEFAULT 0"))
    except Exception:
        pass  # 列已存在时忽略
    # 初始化演示用分类（仅在分类表为空时插入）
    if Category.query.count() == 0:
        seeds = [
            ("教材课本", None, 1),
            ("考研考公", None, 2),
            ("文学小说", None, 3),
            ("计算机/编程", None, 4),
            ("外语学习", None, 5),
            ("其他闲置", None, 6),
        ]
        for name, parent_id, sort in seeds:
            db.session.add(Category(name=name, parent_id=parent_id, sort=sort))
        db.session.commit()

def lan_ip():
    """取本机局域网 IP，用于打印可分享给同学的地址"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    # PyCharm 里右键运行本文件即可。
    # 默认监听 0.0.0.0 -> 同一 WiFi / 局域网里的其他电脑可直接访问。
    HOST = os.environ.get("HOST", "0.0.0.0")
    PORT = int(os.environ.get("PORT", "5000"))

    # 安全：对外开放时绝不启用 Werkzeug 在线调试器（它相当于一个可执行代码的
    # 控制台，局域网里任何人都能用）。only 127.0.0.1 + FLASK_DEBUG=1 时才开。
    # use_reloader=True 仍然保留：改完代码会自动重启，不用手动停服务。
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1" and HOST in ("127.0.0.1", "localhost")
    # 云端部署会注入 PORT：沙箱里不开 reloader，避免派生子进程干扰端口监听
    DEPLOYED = bool(os.environ.get("PORT"))

    # reloader 会再启一个子进程，只在父进程打印一次
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        ip = lan_ip()
        print("=" * 66)
        print("  校园二手书交易平台 已启动")
        print("  本机访问 : http://localhost:%d/" % PORT)
        print("  局域网   : http://%s:%d/   <- 发给同学（需连同一 WiFi）" % (ip, PORT))
        print("  调试模式 : %s" % ("开启" if DEBUG else "关闭（对外安全）"))
        print("=" * 66)

    app.run(host=HOST, port=PORT, debug=DEBUG, use_reloader=not DEPLOYED, threaded=True)
