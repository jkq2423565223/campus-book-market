"""书籍模块冒烟测试：用独立临时 SQLite 库跑通发布/列表/筛选/详情/我的/修改/下架"""
import os

# 必须在 create_app() 之前指定独立测试库，避免污染真实 campus_book.db
db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_test_books.db")
if os.path.exists(db_path):
    os.remove(db_path)
os.environ["DEV_RETURN_CODE"] = "true"
os.environ["DATABASE_URL"] = "sqlite:///" + db_path

from app import create_app
from app.extensions import db
from app.models import Category

app = create_app()
app.config["TESTING"] = True

with app.app_context():
    db.create_all()
    if Category.query.count() == 0:
        for i, name in enumerate(["教材课本", "考研考公", "文学小说", "计算机/编程", "外语学习", "其他闲置"], 1):
            db.session.add(Category(id=i, name=name, sort=i))
        db.session.commit()

c = app.test_client()


def req(method, path, json=None, token=None):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if json is not None:
        headers["Content-Type"] = "application/json"
    r = c.open(path, method=method, json=json, headers=headers)
    return r.status_code, r.get_json()


ok = True


def check(label, cond):
    global ok
    print(("PASS" if cond else "FAIL"), "-", label)
    if not cond:
        ok = False


# 1. 注册 + 拿 token
s, d = req("POST", "/api/auth/register", {"student_id": "202311001", "email": "bk1@b.com",
                                          "password": "abc123", "nickname": "书主"})
check("注册", s == 201 and d["code"] == 0)
token = d["data"]["access_token"]

# 2. 分类列表
s, d = req("GET", "/api/books/categories")
check("分类列表", s == 200 and len(d["data"]) >= 6)

# 3. 发布两本书
s, d = req("POST", "/api/books", {"title": "计算机网络 谢希仁", "author": "谢希仁",
                                  "price": 25.0, "condition": "几乎全新", "category_id": 4,
                                  "campus": "中心校区", "description": "第九版，几乎没写"}, token=token)
check("发布书1", s == 201 and d["code"] == 0)
book1 = d["data"]["id"]
s, d = req("POST", "/api/books", {"title": "考研英语真题", "price": 18.5,
                                  "condition": "轻度使用", "category_id": 2}, token=token)
check("发布书2", s == 201 and d["code"] == 0)

# 4. 列表（默认在售）
s, d = req("GET", "/api/books")
check("列表默认返回", s == 200 and d["data"]["total"] == 2)

# 5. 关键词搜索
s, d = req("GET", "/api/books?keyword=计算机")
check("关键词搜索", s == 200 and d["data"]["total"] == 1 and "计算机" in d["data"]["items"][0]["title"])

# 6. 分类筛选
s, d = req("GET", "/api/books?category_id=2")
check("分类筛选", s == 200 and d["data"]["total"] == 1 and d["data"]["items"][0]["category_id"] == 2)

# 7. 价格区间 + 排序
s, d = req("GET", "/api/books?min_price=20&sort=price_asc")
check("价格筛选", s == 200 and d["data"]["total"] == 1 and float(d["data"]["items"][0]["price"]) >= 20)

# 8. 详情（浏览量+1）
before = req("GET", f"/api/books/{book1}")[1]["data"]["views"]
s, d = req("GET", f"/api/books/{book1}")
check("详情+浏览量", s == 200 and d["data"]["views"] == before + 1)

# 9. 我的发布
s, d = req("GET", "/api/books/mine", token=token)
check("我的发布", s == 200 and d["data"]["total"] == 2)

# 10. 修改
s, d = req("PUT", f"/api/books/{book1}", {"price": 20.0, "condition": "全新"}, token=token)
check("修改书籍", s == 200 and d["code"] == 0 and float(d["data"]["price"]) == 20.0)

# 11. 下架（软删除）
s, d = req("DELETE", f"/api/books/{book1}", token=token)
check("下架书籍", s == 200 and d["msg"] == "已下架")
s, d = req("GET", "/api/books")
check("下架后不在在售列表", s == 200 and d["data"]["total"] == 1)

# 12. 未登录发布应被拒
s, d = req("POST", "/api/books", {"title": "无权限书", "price": 10})
check("未登录拒绝发布", s == 401)

# 13. 改他人书应被拒
s2, d2 = req("POST", "/api/auth/register", {"student_id": "202311002", "email": "bk2@b.com",
                                            "password": "abc123", "nickname": "路人"})
token2 = d2["data"]["access_token"]
s, d = req("PUT", f"/api/books/{book1}", {"price": 1.0}, token=token2)
check("改他人书被拒", s == 403)

print("\n" + ("ALL BOOK TESTS PASSED ✅" if ok else "SOME TESTS FAILED ❌"))
