# 校园二手书交易平台

《智能系统设计与开发》课程设计项目。面向校园场景的二手教材交易系统，提供网页端与微信小程序双端访问，包含完整交易闭环、买卖沟通、学生认证、管理看板与智能能力（语义检索、分类推荐、品相折旧估价、OCR 认证）。

## 技术栈

- 后端：Python + Flask + SQLAlchemy + SQLite + JWT
- 前端：原生 HTML / CSS / JavaScript（前后端分离）
- 小程序：微信小程序原生开发
- 智能能力：TF-IDF 余弦相似度语义检索、朴素贝叶斯分类、同类品相折算估价、OCR 辅助识别（依赖本机 Tesseract，未安装时自动降级为手动填写）

## 目录结构

```
backend/      后端服务与网页前端（开发主目录）
  app/        Flask 应用：模型、API 接口、配置
  static/     网页前端页面、脚本、样式
  instance/   运行时数据库目录（已忽略，需本地初始化）
  run.py      启动入口
miniprogram/  微信小程序源码
  pages/      各功能页面
  utils/      接口封装
publish/      线上部署版本（与后端同源，静态与接口同域）
```

## 本地运行

```bash
cd backend
pip install -r requirements.txt
python run.py
```

浏览器打开 `http://127.0.0.1:5000/static/index.html`。首次运行会自动创建 SQLite 数据库并建表；初始化管理员可用 `make_admin.py`。

微信小程序：用微信开发者工具导入 `miniprogram/` 目录，在 `utils/api.js` 中配置后端地址后编译或预览。

## 数据库与配置说明

`schema.sql` 为建表脚本。`.env.example` 为环境变量模板，复制为 `.env` 后填入实际密钥；真实 `.env`、数据库文件、Python 虚拟环境均已加入 `.gitignore`，不在仓库中提交。

## 主要功能

- 注册登录、JWT 鉴权、登录失败锁定、令牌黑名单吊销
- 书籍发布、图片上传、搜索筛选、收藏
- 下单交易（见面给 / 不见面给两种交付方式）、订单流转、评价信用分
- 买卖双方消息沟通、未读提醒
- 学生认证（OCR 辅助 + 管理员复核）
- 管理员数据看板、认证审核
- AI 语义搜索、分类推荐、折旧估价

## 演示环境

- 本地：`http://127.0.0.1:5000`
- 线上：WorkBuddy 托管部署版本
