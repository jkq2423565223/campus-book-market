"""交付方式（见面给 / 不见面给）端到端测试 —— 带安全锁，绝不碰真实库。

新流程全程没有任何确认码/取件码：
    见面给 face：卖家接单 → 任意一方确认完成
    不见面给 drop：卖家接单 → 卖家填放置地点 → 买家确认收货

运行： .venv/Scripts/python.exe delivery_test.py
"""
import gc
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TMP_NAME = "test_delivery.db"
TMP_ABS = os.path.join(ROOT, "instance", TMP_NAME)

# ---- 安全锁 1：禁止把测试指向真实库 ----
env_url = os.environ.get("DATABASE_URL", "")
assert "campus_book.db" not in env_url.lower(), "禁止在真实库上运行测试！"

# ---- 安全锁 2：清理旧测试库（仅当文件名精确匹配）----
if os.path.basename(TMP_ABS) != TMP_NAME:
    sys.exit("测试库文件名不符，拒绝清理")
if os.path.exists(TMP_ABS):
    os.remove(TMP_ABS)

os.environ["DATABASE_URL"] = "sqlite:///" + TMP_NAME

from app import create_app
from app.extensions import db
from app.models import Book, Category, Message, Order, User

app = create_app()
with app.app_context():
    assert "test_delivery.db" in str(db.engine.url), "拒绝在非测试库上运行！"
    db.create_all()
    db.session.add_all([Category(name=n) for n in ["教材课本", "考研考公", "文学小说", "计算机/编程", "外语学习", "其他闲置"]])
    db.session.flush()
    seller = User(student_id="2026001", email="s@t.com", nickname="卖家")
    seller.set_password("test123")
    buyer = User(student_id="2026002", email="b@t.com", nickname="买家")
    buyer.set_password("test123")
    other = User(student_id="2026003", email="o@t.com", nickname="路人")
    other.set_password("test123")
    db.session.add_all([seller, buyer, other])
    db.session.flush()
    for i in range(3):
        db.session.add(Book(title="测试书%d" % i, price=20 + i, category_id=1,
                            condition="几乎全新", seller_id=seller.id, status="on_sale"))
    db.session.commit()

c = app.test_client()
passed = 0
failed = []


def check(name, cond):
    global passed
    if cond:
        passed += 1
    else:
        failed.append(name)
    print(("  OK  " if cond else " FAIL ") + name)


def login(identifier):
    r = c.post("/api/auth/login", json={"identifier": identifier, "password": "test123"})
    assert r.status_code == 200, (identifier, r.get_json())
    return r.get_json()["data"]["access_token"]


S = {"Authorization": "Bearer " + login("2026001")}
B = {"Authorization": "Bearer " + login("2026002")}
O = {"Authorization": "Bearer " + login("2026003")}

print("\n=== 下单与交付方式校验 ===")
r = c.post("/api/trade/order", json={"book_id": 1, "delivery_method": "bad"}, headers=B)
check("非法交付方式被拒 400", r.status_code == 400)
r = c.post("/api/trade/order", json={
    "book_id": 1, "delivery_method": "drop", "delivery_note": "希望放在一楼"
}, headers=B)
check("不见面给下单 201", r.status_code == 201)
d = r.get_json()["data"]
check("返回 drop 交付方式", d["delivery_method"] == "drop")
check("返回交付备注", d["delivery_note"] == "希望放在一楼")
check("下单不带任何码", "confirmation_code" not in d and "locker_code" not in d)
oid = d["id"]
r = c.post("/api/trade/order", json={"book_id": 2, "delivery_method": "face"}, headers=B)
check("见面给下单 201", r.status_code == 201)
fid = r.get_json()["data"]["id"]

r = c.post("/api/trade/order", json={"book_id": 1}, headers=B)
check("重复下单被拒 400", r.status_code == 400)

print("\n=== 卖家接受：不再生成任何码 ===")
r = c.post("/api/trade/orders/%d/accept" % oid, headers=S)
check("卖家接受不见面订单 200", r.status_code == 200)
r = c.get("/api/trade/orders/%d" % oid, headers=B)
d = r.get_json()["data"]
check("不生成面交码", "confirmation_code" not in d)
check("未登记时没有放置地点", not d.get("drop_location"))
r = c.post("/api/trade/orders/%d/accept" % fid, headers=S)
check("卖家接受见面订单 200", r.status_code == 200)
r = c.get("/api/trade/orders/%d" % fid, headers=B)
check("见面订单也不生成码", "confirmation_code" not in (r.get_json()["data"]))

