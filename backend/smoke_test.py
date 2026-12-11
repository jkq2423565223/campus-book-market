import os, tempfile, json

# 用临时 SQLite 文件代替 MySQL，仅做逻辑冒烟测试
fd, db_path = tempfile.mkstemp(suffix=".db")
os.close(fd)
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

from app import create_app
from app.extensions import db

app = create_app()
with app.app_context():
    db.create_all()

c = app.test_client()
def req(method, path, json_body=None, token=None):
    h = {}
    if token: h["Authorization"] = "Bearer " + token
    r = c.open(f"/api/auth{path}", method=method,
               json=json_body, headers=h)
    return r.status_code, r.get_json()

# 1. 注册
s, d = req("POST", "/register", {"student_id":"202301001","nickname":"小明",
        "email":"ming@school.edu.cn","password":"abc123"})
print("REGISTER", s, d["code"], d["msg"])
assert s == 201 and d["code"] == 0
access = d["data"]["access_token"]

# 2. 重复学号
s, d = req("POST", "/register", {"student_id":"202301001","nickname":"小明2",
        "email":"ming2@school.edu.cn","password":"abc123"})
print("REGISTER DUP", s, d["code"], d["msg"])
assert s == 409

# 3. 参数校验
s, d = req("POST", "/register", {"student_id":"123","nickname":"x",
        "email":"bad","password":"a"})
print("REGISTER BAD", s, d["code"], d["msg"])
assert s == 400

# 4. 登录（学号）
s, d = req("POST", "/login", {"identifier":"202301001","password":"abc123"})
print("LOGIN", s, d["code"], d["msg"], "new_device=", d["data"].get("new_device_login"))
assert s == 200 and d["code"] == 0
access = d["data"]["access_token"]

# 5. 错误密码锁定
for i in range(5):
    s, d = req("POST", "/login", {"identifier":"202301001","password":"wrong"})
print("LOGIN WRONG x5", s, d["code"], d["msg"])
s, d = req("POST", "/login", {"identifier":"202301001","password":"abc123"})
print("LOGIN LOCKED", s, d["code"], d["msg"])
assert s == 423

# 6. me 鉴权
s, d = req("GET", "/me", token=access)
print("ME", s, d["code"], d["data"]["nickname"])
assert s == 200

# 7. 改密
s, d = req("POST", "/change-password", {"old_password":"abc123","new_password":"newpass1"}, token=access)
print("CHPWD", s, d["code"], d["msg"])
assert s == 200

# 8. 改密后旧密码登录失败，新密码成功（先解除上一步触发的账号锁定）
with app.app_context():
    from app.models import User as _U
    u = _U.query.filter_by(student_id="202301001").first()
    u.locked_until = None
    u.failed_login_attempts = 0
    db.session.commit()

s, d = req("POST", "/login", {"identifier":"202301001","password":"abc123"})
print("OLD PWD after change", s, d["code"])
assert s == 401
s, d = req("POST", "/login", {"identifier":"202301001","password":"newpass1"})
print("NEW PWD", s, d["code"])
assert s == 200

# 9. 验证码 + 验证邮箱
s, d = req("POST", "/send-verify-code", {"email":"ming@school.edu.cn"})
print("SEND CODE", s, d["code"], "code=", d.get("data",{}).get("code") if isinstance(d.get("data"),dict) else None)
code = d.get("data", {}).get("code")
s, d = req("POST", "/verify-email", {"email":"ming@school.edu.cn","code":code})
print("VERIFY EMAIL", s, d["code"], d["msg"])
assert s == 200 and d["code"] == 0

# 10. logout 后 me 失效
s, d = req("POST", "/logout", token=access)
print("LOGOUT", s, d["code"])
s, d = req("GET", "/me", token=access)
print("ME after logout", s, "(期望 401，证明令牌已失效)")
assert s == 401

try:
    os.remove(db_path)
except OSError:
    pass
print("\nALL SMOKE TESTS PASSED ✅")
