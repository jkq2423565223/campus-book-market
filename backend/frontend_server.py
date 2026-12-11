"""独立前端服务器（可选，用于演示标准的前后端分离部署）

后端：PyCharm 运行 run.py             -> http://localhost:5000  只提供 /api/* JSON 接口
前端：python frontend_server.py       -> http://localhost:8080  只提供静态页面

两个进程、两个端口、两台机器都可以，前端通过 HTTP + JSON + JWT 与后端通信，
这就是教科书意义上的「前后端分离」。common.js 会自动探测端口并指向 5000，
前端代码一行都不用改。

如果后端不在同一台机器，在 static/index.html 与 static/app.html 的 <head> 里
（在引入 common.js 之前）加一行即可：
    <script>window.CUSTOM_API_BASE = "http://后端IP:5000";</script>

不运行本脚本也可以：直接用 Flask 的 http://localhost:5000/static/index.html，
那是「同源部署」，架构上仍是前后端分离，只是页面和接口由同一个进程托管。
"""

import os
import socket
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("FRONTEND_PORT", "8080"))
HOST = os.environ.get("FRONTEND_HOST", "0.0.0.0")


class FrontendHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # 根目录设为 backend/，这样 /static/... 与 Flask 的 URL 完全一致
        super().__init__(*args, directory=BASE, **kwargs)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.path = "/static/index.html"
        return super().do_GET()

    def end_headers(self):
        # 前端改动刷新即可生效，避免浏览器缓存旧脚本
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def lan_ip():
    """取本机在局域网中的 IP（用于打印可分享给同学的地址）"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    ip = lan_ip()
    print("=" * 62)
    print("  前端独立服务器已启动（与后端 5000 分离）")
    print("  本机访问 : http://localhost:%d/" % PORT)
    print("  局域网   : http://%s:%d/   <- 发给同学" % (ip, PORT))
    print("  后端接口 : http://%s:5000/api/  (需先运行 run.py)" % ip)
    print("=" * 62)
    ThreadingHTTPServer((HOST, PORT), FrontendHandler).serve_forever()