print("\n=== 卖家登记放置地点（权限与校验）===")
r = c.post("/api/trade/orders/%d/drop" % oid, json={"location": "6号楼一楼"}, headers=B)
check("买家不能登记地点 403", r.status_code == 403)
r = c.post("/api/trade/orders/%d/drop" % oid, json={"location": "6号楼一楼"}, headers=O)
check("路人不能登记地点 403", r.status_code == 403)
r = c.post("/api/trade/orders/%d/drop" % fid, json={"location": "6号楼一楼"}, headers=S)
check("见面订单不能登记地点 400", r.status_code == 400)
r = c.post("/api/trade/orders/%d/drop" % oid, json={}, headers=S)
check("空地点被拒 400", r.status_code == 400)
r = c.post("/api/trade/orders/%d/drop" % oid, json={"location": "6号楼一楼大厅靠窗桌"}, headers=S)
check("卖家登记地点 200", r.status_code == 200)
d = r.get_json()["data"]
check("地点已保存", d["drop_location"] == "6号楼一楼大厅靠窗桌")
r = c.get("/api/trade/orders/%d" % oid, headers=B)
check("买家能看到放置地点", r.get_json()["data"]["drop_location"] == "6号楼一楼大厅靠窗桌")

print("\n=== 确认完成 / 确认收货（无需任何码）===")
r = c.post("/api/trade/orders/%d/finish" % oid, json={}, headers=O)
check("路人不能确认完成 403", r.status_code == 403)
r = c.post("/api/trade/orders/%d/finish" % fid, json={}, headers=B)
check("买家确认收货完成见面订单 200", r.status_code == 200)
check("见面订单状态 completed", r.get_json()["data"]["status"] == "completed")
r = c.post("/api/trade/orders/%d/finish" % oid, json={}, headers=B)
check("买家确认收货完成不见面订单 200", r.status_code == 200)
check("不见面订单状态 completed", r.get_json()["data"]["status"] == "completed")

print("\n=== 完成后的联动 ===")
with app.app_context():
    check("订单1状态 completed", Order.query.get(oid).status == "completed")
    check("书1已下架为 sold", Book.query.get(1).status == "sold")
    msgs = [m.content for m in Message.query.filter_by(order_id=oid).all()]
    check("地点通知含具体位置", any("6号楼一楼大厅靠窗桌" in m for m in msgs))
    check("完成有系统通知", any("交易完成" in m for m in msgs))
r = c.get("/api/trade/orders?role=buyer", headers=B)
check("订单列表带交付方式字段", all("delivery_method" in it for it in r.get_json()["data"]["items"]))

print("\n=== 旧接口兼容别名（不传码也可完成）===")
r = c.post("/api/books", json={"title": "兼容测试书", "price": 10, "category_id": 1, "condition": "全新"}, headers=S)
bid = r.get_json()["data"]["id"]
r = c.post("/api/trade/order", json={"book_id": bid, "delivery_method": "drop"}, headers=B)
oid3 = r.get_json()["data"]["id"]
c.post("/api/trade/orders/%d/accept" % oid3, headers=S)
r = c.post("/api/trade/orders/%d/locker" % oid3, json={"building": "6号楼", "location": "一楼", "code": "8823"}, headers=S)
check("旧 /locker 路径转到登记地点 200", r.status_code == 200)
r = c.post("/api/trade/orders/%d/pickup" % oid3, json={"code": "0000"}, headers=B)
check("旧 /pickup 路径忽略错误码直接完成 200", r.status_code == 200 and r.get_json()["data"]["status"] == "completed")

print("\n=== 系统通知 ===")
r = c.get("/api/message/conversations", headers=B)
check("买家会话可用 200", r.status_code == 200)

# ---- 清理 ----
with app.app_context():
    db.session.remove()
    db.engine.dispose()
gc.collect()
if os.path.exists(TMP_ABS):
    os.remove(TMP_ABS)

print("\n结果：%d 项通过，%d 项失败" % (passed, len(failed)))
if failed:
    print("失败项：", failed)
    sys.exit(1)
print("临时库已清理，真实库未触碰")
