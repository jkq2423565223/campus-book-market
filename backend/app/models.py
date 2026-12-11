from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class User(db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(db.String(32), unique=True, nullable=False, comment="学号")
    email = db.Column(db.String(120), unique=True, nullable=False, comment="邮箱")
    password_hash = db.Column(db.String(255), nullable=False, comment="密码哈希")

    nickname = db.Column(db.String(50), nullable=False, comment="昵称")
    avatar = db.Column(db.String(255), nullable=True, comment="头像URL")
    college = db.Column(db.String(100), nullable=True, comment="学院")
    major = db.Column(db.String(100), nullable=True, comment="专业")
    grade = db.Column(db.String(20), nullable=True, comment="年级")

    is_student_verified = db.Column(
        db.Boolean, default=False, comment="学生认证状态（校园卡审核）"
    )
    is_admin = db.Column(db.Boolean, default=False, comment="是否管理员")
    email_verified = db.Column(db.Boolean, default=False, comment="邮箱是否已验证")
    credit_score = db.Column(db.Integer, default=100, comment="信用分")
    status = db.Column(db.String(20), default="active", comment="active/disabled")

    # 登录异常保护
    failed_login_attempts = db.Column(db.Integer, default=0, comment="连续登录失败次数")
    locked_until = db.Column(db.DateTime, nullable=True, comment="锁定截止时间")

    # 登录痕迹（用于异地登录提示）
    last_login_ip = db.Column(db.String(64), nullable=True)
    last_login_at = db.Column(db.DateTime, nullable=True)

    # 邮箱验证码
    email_code = db.Column(db.String(10), nullable=True)
    email_code_expire = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "student_id": self.student_id,
            "nickname": self.nickname,
            "email": self.email,
            "email_verified": self.email_verified,
            "is_student_verified": self.is_student_verified,
            "is_admin": bool(self.is_admin),
            "credit_score": self.credit_score,
            "college": self.college,
            "major": self.major,
            "grade": self.grade,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class TokenBlocklist(db.Model):
    """退出登录后登记的失效令牌表"""

    __tablename__ = "token_blocklist"

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 书籍品相可选值
BOOK_CONDITIONS = ["全新", "几乎全新", "轻度使用", "明显使用痕迹", "破损或缺页"]
# 书籍状态：在售 / 已售 / 已下架
BOOK_STATUS = ["on_sale", "sold", "off_shelf"]


class Category(db.Model):
    """书籍分类（支持二级：父分类 -> 子分类）"""

    __tablename__ = "category"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, comment="分类名称")
    parent_id = db.Column(
        db.Integer, db.ForeignKey("category.id"), nullable=True, comment="父分类ID，顶级为NULL"
    )
    sort = db.Column(db.Integer, default=0, comment="排序权重")

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "parent_id": self.parent_id, "sort": self.sort}


