"""交易模块接口：下单 / 议价 / 交付 / 订单管理

统一返回结构:
    {"code": 0, "msg": "...", "data": {...}}   # 成功
    {"code": 4xx, "msg": "..."}                  # 业务失败

交付方式（delivery_method）只有两种，全程不需要任何确认码/取件码:
    face = 见面给：当面把书交给买家，任意一方确认完成即可
    drop = 不见面给：卖家把书放到约定地点并填写地点，买家自取后确认收货

交易流程状态机:
    pending  --(卖家接受原价 / 接受议价)-->  accepted
      accepted --[face] (任意一方确认完成)----------> completed
      accepted --[drop] (卖家登记地点 → 买家确认收货) --> completed
    pending  --(任意一方取消 / 卖家拒绝)-->  cancelled / rejected
    accepted --(任意一方取消)------------->  cancelled

说明：老版本使用过 face 码 / locker 取件码，相关历史列保留在库中以免迁移丢数据，
但本模块一律不再生成、校验或返回任何码。/confirm、/pickup、/locker 三个旧路径
保留为兼容别名，内部转到新的「确认完成 / 登记地点」逻辑。
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import Book, Message, Offer, Order, User

trade_bp = Blueprint("trade", __name__, url_prefix="/api/trade")

# 交付方式
DELIVERY_FACE = "face"
DELIVERY_DROP = "drop"
DELIVERY_METHODS = (DELIVERY_FACE, DELIVERY_DROP)


def _parse_float(value, default=None):
    try:
        return float(value) if value not in (None, "") else default
    except (InvalidOperation, ValueError, TypeError):
        return default


def _role(o: Order, uid: int):
    if o.buyer_id == uid:
        return "buyer"
    if o.seller_id == uid:
        return "seller"
    return None


def _other(o: Order, uid: int) -> int:
    """交易对手的用户 id"""
    return o.seller_id if uid == o.buyer_id else o.buyer_id


def _book_title(o: Order) -> str:
    return o.book.title if o.book else "书籍"


def _nick(uid: int) -> str:
    u = User.query.get(uid)
    return u.nickname if u else "用户"


def _notify(receiver_id: int, o: Order, content: str):
    """生成一条订单事件系统通知（sender=系统），随当前事务一起提交。"""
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


def _method(o: Order) -> str:
    """归一化的交付方式，兼容历史订单（locker / 空值都按对应新值处理）"""
    if o.delivery_method == "locker":
        return DELIVERY_DROP
    return o.delivery_method if o.delivery_method in DELIVERY_METHODS else DELIVERY_FACE


def _method_text(method: str) -> str:
    return "不见面给（放到约定地点自取）" if method == DELIVERY_DROP else "见面给"


def _order_payload(o: Order, role: str):
    d = o.to_dict(role=role, with_book=True)
    other = o.seller if role == "buyer" else o.buyer
    d["counterparty"] = {
        "id": other.id,
        "nickname": other.nickname,
        "credit_score": other.credit_score,
        "is_student_verified": other.is_student_verified,
    }
    d["role"] = role
    d["offers"] = [of.to_dict() for of in o.offers.order_by(Offer.created_at.asc()).all()]
    d["delivery_method"] = _method(o)
    return d


# ------------------------------------------------------------
# 下单
# ------------------------------------------------------------
@trade_bp.post("/order")
@jwt_required()
def create_order():
    """买家对一本书下单（默认成交价=书价，等待卖家确认/议价）

    可选字段：
        delivery_method: face（见面给，默认）或 drop（不见面给）
        delivery_note:   交付备注（选填）
    """
    uid = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    book_id = data.get("book_id")
    if not book_id:
        return jsonify(code=400, msg="缺少 book_id"), 400
    book = Book.query.get(book_id)
    if not book:
        return jsonify(code=404, msg="书籍不存在"), 404
    if book.status != "on_sale":
        return jsonify(code=400, msg="该书已下架或已售出"), 400
    if book.seller_id == uid:
        return jsonify(code=400, msg="不能购买自己发布的书"), 400

    method = data.get("delivery_method") or DELIVERY_FACE
    if method == "locker":  # 历史值兼容
        method = DELIVERY_DROP
    if method not in DELIVERY_METHODS:
        return jsonify(code=400, msg="交付方式只能是 face 或 drop"), 400
    note = (data.get("delivery_note") or "").strip()[:255] or None

    # 避免对同一本书重复发起进行中的订单
    exist = (
        Order.query.filter_by(book_id=book_id, buyer_id=uid)
        .filter(Order.status.in_(["pending", "accepted"]))
        .first()
    )
    if exist:
        return (
            jsonify(code=400, msg="您已对该书发起过订单", data=exist.to_dict(role="buyer")),
            400,
        )

    o = Order(
        book_id=book_id,
        buyer_id=uid,
        seller_id=book.seller_id,
        price=book.price,
        status="pending",
        delivery_method=method,
        delivery_note=note,
    )
    db.session.add(o)
    db.session.flush()  # 先拿到 o.id，供系统通知关联订单
    extra = f"，备注：{note}" if note else ""
    _notify(
        o.seller_id,
        o,
        f"📦 新订单：买家「{_nick(uid)}」对《{_book_title(o)}》发起了订单"
        f"（¥{float(o.price):.2f}，交付方式：{_method_text(method)}{extra}），等待卖家确认或议价",
    )
    db.session.commit()
    return (
        jsonify(code=0, msg="下单成功，已通知卖家", data=o.to_dict(role="buyer")),
        201,
    )


# ------------------------------------------------------------
# 我的订单（买 / 卖视角）
# ------------------------------------------------------------
@trade_bp.get("/orders")
@jwt_required()
def my_orders():
    uid = int(get_jwt_identity())
    role = request.args.get("role", "buyer")
    status = request.args.get("status")

    q = Order.query
    if role == "seller":
        q = q.filter(Order.seller_id == uid)
    else:
        q = q.filter(Order.buyer_id == uid)
    if status:
        q = q.filter(Order.status == status)

    items = q.order_by(Order.updated_at.desc()).limit(200).all()
    out = []
    for o in items:
        d = o.to_dict(role=role)
        other = o.seller if role == "buyer" else o.buyer
        d["counterparty"] = {
            "id": other.id,
            "nickname": other.nickname,
            "credit_score": other.credit_score,
            "is_student_verified": other.is_student_verified,
        }
        last = o.offers.order_by(Offer.created_at.desc()).first()
        d["latest_offer"] = last.to_dict() if last else None
        out.append(d)
    return jsonify(code=0, data={"items": out, "role": role})


# ------------------------------------------------------------
# 订单详情
# ------------------------------------------------------------
@trade_bp.get("/orders/<int:oid>")
@jwt_required()
def order_detail(oid: int):
    uid = int(get_jwt_identity())
    o = Order.query.get(oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权查看该订单"), 403
    return jsonify(code=0, data=_order_payload(o, role))


# ------------------------------------------------------------
# 议价出价
# ------------------------------------------------------------
@trade_bp.post("/orders/<int:oid>/offer")
@jwt_required()
def make_offer(oid: int):
    uid = int(get_jwt_identity())
    o = Order.query.get(oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权操作"), 403
    if o.status != "pending":
        return jsonify(code=400, msg="当前订单状态不可议价"), 400

    data = request.get_json(silent=True) or {}
    price = _parse_float(data.get("price"))
    if price is None or price <= 0:
        return jsonify(code=400, msg="出价不合法"), 400
    msg = (data.get("message") or "").strip() or None

    offer = Offer(
        order_id=o.id,
        proposer_id=uid,
        price=Decimal(str(price)),
        message=msg,
        status="pending",
    )
    db.session.add(offer)
    _notify(
        _other(o, uid),
        o,
        f"💰 议价：{'买家' if role == 'buyer' else '卖家'}「{_nick(uid)}」"
        f"对《{_book_title(o)}》出价 ¥{price:.2f}" + (f"（{msg}）" if msg else ""),
    )
    db.session.commit()
    return jsonify(code=0, msg="议价已发送，已通知对方", data=offer.to_dict()), 201


# ------------------------------------------------------------
# 答复议价（仅交易对手可答复）
# ------------------------------------------------------------
@trade_bp.post("/orders/<int:oid>/offer/<int:oid2>/respond")
@jwt_required()
def respond_offer(oid: int, oid2: int):
    uid = int(get_jwt_identity())
    o = Order.query.get(oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权操作"), 403

    offer = Offer.query.get(oid2)
    if not offer or offer.order_id != o.id:
        return jsonify(code=404, msg="议价记录不存在"), 404
    if offer.proposer_id == uid:
        return jsonify(code=400, msg="不能答复自己的议价"), 400
    if offer.status != "pending":
        return jsonify(code=400, msg="该议价已处理"), 400
    if o.status != "pending":
        return jsonify(code=400, msg="订单已不可议价"), 400

    data = request.get_json(silent=True) or {}
    action = data.get("action")
    if action not in ("accept", "reject"):
        return jsonify(code=400, msg="action 必须是 accept 或 reject"), 400

    if action == "accept":
        offer.status = "accepted"
        o.price = offer.price
        o.status = "accepted"
        o.updated_at = datetime.utcnow()
        # 其余未处理的议价一并置为拒绝
        Offer.query.filter(
            Offer.order_id == o.id, Offer.id != offer.id, Offer.status == "pending"
        ).update({"status": "rejected"})
        msg = "已接受议价，订单成立"
        if _method(o) == DELIVERY_DROP:
            tip = "请把书放到约定地点并在订单中填写地点，通知买家自取"
        else:
            tip = "请与买家约定时间地点当面交付"
        _notify(
            _other(o, uid),
            o,
            f"✅ 订单已成立：《{_book_title(o)}》成交价 ¥{float(o.price):.2f}，{tip}",
        )
    else:
        offer.status = "rejected"
        msg = "已拒绝该议价"
        _notify(
            offer.proposer_id,
            o,
            f"❌ 对方拒绝了你对《{_book_title(o)}》的 ¥{float(offer.price):.2f} 议价，可以重新出价",
        )

    db.session.commit()
    return jsonify(code=0, msg=msg, data=_order_payload(o, role))


# ------------------------------------------------------------
# 卖家接受原价
# ------------------------------------------------------------
@trade_bp.post("/orders/<int:oid>/accept")
@jwt_required()
def accept_order(oid: int):
    uid = int(get_jwt_identity())
    o = Order.query.get(oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    if o.seller_id != uid:
        return jsonify(code=403, msg="只有卖家可以确认订单"), 403
    if o.status != "pending":
        return jsonify(code=400, msg="订单已处理"), 400

    o.status = "accepted"
    o.updated_at = datetime.utcnow()
    if _method(o) == DELIVERY_DROP:
        tip = "请把书放到约定地点并在订单中填写地点，通知买家自取"
    else:
        tip = "请与买家约定时间地点当面交付，收到书后任意一方确认完成即可"
    _notify(
        o.buyer_id,
        o,
        f"✅ 卖家已接受订单：《{_book_title(o)}》成交价 ¥{float(o.price):.2f}，{tip}",
    )
    db.session.commit()
    return jsonify(code=0, msg="已接受订单，已通知买家", data=_order_payload(o, "seller"))


# ------------------------------------------------------------
# 卖家登记放置地点（仅「不见面给」订单）
# ------------------------------------------------------------
def _save_drop_location(oid: int, uid: int, location: str):
    o = Order.query.get(oid)
    if not o:
        return None, (jsonify(code=404, msg="订单不存在"), 404)
    if o.seller_id != uid:
        return None, (jsonify(code=403, msg="只有卖家可以登记放置地点"), 403)
    if o.status != "accepted":
        return None, (jsonify(code=400, msg="订单尚未成立，无法登记放置地点"), 400)
    if _method(o) != DELIVERY_DROP:
        return None, (jsonify(code=400, msg="该订单不是不见面交付"), 400)
    if not location:
        return None, (jsonify(code=400, msg="请填写放置地点"), 400)

    o.drop_location = location[:200]
    o.updated_at = datetime.utcnow()
    _notify(
        o.buyer_id,
        o,
        f"📍 书已放好：《{_book_title(o)}》放置在「{o.drop_location}」，"
        "请前往自取，拿到书后在订单中确认收货",
    )
    db.session.commit()
    return o, None


@trade_bp.post("/orders/<int:oid>/drop")
@jwt_required()
def set_drop_location(oid: int):
    uid = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    location = (data.get("location") or data.get("drop_location") or "").strip()
    o, err = _save_drop_location(oid, uid, location)
    if err:
        return err
    return jsonify(
        code=0, msg="放置地点已登记，已通知买家", data=_order_payload(o, "seller")
    )


# 旧路径 /locker 兼容：把 building + location 拼成一句地点，不再存任何码
@trade_bp.post("/orders/<int:oid>/locker")
@jwt_required()
def set_locker_alias(oid: int):
    uid = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    building = (data.get("building") or "").strip()
    location = (data.get("location") or "").strip()
    text = " ".join(x for x in (building, location) if x)
    o, err = _save_drop_location(oid, uid, text)
    if err:
        return err
    return jsonify(code=0, msg="放置地点已登记，已通知买家", data=_order_payload(o, "seller"))


# ------------------------------------------------------------
# 确认完成 / 确认收货（买卖双方均可，无需任何码）
# ------------------------------------------------------------
def _finish_order(oid: int, uid: int):
    """返回 (订单, 角色, 错误响应)；成功时错误响应为 None。"""
    o = Order.query.get(oid)
    if not o:
        return None, None, (jsonify(code=404, msg="订单不存在"), 404)
    role = _role(o, uid)
    if role is None:
        return None, None, (jsonify(code=403, msg="无权操作"), 403)
    if o.status != "accepted":
        return None, None, (jsonify(code=400, msg="订单尚未成立，无法确认完成"), 400)

    o.status = "completed"
    o.updated_at = datetime.utcnow()
    if o.book:
        o.book.status = "sold"  # 交易完成，书籍下架为已售
    _notify(
        _other(o, uid),
        o,
        f"🎉 交易完成：《{_book_title(o)}》已确认交付，感谢使用校园二手书平台",
    )
    db.session.commit()
    return o, role, None


@trade_bp.post("/orders/<int:oid>/finish")
@jwt_required()
def finish_order(oid: int):
    uid = int(get_jwt_identity())
    o, role, err = _finish_order(oid, uid)
    if err:
        return err
    return jsonify(code=0, msg="交易完成，已通知对方", data=_order_payload(o, role))


# 旧路径 /confirm、/pickup 兼容：忽略 code 字段，直接确认完成
@trade_bp.post("/orders/<int:oid>/confirm")
@jwt_required()
def confirm_alias(oid: int):
    uid = int(get_jwt_identity())
    o, role, err = _finish_order(oid, uid)
    if err:
        return err
    return jsonify(code=0, msg="交易完成，已通知对方", data=_order_payload(o, role))


@trade_bp.post("/orders/<int:oid>/pickup")
@jwt_required()
def pickup_alias(oid: int):
    return confirm_alias(oid)


# ------------------------------------------------------------
# 取消订单（买家或卖家，仅 pending/accepted 可取消）
# ------------------------------------------------------------
@trade_bp.post("/orders/<int:oid>/cancel")
@jwt_required()
def cancel_order(oid: int):
    uid = int(get_jwt_identity())
    o = Order.query.get(oid)
    if not o:
        return jsonify(code=404, msg="订单不存在"), 404
    role = _role(o, uid)
    if role is None:
        return jsonify(code=403, msg="无权操作"), 403
    if o.status not in ("pending", "accepted"):
        return jsonify(code=400, msg="当前状态不可取消"), 400

    o.status = "cancelled"
    o.updated_at = datetime.utcnow()
    _notify(_other(o, uid), o, f"⚠️ 订单已取消：《{_book_title(o)}》交易终止")
    db.session.commit()
    return jsonify(code=0, msg="订单已取消，已通知对方", data=_order_payload(o, role))


# ------------------------------------------------------------
# 管理员：全部订单（供后台管理与数据可视化）
# ------------------------------------------------------------
@trade_bp.get("/admin/orders")
@jwt_required()
def admin_orders():
    uid = int(get_jwt_identity())
    admin = User.query.get(uid)
    if not admin or not admin.is_admin:
        return jsonify(code=403, msg="无权限"), 403
    items = Order.query.order_by(Order.created_at.desc()).limit(500).all()
    return jsonify(
        code=0,
        data={
            "items": [o.to_dict(role=None, with_book=True) for o in items],
            "total": len(items),
        },
    )
