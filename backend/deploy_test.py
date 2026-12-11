"""管理员体系 + CORS + 分离部署 端到端测试（独立临时库）

安全锁：环境变量必须在导入 app 之前设置；create_app 后断言引擎连的是测试库，
否则拒绝 drop_all；结束时删除临时库。绝不触碰真实 campus_book.db。
"""
import os

# 关键：必须在所有 from app ... 导入之前设置
os.environ["DATABASE_URL"] = "sqlite:///deploy_test.db"

from app import create_app
from app.extensions import db
from app.models import User

app = create_app()
with app.app_context():
    _uri = str(db.engine.url)
    assert "deploy_test.db" in _uri, "拒绝在真实库上执行测试！当前引擎：" + _uri
    db.drop_all()
    db.create_all()

client = app.test_client()
PASS = 0


def chk(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print("  [OK] " + name)
    else:
        print("  [FAIL] " + name + (" | " + str(extra) if extra else ""))
        raise AssertionError(name)


def call(method, path, token=None, body=None, headers=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = "Bearer " + token
    if body is not None:
        h["Content-Type"] = "application/json"
        resp = client.open(path, method=method, headers=h, json=body)
    else:
        resp = client.open(path, method=method, headers=h)
    try:
        return resp, resp.get_json()
    except Exception:
        return resp, None


def register(sid, email, nick):
    r, d = call("POST", "/api/auth/register",
                body={"student_id": sid, "email": email, "nickname": nick, "password": "test123"})
    assert d and d["code"] == 0, d
    return d["data"]["access_token"], d["data"]["user"]


print("\n=== 1. 入口与跨域（前后端分离） ===")
r, _ = call("GET", "/")
chk("根路径重定向到登录页", r.status_code == 302 and "/static/index.html" in r.headers.get("Location", ""))
r, d = call("GET", "/api")
chk("API 健康检查", r.status_code == 200 and d.get("status") == "ok")

origin = {"Origin": "http://localhost:8080",
          "Access-Control-Request-Method": "POST",
          "Access-Control-Request-Headers": "content-type,authorization"}
r, _ = call("OPTIONS", "/api/books", headers=origin)
chk("OPTIONS 预检返回 204", r.status_code == 204, r.status_code)
chk("预检允许独立前端来源", r.headers.get("Access-Control-Allow-Origin") == "http://localhost:8080")
chk("预检允许两种令牌头", "Authorization" in r.headers.get("Access-Control-Allow-Headers", "")
    and "X-App-Token" in r.headers.get("Access-Control-Allow-Headers", ""))
r, _ = call("GET", "/api/books", headers={"Origin": "http://192.168.1.9:8080"})
chk("普通响应也带 CORS 头", r.headers.get("Access-Control-Allow-Origin") == "http://192.168.1.9:8080")
r, _ = call("GET", "/static/index.html")
chk("同源模式静态页仍可访问", r.status_code == 200)
r, _ = call("GET", "/")
chk("非 API 路径不注入 CORS", "Access-Control-Allow-Origin" not in r.headers)

print("\n=== 2. 注册与身份字段 ===")
admin_tok, admin = register("20260001", "admin@t.edu", "管理员A")
alice_tok, alice = register("20260002", "alice@t.edu", " Alice")
bob_tok, bob = register("20260003", "bob@t.edu", "Bob")
chk("登录/注册返回含 is_admin 字段", admin.get("is_admin") is False, admin)
chk("新注册用户默认不是管理员", alice.get("is_admin") is False)

# 模拟「第一个管理员用 make_admin.py 创建」
with app.app_context():
    u = db.session.get(User, admin["id"])
    u.is_admin = True
    db.session.commit()

r, d = call("GET", "/api/auth/me", token=admin_tok)
chk("重新拉取 /me 可见管理员身份", d["data"].get("is_admin") is True, d)

# 线上分享链接的网关会注入自己的 Authorization，前端必须改用 X-App-Token
r, d = call("GET", "/api/auth/me", headers={"X-App-Token": "Bearer " + admin_tok})
chk("自定义令牌头 X-App-Token 可鉴权", d.get("code") == 0 and d["data"]["id"] == admin["id"], d)
r, d = call("GET", "/api/auth/me", headers={
    "Authorization": "Bearer gateway.junk.token",
    "X-App-Token": "Bearer " + admin_tok,
})
chk("网关注入无效 Authorization 时以 X-App-Token 为准", d.get("code") == 0, d)

print("\n=== 3. 用户管理权限 ===")
r, d = call("GET", "/api/admin/users")
chk("未登录访问 -> 401", r.status_code == 401, r.status_code)
r, d = call("GET", "/api/admin/users", token=alice_tok)
chk("普通用户访问 -> 403", r.status_code == 403, r.status_code)
r, d = call("GET", "/api/stats/overview", token=alice_tok)
chk("数据看板对普通用户仍 403（回归）", r.status_code == 403, r.status_code)

r, d = call("GET", "/api/admin/users", token=admin_tok)
chk("管理员可读取用户列表", d["code"] == 0 and d["data"]["total"] == 3, d)
chk("列表统计管理员数", d["data"]["admin_count"] == 1, d["data"]["admin_count"])
self_row = next(x for x in d["data"]["items"] if x["id"] == admin["id"])
chk("列表标记 is_self", self_row["is_self"] is True)
chk("列表含发布/订单统计字段", "book_count" in self_row and "buy_order_count" in self_row)
r, d = call("GET", "/api/admin/users?q=Bob", token=admin_tok)
chk("按昵称搜索", d["code"] == 0 and len(d["data"]["items"]) == 1, d)
r, d = call("GET", "/api/admin/users?q=20260002", token=admin_tok)
chk("按学号搜索", len(d["data"]["items"]) == 1 and d["data"]["items"][0]["nickname"].strip() == "Alice")

print("\n=== 4. 授权 / 撤销 / 禁用 ===")
r, d = call("POST", "/api/admin/users/%d/admin" % alice["id"], token=admin_tok,
            body={"is_admin": True})
chk("管理员可把他人设为管理员", d["code"] == 0 and d["data"]["is_admin"] is True, d)
r, d = call("GET", "/api/stats/overview", token=alice_tok)
chk("新管理员立刻能看数据看板", d["code"] == 0, d)

r, d = call("POST", "/api/admin/users/%d/admin" % admin["id"], token=admin_tok,
            body={"is_admin": False})
chk("不能修改自己的身份", r.status_code == 400, d)
r, d = call("POST", "/api/admin/users/99999/admin", token=admin_tok,
            body={"is_admin": True})
chk("不存在的用户 -> 404", r.status_code == 404, d)
r, d = call("POST", "/api/admin/users/%d/admin" % bob["id"], token=admin_tok,
            body={"is_admin": "yes"})
chk("非法参数 -> 400", r.status_code == 400, d)

r, d = call("POST", "/api/admin/users/%d/status" % bob["id"], token=admin_tok,
            body={"status": "disabled"})
chk("可禁用账号", d["code"] == 0 and d["data"]["status"] == "disabled", d)
r, d = call("POST", "/api/auth/login", body={"identifier": "20260003", "password": "test123"})
chk("被禁用的账号无法登录", r.status_code == 403, d)
r, d = call("POST", "/api/admin/users/%d/status" % bob["id"], token=admin_tok,
            body={"status": "active"})
chk("可重新启用账号", d["code"] == 0 and d["data"]["status"] == "active", d)

# 只留一个管理员时不允许撤销
r, d = call("POST", "/api/admin/users/%d/admin" % alice["id"], token=admin_tok,
            body={"is_admin": False})
chk("撤销倒数第二名管理员成功", d["code"] == 0, d)
r, d = call("POST", "/api/admin/users/%d/admin" % admin["id"], token=admin_tok,
            body={"is_admin": False})
chk("不能把自己从管理员改成普通用户", r.status_code == 400)
r, d = call("GET", "/api/admin/users", token=admin_tok)
chk("至少保留一名管理员", d["data"]["admin_count"] >= 1, d["data"]["admin_count"])

print("\n=== 5. 清理 ===")
with app.app_context():
    db.session.remove()
    db.drop_all()
    db.engine.dispose()
try:
    os.remove(os.path.join(app.instance_path, "deploy_test.db"))
except OSError:
    pass
print("\n🎉 全部 %d 项检查通过，真实库未被触碰。\n" % PASS)
