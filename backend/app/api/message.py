"""消息中心接口：订单会话、买卖双方沟通、未读提醒

设计说明：
  - 一条订单 = 一个会话，只有订单双方（买家/卖家）可以查看和发言。
  - msg_type="chat"   用户聊天消息，sender=发言者，receiver=交易对手。
  - msg_type="system" 订单事件通知，sender=系统，receiver=需要被提醒的一方。
  - 同一订单下所有消息对双方都可见（保留完整上下文）；未读数只统计 receiver=自己 的未读消息。
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import Message, Order

message_bp = Blueprint("message", __name__, url_prefix="/api/message")

MAX_CONTENT_LEN = 500


def _order_for_user(oid: int, uid: int):
    """校验订单存在且当前用户是订单双方之一"""
    o = Order.query.get(oid)
    if not o:
        return None
    if uid not in (o.buyer_id, o.seller_id):
        return None
    return o


def _other_party(o: Order, uid: int) -> int:
    return o.seller_id if uid == o.buyer_id else o.buyer_id


def _conversation_payload(o: Order, uid: int) -> dict:
    last = (
        Message.query.filter_by(order_id=o.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .first()
    )
    unread = Message.query.filter_by(order_id=o.id, receiver_id=uid, is_read=False).count()
    other = o.seller if uid == o.buyer_id else o.buyer
    return {
        "order_id": o.id,
        "book_id": o.book_id,
        "book_title": o.book.title if o.book else None,
        "book_cover": o.book.cover_url if o.book else None,
        "order_status": o.status,
        "price": float(o.price) if o.price is not None else None,
        "role": "buyer" if uid == o.buyer_id else "seller",
        "counterparty": {
            "id": other.id,
            "nickname": other.nickname,
            "is_student_verified": other.is_student_verified,
        },
        "last_message": last.to_dict() if last else None,
        "unread": unread,
        "updated_at": last.created_at.isoformat() if last and last.created_at else
                      (o.updated_at.isoformat() if o.updated_at else None),
    }


@message_bp.get("/conversations")
@jwt_required()
def conversations():
    """我参与的所有订单会话（按最后消息时间倒序）"""
    uid = int(get_jwt_identity())
    orders = (
        Order.query.filter(db.or_(Order.buyer_id == uid, Order.seller_id == uid))
        .order_by(Order.updated_at.desc())
        .all()
    )
    items = [_conversation_payload(o, uid) for o in orders]
    items.sort(key=lambda x: x["updated_at"] or "", reverse=True)
    return jsonify(code=0, data={"items": items})


@message_bp.get("/orders/<int:oid>/messages")
@jwt_required()
def list_messages(oid: int):
    """某订单的全部消息；打开即把发给当前用户的未读消息标记为已读"""
    uid = int(get_jwt_identity())
    o = _order_for_user(oid, uid)
    if not o:
        return jsonify(code=403, msg="无权查看该会话"), 403

    msgs = (
        Message.query.filter_by(order_id=oid)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    # 标记已读
    Message.query.filter_by(order_id=oid, receiver_id=uid, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()

    other = o.seller if uid == o.buyer_id else o.buyer
    return jsonify(
        code=0,
        data={
            "items": [m.to_dict() for m in msgs],
            "order_id": o.id,
            "order_status": o.status,
            "book_title": o.book.title if o.book else None,
            "counterparty": {"id": other.id, "nickname": other.nickname},
        },
    )


@message_bp.post("/orders/<int:oid>/messages")
@jwt_required()
def send_message(oid: int):
    """发送聊天消息（仅订单双方）"""
    uid = int(get_jwt_identity())
    o = _order_for_user(oid, uid)
    if not o:
        return jsonify(code=403, msg="无权在该会话发言"), 403

    data = request.get_json(silent=True) or {}
    content = (data.get("content") or "").strip()
    if not content:
        return jsonify(code=400, msg="消息内容不能为空"), 400
    if len(content) > MAX_CONTENT_LEN:
        return jsonify(code=400, msg=f"消息不能超过 {MAX_CONTENT_LEN} 字"), 400

    m = Message(
        order_id=oid,
        sender_id=uid,
        receiver_id=_other_party(o, uid),
        content=content,
        msg_type="chat",
        is_read=False,
    )
    db.session.add(m)
    db.session.commit()
    return jsonify(code=0, msg="已发送", data=m.to_dict()), 201


@message_bp.get("/unread")
@jwt_required()
def unread_count():
    """当前用户未读消息总数（前端轮询用于红点提醒）"""
    uid = int(get_jwt_identity())
    total = Message.query.filter_by(receiver_id=uid, is_read=False).count()
    return jsonify(code=0, data={"unread": total})
