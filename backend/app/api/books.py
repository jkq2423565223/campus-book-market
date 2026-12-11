"""书籍发布与浏览接口

统一返回结构:
    {"code": 0, "msg": "...", "data": {...}}   # 成功
    {"code": 4xx, "msg": "..."}                  # 业务失败
"""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import BOOK_CONDITIONS, Book, Category, User

books_bp = Blueprint("books", __name__, url_prefix="/api/books")


def _parse_float(value, default=None):
    try:
        return float(value) if value not in (None, "") else default
    except (InvalidOperation, ValueError, TypeError):
        return default


@books_bp.get("/categories")
def list_categories():
    """返回分类树（顶级分类 + 其子分类）"""
    cats = Category.query.order_by(Category.sort, Category.id).all()
    top = [c for c in cats if c.parent_id is None]
    result = []
    for t in top:
        children = [c.to_dict() for c in cats if c.parent_id == t.id]
        node = t.to_dict()
        node["children"] = children
        result.append(node)
    return jsonify(code=0, data=result)


@books_bp.get("")
def list_books():
    """书籍列表：分页 + 关键词 + 分类 + 品相 + 价格区间 + 排序"""
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 12, type=int), 50)
    keyword = (request.args.get("keyword") or "").strip()
    category_id = request.args.get("category_id", type=int)
    condition = request.args.get("condition")
    status = request.args.get("status", "on_sale")  # 默认只看在售
    min_price = _parse_float(request.args.get("min_price"))
    max_price = _parse_float(request.args.get("max_price"))
    sort = request.args.get("sort", "newest")  # newest / price_asc / price_desc

    q = Book.query
    if status:
        q = q.filter(Book.status == status)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(
            db.or_(Book.title.ilike(like), Book.author.ilike(like), Book.isbn.ilike(like))
        )
    if category_id:
        q = q.filter(Book.category_id == category_id)
    if condition:
        q = q.filter(Book.condition == condition)
    if min_price is not None:
        q = q.filter(Book.price >= min_price)
    if max_price is not None:
        q = q.filter(Book.price <= max_price)

    if sort == "price_asc":
        q = q.order_by(Book.price.asc(), Book.created_at.desc())
    elif sort == "price_desc":
        q = q.order_by(Book.price.desc(), Book.created_at.desc())
    else:
        q = q.order_by(Book.created_at.desc())

    pagination = q.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify(
        code=0,
        data={
            "items": [b.to_dict(with_seller=False) for b in pagination.items],
            "page": page,
            "per_page": per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        },
    )