class Book(db.Model):
    """二手书商品"""

    __tablename__ = "book"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    title = db.Column(db.String(200), nullable=False, comment="书名")
    author = db.Column(db.String(100), nullable=True, comment="作者")
    isbn = db.Column(db.String(20), nullable=True, index=True, comment="ISBN")
    publisher = db.Column(db.String(100), nullable=True, comment="出版社")

    cover_url = db.Column(db.String(512), nullable=True, comment="封面图URL")
    price = db.Column(db.Numeric(10, 2), nullable=False, comment="售价")
    original_price = db.Column(db.Numeric(10, 2), nullable=True, comment="原价")
    condition = db.Column(db.String(20), nullable=False, comment="品相：" + "/".join(BOOK_CONDITIONS))

    category_id = db.Column(
        db.Integer, db.ForeignKey("category.id"), nullable=True, comment="分类"
    )
    description = db.Column(db.Text, nullable=True, comment="书籍描述")
    campus = db.Column(db.String(100), nullable=True, comment="交易校区/地点")

    status = db.Column(db.String(20), default="on_sale", comment="on_sale/sold/off_shelf")
    seller_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="卖家"
    )
    views = db.Column(db.Integer, default=0, comment="浏览量")

    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    seller = db.relationship(
        "User", backref=db.backref("books", lazy="dynamic")
    )
    category = db.relationship("Category")

    def to_dict(self, with_seller: bool = True) -> dict:
        d = {
            "id": self.id,
            "title": self.title,
            "author": self.author,
            "isbn": self.isbn,
            "publisher": self.publisher,
            "cover_url": self.cover_url,
            "price": float(self.price) if self.price is not None else None,
            "original_price": float(self.original_price) if self.original_price is not None else None,
            "condition": self.condition,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "description": self.description,
            "campus": self.campus,
            "status": self.status,
            "views": self.views,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if with_seller and self.seller:
            d["seller"] = {
                "id": self.seller.id,
                "nickname": self.seller.nickname,
                "college": self.seller.college,
                "credit_score": self.seller.credit_score,
                "is_student_verified": self.seller.is_student_verified,
            }
        return d


# 学生认证状态：待审核 / 已通过 / 已拒绝
VERIFY_STATUS = ["pending", "approved", "rejected"]


class StudentVerification(db.Model):
    """学生认证（校园卡）申请记录"""

    __tablename__ = "student_verification"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="申请人"
    )
    real_name = db.Column(db.String(50), nullable=True, comment="持卡人真实姓名")
    card_student_id = db.Column(db.String(32), nullable=True, comment="校园卡识别/填写的学号")
    card_image = db.Column(db.String(512), nullable=True, comment="校园卡图片URL")
    status = db.Column(db.String(20), default="pending", comment="pending/approved/rejected")
    review_note = db.Column(db.String(255), nullable=True, comment="审核备注")
    reviewer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True, comment="审核人")
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", foreign_keys=[user_id], backref=db.backref("verifications", lazy="dynamic"))

    def to_dict(self, with_user: bool = False) -> dict:
        d = {
            "id": self.id,
            "user_id": self.user_id,
            "real_name": self.real_name,
            "card_student_id": self.card_student_id,
            "card_image": self.card_image,
            "status": self.status,
            "review_note": self.review_note,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
        }
        if with_user and self.user:
            d["user"] = {"id": self.user.id, "nickname": self.user.nickname, "student_id": self.user.student_id}
        return d


# ============================================================
# 交易模块：订单 + 议价
# ============================================================
# 订单状态：待确认 / 已接受(待面交) / 已完成 / 已取消 / 已拒绝
ORDER_STATUS = ["pending", "accepted", "completed", "cancelled", "rejected"]
# 议价状态：待答复 / 已接受 / 已拒绝
OFFER_STATUS = ["pending", "accepted", "rejected"]


