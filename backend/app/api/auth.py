"""注册 / 登录 / 鉴权 / 改密 / 邮箱验证 接口

统一返回结构:
    {"code": 0, "msg": "..."， "data": {...}}   # 成功
    {"code": 4xx, "msg": "..."}                  # 业务失败
"""
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)

from app.extensions import db
from app.models import TokenBlocklist, User
from app.utils.security import (
    generate_code,
    is_valid_email,
    is_valid_password,
    is_valid_student_id,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    student_id = (data.get("student_id") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""
    nickname = (data.get("nickname") or "").strip()

    if not is_valid_student_id(student_id):
        return jsonify(code=400, msg="学号格式不正确（6-20位字母或数字）"), 400
    if not is_valid_email(email):
        return jsonify(code=400, msg="邮箱格式不正确"), 400
    if not is_valid_password(password):
        return jsonify(code=400, msg="密码长度需为6-64位"), 400
    if not nickname:
        return jsonify(code=400, msg="昵称不能为空"), 400

    if User.query.filter_by(student_id=student_id).first():
        return jsonify(code=409, msg="该学号已注册"), 409
    if User.query.filter_by(email=email).first():
        return jsonify(code=409, msg="该邮箱已被使用"), 409

    user = User(student_id=student_id, email=email, nickname=nickname)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    access = create_access_token(identity=str(user.id))
    refresh = create_refresh_token(identity=str(user.id))
    return (
        jsonify(
            code=0,
            msg="注册成功",
            data={
                "user": user.to_dict(),
                "access_token": access,
                "refresh_token": refresh,
            },
        ),
        201,
    )


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or "").strip()
    password = data.get("password") or ""
    if not identifier or not password:
        return jsonify(code=400, msg="请输入账号和密码"), 400

    user = User.query.filter(
        (User.student_id == identifier) | (User.email == identifier)
    ).first()

    if not user:
        return jsonify(code=401, msg="账号或密码错误"), 401
    if user.status == "disabled":
        return jsonify(code=403, msg="账号已被禁用，请联系管理员"), 403
    if user.is_locked():
        return jsonify(code=423, msg="账号已锁定，请稍后再试"), 423
    if not user.check_password(password):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= current_app.config["MAX_FAILED_LOGINS"]:
            user.locked_until = datetime.utcnow() + timedelta(
                minutes=current_app.config["LOCK_MINUTES"]
            )
        db.session.commit()
        return jsonify(code=401, msg="账号或密码错误"), 401

    # 登录成功：重置失败计数，记录登录痕迹
    prev_ip = user.last_login_ip
    user.failed_login_attempts = 0
    user.locked_until = None
    new_ip = bool(prev_ip) and prev_ip != request.remote_addr
    user.last_login_ip = request.remote_addr
    user.last_login_at = datetime.utcnow()
    db.session.commit()

    access = create_access_token(identity=str(user.id))
    refresh = create_refresh_token(identity=str(user.id))
    return jsonify(
        code=0,
        msg="登录成功",
        data={
            "user": user.to_dict(),
            "access_token": access,
            "refresh_token": refresh,
            "new_device_login": new_ip,
        },
    )


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    uid = get_jwt_identity()
    access = create_access_token(identity=uid)
    return jsonify(code=0, data={"access_token": access})


@auth_bp.post("/logout")
@jwt_required()
def logout():
    jti = get_jwt()["jti"]
    db.session.add(TokenBlocklist(jti=jti))
    db.session.commit()
    return jsonify(code=0, msg="已退出登录")


@auth_bp.get("/me")
@jwt_required()
def me():
    uid = get_jwt_identity()
    user = db.session.get(User, int(uid))
    if not user:
        return jsonify(code=404, msg="用户不存在"), 404
    return jsonify(code=0, data=user.to_dict())


@auth_bp.post("/change-password")
@jwt_required()
def change_password():
    uid = get_jwt_identity()
    user = db.session.get(User, int(uid))
    if not user:
        return jsonify(code=404, msg="用户不存在"), 404

    data = request.get_json(silent=True) or {}
    old = data.get("old_password") or ""
    new = data.get("new_password") or ""
    if not user.check_password(old):
        return jsonify(code=400, msg="原密码错误"), 400
    if not is_valid_password(new):
        return jsonify(code=400, msg="新密码长度需为6-64位"), 400

    user.set_password(new)
    db.session.commit()
    return jsonify(code=0, msg="密码修改成功")


@auth_bp.post("/send-verify-code")
def send_verify_code():
    """发送邮箱验证码（开发模式下直接随响应返回，便于联调）"""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()
    if not is_valid_email(email):
        return jsonify(code=400, msg="邮箱格式不正确"), 400
    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify(code=404, msg="该邮箱未注册"), 404

    code = generate_code()
    user.email_code = code
    user.email_code_expire = datetime.utcnow() + timedelta(minutes=10)
    db.session.commit()

    resp = {"code": 0, "msg": "验证码已发送（10分钟内有效）"}
    if current_app.config.get("DEV_RETURN_CODE"):
        resp["data"] = {"code": code}
    return jsonify(**resp)


@auth_bp.post("/verify-email")
def verify_email():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()
    code = (data.get("code") or "").strip()

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify(code=404, msg="该邮箱未注册"), 404
    if not user.email_code or user.email_code != code:
        return jsonify(code=400, msg="验证码错误"), 400
    if user.email_code_expire and user.email_code_expire < datetime.utcnow():
        return jsonify(code=400, msg="验证码已过期"), 400

    user.email_verified = True
    user.email_code = None
    user.email_code_expire = None
    db.session.commit()
    return jsonify(code=0, msg="邮箱验证成功")
