import os

from flask import Flask, jsonify, redirect, request
from sqlalchemy import inspect, text

from app.config import Config
from app.extensions import db, jwt
from app.api.auth import auth_bp
from app.api.books import books_bp
from app.api.upload import upload_bp
from app.api.verify import verify_bp
from app.api.trade import trade_bp
from app.api.message import message_bp
from app.api.favorite import favorite_bp
from app.api.stats import stats_bp
from app.api.admin import admin_bp
from app.api.review import review_bp
from app.api.ai import ai_bp

# 项目根目录 backend/，静态文件实际放在 backend/static
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app():
    app = Flask(
        __name__,
        static_folder=os.path.join(BASE_DIR, "static"),
        static_url_path="/static",
    )
    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)

    # 退出登录：把 token 的 jti 加入黑名单，使已签发的 access token 失效
    from app.models import TokenBlocklist

    @jwt.token_in_blocklist_loader
    def check_blocklist(jwt_header, jwt_payload):
        jti = jwt_payload["jti"]
        return (
            db.session.query(TokenBlocklist).filter_by(jti=jti).first() is not None
        )

    app.register_blueprint(auth_bp)
    app.register_blueprint(books_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(verify_bp)
    app.register_blueprint(trade_bp)
    app.register_blueprint(message_bp)
    app.register_blueprint(favorite_bp)
    app.register_blueprint(stats_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(review_bp)
    app.register_blueprint(ai_bp)

    # ---- 轻量 schema 迁移：给已有数据库补齐新增列（SQLite 的 create_all 不会改旧表）----
    # 用 inspector 检查列是否已存在，存在则跳过，因此可重复安全执行，不丢历史数据。
    with app.app_context():
        try:
            cols = {c["name"] for c in inspect(db.engine).get_columns("trade_order")}
            additions = {
                "delivery_method": "VARCHAR(16) DEFAULT 'face'",
                "delivery_note": "VARCHAR(255)",
                "drop_location": "VARCHAR(200)",
                # 历史列：老库补齐，避免 ALTER 之外的代码引用报错（新逻辑不使用）
                "locker_building": "VARCHAR(64)",
                "locker_location": "VARCHAR(128)",
                "locker_code": "VARCHAR(32)",
            }
            for col, ddl in additions.items():
                if col not in cols:
                    with db.engine.begin() as conn:
                        conn.execute(text("ALTER TABLE trade_order ADD COLUMN %s %s" % (col, ddl)))
        except Exception:
            pass  # 表尚不存在（首次启动会由 create_all 建出完整新表）时忽略

    # ---- JWT 请求头兼容 ----
    # 线上分享链接的反向代理网关会自行注入 Authorization 头（用于分享码鉴权），
    # 会挤掉前端传来的 JWT。因此前端统一改用 X-App-Token，这里在鉴权之前
    # 把它的值写回标准的 Authorization，Flask-JWT-Extended 无需额外配置，
    # 本机调试/测试脚本继续用 Authorization 也完全兼容。
    @app.before_request
    def bridge_token_header():
        custom = request.headers.get("X-App-Token")
        if custom:
            request.environ["HTTP_AUTHORIZATION"] = custom

    # ---- 前后端分离：允许前端独立部署在其它端口/主机 ----
    # 令牌不放在 Cookie 里，因此回显 Origin 是安全的。
    @app.before_request
    def cors_preflight():
        if request.method == "OPTIONS" and request.path.startswith("/api/"):
            return "", 204

    @app.after_request
    def cors_headers(resp):
        if request.path.startswith("/api/"):
            resp.headers["Access-Control-Allow-Origin"] = request.headers.get("Origin", "*")
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-App-Token"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            resp.headers["Access-Control-Max-Age"] = "86400"
        return resp

    @app.get("/")
    def index():
        # 别人只输入 http://<IP>:5000 也能直接进登录页
        return redirect("/static/index.html")

    @app.get("/api")
    def api_health():
        return {"msg": "Campus Book Platform API", "status": "ok"}

    @app.get("/manifest.json")
    def pwa_manifest():
        """PWA 清单：把当前页面的分享码等查询参数透传给 start_url 与图标。

        在线分享链接的网关要求每个请求都带 ?sharecode=...，静态清单文件
        无法做到；这里由后端按请求参数动态生成，手机「添加到主屏幕」后
        仍能从带门禁参数的地址启动。本机/局域网访问时参数为空，同样可用。
        """
        qs = request.query_string.decode("utf-8", "ignore")
        # 某些分享网关在转发时会把用于门禁的 sharecode 参数剥掉（或重定向到
        # 不带参数的地址），此时从浏览器自动带上的 Referer 里取回同一个参数。
        if "sharecode=" not in qs:
            from urllib.parse import parse_qs, quote, urlparse

            code = parse_qs(urlparse(request.headers.get("Referer", "")).query).get(
                "sharecode", [""]
            )[0]
            if code:
                qs = "sharecode=" + quote(code)
        suffix = ("?" + qs) if qs else ""
        return jsonify({
            "name": "校园二手书交易平台",
            "short_name": "校园二手书",
            "description": "让旧书在校园里流动起来",
            "lang": "zh-CN",
            "start_url": "/static/index.html" + suffix,
            "scope": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": "#f1f5f9",
            "theme_color": "#4c6ef5",
            "icons": [
                {
                    "src": "/static/icons/icon-192.png" + suffix,
                    "sizes": "192x192",
                    "type": "image/png",
                    "purpose": "any",
                },
                {
                    "src": "/static/icons/icon-512.png" + suffix,
                    "sizes": "512x512",
                    "type": "image/png",
                    "purpose": "any",
                },
            ],
        })

    return app
