"""AI 智能书童接口

三个功能全部使用 Python 标准库实现，不依赖任何第三方 AI 框架或外部 API：

1. 语义搜索  —— 中文字符 2-gram + TF-IDF 向量化 + 余弦相似度
   （绕开分词依赖，能匹配"严蔚敏数据结构"与"数据结构（C语言版）"这类非精确写法）
2. 智能分类  —— 朴素贝叶斯文本分类 + 分类关键词先验（领域知识增强）
3. 智能估价  —— 同类书品相折算基准价 + 原价折扣率，加权得出建议价区间

统一返回结构：{"code": 0, "msg": "...", "data": {...}}
"""
import math
import re
from collections import Counter
from statistics import median

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.models import BOOK_CONDITIONS, Book, Category

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

# 品相 -> 价格系数（把不同品相的价格折算到"全新基准价"）
CONDITION_FACTOR = {
    "全新": 1.0,
    "几乎全新": 0.85,
    "轻度使用": 0.70,
    "明显使用痕迹": 0.55,
    "破损或缺页": 0.35,
}

# 各分类的典型关键词先验，用于解决冷启动（库里书少时依然能分类）
CATEGORY_PRIOR = {
    "教材课本": [
        "高等数学", "线性代数", "概率论", "大学物理", "无机化学", "教材", "课本",
        "同济", "上册", "下册", "第版", "必修", "专业课本", "习题集",
    ],
    "考研考公": [
        "考研", "考公", "公务员", "行测", "申论", "真题", "政治", "英语一",
        "数学一", "红宝书", "肖秀荣", "词汇闪过", "复试", "押题",
    ],
    "文学小说": [
        "小说", "文学", "散文", "诗集", "名著", "百年孤独", "鲁迅", "茅盾",
        "童话", "随笔", "科幻", "悬疑", "传记", "读者",
    ],
    "计算机/编程": [
        "计算机", "编程", "数据结构", "算法", "操作系统", "计算机网络", "数据库",
        "编译原理", "java", "python", "c语言", "软件工程", "机器学习",
    ],
    "外语学习": [
        "英语", "新概念", "单词", "托福", "雅思", "日语", "韩语", "四六级",
        "词汇", "外研社", "双语", "语法",
    ],
    "其他闲置": ["其他", "闲置", "杂物", "二手", "生活", "杂志", "画册"],
}


# ---------------------------------------------------------------------------
# 文本向量化工具（纯标准库）
# ---------------------------------------------------------------------------
def tokenize(text):
    """中文按字符 2-gram 切分，英文/数字按词切分，全部转小写。

    例如 "数据结构C语言版" -> ["数据", "据结", "结构", "c语言", "语言", "版"]
    这样不需要 jieba 等分词库，也能表现中文文本的局部特征。
    """
    if not text:
        return []
    text = str(text).lower()
    segments = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text)
    tokens = []
    for seg in segments:
        if "\u4e00" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                tokens.append(seg)
            else:
                tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
        else:
            tokens.append(seg)
    return tokens


def book_text(book):
    """把一本书的结构化字段拼成用于向量化的文本"""
    parts = [book.title or "", book.author or "", book.publisher or ""]
    if book.category:
        parts.append(book.category.name or "")
    parts.append(book.description or "")
    return " ".join(parts)


def tfidf_vectors(docs):
    """构建 TF-IDF 矩阵。返回 (向量列表, idf 字典)。"""
    n = len(docs)
    df = Counter()
    for doc in docs:
        df.update(set(doc))
    idf = {term: math.log((n + 1) / (freq + 1)) + 1.0 for term, freq in df.items()}

    vectors = []
    for doc in docs:
        if not doc:
            vectors.append({})
            continue
        tf = Counter(doc)
        total = sum(tf.values())
        vectors.append(
            {term: (count / total) * idf[term] for term, count in tf.items() if term in idf}
        )
    return vectors, idf


def query_vector(tokens, idf):
    """用查询词在已有 idf 上构建向量（新词 idf 取一个偏大的默认值）"""
    if not tokens:
        return {}
    tf = Counter(tokens)
    total = sum(tf.values())
    return {term: (count / total) * idf.get(term, math.log(100.0) + 1.0) for term, count in tf.items()}


