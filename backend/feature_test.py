"""数据看板 + 我的收藏 端到端测试（独立临时库）

安全锁：环境变量必须在导入 app 之前设置；create_app 后断言引擎连的是测试库，
否则拒绝 drop_all；结束时删除临时库。绝不触碰真实 campus_book.db。
"""
import os
from datetime import datetime, timedelta
from decimal import Decimal

# 关键：必须在所有 from app ... 导入之前设置
os.environ["DATABASE_URL"] = "sqlite:///feature_test.db"

from app import create_app
from app.extensions import db
from app.models import Book, Category, Favorite, Order, User

app = create_app()
with app.app_context():
    _uri = str(db.engine.url)
    assert "feature_test.db" in _uri, "拒绝在真实库上执行测试！当前引擎：" + _uri
    db.drop_all()
    db.create_all()

client = app.test_client()


def call(method, path, token=None, body=None):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        return _open(method, path, headers, body)
    resp = client.open(path, method=method, headers=headers)
    return resp, resp.get_json()


def _open(method, path, headers, body):
    headers = dict(headers, **{"Content-Type": "application/json"})
    resp = client.open(path, method=method, headers=headers, json=body)
    return resp, resp.get_json()


def register(sid, email, nick, pwd="test123"):
    _, d = call("POST", "/api/auth/register",
                body={"student_id": sid, "email": email, "nickname": nick, "password": pwd})
    assert d["code"] == 0, d
    return d["data"]["access_token"], d["data"]["user"]


def chk(name, cond):
    print(("✅ " if cond else "❌ ") + name)
    if not cond:
        raise SystemExit("测试失败: " + name)


admin_tok, admin = register("20269001", "t_admin@campus.edu", "测试管理员")
alice_tok, alice = register("20269002", "t_alice@campus.edu", "Alice")
bob_tok, bob = register("20269003", "t_bob@campus.edu", "Bob")

with app.app_context():
    db.session.get(User, admin["id"]).is_admin = True
    c1 = Category(name="教材课本", sort=1)
    c2 = Category(name="计算机/编程", sort=2)
    db.session.add_all([c1, c2])
    db.session.flush()

    now = datetime.utcnow()
    books = [
        Book(title="测试书A", author="作者A", price=Decimal("8.00"), condition="几乎全新",
             category_id=c1.id, seller_id=alice["id"], status="on_sale", views=50,
             created_at=now - timedelta(days=2)),
        Book(title="测试书B", author="作者B", price=Decimal("25.00"), condition="轻度使用",
             category_id=c2.id, seller_id=alice["id"], status="on_sale", views=30,
             created_at=now - timedelta(days=1)),
        Book(title="测试书C", author="作者C", price=Decimal("60.00"), condition="全新",
             category_id=c2.id, seller_id=bob["id"], status="sold", views=10,
             created_at=now - timedelta(days=1)),
    ]
    db.session.add_all(books)
    db.session.flush()
    B1, B2, B3 = [b.id for b in books]
    orders = [
        Order(book_id=B3, buyer_id=alice["id"], seller_id=bob["id"],
              price=Decimal("60.00"), status="completed", created_at=now - timedelta(days=1)),
        Order(book_id=B2, buyer_id=bob["id"], seller_id=alice["id"],
              price=Decimal("25.00"), status="pending", created_at=now),
    ]
    db.session.add_all(orders)
    db.session.commit()

print("\n--- 数据看板权限 ---")
r, d = call("GET", "/api/stats/overview")
chk("未登录访问统计 -> 401", r.status_code == 401)
r, d = call("GET", "/api/stats/overview", token=alice_tok)
chk("普通用户访问统计 -> 403", r.status_code == 403)
r, d = call("GET", "/api/stats/overview", token=admin_tok)
chk("管理员访问统计 -> 200", r.status_code == 200 and d["code"] == 0)

s = d["data"]
ov = s["overview"]
print("\n--- 统计口径 ---")
chk("概览用户数=3 / 书籍数=3 / 订单数=2",
    ov["users"] == 3 and ov["books"] == 3 and ov["orders"] == 2)
chk("在售书=2 / 已售=1", ov["on_sale"] == 2 and ov["sold"] == 1)
chk("已完成订单=1 且成交总额=60", ov["completed_orders"] == 1 and ov["total_amount"] == 60.0)
chk("近7天趋势长度为7", len(s["trend_daily"]) == 7)
chk("近6月趋势长度为6", len(s["trend_monthly"]) == 6)
chk("近7天订单合计=2", sum(x["orders"] for x in s["trend_daily"]) == 2)
chk("分类分布合计=3", sum(x["total"] for x in s["category_distribution"]) == 3)
chk("价格区间合计=在售书2本", sum(x["count"] for x in s["price_distribution"]) == 2)
chk("订单状态合计=2", sum(x["count"] for x in s["order_status"]) == 2)
chk("热门书籍按浏览量降序", [b["views"] for b in s["top_books"]] ==
    sorted([b["views"] for b in s["top_books"]], reverse=True))
chk("最近订单含状态中文名", all(x["status_label"] for x in s["recent_orders"]))

print("\n--- 我的收藏 ---")
r, d = call("POST", "/api/favorite/%d/toggle" % B1, body={})
chk("未登录收藏 -> 401", r.status_code == 401)
r, d = call("POST", "/api/favorite/999999/toggle", token=alice_tok, body={})
chk("收藏不存在的书 -> 404", r.status_code == 404)

r, d = call("POST", "/api/favorite/%d/toggle" % B1, token=alice_tok, body={})
chk("Alice 收藏书A", d["code"] == 0 and d["data"]["favorited"] is True and d["data"]["count"] == 1)
r, d = call("GET", "/api/favorite/%d/status" % B1, token=alice_tok)
chk("状态接口返回已收藏", d["data"]["favorited"] is True and d["data"]["count"] == 1)
r, d = call("POST", "/api/favorite/%d/toggle" % B1, token=bob_tok, body={})
chk("Bob 收藏同一本书，总数=2", d["data"]["favorited"] is True and d["data"]["count"] == 2)

r, d = call("GET", "/api/favorite/ids", token=alice_tok)
chk("Alice 的收藏 ids 只有书A", d["data"]["ids"] == [B1])
r, d = call("GET", "/api/favorite/mine", token=alice_tok)
chk("收藏列表返回完整书籍信息",
    d["data"]["total"] == 1 and d["data"]["items"][0]["title"] == "测试书A"
    and d["data"]["items"][0]["cover_url"] is None)

r, d = call("POST", "/api/favorite/%d/toggle" % B1, token=alice_tok, body={})
chk("再次点击 = 取消收藏", d["data"]["favorited"] is False and d["data"]["count"] == 1)
r, d = call("GET", "/api/favorite/ids", token=alice_tok)
chk("取消后 ids 为空", d["data"]["ids"] == [])

print("\n--- 联动：收藏数进入看板 ---")
r, d = call("GET", "/api/stats/overview", token=admin_tok)
chk("看板 favorites=1（Bob 仍收藏）", d["data"]["overview"]["favorites"] == 1)

print("\n--- 收藏唯一约束 ---")
with app.app_context():
    n = Favorite.query.filter_by(user_id=bob["id"], book_id=B1).count()
    chk("同一用户对同一本书只有一条记录", n == 1)

# 清理临时库
with app.app_context():
    db.session.remove()
    db.engine.dispose()
try:
    os.remove(os.path.join(app.instance_path, "feature_test.db"))
except OSError:
    pass
print("\n🎉 数据看板 + 收藏测试全部通过！临时库已清理。")
