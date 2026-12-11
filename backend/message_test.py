"""消息中心端到端测试：订单事件通知 + 买卖双方沟通 + 未读/已读 + 越权校验
使用独立临时库；环境变量必须在导入 app 之前设置（config.py 导入时即固化 DATABASE_URL）。
"""
import os

# 关键：必须在所有 from app ... 导入之前设置
os.environ["DATABASE_URL"] = "sqlite:///message_test.db"

from app import create_app
from app.extensions import db
from app.models import Book, Category

app = create_app()

# 安全锁：确认连的是临时测试库，绝不在真实库上执行 drop_all
with app.app_context():
    _uri = str(db.engine.url)
    assert "message_test.db" in _uri, "拒绝在真实库上执行测试！当前引擎：" + _uri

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


def unread(tok):
    _, d = call("GET", "/api/message/unread", token=tok)
    return d["data"]["unread"]


print("========== 消息中心测试 ==========")
seller_tok, seller = register("20220001", "s1@t.com", "卖家小B")
buyer_tok, buyer = register("20220002", "b1@t.com", "买家小A")
third_tok, third = register("20220003", "x1@t.com", "路人甲")

_, d = call("POST", "/api/books", token=seller_tok,
            body={"title": "计算机网络", "price": 45, "category_id": CAT_ID, "condition": "几乎全新"})
chk("卖家发布书籍", d["code"] == 0)
book_id = d["data"]["id"]

# --- 1. 下单后卖家必须收到通知 ---
chk("初始未读均为0", unread(seller_tok) == 0 and unread(buyer_tok) == 0)
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": book_id})
chk("买家下单成功", d["code"] == 0)
order_id = d["data"]["id"]
chk("卖家收到下单通知(未读+1)", unread(seller_tok) == 1)
chk("买家自己不产生未读", unread(buyer_tok) == 0)

_, d = call("GET", "/api/message/conversations", token=seller_tok)
chk("卖家会话列表出现该订单", d["code"] == 0 and len(d["data"]["items"]) == 1
    and d["data"]["items"][0]["order_id"] == order_id)
chk("会话显示未读1 + 书名", d["data"]["items"][0]["unread"] == 1
    and d["data"]["items"][0]["book_title"] == "计算机网络")

_, d = call("GET", "/api/message/conversations", token=buyer_tok)
chk("买家会话列表也有该订单", d["code"] == 0 and len(d["data"]["items"]) == 1)

_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=buyer_tok)
chk("会话含下单系统通知", d["code"] == 0
    and any(m["msg_type"] == "system" and "新订单" in m["content"] for m in d["data"]["items"]))

# --- 2. 双方聊天 ---
_, d = call("POST", f"/api/message/orders/{order_id}/messages", token=buyer_tok,
            body={"content": "学长您好，这本书能便宜点吗？"})
chk("买家发送聊天消息", d["code"] == 0 and d["data"]["msg_type"] == "chat")
chk("聊天消息发给卖家", d["data"]["receiver_id"] == seller["id"])
chk("卖家未读变为2", unread(seller_tok) == 2)

_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=seller_tok)
chk("卖家看到买家消息", any(m["content"] == "学长您好，这本书能便宜点吗？" for m in d["data"]["items"]))
chk("打开会话后卖家未读清零", unread(seller_tok) == 0)

_, d = call("POST", f"/api/message/orders/{order_id}/messages", token=seller_tok,
            body={"content": "可以，25 元你周末来图书馆拿"})
chk("卖家回复成功", d["code"] == 0)
chk("买家收到回复未读+1", unread(buyer_tok) == 1)

# --- 3. 越权与参数校验 ---
_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=third_tok)
chk("无关第三方不能看会话(403)", d["code"] == 403)
_, d = call("POST", f"/api/message/orders/{order_id}/messages", token=third_tok,
            body={"content": "我也想买"})
chk("无关第三方不能发言(403)", d["code"] == 403)
_, d = call("POST", f"/api/message/orders/{order_id}/messages", token=buyer_tok,
            body={"content": "   "})
chk("空消息被拒(400)", d["code"] == 400)
_, d = call("POST", f"/api/message/orders/{order_id}/messages", token=buyer_tok,
            body={"content": "超" * 501})
chk("超长消息被拒(400)", d["code"] == 400)

# --- 4. 其它订单事件也会产生系统通知 ---
_, d = call("POST", f"/api/trade/orders/{order_id}/offer", token=buyer_tok,
            body={"price": 25, "message": "25 可以吗"})
chk("买家发起议价", d["code"] == 0)
offer_id = d["data"]["id"]
_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=seller_tok)
chk("卖家收到议价系统通知", any(m["msg_type"] == "system" and "议价" in m["content"]
                          for m in d["data"]["items"]))

_, d = call("POST", f"/api/trade/orders/{order_id}/offer/{offer_id}/respond",
            token=seller_tok, body={"action": "accept"})
chk("卖家接受议价", d["code"] == 0)
_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=buyer_tok)
chk("买家收到订单成立系统通知", any("订单已成立" in m["content"] for m in d["data"]["items"]))

_, d = call("POST", f"/api/trade/orders/{order_id}/finish", token=buyer_tok)
chk("买家确认收货完成", d["code"] == 0)
_, d = call("GET", f"/api/message/orders/{order_id}/messages", token=buyer_tok)
chk("买家收到交易完成系统通知", any("交易完成" in m["content"] for m in d["data"]["items"]))

# --- 5. 第二个订单验证取消通知 ---
_, d = call("POST", "/api/books", token=seller_tok,
            body={"title": "线性代数", "price": 20, "category_id": CAT_ID})
bid2 = d["data"]["id"]
_, d = call("POST", "/api/trade/order", token=buyer_tok, body={"book_id": bid2})
oid2 = d["data"]["id"]
_, d = call("POST", f"/api/trade/orders/{oid2}/cancel", token=buyer_tok, body={})
chk("买家取消订单", d["code"] == 0)
_, d = call("GET", f"/api/message/orders/{oid2}/messages", token=seller_tok)
chk("卖家收到取消系统通知", any("订单已取消" in m["content"] for m in d["data"]["items"]))

print("\n🎉 全部消息中心测试通过！")

# 释放连接并删除临时库
with app.app_context():
    db.session.remove()
    db.engine.dispose()
try:
    os.remove(os.path.join(app.instance_path, "message_test.db"))
except OSError:
    pass
