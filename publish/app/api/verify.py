"""学生认证（校园卡）接口

流程：用户上传校园卡图片 + 填写真实姓名/学号 -> 提交 -> 管理员审核 -> 通过后标记 is_student_verified
智能能力：提交时可调用 /ocr 对校园卡图片做 OCR 文字识别（自动提取姓名/学号），
         若本机未安装 Tesseract 引擎则优雅降级，提示用户手动填写。
"""
import os

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import StudentVerification, User

verify_bp = Blueprint("verify", __name__, url_prefix="/api/verify")


def _admin_user():
    uid = int(get_jwt_identity())
    return User.query.get(uid)


def _latest(user_id):
    return (
        StudentVerification.query.filter_by(user_id=user_id)
        .order_by(StudentVerification.submitted_at.desc())
        .first()
    )


@verify_bp.post("/submit")
@jwt_required()
def submit():
    """提交学生认证申请（需登录）"""
    uid = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    card_image = (data.get("card_image") or "").strip()
    if not card_image:
        return jsonify(code=400, msg="请先上传校园卡图片"), 400

    real_name = (data.get("real_name") or "").strip() or None
    card_student_id = (data.get("card_student_id") or "").strip() or None

    exist = _latest(uid)
    if exist and exist.status == "pending":
        # 覆盖上一次待审核的申请
        exist.real_name = real_name
        exist.card_student_id = card_student_id
        exist.card_image = card_image
        exist.review_note = None
        exist.reviewed_at = None
        exist.status = "pending"
        v = exist
    else:
        v = StudentVerification(
            user_id=uid,
            real_name=real_name,
            card_student_id=card_student_id,
            card_image=card_image,
            status="pending",
        )
        db.session.add(v)
    db.session.commit()
    return jsonify(code=0, msg="已提交，等待审核", data=v.to_dict())


@verify_bp.get("/status")
@jwt_required()
def status():
    """查看我的认证状态（需登录）"""
    uid = int(get_jwt_identity())
    v = _latest(uid)
    return jsonify(code=0, data=v.to_dict() if v else None)


@verify_bp.post("/ocr")
@jwt_required()
def ocr():
    """对校园卡图片做 OCR 识别（智能能力，可降级）"""
    data = request.get_json(silent=True) or {}
    url = (data.get("image_url") or "").strip()
    if not url:
        return jsonify(code=400, msg="缺少图片地址"), 400

    # 把 /static/uploads/xxx 映射到本地文件
    local = url
    if url.startswith("/static/"):
        local = os.path.join(current_app.static_folder, url[len("/static/"):])
    if not os.path.isfile(local):
        return jsonify(code=400, msg="图片文件不存在"), 400

    try:
        from PIL import Image
        import pytesseract
    except Exception as e:
        return jsonify(
            code=2,
            msg="本机未安装 OCR 引擎（Tesseract），请手动填写姓名/学号；已自动安装 pytesseract 但缺少系统引擎",
            data={"available": False, "error": str(e)},
        )

    try:
        img = Image.open(local).convert("L")  # 灰度化提升识别率
        text = pytesseract.image_to_string(img, lang="chi_sim+eng")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return jsonify(
            code=0,
            msg="识别完成",
            data={"available": True, "text": "\n".join(lines), "lines": lines},
        )
    except Exception as e:
        # Tesseract 引擎未安装会在这里抛出 TesseractNotFoundError
        return jsonify(
            code=2,
            msg="OCR 引擎不可用，请手动填写（需在系统安装 Tesseract 并配置中文包）",
            data={"available": False, "error": str(e)},
        )


@verify_bp.get("/list")
@jwt_required()
def list_all():
    """管理员：列出认证申请（可选 ?status=pending）"""
    admin = _admin_user()
    if not admin or not admin.is_admin:
        return jsonify(code=403, msg="无权限"), 403
    status = request.args.get("status")
    q = StudentVerification.query
    if status:
        q = q.filter(StudentVerification.status == status)
    items = q.order_by(StudentVerification.submitted_at.desc()).limit(200).all()
    return jsonify(code=0, data=[v.to_dict(with_user=True) for v in items])


@verify_bp.post("/<int:vid>/review")
@jwt_required()
def review(vid: int):
    """管理员：审核通过 / 拒绝"""
    admin = _admin_user()
    if not admin or not admin.is_admin:
        return jsonify(code=403, msg="无权限"), 403
    v = StudentVerification.query.get(vid)
    if not v:
        return jsonify(code=404, msg="申请不存在"), 404
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    note = (data.get("note") or "").strip() or None
    if action not in ("approve", "reject"):
        return jsonify(code=400, msg="action 必须是 approve 或 reject"), 400

    v.status = "approved" if action == "approve" else "rejected"
    v.review_note = note
    v.reviewer_id = admin.id
    from datetime import datetime
    v.reviewed_at = datetime.utcnow()
    v.user.is_student_verified = (action == "approve")
    db.session.commit()
    return jsonify(code=0, msg="已" + ("通过" if action == "approve" else "拒绝"), data=v.to_dict())
