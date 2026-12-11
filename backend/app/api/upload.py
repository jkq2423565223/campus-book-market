"""图片上传接口

接受 multipart 文件上传，保存到 static/uploads/ 目录，返回可访问的 URL。
仅登录用户可上传。
"""
import os
import uuid
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

upload_bp = Blueprint("upload", __name__, url_prefix="/api/upload")

ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_SIZE = 5 * 1024 * 1024  # 5MB


def allowed_file(name: str) -> bool:
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED_EXT


@upload_bp.post("/image")
@jwt_required()
def upload_image():
    """上传一张图片，返回其可访问 URL"""
    if "file" not in request.files:
        return jsonify(code=400, msg="未选择文件"), 400
    f = request.files["file"]
    if not f or f.filename == "":
        return jsonify(code=400, msg="未选择文件"), 400
    if not allowed_file(f.filename):
        return jsonify(code=400, msg="仅支持 png/jpg/jpeg/gif/webp 图片"), 400

    # 读取判断大小（避免读到内存过大）
    f.seek(0, os.SEEK_END)
    size = f.tell()
    if size == 0:
        return jsonify(code=400, msg="文件为空"), 400
    if size > MAX_SIZE:
        return jsonify(code=400, msg="图片不能超过 5MB"), 400
    f.seek(0)

    ext = f.filename.rsplit(".", 1)[1].lower()
    fname = datetime.utcnow().strftime("%Y%m%d%H%M%S") + "_" + uuid.uuid4().hex[:8] + "." + ext
    upload_dir = os.path.join(current_app.static_folder, "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    save_path = os.path.join(upload_dir, fname)
    f.save(save_path)

    url = "/static/uploads/" + fname
    return jsonify(code=0, msg="上传成功", data={"url": url, "size": size})
