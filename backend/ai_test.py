"""AI 智能书童端到端测试（安全锁：只用独立临时库，绝不碰真实数据）"""
import os
import sys
import tempfile

# 安全锁：必须在导入 app 之前设置环境变量
TMP_DB = os.path.join(tempfile.gettempdir(), "campus_book_ai_test.db")
if os.path.exists(TMP_DB):
    os.remove(TMP_DB)
os.environ["DATABASE_URL"] = "sqlite:///" + TMP_DB.replace("\\", "/")

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Book, Category, User  # noqa: E402

# 二次断言：确认连的是临时库
from app.config import Config  # noqa: E402
assert "campus_book_ai_test.db" in Config.SQLALCHEMY_DATABASE_URI, "拒绝测试真实库！"

app = create_app()
passed = 0
failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print("  PASS", name, detail)
    else:
        failed += 1
        print("  FAIL", name, detail)


with app.app_context():
    db.create_all()
    db.session.add_all([Category(name=n) for n in [
        "教材课本", "考研考公", "文学小说", "计算机/编程", "外语学习", "其他闲置"
    ]])
    db.session.flush()
    u = User(student_id="20261126", email="ai@test.com", nickname="AI测试卖家")
    u.set_password("test123")
    db.session.add(u)
    db.session.flush()
    db.session.add_all([
        Book(title="计算机网络（第8版）", price=45, original_price=79, condition="几乎全新", category_id=4, seller_id=u.id, status="on_sale"),
        Book(title="数据结构（C语言版）", author="严蔚敏", price=30, original_price=58, condition="几乎全新", category_id=4, seller_id=u.id, status="on_sale", description="严蔚敏教材"),
        Book(title="高等数学 同济第七版 上册", price=22, original_price=49.8, condition="轻度使用", category_id=1, seller_id=u.id, status="on_sale"),
        Book(title="线性代数 同济第六版", price=12, original_price=32, condition="几乎全新", category_id=1, seller_id=u.id, status="on_sale"),
        Book(title="考研英语词汇闪过", price=18, original_price=45, condition="轻度使用", category_id=2, seller_id=u.id, status="on_sale"),
        Book(title="新概念英语 2", price=15, original_price=38, condition="明显使用痕迹", category_id=5, seller_id=u.id, status="on_sale"),
        Book(title="百年孤独", price=25, original_price=55, condition="几乎全新", category_id=3, seller_id=u.id, status="on_sale"),
    ])
    db.session.commit()

c = app.test_client()
r = c.post("/api/auth/login", json={"identifier": "20261126", "password": "test123"})
assert r.status_code == 200, "登录失败"
TOKEN = r.get_json()["data"]["access_token"]
H = {"Authorization": "Bearer " + TOKEN, "X-App-Token": "Bearer " + TOKEN}

print("\n=== 1. 鉴权保护 ===")
for path, payload in [
    ("/api/ai/search", {"q": "高数"}),
    ("/api/ai/classify", {"title": "高等数学"}),
    ("/api/ai/price", {"title": "高等数学"}),
]:
    resp = c.post(path, json=payload)
    check(path + " 未登录 401", resp.status_code == 401, str(resp.status_code))

print("\n=== 2. 语义搜索（TF-IDF + 余弦相似度） ===")
cases = [
    ("严蔚敏数据结构", "数据结构（C语言版）"),
    ("考研英语词汇", "考研英语词汇闪过"),
    ("同济高等数学", "高等数学 同济第七版 上册"),
    ("百年孤独小说", "百年孤独"),
]
for q, expect in cases:
    d = c.post("/api/ai/search", json={"q": q, "limit": 5}, headers=H).get_json()
    items = d.get("data", {}).get("items", [])
    check("搜索「%s」命中《%s》" % (q, expect),
          bool(items) and items[0]["title"] == expect,
          "首位=%s 匹配度=%s" % (items[0]["title"], items[0]["match_percent"]) if items else "无结果")
d = c.post("/api/ai/search", json={"q": "数据结构", "limit": 2}, headers=H).get_json()
check("limit 生效（不超过上限）", len(d["data"]["items"]) <= 2,
      "返回 %d 条" % len(d["data"]["items"]))
