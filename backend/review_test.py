"""交易评价模块端到端测试：独立临时数据库，不污染真实库。

覆盖：订单未完成不可评价 -> 完成交易 -> 双方互评 -> 信用分联动 ->
      重复评价拦截 -> 评价汇总 -> 系统通知 -> PWA 清单参数透传。
"""
import os

# 必须在导入 app 之前设置：config.py 在模块导入时就固化了 DATABASE_URL
os.environ["DATABASE_URL"] = "sqlite:///test_review.db"

from app import create_app
from app.extensions import db
from app.models import Category, Message, Order, Review, User

app = create_app()

# 安全锁：确认连的是临时测试库，绝不在真实库上 drop_all
with app.app_context():
    _uri = str(db.engine.url)
    assert "test_review.db" in _uri, "拒绝在真实库上执行测试！当前引擎：" + _uri

with app.app_context():
    db.drop_all()
    db.create_all()
    cat = Category(name="测试分类", sort=1)
    db.session.add(cat)
    db.session.commit()
    CAT_ID = cat.id

client = app.test_client()


def call(method, path, token=None, body=None, custom_header=False):
    headers = {}
    if token:
        headers["X-App-Token" if custom_header else "Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
        resp = client.open(path, method=method, headers=headers, json=body)
    else:
        resp = client.open(path, method=method, headers=headers)
    return resp, resp.get_json()


def register(sid, email, nick, pwd="test123"):
    _, d = call("POST", "/api/auth/register",
                body={"student_id": sid, "email": email, "nickname": nick, "password": pwd})
    assert d["code"] == 0, d
    return d["data"]["access_token"], d["data"]["user"]


def chk(name, cond):
    print(("OK  " if cond else "FAIL ") + name)
    if not cond:
        raise SystemExit("测试失败: " + name)


print("========== 交易评价测试 ==========")
buyer_tok, buyer = register("20210001", "buyer@t.com", "买家小A")
seller_tok, seller = register("20210002", "seller@t.com", "卖家小B")
third_tok, third = register("20210003", "third@t.com", "路人小C")

_, d = call("POST", "/api/books", token=seller_tok,
            body={"title": "计算机网络", "price": 30, "category_id": CAT_ID, "condition": "几乎全新"})
book_id = d["data"]["id"]
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": book_id})
order_id = d["data"]["id"]

# 1. 未完成不可评价
r, d = call("POST", f"/api/review/order/{order_id}", token=buyer_tok, body={"rating": 5})
chk("订单未完成不可评价", r.status_code == 400 and d["code"] == 400)
r, d = call("GET", f"/api/review/order/{order_id}", token=buyer_tok)
chk("未完成订单状态 can_review=False", d["code"] == 0 and d["data"]["can_review"] is False)
r, d = call("GET", f"/api/review/order/{order_id}")
chk("未登录查看评价 401", r.status_code == 401)
r, d = call("GET", f"/api/review/order/{order_id}", token=third_tok)
chk("无关用户查看评价 403", r.status_code == 403)

# 2. 走完交易：卖家接受 -> 买家确认收货（无需任何码）
_, d = call("POST", f"/api/trade/orders/{order_id}/accept", token=seller_tok, body={})
chk("卖家接受订单", d["code"] == 0)
_, d = call("POST", f"/api/trade/orders/{order_id}/finish", token=buyer_tok, body={})
chk("买家确认收货完成", d["code"] == 0)
with app.app_context():
    o = db.session.get(Order, order_id)
    chk("订单状态 completed", o.status == "completed")

# 3. 非法评价
r, d = call("POST", f"/api/review/order/{order_id}", token=buyer_tok, body={"rating": 9})
chk("评分越界被拦", r.status_code == 400)
r, d = call("POST", f"/api/review/order/{order_id}", token=buyer_tok,
            body={"rating": 5, "content": "好" * 301})
chk("评价超长被拦", r.status_code == 400)
r, d = call("POST", f"/api/review/order/{order_id}", token=third_tok, body={"rating": 5})
chk("无关用户不能评价", r.status_code == 403)
_, d = call("GET", f"/api/review/order/{order_id}", token=buyer_tok)
chk("完成后 can_review=True", d["data"]["can_review"] is True and len(d["data"]["tags"]) >= 3)

# 4. 买家给卖家 1 星（自定义头兼容分享网关）
r, d = call("POST", f"/api/review/order/{order_id}", token=buyer_tok, custom_header=True,
            body={"rating": 1, "tag": "有待改进", "content": "书况与描述不符"})
chk("买家提交差评 201", r.status_code == 201 and d["code"] == 0)
chk("信用分联动 -6", d["data"]["target_credit_score"] == 94)
with app.app_context():
    chk("卖家信用分落库 94", db.session.get(User, seller["id"]).credit_score == 94)

# 5. 卖家给买家 5 星（上限 100）
r, d = call("POST", f"/api/review/order/{order_id}", token=seller_tok,
            body={"rating": 5, "tag": "交易爽快"})
chk("卖家提交好评 201", r.status_code == 201 and d["data"]["target_credit_score"] == 100)

# 6. 重复评价
r, d = call("POST", f"/api/review/order/{order_id}", token=buyer_tok, body={"rating": 5})
chk("重复评价被拦", r.status_code == 400)
with app.app_context():
    chk("每人每单仅一条评价", Review.query.filter_by(order_id=order_id).count() == 2)

# 7. 评价列表 / 汇总
r, d = call("GET", f"/api/review/order/{order_id}", token=buyer_tok)
chk("订单评价列表 2 条且不可再评", d["data"]["total"] == 2 and d["data"]["can_review"] is False
    and d["data"]["my_review"]["rating"] == 1)
r, d = call("GET", f"/api/review/user/{seller['id']}", token=buyer_tok)
chk("卖家评价汇总 avg=1.0", d["data"]["total"] == 1 and d["data"]["avg_rating"] == 1.0
    and d["data"]["distribution"]["1"] == 1)
r, d = call("GET", "/api/review/mine", token=buyer_tok)
chk("我收到的评价 1 条 5 星", d["data"]["total"] == 1 and d["data"]["items"][0]["rating"] == 5)
r, d = call("GET", "/api/review/user/999999", token=buyer_tok)
chk("不存在的用户 404", r.status_code == 404)
with app.app_context():
    notices = Message.query.filter_by(order_id=order_id, msg_type="system").all()
    chk("评价生成系统通知", any("交易评价" in m.content for m in notices))

# 8. PWA 清单参数透传（在线分享链接的 sharecode 门禁）
r, d = client.get("/manifest.json?sharecode=ABC123"), None
d = r.get_json()
chk("清单带门禁参数", r.status_code == 200 and "?sharecode=ABC123" in d["start_url"]
    and "?sharecode=ABC123" in d["icons"][0]["src"])
r, d = client.get("/manifest.json"), None
d = r.get_json()
chk("本机无参数清单可用", r.status_code == 200 and d["start_url"] == "/static/index.html")

print("========== 全部通过 ==========")

# 清理临时库
with app.app_context():
    db.session.remove()
    db.drop_all()
try:
    os.remove(os.path.join(app.instance_path, "test_review.db"))
except OSError:
    pass