def cosine_similarity(a, b):
    if not a or not b:
        return 0.0
    # 遍历较短的字典，减少计算量
    if len(a) > len(b):
        a, b = b, a
    dot = sum(weight * b.get(term, 0.0) for term, weight in a.items())
    norm_a = math.sqrt(sum(w * w for w in a.values()))
    norm_b = math.sqrt(sum(w * w for w in b.values()))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


# ---------------------------------------------------------------------------
# 1. 语义搜索
# ---------------------------------------------------------------------------
@ai_bp.post("/search")
@jwt_required()
def semantic_search():
    """按语义相似度搜索书籍（不是简单的 LIKE 模糊匹配）。

    请求体：{"q": "严蔚敏数据结构", "limit": 10}
    """
    data = request.get_json(silent=True) or {}
    query = (data.get("q") or "").strip()
    if not query:
        return jsonify(code=400, msg="请输入搜索内容"), 400
    try:
        limit = max(1, min(int(data.get("limit", 10)), 50))
    except (TypeError, ValueError):
        limit = 10

    books = Book.query.filter_by(status="on_sale").all()
    if not books:
        return jsonify(code=0, data={"items": [], "total": 0, "query": query, "engine": "TF-IDF + 余弦相似度"})

    docs = [tokenize(book_text(b)) for b in books]
    vectors, idf = tfidf_vectors(docs)
    q_vec = query_vector(tokenize(query), idf)

    scored = []
    for book, vec in zip(books, vectors):
        score = cosine_similarity(q_vec, vec)
        if score > 0:
            scored.append((score, book))
    scored.sort(key=lambda item: -item[0])
    top = scored[:limit]

    max_score = top[0][0] if top else 1.0
    items = []
    for score, book in top:
        d = book.to_dict()
        d["match_score"] = round(score, 4)
        d["match_percent"] = round(score / max_score * 100) if max_score else 0
        items.append(d)

    return jsonify(
        code=0,
        data={
            "items": items,
            "total": len(scored),
            "query": query,
            "engine": "TF-IDF + 余弦相似度",
        },
    )


# ---------------------------------------------------------------------------
# 2. 智能分类（朴素贝叶斯 + 关键词先验）
# ---------------------------------------------------------------------------
@ai_bp.post("/classify")
@jwt_required()
def smart_classify():
    """根据书名/描述推荐分类。

    请求体：{"title": "数据结构（C语言版）", "description": "严蔚敏教材", "author": "严蔚敏"}
    """
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    author = (data.get("author") or "").strip()
    if not title:
        return jsonify(code=400, msg="请填写书名"), 400

    cats = Category.query.filter_by(parent_id=None).order_by(Category.sort, Category.id).all()
    if not cats:
        return jsonify(code=404, msg="暂无可用分类"), 404
    names = [c.name for c in cats]
    name_to_id = {c.name: c.id for c in cats}

    # 训练：每本书作为所属分类的一个样本；关键词先验按 6 倍权重加入
    word_counts = {name: Counter() for name in names}
    doc_counts = Counter()

    for book in Book.query.all():
        label = book.category.name if book.category else None
        if label not in word_counts:
            continue
        doc_counts[label] += 1
        words = tokenize(book_text(book))
        for term in words:
            word_counts[label][term] += 1

    for name, keywords in CATEGORY_PRIOR.items():
        if name not in word_counts:
            continue
        for kw in keywords:
            for term in tokenize(kw):
                word_counts[name][term] += 6

    vocab = set()
    for counter in word_counts.values():
        vocab.update(counter.keys())
    v = len(vocab) or 1
    total_docs = sum(doc_counts.values())

    query_tokens = tokenize(" ".join([title, author, description]))
    if not query_tokens:
        return jsonify(code=400, msg="书名内容过短，无法识别"), 400

    log_probs = {}
    for name in names:
        # 拉普拉斯平滑
        log_p_class = math.log((doc_counts[name] + 1.0) / (total_docs + len(names)))
        denom = sum(word_counts[name].values()) + v
        log_p_words = 0.0
        for term in set(query_tokens):
            log_p_words += math.log((word_counts[name][term] + 1.0) / denom)
        log_probs[name] = log_p_class + log_p_words

    # 转成相对置信度（softmax，减去最大值防溢出）
    peak = max(log_probs.values())
    exps = {name: math.exp(value - peak) for name, value in log_probs.items()}
    total_exp = sum(exps.values())
    ranked = sorted(exps.items(), key=lambda item: -item[1])

    candidates = [
        {
            "category_id": name_to_id[name],
            "category_name": name,
            "confidence": round(prob / total_exp, 4),
        }
        for name, prob in ranked[:3]
    ]
    best = candidates[0]
    return jsonify(
        code=0,
        data={
            "category_id": best["category_id"],
            "category_name": best["category_name"],
            "confidence": best["confidence"],
            "candidates": candidates,
            "algorithm": "朴素贝叶斯 + 关键词先验",
        },
    )