d = c.post("/api/ai/search", json={"q": "  "}, headers=H)
check("空关键词 400", d.status_code == 400)
d = c.post("/api/ai/search", json={"q": "不存在zzzz"}, headers=H).get_json()
check("无结果返回空列表", d["data"]["items"] == [])

print("\n=== 3. 智能分类（朴素贝叶斯 + 关键词先验） ===")
cases = [
    ({"title": "数据结构（C语言版）", "author": "严蔚敏"}, "计算机/编程"),
    ({"title": "新概念英语 2"}, "外语学习"),
    ({"title": "百年孤独"}, "文学小说"),
    ({"title": "考研英语词汇闪过"}, "考研考公"),
    ({"title": "线性代数 同济第六版"}, "教材课本"),
]
for payload, expect in cases:
    d = c.post("/api/ai/classify", json=payload, headers=H).get_json()
    data = d.get("data", {})
    check("分类《%s》→ %s" % (payload["title"], expect),
          data.get("category_name") == expect,
          "得到=%s 置信度=%s" % (data.get("category_name"), data.get("confidence")))
    check("  置信度合理", 0 <= data.get("confidence", -1) <= 1)
    check("  有候选列表", len(data.get("candidates", [])) >= 1)
d = c.post("/api/ai/classify", json={"title": "  "}, headers=H)
check("空书名 400", d.status_code == 400)

print("\n=== 4. 智能估价（同类品相折算 + 原价折扣） ===")
d = c.post("/api/ai/price", json={
    "title": "线性代数", "category_id": 1, "condition": "轻度使用", "original_price": 32
}, headers=H).get_json()
data = d.get("data", {})
check("返回建议价", data.get("suggested", 0) > 0, "¥%s" % data.get("suggested"))
check("区间包含建议价", data["low"] <= data["suggested"] <= data["high"],
      "%s ≤ %s ≤ %s" % (data["low"], data["suggested"], data["high"]))
check("有同类参考样本", data.get("sample_count", 0) >= 1, str(data.get("sample_count")))
check("有参考书籍列表", len(data.get("reference", [])) >= 1)

# 品相越差价格越低
prices = {}
for cond in ["全新", "几乎全新", "轻度使用", "明显使用痕迹", "破损或缺页"]:
    d = c.post("/api/ai/price", json={
        "title": "线性代数", "category_id": 1, "condition": cond, "original_price": 32
    }, headers=H).get_json()
    prices[cond] = d["data"]["suggested"]
check("品相递减价格单调下降",
      all(prices[a] > prices[b] for a, b in zip(list(prices)[:-1], list(prices)[1:])),
      str(prices))

# 无分类时用语义相似补充
d = c.post("/api/ai/price", json={"title": "数据结构C语言", "condition": "几乎全新"}, headers=H).get_json()
check("无分类时语义补充样本", d["data"]["sample_count"] >= 1, str(d["data"]["sample_count"]))

# 无原价也能出价
d = c.post("/api/ai/price", json={"title": "高等数学", "category_id": 1, "condition": "全新"}, headers=H).get_json()
check("无原价仍可估价", d["data"]["suggested"] > 0, "¥%s" % d["data"]["suggested"])

print("\n=== 5. 响应结构一致性 ===")
for path, payload in [
    ("/api/ai/search", {"q": "数学"}),
    ("/api/ai/classify", {"title": "教材"}),
    ("/api/ai/price", {"title": "教材", "category_id": 1}),
]:
    d = c.post(path, json=payload, headers=H).get_json()
    check(path + " code=0", d.get("code") == 0)
    check(path + " 有 data", isinstance(d.get("data"), dict))

print("\n=== 结果 ===")
print("PASS %d / FAIL %d" % (passed, failed))

# 清理临时库
with app.app_context():
    db.drop_all()
    db.engine.dispose()
try:
    if os.path.exists(TMP_DB):
        os.remove(TMP_DB)
    print("临时库已清理")
except OSError:
    print("临时库将在系统重启后自动清理（数据已 drop）")
sys.exit(0 if failed == 0 else 1)