@books_bp.get("/mine")
@jwt_required()
def my_books():
    """当前用户发布的书籍（含已下架/已售）"""
    uid = int(get_jwt_identity())
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 50)
    pagination = (
        Book.query.filter_by(seller_id=uid)
        .order_by(Book.created_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return jsonify(
        code=0,
        data={
            "items": [b.to_dict(with_seller=False) for b in pagination.items],
            "total": pagination.total,
        },
    )


@books_bp.get("/recommend")
@jwt_required()
def recommend():
    """个性化推荐（智能能力）：基于内容相似度（用户发布书籍的分类 + 价格/新鲜度加权）"""
    uid = int(get_jwt_identity())
    # 用户发布过的书籍分类，作为兴趣画像
    my_cats = {b.category_id for b in Book.query.filter_by(seller_id=uid).all() if b.category_id}

    candidates = (
        Book.query.filter(Book.status == "on_sale", Book.seller_id != uid)
        .order_by(Book.created_at.desc())
        .limit(100)
        .all()
    )

    def score(b: Book) -> float:
        s = 0.0
        if my_cats and b.category_id in my_cats:
            s += 5.0  # 命中兴趣分类
        # 越新越优先
        s += 1.0
        # 价格越便宜越优先（学生更敏感）
        try:
            price = float(b.price) if b.price is not None else 999
        except (ValueError, TypeError):
            price = 999
        s += max(0, (120 - price) / 40.0)
        return s

    # 冷启动：无兴趣画像时，按浏览量+新鲜度兜底
    # 用时间戳排序，避免 created_at 为 None 时 datetime 与 int 混比较抛 TypeError
    if not my_cats:
        candidates.sort(
            key=lambda b: (
                b.views or 0,
                b.created_at.timestamp() if b.created_at else 0,
            ),
            reverse=True,
        )
    else:
        candidates.sort(key=score, reverse=True)

    items = [b.to_dict(with_seller=True) for b in candidates[:8]]
    return jsonify(
        code=0,
        data={"items": items, "based_on_categories": [c for c in my_cats if c]},
    )


@books_bp.post("")
@jwt_required()
def publish_book():
    """发布一本书（需登录）"""
    uid = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify(code=400, msg="书名不能为空"), 400

    price = _parse_float(data.get("price"))
    if price is None or price < 0:
        return jsonify(code=400, msg="价格不合法"), 400

    condition = data.get("condition")
    if condition and condition not in BOOK_CONDITIONS:
        return jsonify(code=400, msg="品相取值不合法"), 400

    category_id = int(data["category_id"]) if data.get("category_id") else None
    if category_id:
        if not Category.query.get(category_id):
            return jsonify(code=400, msg="分类不存在"), 400

    book = Book(
        title=title,
        author=(data.get("author") or "").strip() or None,
        isbn=(data.get("isbn") or "").strip() or None,
        publisher=(data.get("publisher") or "").strip() or None,
        cover_url=(data.get("cover_url") or "").strip() or None,
        price=Decimal(str(price)),
        original_price=Decimal(str(_parse_float(data.get("original_price"))))
        if _parse_float(data.get("original_price")) is not None
        else None,
        condition=condition or BOOK_CONDITIONS[2],
        category_id=category_id,
        description=(data.get("description") or "").strip() or None,
        campus=(data.get("campus") or "").strip() or None,
        seller_id=uid,
        status="on_sale",
    )
    db.session.add(book)
    db.session.commit()
    return jsonify(code=0, msg="发布成功", data=book.to_dict()), 201


@books_bp.get("/<int:book_id>")
def book_detail(book_id: int):
    """书籍详情（浏览量 +1）"""
    book = Book.query.get(book_id)
    if not book:
        return jsonify(code=404, msg="书籍不存在"), 404
    book.views = (book.views or 0) + 1
    db.session.commit()
    return jsonify(code=0, data=book.to_dict())


@books_bp.put("/<int:book_id>")
@jwt_required()
def update_book(book_id: int):
    """修改书籍（仅本人）"""
    uid = int(get_jwt_identity())
    book = Book.query.get(book_id)
    if not book:
        return jsonify(code=404, msg="书籍不存在"), 404
    if book.seller_id != uid:
        return jsonify(code=403, msg="只能修改自己发布的书籍"), 403

    data = request.get_json(silent=True) or {}
    for field in ("title", "author", "isbn", "publisher", "cover_url", "description", "campus"):
        if field in data:
            val = (data.get(field) or "").strip()
            setattr(book, field, val or None)
    if "price" in data:
        p = _parse_float(data.get("price"))
        if p is None or p < 0:
            return jsonify(code=400, msg="价格不合法"), 400
        book.price = Decimal(str(p))
    if "condition" in data and data.get("condition"):
        if data.get("condition") not in BOOK_CONDITIONS:
            return jsonify(code=400, msg="品相取值不合法"), 400
        book.condition = data.get("condition")
    if "category_id" in data:
        cid = data.get("category_id")
        if cid and not Category.query.get(cid):
            return jsonify(code=400, msg="分类不存在"), 400
        book.category_id = cid
    if "status" in data and data.get("status") in ("on_sale", "sold", "off_shelf"):
        book.status = data.get("status")

    db.session.commit()
    return jsonify(code=0, msg="修改成功", data=book.to_dict())


@books_bp.delete("/<int:book_id>")
@jwt_required()
def delete_book(book_id: int):
    """下架/删除书籍（仅本人）：默认改为 off_shelf，hard=true 物理删除"""
    uid = int(get_jwt_identity())
    book = Book.query.get(book_id)
    if not book:
        return jsonify(code=404, msg="书籍不存在"), 404
    if book.seller_id != uid:
        return jsonify(code=403, msg="只能操作自己发布的书籍"), 403

    hard = request.args.get("hard") == "true"
    if hard:
        db.session.delete(book)
        msg = "已删除"
    else:
        book.status = "off_shelf"
        msg = "已下架"
    db.session.commit()
    return jsonify(code=0, msg=msg)
