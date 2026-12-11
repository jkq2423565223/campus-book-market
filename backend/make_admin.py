"""管理员设置工具（命令行，直接操作真实数据库）

用法（在 backend 目录下、用 .venv 的 Python 执行）：
    .venv\\Scripts\\python make_admin.py                 查看所有用户及管理员状态
    .venv\\Scripts\\python make_admin.py 2024900334     把该学号设为管理员
    .venv\\Scripts\\python make_admin.py --revoke 学号   撤销管理员
    .venv\\Scripts\\python make_admin.py 1234@qq.com    也支持用邮箱指定

第一个管理员必须用本脚本（或 Navicat 里把 user 表 is_admin 改成 1）创建；
之后登录网页，在「管理员后台 → 用户管理」里点一下就能给其他用户授权，
不用再运行脚本。注意：注册接口永远不会自动产生管理员，避免局域网里
任何人注册后都拿到后台权限。
"""
import sys

from app import create_app
from app.extensions import db
from app.models import User

app = create_app()


def show_all():
    users = User.query.order_by(User.id).all()
    print("=" * 68)
    print("  用户列表")
    print("=" * 68)
    print("  %-4s %-14s %-22s %-16s %-8s %-8s" % ("ID", "学号", "邮箱", "昵称", "管理员", "状态"))
    print("  " + "-" * 64)
    for u in users:
        print("  %-4s %-14s %-22s %-16s %-8s %-8s" % (
            u.id, u.student_id, u.email, u.nickname,
            "★ 是" if u.is_admin else "-", u.status or "active",
        ))
    print("=" * 68)
    print("  管理员人数：%d" % sum(1 for u in users if u.is_admin))


def main():
    args = sys.argv[1:]
    with app.app_context():
        if not args:
            show_all()
            return

        revoke = "--revoke" in args
        args = [a for a in args if a != "--revoke"]
        if len(args) != 1:
            print("参数错误。示例：python make_admin.py 2024900334")
            sys.exit(1)

        key = args[0].strip()
        user = User.query.filter(
            (User.student_id == key) | (User.email == key)
        ).first()
        if not user:
            print("找不到用户：%s（可先用 python make_admin.py 查看列表）" % key)
            sys.exit(1)

        if revoke:
            others = User.query.filter(User.id != user.id, User.is_admin.is_(True)).count()
            if user.is_admin and others < 1:
                print("拒绝：至少需要保留一名管理员")
                sys.exit(1)
            user.is_admin = False
            action = "已撤销管理员"
        else:
            user.is_admin = True
            action = "已设为管理员"
        db.session.commit()
        print("%s：%s（%s / %s）" % (action, user.nickname, user.student_id, user.email))
        print("提示：该用户需重新登录一次，" +
              ("管理员后台入口才会消失。" if revoke else "前端才会显示「管理员后台」入口。"))
        show_all()


if __name__ == "__main__":
    main()
