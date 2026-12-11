"""管理员数据看板统计接口（课程要求的数据可视化数据层）

所有聚合在 Python 内完成，不依赖 SQLite/MySQL 特有函数，切换数据库无需改动。
仅管理员可访问，返回结构统一 {code, msg, data}。
"""
from collections import defaultdict
from datetime import datetime, timedelta

from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import (
    Book,
    Category,
    Favorite,
    Message,
    Order,
    StudentVerification,
    User,
)

stats_bp = Blueprint("stats", __name__, url_prefix="/api/stats")

# 订单状态展示顺序与中文名
STATUS_ORDER = [
    ("pending", "待确认"),
    ("accepted", "待交付"),
    ("completed", "已完成"),
    ("cancelled", "已取消"),
    ("rejected", "已拒绝"),
]

# 在售书价格区间（上界不含）
PRICE_BUCKETS = [
    ("0-10元", 0, 10),
    ("10-20元", 10, 20),
    ("20-30元", 20, 30),
    ("30-50元", 30, 50),
    ("50元以上", 50, None),
]

# 数据库里 datetime 由 datetime.utcnow() 写入（UTC），展示时换算为北京时间(UTC+8)
LOCAL_OFFSET = timedelta(hours=8)


def _local_date(dt):
    if not dt:
        return None
    return (dt + LOCAL_OFFSET).date()


def _amount(o):
    try:
        return float(o.price or 0)
    except (TypeError, ValueError):
        return 0.0


def _trend(orders, books, days=7):
    """近 N 天趋势：新增订单 / 新增书籍 / 已完成订单成交额"""
    today = _local_date(datetime.utcnow())
    start = today - timedelta(days=days - 1)
    result = []
    for i in range(days):
        day = start + timedelta(days=i)
        result.append({
            "date": day.isoformat(),
            "label": "%02d/%02d" % (day.month, day.day),
            "orders": 0,
            "books": 0,
            "amount": 0.0,
        })
    idx = {r["date"]: r for r in result}

    for o in orders:
        d = _local_date(o.created_at)
        if d and d.isoformat() in idx:
            idx[d.isoformat()]["orders"] += 1
            if o.status == "completed":
                idx[d.isoformat()]["amount"] += _amount(o)
    for b in books:
        d = _local_date(b.created_at)
        if d and d.isoformat() in idx:
            idx[d.isoformat()]["books"] += 1

    for r in result:
        r["amount"] = round(r["amount"], 2)
    return result


def _monthly(orders, books, months=6):
    """近 N 个月趋势：按自然月聚合"""
    today = _local_date(datetime.utcnow())
    buckets = []
    y, m = today.year, today.month
    for _ in range(months):
        buckets.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    buckets.reverse()

    result = [{
        "month": "%04d-%02d" % (yy, mm),
        "label": "%d月" % mm,
        "orders": 0,
        "books": 0,
        "amount": 0.0,
    } for yy, mm in buckets]
    idx = {r["month"]: r for r in result}

    for o in orders:
        d = _local_date(o.created_at)
        if not d:
            continue
        key = "%04d-%02d" % (d.year, d.month)
        if key in idx:
            idx[key]["orders"] += 1
            if o.status == "completed":
                idx[key]["amount"] += _amount(o)
    for b in books:
        d = _local_date(b.created_at)
        if not d:
            continue
        key = "%04d-%02d" % (d.year, d.month)
        if key in idx:
            idx[key]["books"] += 1
    for r in result:
        r["amount"] = round(r["amount"], 2)
    return result


@stats_bp.get("/overview")
@jwt_required()
def overview():
    """数据看板全量统计（管理员）"""
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_admin:
        return jsonify(code=403, msg="需要管理员权限"), 403

    users = User.query.all()
    books = Book.query.all()
    orders = Order.query.all()
    cats = Category.query.all()
    cat_name = {c.id: c.name for c in cats}

    on_sale = [b for b in books if b.status == "on_sale"]
    completed = [o for o in orders if o.status == "completed"]

    # --- 概览指标 ---
    ov = {
        "users": len(users),
        "verified_users": sum(1 for u in users if u.is_student_verified),
        "books": len(books),
        "on_sale": len(on_sale),
        "sold": sum(1 for b in books if b.status == "sold"),
        "orders": len(orders),
        "completed_orders": len(completed),
        "total_amount": round(sum(_amount(o) for o in completed), 2),
        "pending_verify": StudentVerification.query.filter_by(status="pending").count(),
        "messages": Message.query.count(),
        "favorites": Favorite.query.count(),
    }

    # --- 分类分布（含未分类） ---
    cat = defaultdict(lambda: {"name": "未分类", "total": 0, "on_sale": 0})
    for b in books:
        key = b.category_id
        item = cat[key]
        item["name"] = cat_name.get(key) or "未分类"
        item["total"] += 1
        if b.status == "on_sale":
            item["on_sale"] += 1
    category_distribution = sorted(
        [{"name": v["name"], "total": v["total"], "on_sale": v["on_sale"]} for v in cat.values()],
        key=lambda x: (-x["total"], x["name"]),
    )

    # --- 订单状态分布 ---
    status_count = defaultdict(int)
    for o in orders:
        status_count[o.status] += 1
    order_status = [
        {"status": s, "label": label, "count": status_count.get(s, 0)}
        for s, label in STATUS_ORDER
    ]

    # --- 在售书价格区间 ---
    price_distribution = []
    for label, lo, hi in PRICE_BUCKETS:
        n = 0
        for b in on_sale:
            p = _amount(b)
            if lo <= p and (hi is None or p < hi):
                n += 1
        price_distribution.append({"label": label, "count": n})

    # --- 热门书籍 Top5（按浏览量） ---
    top_books = [
        {
            "id": b.id,
            "title": b.title,
            "views": b.views or 0,
            "price": _amount(b),
            "cover_url": b.cover_url,
            "category_name": cat_name.get(b.category_id) or "未分类",
            "status": b.status,
        }
        for b in sorted(books, key=lambda x: (x.views or 0), reverse=True)[:5]
    ]

    # --- 最近订单 ---
    user_name = {u.id: u.nickname for u in users}
    recent_orders = [
        {
            "id": o.id,
            "book_title": o.book.title if o.book else "书籍#%d" % o.book_id,
            "buyer": user_name.get(o.buyer_id, "—"),
            "seller": user_name.get(o.seller_id, "—"),
            "price": _amount(o),
            "status": o.status,
            "status_label": dict(STATUS_ORDER).get(o.status, o.status),
            "created_at": o.created_at.isoformat() if o.created_at else None,
        }
        for o in sorted(orders, key=lambda x: x.created_at or datetime.min, reverse=True)[:5]
    ]

    return jsonify(code=0, msg="统计完成", data={
        "overview": ov,
        "category_distribution": category_distribution,
        "order_status": order_status,
        "price_distribution": price_distribution,
        "trend_daily": _trend(orders, books, 7),
        "trend_monthly": _monthly(orders, books, 6),
        "top_books": top_books,
        "recent_orders": recent_orders,
        "generated_at": datetime.utcnow().isoformat(),
    })
