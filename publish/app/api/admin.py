"""管理员 · 用户管理接口

权限：所有接口都要求登录且当前用户 is_admin=True。
第一个管理员请用命令行脚本创建：python make_admin.py 学号
之后就可以在本页面把其他用户直接设为管理员，不必再碰数据库。
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import func, or_

from app.extensions import db
from app.models import Book, Order, User

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _me():
    return User.query.get(int(get_jwt_identity()))


def _deny_if_not_admin():
    """返回 (user, error_response)；是管理员时 error_response 为 None"""
    me = _me()
    if not me:
        return None, (jsonify(code=401, msg="登录已失效，请重新登录"), 401)
    if not me.is_admin:
        return None, (jsonify(code=403, msg="仅管理员可操作"), 403)
    return me, None


@admin_bp.get("/users")
@jwt_required()
def list_users():
    """用户列表（支持按学号/昵称/邮箱模糊搜索）"""
    me, err = _deny_if_not_admin()
    if err:
        return err

    kw = (request.args.get("q") or "").strip()
    query = User.query
    if kw:
        like = "%" + kw + "%"
        query = query.filter(
            or_(User.student_id.like(like), User.nickname.like(like), User.email.like(like))
        )
    users = query.order_by(User.id).all()

    # 用 Python 聚合，避免绑定 SQLite / MySQL 方言
    book_counts = {}
    for bid, cnt in db.session.query(Book.seller_id, func.count(Book.id)).group_by(Book.seller_id):
        book_counts[bid] = cnt
    buy_counts = {}
    for uid, cnt in db.session.query(Order.buyer_id, func.count(Order.id)).group_by(Order.buyer_id):
        buy_counts[uid] = cnt
    sell_counts = {}
    for uid, cnt in db.session.query(Order.seller_id, func.count(Order.id)).group_by(Order.seller_id):
        sell_counts[uid] = cnt

    items = []
    for u in users:
        d = u.to_dict()
        d.update({
            "book_count": book_counts.get(u.id, 0),
            "buy_order_count": buy_counts.get(u.id, 0),
            "sell_order_count": sell_counts.get(u.id, 0),
            "is_self": u.id == me.id,
        })
        items.append(d)

    return jsonify(code=0, msg="ok", data={
        "items": items,
        "total": len(items),
        "admin_count": sum(1 for u in users if u.is_admin),
    })


@admin_bp.post("/users/<int:uid>/admin")
@jwt_required()
def set_admin(uid):
    """授予 / 撤销管理员"""
    me, err = _deny_if_not_admin()
    if err:
        return err
    if uid == me.id:
        return jsonify(code=400, msg="不能修改自己的管理员身份"), 400

    target = User.query.get(uid)
    if not target:
        return jsonify(code=404, msg="用户不存在"), 404

    data = request.get_json(silent=True) or {}
    flag = data.get("is_admin")
    if not isinstance(flag, bool):
        return jsonify(code=400, msg="参数 is_admin 需为 true / false"), 400
    if not flag and target.is_admin:
        # 至少保留一名管理员，避免把所有入口锁死
        others = User.query.filter(User.id != uid, User.is_admin.is_(True)).count()
        if others < 1:
            return jsonify(code=400, msg="至少需要保留一名管理员"), 400

    target.is_admin = flag
    db.session.commit()
    return jsonify(
        code=0,
        msg=("已将「%s」设为管理员" % target.nickname) if flag else ("已撤销「%s」的管理员" % target.nickname),
        data=target.to_dict(),
    )


@admin_bp.post("/users/<int:uid>/status")
@jwt_required()
def set_status(uid):
    """禁用 / 启用账号"""
    me, err = _deny_if_not_admin()
    if err:
        return err
    if uid == me.id:
        return jsonify(code=400, msg="不能禁用自己的账号"), 400

    target = User.query.get(uid)
    if not target:
        return jsonify(code=404, msg="用户不存在"), 404
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("active", "disabled"):
        return jsonify(code=400, msg="status 只能是 active 或 disabled"), 400

    target.status = status
    db.session.commit()
    return jsonify(
        code=0,
        msg=("已启用「%s」" % target.nickname) if status == "active" else ("已禁用「%s」" % target.nickname),
        data=target.to_dict(),
    )
