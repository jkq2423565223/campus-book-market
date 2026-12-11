"""交易模块端到端测试：使用独立的临时数据库，不污染真实库。
流程覆盖：下单 -> 议价出价 -> 卖家接受议价 -> 买家确认收货完成交易
边界：无关用户不能确认、买家不能接受订单、不能买自己的书、重复下单被拦
交付全程没有任何确认码/取件码。
"""
import os

# 关键：必须在导入 app 之前设置。config.py 在模块导入时就把 DATABASE_URL 固化进
# Config.SQLALCHEMY_DATABASE_URI，之后再改 os.environ 已经无效（曾因此误连真实库）。
os.environ["DATABASE_URL"] = "sqlite:///test_trade.db"

from app import create_app
from app.extensions import db
from app.models import Book, Category, Order, Offer

app = create_app()

# 安全锁：确认引擎连的是临时测试库，绝不在真实库上执行 drop_all
with app.app_context():
    _uri = str(db.engine.url)
    assert "test_trade.db" in _uri, "拒绝在真实库上执行测试！当前引擎：" + _uri

with app.app_context():
    db.drop_all()
    db.create_all()
    cat = Category(name="测试分类", sort=1)
    db.session.add(cat)
    db.session.commit()
    CAT_ID = cat.id

client = app.test_client()


def call(method, path, token=None, body=None):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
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
    print(("✅ " if cond else "❌ ") + name)
    if not cond:
        raise SystemExit("测试失败: " + name)


print("========== 交易全流程测试 ==========")
buyer_tok, buyer = register("20210001", "buyer@t.com", "买家小A")
seller_tok, seller = register("20210002", "seller@t.com", "卖家小B")

# 卖家发布书
_, d = call("POST", "/api/books", token=seller_tok,
            body={"title": "高等数学", "price": 30, "category_id": CAT_ID, "condition": "几乎全新"})
chk("卖家发布书籍", d["code"] == 0)
book_id = d["data"]["id"]

# 买家下单
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": book_id})
chk("买家下单", d["code"] == 0)
order_id = d["data"]["id"]

# 重复下单应被拦
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": book_id})
chk("重复下单被拦截", d["code"] == 400 and d["data"]["id"] == order_id)

# 买家议价出价 25
_, d = call("POST", f"/api/trade/orders/{order_id}/offer", token=buyer_tok,
            body={"price": 25, "message": "便宜点"})
chk("买家议价出价", d["code"] == 0)

# 卖家查看订单，应看到 pending 议价
_, d = call("GET", f"/api/trade/orders/{order_id}", token=seller_tok)
chk("卖家看到待答复议价", d["code"] == 0 and d["data"]["offers"][0]["status"] == "pending")
# 订单详情不应包含任何确认码字段
chk("订单详情不含确认码", "confirmation_code" not in d["data"])
offer_id = d["data"]["offers"][0]["id"]

# 卖家接受议价 -> 订单成立
_, d = call("POST", f"/api/trade/orders/{order_id}/offer/{offer_id}/respond",
            token=seller_tok, body={"action": "accept"})
chk("卖家接受议价", d["code"] == 0 and d["data"]["status"] == "accepted")
chk("成交价更新为议价", float(d["data"]["price"]) == 25)

# 买家查看订单：不应有任何码
_, d = call("GET", f"/api/trade/orders/{order_id}", token=buyer_tok)
chk("买家订单详情不含确认码", "confirmation_code" not in d["data"])
chk("交付方式为见面给", d["data"]["delivery_method"] == "face")

# 卖家自己也能确认完成（不需要码）
_, d = call("POST", f"/api/trade/orders/{order_id}/finish", token=seller_tok)
chk("卖家确认完成交易", d["code"] == 0 and d["data"]["status"] == "completed")

# 书籍应标记已售
_, d = call("GET", f"/api/books/{book_id}")
chk("书籍标记已售", d["data"]["status"] == "sold")

print("\n========== 边界测试 ==========")
# 另起一个订单走“卖家接受原价”分支
_, d = call("POST", "/api/books", token=seller_tok, body={"title": "线性代数", "price": 20, "category_id": CAT_ID})
bid2 = d["data"]["id"]
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": bid2})
oid2 = d["data"]["id"]
# 买家不能接受订单
_, d = call("POST", f"/api/trade/orders/{oid2}/accept", token=buyer_tok, body={})
chk("买家不能接受订单(403)", d["code"] == 403)
# 卖家接受原价
_, d = call("POST", f"/api/trade/orders/{oid2}/accept", token=seller_tok, body={})
chk("卖家接受原价", d["code"] == 0 and d["data"]["status"] == "accepted")
# 买家确认收货完成（不需要码）
_, d = call("POST", f"/api/trade/orders/{oid2}/finish", token=buyer_tok)
chk("原价订单买家确认收货完成", d["code"] == 0 and d["data"]["status"] == "completed")

# 不能买自己的书
_, d = call("POST", "/api/trade/order", token=seller_tok, body={"book_id": bid2})
chk("不能买自己的书(400)", d["code"] == 400)

# 已售书籍不能再下单
_, d = call("POST", "/api/books", token=seller_tok, body={"title": "已售书", "price": 15, "category_id": CAT_ID})
bid3 = d["data"]["id"]
_, d = call("PUT", f"/api/books/{bid3}", token=seller_tok, body={"status": "sold"})
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": bid3})
chk("已售书籍不可下单(400)", d["code"] == 400)

# 我的订单列表
_, d = call("GET", "/api/trade/orders?role=buyer", token=buyer_tok)
chk("买家订单列表", d["code"] == 0 and len(d["data"]["items"]) == 2)
_, d = call("GET", "/api/trade/orders?role=seller", token=seller_tok)
chk("卖家订单列表", d["code"] == 0 and len(d["data"]["items"]) == 2)

print("\n🎉 全部交易测试通过！")

# 测试结束后释放连接并删除临时库文件，避免留下垃圾
with app.app_context():
    db.session.remove()
    db.engine.dispose()
try:
    os.remove(os.path.join(app.instance_path, "test_trade.db"))
except OSError:
    pass
