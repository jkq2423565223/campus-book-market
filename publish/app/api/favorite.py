"""我的收藏：收藏 / 取消收藏 / 收藏列表 / 收藏状态（均需登录）"""
from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import Book, Favorite

favorite_bp = Blueprint("favorite", __name__, url_prefix="/api/favorite")


def _count(book_id):
    return Favorite.query.filter_by(book_id=book_id).count()


@favorite_bp.get("/ids")
@jwt_required()
def my_ids():
    """当前用户已收藏的书籍 id 列表（前端批量渲染卡片用）"""
    uid = int(get_jwt_identity())
    ids = [r[0] for r in db.session.query(Favorite.book_id)
           .filter(Favorite.user_id == uid)
           .order_by(Favorite.created_at.desc()).all()]
    return jsonify(code=0, data={"ids": ids, "total": len(ids)})


@favorite_bp.get("/mine")
@jwt_required()
def mine():
    """我的收藏列表（含书籍完整信息）"""
    uid = int(get_jwt_identity())
    favs = (Favorite.query.filter_by(user_id=uid)
            .order_by(Favorite.created_at.desc()).all())
    items = []
    for f in favs:
        if not f.book:
            continue
        b = f.book.to_dict(with_seller=True)
        b["favorited_at"] = f.created_at.isoformat() if f.created_at else None
        items.append(b)
    return jsonify(code=0, data={"items": items, "total": len(items)})


@favorite_bp.get("/<int:book_id>/status")
@jwt_required()
def status(book_id):
    """某本书的收藏状态与该书总收藏数"""
    uid = int(get_jwt_identity())
    if not db.session.get(Book, book_id):
        return jsonify(code=404, msg="书籍不存在"), 404
    favorited = Favorite.query.filter_by(user_id=uid, book_id=book_id).first() is not None
    return jsonify(code=0, data={"favorited": favorited, "count": _count(book_id)})


@favorite_bp.post("/<int:book_id>/toggle")
@jwt_required()
def toggle(book_id):
    """收藏 / 取消收藏（切换）"""
    uid = int(get_jwt_identity())
    if not db.session.get(Book, book_id):
        return jsonify(code=404, msg="书籍不存在"), 404

    fav = Favorite.query.filter_by(user_id=uid, book_id=book_id).first()
    if fav:
        db.session.delete(fav)
        favorited = False
        msg = "已取消收藏"
    else:
        db.session.add(Favorite(user_id=uid, book_id=book_id))
        favorited = True
        msg = "已加入收藏"
    db.session.commit()
    return jsonify(code=0, msg=msg, data={
        "favorited": favorited,
        "count": _count(book_id),
    })