# ---------------------------------------------------------------------------
# 3. 智能估价
# ---------------------------------------------------------------------------
@ai_bp.post("/price")
@jwt_required()
def smart_price():
    """根据同类书价格与品相给出建议售价区间。

    请求体：{"title": "...", "category_id": 1, "condition": "轻度使用", "original_price": 49.8}
    """
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    category_id = data.get("category_id")
    condition = (data.get("condition") or "几乎全新").strip()
    if condition not in CONDITION_FACTOR:
        condition = "几乎全新"
    try:
        category_id = int(category_id) if category_id not in (None, "", "0") else None
    except (TypeError, ValueError):
        category_id = None
    try:
        original_price = float(data.get("original_price")) if data.get("original_price") not in (None, "") else None
    except (TypeError, ValueError):
        original_price = None

    target_factor = CONDITION_FACTOR[condition]

    # 同类书（含已售，作为历史成交参考）折算成全新基准价
    query = Book.query.filter(Book.status.in_(["on_sale", "sold"]), Book.price.isnot(None))
    peers = []
    if category_id:
        peers = [b for b in query.all() if b.category_id == category_id]
    # 同类不足 2 本时，用语义相似度补充参考样本
    if len(peers) < 2 and title:
        all_books = query.all()
        docs = [tokenize(book_text(b)) for b in all_books]
        vectors, idf = tfidf_vectors(docs)
        q_vec = query_vector(tokenize(title), idf)
        extras = sorted(
            ((cosine_similarity(q_vec, vec), b) for b, vec in zip(all_books, vectors) if b not in peers),
            key=lambda item: -item[0],
        )
        need = max(0, 5 - len(peers))
        peers.extend([b for score, b in extras if score > 0.05][:need])

    peer_bases = []
    ratios = []
    for b in peers:
        factor = CONDITION_FACTOR.get(b.condition, 0.85)
        try:
            price = float(b.price)
        except (TypeError, ValueError):
            continue
        if price > 0:
            peer_bases.append(price / factor)
        if b.original_price:
            try:
                op = float(b.original_price)
                if op > 0:
                    ratios.append(price / op)
            except (TypeError, ValueError):
                pass

    base = median(peer_bases) if peer_bases else None
    ratio = median(ratios) if ratios else 0.45

    if base is not None:
        suggested = base * target_factor
    elif original_price:
        suggested = original_price * ratio * target_factor
    else:
        suggested = 20.0 * target_factor

    # 若填了原价，把两条路径加权融合（同类 6 : 原价折扣 4）
    if original_price:
        via_original = original_price * ratio * target_factor
        suggested = suggested * 0.6 + via_original * 0.4

    suggested = round(max(1.0, suggested), 1)
    low = round(max(1.0, suggested * 0.85), 1)
    high = round(suggested * 1.15 + 0.9, 1)

    return jsonify(
        code=0,
        data={
            "suggested": suggested,
            "low": low,
            "high": high,
            "condition": condition,
            "condition_factor": target_factor,
            "sample_count": len(peer_bases),
            "reference": [
                {"title": b.title, "price": float(b.price), "condition": b.condition}
                for b in peers[:5]
            ],
            "algorithm": "同类品相折算 + 原价折扣加权",
        },
    )
