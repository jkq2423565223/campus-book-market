"""交易评价模块：订单完成后买卖双方互评，并联动信用分

统一返回结构:
    {"code": 0, "msg": "...", "data": {...}}   # 成功
    {"code": 4xx, "msg": "..."}                  # 业务失败

规则:
    - 只有订单双方、且订单状态为 completed 时才能评价
    - 每人每单只能评价一次，不能评价自己
    - 评分 1-5 星；信用分按该用户收到的全部评价重算（幂等）
    - 评价后给对方生成一条系统通知，消息中心可见
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import Message, Order, Review, User

review_bp = Blueprint("review", __name__, url_prefix="/api/review")

# 不同星级对信用分的影响（基于全部评价重算，避免重复提交造成漂移）
RATING_DELTA = {1: -6, 2: -4, 3: 0, 4: 1, 5: 2}
ALLOWED_TAGS = ["书况相符", "交易爽快", "沟通及时", "交付准时", "包装仔细", "有待改进"]


def _role(o: Order, uid: int):
    if o.buyer_id == uid:
        return "buyer"
    if o.seller_id == uid:
        return "seller"
    return None


def _recalc_credit(target_id: int):
    """按被评价人收到的所有评价重算信用分，并夹在 0-100 之间"""
    rows = db.session.query(Review.rating).filter(Review.target_id == target_id).all()
    score = 100 + sum(RATING_DELTA.get(int(r[0]), 0) for r in rows)
    u = db.session.get(User, target_id)
    if u:
        u.credit_score = max(0, min(100, score))
    return u.credit_score if u else 100


def _notify(receiver_id: int, o: Order, content: str):
    db.session.add(
        Message(
            order_id=o.id,
            sender_id=None,
            receiver_id=receiver_id,
            content=content,
            msg_type="system",
            is_read=False,
        )
    )


@review_bp.get("/order/<int:oid>")
@jwt_required()
def order_reviews(oid: int):
    """某订单的评价状态：我能否评价、我已提交的评价、双方评价列表"""
    uid = int(get_jwt_identity())
    o = db.session.get(Order, oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权查看该订单评价"), 403

    reviews = (
        Review.query.filter_by(order_id=oid).order_by(Review.created_at.asc()).all()
    )
    mine = next((r for r in reviews if r.rater_id == uid), None)
    return jsonify(
        code=0,
        data={
            "order_id": oid,
            "order_status": o.status,
            "role": role,
            "can_review": o.status == "completed" and mine is None,
            "my_review": mine.to_dict() if mine else None,
            "items": [r.to_dict() for r in reviews],
            "total": len(reviews),
            "tags": ALLOWED_TAGS,
        },
    )


@review_bp.post("/order/<int:oid>")
@jwt_required()
def submit_review(oid: int):
    """对已完成订单的交易对手提交评价"""
    uid = int(get_jwt_identity())
    o = db.session.get(Order, oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权评价该订单"), 403
    if o.status != "completed":
        return jsonify(code=400, msg="交易完成后才能评价"), 400

    exists = Review.query.filter_by(order_id=oid, rater_id=uid).first()
    if exists:
        return jsonify(code=400, msg="你已经评价过这笔交易了"), 400

    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if rating not in RATING_DELTA:
        return jsonify(code=400, msg="评分必须是 1-5 星"), 400

    content = (data.get("content") or "").strip()
    if len(content) > 300:
        return jsonify(code=400, msg="评价内容不能超过 300 字"), 400
    tag = (data.get("tag") or "").strip()
    if tag and tag not in ALLOWED_TAGS:
        tag = None

    target_id = o.seller_id if role == "buyer" else o.buyer_id
    r = Review(
        order_id=oid,
        rater_id=uid,
        target_id=target_id,
        rater_role=role,
        rating=rating,
        content=content or None,
        tag=tag or None,
    )
    db.session.add(r)
    db.session.flush()
    new_score = _recalc_credit(target_id)
    _notify(
        target_id,
        o,
        f"⭐ 你收到一条交易评价：{'买家' if role == 'buyer' else '卖家'}给出 {rating} 星"
        + (f"（{tag}）" if tag else "")
        + "，可在订单详情中查看",
    )
    db.session.commit()
    return jsonify(
        code=0,
        msg="评价成功，感谢你的反馈",
        data={"review": r.to_dict(), "target_credit_score": new_score},
    ), 201


def _summary(uid: int):
    if not db.session.get(User, uid):
        return None
    rows = (
        Review.query.filter_by(target_id=uid)
        .order_by(Review.created_at.desc())
        .limit(50)
        .all()
    )
    dist = {str(i): 0 for i in range(1, 6)}
    for r in rows:
        key = str(r.rating)
        if key in dist:
            dist[key] += 1
    total = len(rows)
    avg = round(sum(r.rating for r in rows) / total, 1) if total else None
    return {
        "user_id": uid,
        "total": total,
        "avg_rating": avg,
        "distribution": dist,
        "items": [r.to_dict() for r in rows[:10]],
    }


@review_bp.get("/user/<int:uid>")
@jwt_required()
def user_reviews(uid: int):
    """某用户收到的评价汇总：平均分、星级分布、最近评价（登录即可查看）"""
    data = _summary(uid)
    if data is None:
        return jsonify(code=404, msg="用户不存在"), 404
    return jsonify(code=0, data=data)


@review_bp.get("/mine")
@jwt_required()
def my_reviews():
    """我收到的评价（个人中心用）"""
    uid = int(get_jwt_identity())
    return jsonify(code=0, data=_summary(uid))