class Order(db.Model):
    """二手书交易订单"""
    __tablename__ = "trade_order"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    book_id = db.Column(
        db.Integer, db.ForeignKey("book.id"), nullable=False, index=True, comment="关联书籍"
    )
    buyer_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="买家"
    )
    seller_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="卖家"
    )
    # 成交价：默认等于书籍售价，议价被接受后更新为议价金额
    price = db.Column(db.Numeric(10, 2), nullable=False, comment="成交价")
    status = db.Column(
        db.String(20), default="pending", comment="pending/accepted/completed/cancelled/rejected"
    )
    # ---- 交付方式（极简版：没有任何确认码 / 取件码）----
    # face = 见面给：当面把书交给买家，任意一方确认完成即可
    # drop = 不见面给：卖家把书放到约定地点，填写地点后通知买家自取，买家确认收货
    # 历史数据中的 locker 一律按 drop 处理；confirmation_code / locker_* 列保留仅为
    # 兼容旧库，不再参与任何业务逻辑，接口也不再返回。
    delivery_method = db.Column(
        db.String(16), default="face", nullable=True, comment="交付方式 face/drop"
    )
    delivery_note = db.Column(db.String(255), nullable=True, comment="买家下单时的交付备注（选填）")
    drop_location = db.Column(
        db.String(200), nullable=True, comment="不见面交付时卖家登记的放置地点"
    )
    # ---- 历史遗留列，勿在新代码中使用 ----
    confirmation_code = db.Column(db.String(6), nullable=True)
    locker_building = db.Column(db.String(64), nullable=True)
    locker_location = db.Column(db.String(128), nullable=True)
    locker_code = db.Column(db.String(32), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    book = db.relationship("Book")
    buyer = db.relationship("User", foreign_keys=[buyer_id])
    seller = db.relationship("User", foreign_keys=[seller_id])

    def to_dict(self, role: str = None, with_book: bool = True) -> dict:
        d = {
            "id": self.id,
            "book_id": self.book_id,
            "buyer_id": self.buyer_id,
            "seller_id": self.seller_id,
            "price": float(self.price) if self.price is not None else None,
            "status": self.status,
            "delivery_method": "drop" if self.delivery_method == "locker" else (self.delivery_method or "face"),
            "delivery_note": self.delivery_note,
            "drop_location": self.drop_location,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if with_book and self.book:
            d["book"] = {
                "id": self.book.id,
                "title": self.book.title,
                "author": self.book.author,
                "cover_url": self.book.cover_url,
                "condition": self.book.condition,
                "campus": self.book.campus,
                "status": self.book.status,
            }
        return d


class Offer(db.Model):
    """议价记录：买家/卖家就某订单提出的出价与留言"""
    __tablename__ = "trade_offer"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("trade_order.id"), nullable=False, index=True, comment="关联订单"
    )
    proposer_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, comment="出价方"
    )
    price = db.Column(db.Numeric(10, 2), nullable=False, comment="出价金额")
    message = db.Column(db.String(255), nullable=True, comment="议价留言")
    status = db.Column(
        db.String(20), default="pending", comment="pending/accepted/rejected"
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    proposer = db.relationship("User")
    order = db.relationship("Order", backref=db.backref("offers", lazy="dynamic"))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_id": self.order_id,
            "proposer_id": self.proposer_id,
            "proposer_name": self.proposer.nickname if self.proposer else None,
            "price": float(self.price) if self.price is not None else None,
            "message": self.message,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ============================================================
# 消息模块：基于订单的买卖双方沟通 + 系统事件通知
# ============================================================
# 消息类型：chat=用户聊天；system=订单事件系统通知
MSG_TYPES = ["chat", "system"]


class Message(db.Model):
    """订单会话消息（一条订单 = 一个会话）

    sender_id 为 NULL 表示系统发出的通知；
    receiver_id 指向收件人（聊天=交易对手，系统通知=需要被提醒的一方）。
    同一订单下的消息对订单双方都可见，便于保留完整沟通上下文。
    """
    __tablename__ = "message"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("trade_order.id"), nullable=False, index=True, comment="关联订单"
    )
    sender_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=True, comment="发送者，NULL=系统"
    )
    receiver_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=True, index=True, comment="收件人"
    )
    content = db.Column(db.Text, nullable=False, comment="消息内容")
    msg_type = db.Column(db.String(20), default="chat", comment="chat/system")
    is_read = db.Column(db.Boolean, default=False, index=True, comment="是否已读")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])
    order = db.relationship("Order", backref=db.backref("messages", lazy="dynamic"))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_id": self.order_id,
            "sender_id": self.sender_id,
            "sender_name": self.sender.nickname if self.sender else "系统通知",
            "receiver_id": self.receiver_id,
            "content": self.content,
            "msg_type": self.msg_type,
            "is_read": bool(self.is_read),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ============================================================
# 收藏模块：用户收藏感兴趣的书籍
# ============================================================
class Favorite(db.Model):
    """收藏记录（同一用户对同一本书只能收藏一次）"""

    __tablename__ = "favorite"
    __table_args__ = (
        db.UniqueConstraint("user_id", "book_id", name="uq_favorite_user_book"),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="收藏人"
    )
    book_id = db.Column(
        db.Integer, db.ForeignKey("book.id"), nullable=False, index=True, comment="书籍"
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    book = db.relationship("Book")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "book_id": self.book_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "book": self.book.to_dict() if self.book else None,
        }


# ============================================================
# 评价模块：交易完成后买卖双方互评，联动信用分
# ============================================================
class Review(db.Model):
    """一条订单中，一方对另一方的评价（每人每单限一次）"""

    __tablename__ = "review"
    __table_args__ = (
        db.UniqueConstraint("order_id", "rater_id", name="uq_review_order_rater"),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("trade_order.id"), nullable=False, index=True, comment="关联订单"
    )
    rater_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="评价人"
    )
    target_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True, comment="被评价人"
    )
    rater_role = db.Column(db.String(10), nullable=False, comment="评价人角色 buyer/seller")
    rating = db.Column(db.Integer, nullable=False, comment="评分 1-5 星")
    content = db.Column(db.String(300), nullable=True, comment="评价文字")
    tag = db.Column(db.String(30), nullable=True, comment="快捷标签，如 书况相符")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    rater = db.relationship("User", foreign_keys=[rater_id])
    target = db.relationship("User", foreign_keys=[target_id])
    order = db.relationship("Order", backref=db.backref("reviews", lazy="dynamic"))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_id": self.order_id,
            "rater_id": self.rater_id,
            "rater_name": self.rater.nickname if self.rater else "用户",
            "target_id": self.target_id,
            "rater_role": self.rater_role,
            "rating": self.rating,
            "content": self.content,
            "tag": self.tag,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
