/* ============================================================
 * 应用主页逻辑：左侧功能列表 + 右侧内容切换
 * ============================================================ */

let editingId = null; // 正在编辑的书籍 id（null 表示发布新书籍）
let favoriteIds = new Set();   // 当前用户已收藏的书籍 id
let currentAdminTab = "dash"; // 管理员后台当前 Tab：dash=数据看板 / verify=认证审核
let lastChatCount = -1;       // 当前会话最后一条消息 id（自动刷新去重用）

/* ---------- 初始化 ---------- */
document.addEventListener("DOMContentLoaded", async function () {
  if (!getToken()) { location.href = pageUrl("index.html"); return; }

  // 拉取当前用户信息，校验令牌有效性并刷新侧栏
  const r = await api("/me", {}, "获取信息");
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    clearAuth();
    location.href = pageUrl("index.html");
    return;
  }
  setAuth(getToken(), r.data.data);
  renderUser(r.data.data);

  // 绑定左侧导航
  document.querySelectorAll(".nav-item").forEach(function (item) {
    item.addEventListener("click", function () {
      if (item.classList.contains("disabled")) {
        toast("敬请期待", "该功能正在开发中", "success");
        return;
      }
      // 用户主动点“发布书籍”=发新书，清空编辑态与表单
      if (item.dataset.view === "publish") { editingId = null; resetPublishForm(); }
      switchView(item.dataset.view);
    });
  });

  await loadCategories();
  await loadFavoriteIds(); // 收藏状态（卡片星标 / 详情按钮用）
  doSearch(); // 默认展示在售书籍
  loadRecommend(); // 为你推荐

  // 消息提醒：首次检查 + 每 15 秒轮询未读数（卖家也能及时收到新订单）
  await refreshUnread(true);
  setInterval(function () { refreshUnread(false); }, 15000);
  // 停留在消息中心时，每 5 秒自动刷新当前会话，对方发消息无需手动点
  setInterval(autoRefreshChat, 5000);
});

function renderUser(u) {
  $("sb-uname").textContent = u.nickname || "用户";
  $("sb-uid").textContent = u.student_id || "";
  $("sb-avatar").textContent = (u.nickname || "?").trim().charAt(0).toUpperCase();
  // 管理员后台入口只对管理员可见（后端接口同样做了 403 校验）
  const nav = $("nav-admin");
  if (nav) {
    nav.classList.toggle("hidden", !u.is_admin);
    nav.title = u.is_admin ? "数据看板 / 认证审核 / 用户管理" : "";
  }
}

/* ---------- 视图切换 ---------- */
function switchView(name) {
  document.querySelectorAll(".nav-item").forEach(function (n) {
    n.classList.toggle("active", n.dataset.view === name);
  });
  document.querySelectorAll(".view").forEach(function (v) {
    v.classList.toggle("active", v.id === "view-" + name);
  });
  const label = { browse: "浏览书籍", publish: "发布书籍", mine: "我的发布", orders: "我的订单", profile: "个人中心",
    favorite: "我的收藏", message: "消息中心", admin: "管理员后台" }[name] || "";
  $("crumb").textContent = label;

  if (name === "mine") loadMine();
  if (name === "profile") { loadProfile(); loadVerifyStatus(); }
  if (name === "admin") switchAdminTab(currentAdminTab);
  if (name === "browse") loadRecommend();
  if (name === "favorite") loadFavorites();
  if (name === "orders") loadOrders(currentOrderTab || "buyer");
  if (name === "message") { loadConversations(); refreshUnread(false); }
}

/* ---------- 分类下拉 ---------- */
async function loadCategories() {
  const r = await fetch(BOOKS_API + "/categories");
  const d = await r.json();
  if (d.code !== 0) return;
  const s1 = $("bk_cat"), s2 = $("q_cat");
  d.data.forEach(function (c) {
    const o = document.createElement("option");
    o.value = c.id; o.textContent = c.name; s1.appendChild(o); s2.appendChild(o.cloneNode(true));
    (c.children || []).forEach(function (ch) {
      const o2 = document.createElement("option");
      o2.value = ch.id; o2.textContent = "　└ " + ch.name;
      s1.appendChild(o2); s2.appendChild(o2.cloneNode(true));
    });
  });
}

/* ---------- 书籍卡片渲染 ---------- */
function bookCard(b, mode) {
  const card = document.createElement("div");
  card.className = "book-card";
  const cover = b.cover_url
    ? '<div class="book-cover"><img src="' + esc(assetUrl(b.cover_url)) + '" onerror="this.parentNode.innerHTML=\'无封面\'"></div>'
    : '<div class="book-cover">无封面</div>';
  const tags = (b.category_name ? '<span class="book-tag">' + esc(b.category_name) + '</span>' : '') +
               (b.condition ? '<span class="book-tag">' + esc(b.condition) + '</span>' : '');
  const faved = favoriteIds.has(b.id);
  const favBtn = '<button class="fav-btn' + (faved ? ' on' : '') + '" data-book="' + b.id + '"' +
    ' title="' + (faved ? '取消收藏' : '加入收藏') + '"' +
    ' onclick="event.stopPropagation();toggleFavorite(' + b.id + ')">' + (faved ? '★' : '☆') + '</button>';
  card.innerHTML =
    favBtn +
    cover +
    '<div class="book-body">' +
      '<div class="book-title">' + esc(b.title) + '</div>' +
      '<div class="book-author">' + esc(b.author || "未知作者") + '</div>' +
      '<div class="book-meta">' + tags + (b.campus ? ' · ' + esc(b.campus) : '') + '</div>' +
      '<div class="book-price">' + money(b.price) + (b.original_price ? ' <span style="font-size:12px;color:#9aa4b2;text-decoration:line-through;">' + money(b.original_price) + '</span>' : '') + '</div>' +
    '</div>';

  if (mode === "browse") {
    card.onclick = function () { openDetail(b.id); };
  } else if (mode === "mine") {
    const actions = document.createElement("div");
    actions.className = "book-actions";
    const edit = document.createElement("button");
    edit.className = "btn-ghost"; edit.textContent = "编辑";
    edit.onclick = function (e) { e.stopPropagation(); editBook(b.id); };
    const del = document.createElement("button");
    del.className = "btn-danger"; del.textContent = "下架";
    del.onclick = function (e) { e.stopPropagation(); deleteBook(b.id); };
    actions.appendChild(edit); actions.appendChild(del);
    card.appendChild(actions);
  }
  return card;
}

function renderBooks(containerId, items, mode, badgeFn) {
  const box = $(containerId);
  box.innerHTML = "";
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty">没有找到书籍，换个筛选条件试试～</div>';
    return;
  }
  items.forEach(function (b) {
    const card = bookCard(b, mode);
    if (badgeFn) {
      const badge = document.createElement("span");
      badge.className = "book-meta";
      badge.innerHTML = badgeFn(b);
      card.appendChild(badge);
    }
    box.appendChild(card);
  });
}

/* ---------- 搜索 / 浏览 ---------- */
function toggleAiSearch() {
  const on = $("q_ai").checked;
  ["q_cat", "q_cond", "q_min", "q_max", "q_sort"].forEach(function (id) {
    $(id).disabled = on;
  });
  $("q_keyword").placeholder = on
    ? "试试「严蔚敏数据结构」「考研英语词汇」…"
    : "搜索书名 / 作者 / ISBN";
  if (on) doSearch();
}

async function doSearch() {
  const kw = $("q_keyword").value.trim();
  // AI 语义搜索：TF-IDF + 余弦相似度，能匹配写法不一致的书名
  if ($("q_ai").checked) {
    if (!kw) { toast("请输入关键词", "AI 搜索需要一句描述", "error"); return; }
    const o = await aiApi("/search", {
      method: "POST", body: JSON.stringify({ q: kw, limit: 20 }), silent: true
    }, "AI 搜索");
    if (o.res && o.res.ok && o.data.code === 0) {
      const items = o.data.data.items;
      renderBooks("book-list", items, "browse", function (b) {
        return '<span class="ai-match">语义匹配 ' + b.match_percent + '%</span>';
      });
      toast("AI 语义搜索完成", "找到 " + items.length + " 本相关书籍", "success");
    } else {
      toast("AI 搜索失败", (o.data && o.data.msg) || "请稍后重试", "error");
    }
    return;
  }
  const p = new URLSearchParams();
  if (kw) p.set("keyword", kw);
  if ($("q_cat").value) p.set("category_id", $("q_cat").value);
  if ($("q_cond").value) p.set("condition", $("q_cond").value);
  if ($("q_min").value) p.set("min_price", $("q_min").value);
  if ($("q_max").value) p.set("max_price", $("q_max").value);
  if ($("q_sort").value) p.set("sort", $("q_sort").value);
  const r = await fetch(BOOKS_API + "?" + p.toString());
  const d = await r.json();
  if (d.code === 0) {
    renderBooks("book-list", d.data.items, "browse");
    if (d.data.total === 0) toast("搜索完成", "没有匹配的书籍", "success");
  } else {
    toast("搜索失败", d.msg || "HTTP " + r.status, "error");
  }
}

/* ---------- AI 智能助手：发布页推荐分类 + 估价 ---------- */
async function aiSuggest() {
  const title = $("bk_title").value.trim();
  if (!title) { toast("请先填书名", "AI 需要根据书名判断分类和价格", "error"); return; }
  const box = $("ai-assist-result");
  box.classList.remove("hidden");
  box.innerHTML = '<span class="muted">🤖 AI 正在分析…</span>';

  const payload = {
    title: title,
    author: $("bk_author").value.trim(),
    description: $("bk_desc").value.trim(),
    condition: $("bk_cond").value,
    original_price: $("bk_oprice").value || null
  };
  const [c, p] = await Promise.all([
    aiApi("/classify", { method: "POST", body: JSON.stringify(payload), silent: true }, "AI 分类"),
    aiApi("/price", { method: "POST", body: JSON.stringify(payload), silent: true }, "AI 估价")
  ]);
  if (!c.res || !c.res.ok || c.data.code !== 0 || !p.res || !p.res.ok || p.data.code !== 0) {
    box.innerHTML = '<span style="color:#e03131;">AI 分析失败，请稍后重试</span>';
    return;
  }
  const cd = c.data.data, pd = p.data.data;
  window._aiCategoryId = cd.category_id;
  window._aiPrice = pd.suggested;
  const cand = (cd.candidates || []).map(function (x) {
    return x.category_name + " " + Math.round(x.confidence * 100) + "%";
  }).join(" · ");
  box.innerHTML =
    '<div class="ai-line"><b>推荐分类：</b>' + esc(cd.category_name) +
      ' <button type="button" class="btn-mini" onclick="applyAiCategory()">采用</button></div>' +
    '<div class="ai-line"><b>建议售价：</b>' + money(pd.low) + ' – ' + money(pd.high) +
      '（参考 ' + pd.sample_count + ' 本同类书）' +
      ' <button type="button" class="btn-mini" onclick="applyAiPrice()">采用 ' + money(pd.suggested) + '</button></div>' +
    '<div class="ai-hint">分类依据：' + esc(cand) + ' · 算法：' + esc(cd.algorithm) + '</div>';
  toast("AI 分析完成", "已给出分类和定价建议", "success");
}

function applyAiCategory() {
  if (window._aiCategoryId && $("bk_cat")) {
    $("bk_cat").value = String(window._aiCategoryId);
    toast("已采用", "AI 推荐分类已填入", "success");
  }
}
function applyAiPrice() {
  if (window._aiPrice && $("bk_price")) {
    $("bk_price").value = window._aiPrice;
    toast("已采用", "AI 建议价已填入，可自行调整", "success");
  }
}

/* ---------- 详情页：AI 价格参考 ---------- */
async function showAiPriceRef(book) {
  const o = await aiApi("/price", {
    method: "POST",
    body: JSON.stringify({
      title: book.title, category_id: book.category_id,
      condition: book.condition, original_price: book.original_price
    }),
    silent: true
  }, "AI 估价");
  if (!o.res || !o.res.ok || o.data.code !== 0) return;
  const d = o.data.data;
  const el = $("detail-ai-price");
  if (!el) return;
  el.innerHTML = '🤖 AI 估价参考：<b>' + money(d.low) + ' – ' + money(d.high) + '</b>' +
    '（同类 ' + d.sample_count + ' 本 · ' + esc(d.algorithm) + '）';
  el.classList.remove("hidden");
}

/* ---------- 书籍详情弹窗 ---------- */
async function openDetail(id) {
  const r = await fetch(BOOKS_API + "/" + id);
  const d = await r.json();
  if (d.code !== 0) { toast("打开失败", d.msg || "HTTP " + r.status, "error"); return; }
  const b = d.data;
  const cover = b.cover_url
    ? '<img class="detail-cover" src="' + esc(assetUrl(b.cover_url)) + '" onerror="this.style.display=\'none\'">'
    : '<div class="detail-cover" style="display:flex;align-items:center;justify-content:center;color:#b6c0d0;">无封面</div>';
  const seller = b.seller
    ? ('<div class="detail-block"><div class="label">卖家</div>' + esc(b.seller.nickname) +
       (b.seller.is_student_verified ? ' <span class="badge-ok">已认证</span>' : '') +
       ' · 信用分 ' + (b.seller.credit_score != null ? b.seller.credit_score : '—') + '</div>')
    : '';
  $("detail-body").innerHTML =
    cover +
    '<div class="detail-title">' + esc(b.title) + '</div>' +
    '<div class="detail-sub">' + esc(b.author || "未知作者") + (b.isbn ? ' · ISBN ' + esc(b.isbn) : '') + '</div>' +
    '<div class="detail-price">' + money(b.price) +
      (b.original_price ? ' <span style="font-size:14px;color:#9aa4b2;text-decoration:line-through;">' + money(b.original_price) + '</span>' : '') + '</div>' +
    '<div>' + (b.category_name ? '<span class="book-tag">' + esc(b.category_name) + '</span>' : '') +
      (b.condition ? '<span class="book-tag">' + esc(b.condition) + '</span>' : '') +
      (b.campus ? '<span class="book-tag">' + esc(b.campus) + '</span>' : '') + '</div>' +
    seller +
    (b.description ? '<div class="detail-block"><div class="label">书籍描述</div><div class="detail-desc">' + esc(b.description) + '</div></div>' : '') +
    '<div class="detail-block ai-price-ref hidden" id="detail-ai-price"></div>' +
    '<div class="detail-block" style="color:#9aa4b2;font-size:12px;">浏览量 ' + (b.views || 0) + '</div>';

  // 交易入口：在售且非本人发布的书，展示“我想要”
  const me = getUser();
  let actionBtn = "";
  if (b.status === "on_sale" && me && me.id && b.seller && b.seller.id !== me.id) {
    actionBtn =
      '<div class="delivery-pick" id="delivery-pick">' +
        '<div class="label">交付方式</div>' +
        '<div class="delivery-opts">' +
          '<label class="delivery-opt"><input type="radio" name="dmethod" value="face" checked onchange="onDeliveryChange()" /> 🤝 见面给</label>' +
          '<label class="delivery-opt"><input type="radio" name="dmethod" value="drop" onchange="onDeliveryChange()" /> 📦 不见面给（放到约定地点自取）</label>' +
        '</div>' +
        '<div class="delivery-extra hidden" id="delivery-extra">' +
          '<input id="d_note" class="inp" placeholder="交付备注（选填，如 希望放在 6号楼一楼）" />' +
        '</div>' +
      '</div>' +
      '<button class="btn-primary detail-buy" onclick="placeOrder(' + b.id + ')">🛒 我想要（下单）</button>';
  } else if (b.status === "sold") {
    actionBtn = '<div class="detail-block" style="color:#9aa4b2;">该书已售出</div>';
  } else if (b.status === "off_shelf") {
    actionBtn = '<div class="detail-block" style="color:#9aa4b2;">该书已下架</div>';
  } else if (me && me.id && b.seller && b.seller.id === me.id) {
    actionBtn = '<div class="detail-block" style="color:#9aa4b2;">这是你自己发布的书</div>';
  }
  const faved = favoriteIds.has(b.id);
  actionBtn += '<button id="detail-fav-btn" class="btn-ghost detail-buy" onclick="toggleFavorite(' + b.id + ')">' +
    (faved ? '★ 已收藏（点击取消）' : '☆ 加入收藏') + '</button>';
  $("detail-body").innerHTML += actionBtn;

  $("detail-modal").classList.add("show");
  showAiPriceRef(b);
}
function closeModal() { $("detail-modal").classList.remove("show"); }

/* ---------- 封面图上传 ---------- */
function onCoverChange(e) {
  const file = e.target.files && e.target.files[0];
  e.target.value = ""; // 允许重复选择同一文件
  if (!file) return;
  if (file.size > 5 * 1024 * 1024) { toast("上传失败", "图片不能超过 5MB", "error"); return; }

  $("bk_cover_name").textContent = file.name;
  const fd = new FormData();
  fd.append("file", file);
  const headers = {};
  const tk = getToken();
  if (tk) headers["X-App-Token"] = "Bearer " + tk;

  fetch(UPLOAD_API + "/image", { method: "POST", headers: headers, body: fd })
    .then(function (res) { return res.json().then(function (d) { return { res: res, d: d }; }); })
    .then(function (o) {
      if (o.res.ok && o.d.code === 0) {
        $("bk_cover").value = o.d.data.url;
        showCoverPreview(o.d.data.url);
        $("bk_cover_remove").classList.remove("hidden");
        toast("上传成功", "封面已上传", "success");
      } else {
        toast("上传失败", o.d.msg || ("HTTP " + o.res.status), "error");
      }
    })
    .catch(function (err) { toast("上传失败", "网络错误：" + err.message, "error"); });
}
function showCoverPreview(url) {
  const box = $("bk_cover_preview");
  box.classList.remove("hidden");
  box.innerHTML = '<img src="' + esc(assetUrl(url)) + '" alt="封面预览" />';
}
function removeCover() {
  $("bk_cover").value = "";
  $("bk_cover_name").textContent = "";
  $("bk_cover_preview").classList.add("hidden");
  $("bk_cover_preview").innerHTML = "";
  $("bk_cover_remove").classList.add("hidden");
}

/* ---------- 学生认证（校园卡） ---------- */
function onCardChange(e) {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (file.size > 5 * 1024 * 1024) { toast("上传失败", "图片不能超过 5MB", "error"); return; }
  $("vc_image_name").textContent = file.name;
  const fd = new FormData();
  fd.append("file", file);
  const headers = {};
  const tk = getToken();
  if (tk) headers["X-App-Token"] = "Bearer " + tk;
  fetch(UPLOAD_API + "/image", { method: "POST", headers: headers, body: fd })
    .then(function (r) { return r.json().then(function (d) { return { r: r, d: d }; }); })
    .then(function (o) {
      if (o.r.ok && o.d.code === 0) {
        $("vc_image").value = o.d.data.url;
        const box = $("vc_image_preview");
        box.classList.remove("hidden");
        box.innerHTML = '<img src="' + esc(assetUrl(o.d.data.url)) + '" alt="校园卡" />';
        $("vc_image_remove").classList.remove("hidden");
        toast("上传成功", "校园卡已上传", "success");
      } else {
        toast("上传失败", o.d.msg || ("HTTP " + o.r.status), "error");
      }
    })
    .catch(function (err) { toast("上传失败", "网络错误：" + err.message, "error"); });
}
function removeCard() {
  $("vc_image").value = "";
  $("vc_image_name").textContent = "";
  $("vc_image_preview").classList.add("hidden");
  $("vc_image_preview").innerHTML = "";
  $("vc_image_remove").classList.add("hidden");
}

function doOcr() {
  const url = $("vc_image").value.trim();
  if (!url) { toast("请先上传校园卡", "上传后再识别", "error"); return; }
  toast("识别中", "正在 OCR 识别…", "success");
  verifyApi("/ocr", { method: "POST", body: JSON.stringify({ image_url: url }) }, "OCR 识别")
    .then(function (o) {
      const d = o.data;
      if (d && d.code === 0 && d.data && d.data.available) {
        const lines = d.data.lines || [];
        // 简单启发式：纯数字长串→学号；2-4 个汉字→姓名
        lines.forEach(function (ln) {
          const t = ln.trim();
          if (/^\d{6,}$/.test(t) && !$("vc_sid").value) $("vc_sid").value = t;
          else if (/^[\u4e00-\u9fa5]{2,4}$/.test(t) && !$("vc_name").value) $("vc_name").value = t;
        });
        toast("识别完成", "已尝试自动填充，请核对", "success");
      } else {
        const msg = (d && d.msg) || "OCR 不可用";
        toast("OCR 未启用", msg, "error");
      }
    });
}

async function submitVerify() {
  const body = {
    real_name: $("vc_name").value.trim(),
    card_student_id: $("vc_sid").value.trim(),
    card_image: $("vc_image").value.trim()
  };
  if (!body.card_image) { toast("提交失败", "请先上传校园卡照片", "error"); return; }
  const r = await verifyApi("/submit", { method: "POST", body: JSON.stringify(body) }, "提交认证");
  if (r.res && r.res.ok && r.data.code === 0) loadVerifyStatus();
}

async function loadVerifyStatus() {
  const r = await verifyApi("/status", {}, "认证状态");
  if (!r.res || !r.res.ok || r.data.code !== 0) return;
  const v = r.data.data;
  const map = { pending: "审核中", approved: "已通过 ✓", rejected: "未通过 ✗" };
  $("verify-status").textContent = v ? (map[v.status] || v.status) : "未认证";
  const note = $("verify-note");
  if (v && v.review_note) {
    note.style.display = "block";
    note.textContent = "审核备注：" + v.review_note;
  } else {
    note.style.display = "none";
  }
  if (v) {
    if (v.card_image) {
      $("vc_image").value = v.card_image;
      const box = $("vc_image_preview");
      box.classList.remove("hidden");
      box.innerHTML = '<img src="' + esc(v.card_image) + '" alt="校园卡" />';
      $("vc_image_remove").classList.remove("hidden");
    }
    if (v.real_name) $("vc_name").value = v.real_name;
    if (v.card_student_id) $("vc_sid").value = v.card_student_id;
  }
}

/* ---------- 管理员：认证审核 ---------- */
async function loadAdmin() {
  const r = await verifyApi("/list", {}, "审核列表");
  if (!r.res || !r.res.ok) {
    if (r.res && r.res.status === 403) {
      $("admin-list").innerHTML = '<div class="placeholder">🔒 您不是管理员，无权限访问</div>';
    }
    return;
  }
  const items = r.data.data || [];
  if (!items.length) { $("admin-list").innerHTML = '<div class="empty">暂无认证申请</div>'; return; }
  const box = $("admin-list");
  box.innerHTML = "";
  items.forEach(function (v) {
    const card = document.createElement("div");
    card.className = "verify-item";
    const img = v.card_image
      ? '<img class="vi-img" src="' + esc(v.card_image) + '" onerror="this.style.display=\'none\'">'
      : '<div class="vi-img" style="display:flex;align-items:center;justify-content:center;color:#b6c0d0;">无图</div>';
    const stmap = { pending: "待审核", approved: "已通过", rejected: "已拒绝" };
    card.innerHTML =
      img +
      '<div class="vi-info">' +
        '<div class="vi-user">' + esc((v.user && v.user.nickname) || "用户#" + v.user_id) +
          ' <span class="vi-st vi-' + v.status + '">' + stmap[v.status] + '</span></div>' +
        '<div class="vi-meta">姓名：' + esc(v.real_name || "—") + ' · 学号：' + esc(v.card_student_id || "—") + '</div>' +
        (v.review_note ? '<div class="vi-meta">备注：' + esc(v.review_note) + '</div>' : '') +
      '</div>' +
      (v.status === "pending"
        ? '<div class="vi-actions"><button class="btn-primary" onclick="reviewVerify(' + v.id + ', \'approve\')">通过</button>' +
          '<button class="btn-danger" onclick="reviewVerify(' + v.id + ', \'reject\')">拒绝</button></div>'
        : '');
    box.appendChild(card);
  });
}
async function reviewVerify(id, action) {
  const r = await verifyApi("/" + id + "/review", { method: "POST", body: JSON.stringify({ action: action }) }, "审核");
  if (r.res && r.res.ok && r.data.code === 0) loadAdmin();
}

/* ---------- 个性化推荐 ---------- */
async function loadRecommend() {
  // 自动加载类请求：静默，成功/失败都不弹窗（避免进页面就冒红色报错）
  const r = await bkApi("/recommend", { silent: true }, "为你推荐");
  if (r.res && r.res.ok && r.data.code === 0) {
    const items = r.data.data.items || [];
    renderBooks("reco-list", items, "browse");
    if (!items.length) $("reco-list").innerHTML = '<div class="empty">暂无推荐，去发布或浏览更多书籍吧</div>';
  } else {
    $("reco-list").innerHTML = '<div class="empty">推荐暂时不可用，去「浏览书籍」看看吧</div>';
  }
}

/* ---------- 发布 / 编辑 ---------- */
function resetPublishForm() {
  editingId = null;
  $("publish-title").textContent = "发布新书籍";
  $("publish-btn").textContent = "发布书籍";
  $("publish-cancel").classList.add("hidden");
  ["bk_title", "bk_author", "bk_isbn", "bk_oprice", "bk_campus", "bk_desc"].forEach(function (id) { $(id).value = ""; });
  $("bk_price").value = "";
  $("bk_cat").value = "";
  $("bk_cond").value = "几乎全新";
  removeCover();
}

async function submitBook(e) {
  e.preventDefault();
  const body = {
    title: $("bk_title").value.trim(),
    author: $("bk_author").value.trim(),
    isbn: $("bk_isbn").value.trim(),
    price: $("bk_price").value,
    original_price: $("bk_oprice").value || null,
    condition: $("bk_cond").value,
    category_id: $("bk_cat").value ? Number($("bk_cat").value) : null,
    campus: $("bk_campus").value.trim(),
    cover_url: $("bk_cover").value.trim(),
    description: $("bk_desc").value.trim()
  };
  if (!body.title) { toast("发布失败", "书名不能为空", "error"); return false; }
  if (!body.price || Number(body.price) <= 0) { toast("发布失败", "请填写有效价格", "error"); return false; }

  let r;
  if (editingId) {
    r = await bkApi("/" + editingId, { method: "PUT", body: JSON.stringify(body) }, "保存修改");
    if (r.res && r.res.ok && r.data.code === 0) { resetPublishForm(); switchView("mine"); loadMine(); }
  } else {
    r = await bkApi("", { method: "POST", body: JSON.stringify(body) }, "发布书籍");
    if (r.res && r.res.ok && r.data.code === 0) { resetPublishForm(); doSearch(); }
  }
  return false;
}

async function editBook(id) {
  const r = await fetch(BOOKS_API + "/" + id);
  const d = await r.json();
  if (d.code !== 0) { toast("加载失败", d.msg || "HTTP " + r.status, "error"); return; }
  const b = d.data;
  editingId = id;
  $("publish-title").textContent = "编辑书籍：" + b.title;
  $("publish-btn").textContent = "保存修改";
  $("publish-cancel").classList.remove("hidden");
  $("bk_title").value = b.title || "";
  $("bk_author").value = b.author || "";
  $("bk_isbn").value = b.isbn || "";
  $("bk_price").value = b.price != null ? b.price : "";
  $("bk_oprice").value = b.original_price != null ? b.original_price : "";
  $("bk_cond").value = b.condition || "几乎全新";
  $("bk_cat").value = b.category_id != null ? String(b.category_id) : "";
  $("bk_campus").value = b.campus || "";
  $("bk_cover").value = b.cover_url || "";
  if (b.cover_url) {
    showCoverPreview(b.cover_url);
    $("bk_cover_remove").classList.remove("hidden");
    $("bk_cover_name").textContent = "已有封面";
  } else {
    $("bk_cover_preview").classList.add("hidden");
    $("bk_cover_name").textContent = "";
    $("bk_cover_remove").classList.add("hidden");
  }
  $("bk_desc").value = b.description || "";
  switchView("publish");
  window.scrollTo({ top: 0, behavior: "smooth" });
}
function cancelEdit() { resetPublishForm(); }

/* ---------- 我的发布 ---------- */
async function loadMine() {
  const r = await bkApi("/mine", {}, "我的发布");
  if (r.res && r.res.ok && r.data.code === 0) {
    renderBooks("mine-list", r.data.data.items, "mine");
  } else if (r.res && r.res.status === 401) {
    clearAuth(); location.href = pageUrl("index.html");
  }
}

async function deleteBook(id) {
  if (!confirm("确定下架这本书？")) return;
  const r = await bkApi("/" + id, { method: "DELETE" }, "下架书籍");
  if (r.res && r.res.ok && r.data.code === 0) loadMine();
}

/* ---------- 个人中心 ---------- */
async function loadProfile() {
  const u = getUser();
  const card = $("profile-card");
  card.innerHTML =
    row("昵称", esc(u.nickname || "—")) +
    row("学号", esc(u.student_id || "—")) +
    row("邮箱", esc(u.email || "—")) +
    row("学院 / 专业", esc((u.college || "—") + " / " + (u.major || "未填写"))) +
    row("邮箱验证", u.email_verified ? '<span class="badge-ok">已验证</span>' : '<span class="badge-no">未验证</span>') +
    row("学生认证", u.is_student_verified ? '<span class="badge-ok">已认证</span>' : '<span class="badge-no">未认证</span>') +
    row("信用分", u.credit_score != null ? u.credit_score : "—") +
    row("交易评价", '<span id="profile-review">加载中…</span>') +
    row("注册时间", esc((u.created_at || "").replace("T", " ").slice(0, 19) || "—"));
  const rr = await reviewApi("/mine", { silent: true }, "加载评价");
  const cell = $("profile-review");
  if (cell && rr.res && rr.res.ok && rr.data.code === 0) {
    const d = rr.data.data || {};
    cell.innerHTML = d.total
      ? '<span class="rv-stars">' + stars(d.avg_rating) + '</span> ' + d.avg_rating + ' 分 · ' + d.total + ' 条评价'
      : '暂无评价';
  } else if (cell) {
    cell.textContent = "暂无评价";
  }
}
function row(k, v) { return '<div class="profile-row"><span class="k">' + k + '</span><span class="v">' + v + '</span></div>'; }

async function doChangePwd(e) {
  e.preventDefault();
  const oldp = $("old_pwd").value, newp = $("new_pwd").value;
  if (!oldp || !newp) { toast("修改失败", "请填写原密码和新密码", "error"); return false; }
  const r = await api("/change-password", { method: "POST", body: JSON.stringify({ old_password: oldp, new_password: newp }) }, "修改密码");
  if (r.res && r.res.ok && r.data.code === 0) { $("old_pwd").value = ""; $("new_pwd").value = ""; }
  return false;
}

/* ---------- 退出登录 ---------- */
async function doLogout() {
  await api("/logout", { method: "POST" }, "退出登录");
  clearAuth();
  location.href = pageUrl("index.html");
}

/* ============================================================
 * 交易模块：下单 / 议价 / 面交确认
 * ============================================================ */
const ORDER_LABEL = {
  pending: "待确认", accepted: "待交付", completed: "已完成",
  cancelled: "已取消", rejected: "已拒绝"
};
let currentOrderTab = "buyer";

/* ---------- 下单（支持交付方式） ---------- */
function onDeliveryChange() {
  const sel = document.querySelector('input[name="dmethod"]:checked');
  const extra = $("delivery-extra");
  if (extra) extra.classList.toggle("hidden", !(sel && sel.value === "drop"));
}
async function placeOrder(bookId) {
  const sel = document.querySelector('input[name="dmethod"]:checked');
  const method = sel ? sel.value : "face";
  const payload = { book_id: bookId, delivery_method: method };
  if (method === "drop") {
    payload.delivery_note = $("d_note") ? $("d_note").value.trim() : "";
  }
  const r = await tradeApi("/order", { method: "POST", body: JSON.stringify(payload) }, "下单");
  if (r.res && r.res.ok && r.data.code === 0) {
    closeModal();
    openOrder(r.data.data.id);
  } else if (r.data && r.data.code === 400 && r.data.data && r.data.data.id) {
    // 已有进行中的订单，直接打开
    closeModal();
    openOrder(r.data.data.id);
  }
}

/* ---------- 我的订单列表 ---------- */
async function loadOrders(role) {
  role = role || currentOrderTab || "buyer";
  currentOrderTab = role;
  $("tab-buyer").classList.toggle("active", role === "buyer");
  $("tab-seller").classList.toggle("active", role === "seller");
  const r = await tradeApi("/orders?role=" + role, {}, "加载订单");
  const box = $("order-list");
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    box.innerHTML = '<div class="empty">订单加载失败</div>';
    return;
  }
  const items = r.data.data.items || [];
  if (!items.length) {
    box.innerHTML = '<div class="empty">' + (role === "buyer" ? "你还没有买过书" : "还没有人向你买书") + '</div>';
    return;
  }
  box.innerHTML = "";
  items.forEach(function (o) { box.appendChild(orderCard(o, role)); });
}
function switchOrderTab(role) { loadOrders(role); }

function orderCard(o, role) {
  const card = document.createElement("div");
  card.className = "order-card";
  const b = o.book || {};
  const cover = b.cover_url
    ? '<div class="order-cover"><img src="' + esc(assetUrl(b.cover_url)) + '" onerror="this.parentNode.innerHTML=\'无封面\'"></div>'
    : '<div class="order-cover">无封面</div>';
  const cp = o.counterparty || {};
  const offerTxt = o.latest_offer
    ? ('<div class="order-meta">最新议价：' + money(o.latest_offer.price) + ' · ' +
       (o.latest_offer.status === "pending" ? "待答复" : o.latest_offer.status === "accepted" ? "已接受" : "已拒绝") + '</div>')
    : '';
  card.innerHTML =
    cover +
    '<div class="order-info">' +
      '<div class="order-title">' + esc(b.title || ("书籍#" + o.book_id)) + '</div>' +
      '<div class="order-meta">成交价：<b>' + money(o.price) + '</b>' +
        (o.delivery_method === "drop" ? ' <span class="badge-delivery">📦 不见面给</span>' : ' <span class="badge-face">🤝 见面给</span>') + '</div>' +
      offerTxt +
      '<div class="order-meta">' + (role === "buyer" ? "卖家" : "买家") + '：' + esc(cp.nickname || "—") +
        (cp.is_student_verified ? ' <span class="badge-ok">已认证</span>' : '') +
        ' · 信用 ' + (cp.credit_score != null ? cp.credit_score : "—") + '</div>' +
    '</div>' +
    '<div class="order-side">' +
      '<span class="order-status st-' + o.status + '">' + (ORDER_LABEL[o.status] || o.status) + '</span>' +
      '<button class="btn-ghost" onclick="openOrder(' + o.id + ')">查看</button>' +
    '</div>';
  return card;
}

/* ---------- 订单详情弹窗 ---------- */
async function openOrder(id) {
  const r = await tradeApi("/orders/" + id, {}, "订单详情");
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    toast("打开失败", (r.data && r.data.msg) || "HTTP " + (r.res && r.res.status), "error");
    return;
  }
  renderOrder(r.data.data);
  $("order-modal").classList.add("show");
}
function closeOrderModal() { $("order-modal").classList.remove("show"); }

function renderOrder(o) {
  const b = o.book || {};
  const me = getUser();
  const role = o.role;
  const cover = b.cover_url
    ? '<img class="detail-cover" src="' + esc(assetUrl(b.cover_url)) + '" onerror="this.style.display=\'none\'">'
    : '<div class="detail-cover" style="display:flex;align-items:center;justify-content:center;color:#b6c0d0;">无封面</div>';
  const cp = o.counterparty || {};
  const statusBadge = '<span class="order-status st-' + o.status + '">' + (ORDER_LABEL[o.status] || o.status) + '</span>';

  let html =
    '<div class="order-detail-head">' + statusBadge +
      '<span class="order-role-tag">' + (role === "buyer" ? "我是买家" : "我是卖家") + '</span></div>' +
    cover +
    '<div class="detail-title">' + esc(b.title || "书籍") + '</div>' +
    '<div class="detail-price">成交价 ' + money(o.price) +
      (b.condition ? ' · ' + esc(b.condition) : '') + (b.campus ? ' · ' + esc(b.campus) : '') + '</div>' +
    '<div class="order-party">交易' + (role === "buyer" ? "卖家" : "买家") + '：' + esc(cp.nickname || "—") +
      (cp.is_student_verified ? ' <span class="badge-ok">已认证</span>' : '') +
      ' · 信用分 ' + (cp.credit_score != null ? cp.credit_score : "—") + '</div>';

  // 议价时间线
  const offers = o.offers || [];
  if (offers.length) {
    html += '<div class="offer-title">议价记录</div><div class="offer-list">';
    offers.forEach(function (f) {
      const who = (f.proposer_id === me.id) ? "我" : esc(f.proposer_name || "对方");
      const st = f.status === "pending" ? "待答复" : f.status === "accepted" ? "已接受" : "已拒绝";
      html += '<div class="offer-item"><span class="offer-line"><b>' + who + '</b> 出价 <b>' + money(f.price) + '</b>' +
        (f.message ? '（' + esc(f.message) + '）' : '') + ' <span class="offer-st st-' + f.status + '">' + st + '</span></span></div>';
    });
    html += '</div>';
  }

  // 角色相关操作区
  html += '<div class="order-actions" id="order-actions">';
  if (o.status === "pending") {
    if (role === "buyer") {
      html += '<div class="offer-form">' +
        '<input id="offer_price" class="inp" type="number" step="0.01" placeholder="我的出价（可不议价）" />' +
        '<input id="offer_msg" class="inp" placeholder="留言（选填，如：周末自提）" />' +
        '<button class="btn-primary" onclick="submitOffer(' + o.id + ')">发送议价</button>' +
        '</div>' +
        '<button class="btn-danger" onclick="cancelOrder(' + o.id + ')">取消订单</button>';
    } else {
      html += '<button class="btn-primary" onclick="acceptOrder(' + o.id + ')">接受原价（' + money(o.price) + '）</button>';
      const pending = offers.filter(function (f) { return f.status === "pending"; });
      pending.forEach(function (f) {
        const who = (f.proposer_id === me.id) ? "我" : esc(f.proposer_name || "买家");
        html += '<div class="offer-respond">' + who + ' 出价 ' + money(f.price) +
          ' <button class="btn-primary" onclick="respondOffer(' + o.id + ',' + f.id + ',\'accept\')">接受</button>' +
          ' <button class="btn-danger" onclick="respondOffer(' + o.id + ',' + f.id + ',\'reject\')">拒绝</button></div>';
      });
      html += '<button class="btn-danger" onclick="cancelOrder(' + o.id + ')">取消订单</button>';
    }
  } else if (o.status === "accepted") {
    const isDrop = o.delivery_method === "drop";
    html += '<div class="delivery-info"><div class="delivery-info-title">' +
      (isDrop ? '📦 交付方式：不见面给（放到约定地点自取）' : '🤝 交付方式：见面给') + '</div>';
    if (o.delivery_note) {
      html += '<div class="locker-row">买家备注：<b>' + esc(o.delivery_note) + '</b></div>';
    }
    if (isDrop && o.drop_location) {
      html += '<div class="locker-row">放置地点：<b class="drop-location">' + esc(o.drop_location) + '</b></div>';
    }
    if (!isDrop) {
      html += '<div class="code-tip">请与对方约定时间地点当面交付，拿到书后点「确认收货」</div>';
    } else if (!o.drop_location) {
      html += '<div class="code-tip">卖家尚未填写放置地点</div>';
    }
    html += '</div>';
    if (role === "seller" && isDrop) {
      html += '<div class="offer-form locker-form">' +
        '<input id="drop_location" class="inp" placeholder="放置地点（如 6号楼一楼大厅）" value="' + esc(o.drop_location || "") + '" />' +
        '<button class="btn-primary" onclick="setDropLocation(' + o.id + ')">' +
        (o.drop_location ? '更新放置地点并通知买家' : '填写放置地点并通知买家') + '</button>' +
        '</div>';
    }
    html += '<button class="btn-primary" onclick="finishOrder(' + o.id + ')">✅ ' +
      (role === "buyer" ? '我已拿到书，确认收货' : '我已交付，确认完成') + '</button>' +
      '<button class="btn-danger" onclick="cancelOrder(' + o.id + ')">取消订单</button>';
  } else if (o.status === "completed") {
    html += '<div class="order-done">✅ 交易已完成，书籍已售出下架</div>';
    html += '<div id="review-zone" class="review-zone"><div class="rv-loading">正在加载评价…</div></div>';
  } else {
    html += '<div class="order-done">该订单已结束（' + (ORDER_LABEL[o.status] || o.status) + '）</div>';
  }
  html += '<button class="btn-ghost" onclick="contactCounterpart(' + o.id + ')">💬 与对方沟通</button>';
  html += '</div>';

  $("order-body").innerHTML = html;
  if (o.status === "completed") loadOrderReviews(o.id);
}

async function submitOffer(orderId) {
  const price = $("offer_price").value.trim();
  const msg = $("offer_msg").value.trim();
  if (!price || Number(price) <= 0) { toast("发送失败", "请填写有效出价", "error"); return; }
  const r = await tradeApi("/orders/" + orderId + "/offer",
    { method: "POST", body: JSON.stringify({ price: Number(price), message: msg }) }, "发送议价");
  if (r.res && r.res.ok && r.data.code === 0) openOrder(orderId);
}
async function respondOffer(orderId, offerId, action) {
  const r = await tradeApi("/orders/" + orderId + "/offer/" + offerId + "/respond",
    { method: "POST", body: JSON.stringify({ action: action }) }, action === "accept" ? "接受议价" : "拒绝议价");
  if (r.res && r.res.ok && r.data.code === 0) openOrder(orderId);
}
async function acceptOrder(orderId) {
  const r = await tradeApi("/orders/" + orderId + "/accept", { method: "POST", body: "{}" }, "接受订单");
  if (r.res && r.res.ok && r.data.code === 0) openOrder(orderId);
}
async function cancelOrder(orderId) {
  if (!confirm("确定取消该订单？")) return;
  const r = await tradeApi("/orders/" + orderId + "/cancel", { method: "POST", body: "{}" }, "取消订单");
  if (r.res && r.res.ok && r.data.code === 0) { openOrder(orderId); loadOrders(currentOrderTab); }
}
/* 卖家登记放置地点（不见面给），不需要任何码 */
async function setDropLocation(orderId) {
  const location = $("drop_location") ? $("drop_location").value.trim() : "";
  if (!location) { toast("填写失败", "请填写放置地点", "error"); return; }
  const r = await tradeApi("/orders/" + orderId + "/drop", {
    method: "POST", body: JSON.stringify({ location: location })
  }, "登记放置地点");
  if (r.res && r.res.ok && r.data.code === 0) { openOrder(orderId); loadOrders("seller"); }
}
/* 确认完成 / 确认收货：买卖双方均可，不需要码 */
async function finishOrder(orderId) {
  const r = await tradeApi("/orders/" + orderId + "/finish",
    { method: "POST", body: "{}" }, "确认完成");
  if (r.res && r.res.ok && r.data.code === 0) {
    openOrder(orderId);
    loadOrders(currentOrderTab);
  }
}

/* ============================================================
 * 交易评价：订单完成后双方互评，后端联动信用分
 * ============================================================ */
let pendingRating = 0;
let pendingTag = "";
let pendingReviewOrder = null;

function stars(n) {
  let s = "";
  for (let i = 1; i <= 5; i++) s += (i <= Math.round(Number(n) || 0) ? "★" : "☆");
  return s;
}

async function loadOrderReviews(oid) {
  const zone = $("review-zone");
  if (!zone) return;
  const r = await reviewApi("/order/" + oid, { silent: true }, "加载评价");
  if (!zone.isConnected) return; // 期间弹窗已被重新渲染，丢弃旧结果
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    zone.innerHTML = '<div class="rv-loading">评价暂时无法加载</div>';
    return;
  }
  const d = r.data.data || {};
  pendingReviewOrder = oid;
  pendingRating = 0;
  pendingTag = "";
  let html = '<div class="rv-head">交易评价 <span class="rv-count">' + (d.total || 0) + ' 条</span></div>';
  const items = d.items || [];
  if (!items.length) {
    html += '<div class="rv-empty">还没有人评价这笔交易</div>';
  } else {
    html += '<div class="rv-list">';
    items.forEach(function (it) {
      html += '<div class="rv-item">' +
        '<div class="rv-item-top"><b>' + esc(it.rater_role === "buyer" ? "买家" : "卖家") +
        ' · ' + esc(it.rater_name) + '</b><span class="rv-stars">' + stars(it.rating) + '</span></div>' +
        ((it.tag || it.content)
          ? '<div class="rv-item-body">' + (it.tag ? '<span class="rv-tag">' + esc(it.tag) + '</span>' : '') + esc(it.content || '') + '</div>'
          : '') +
        '</div>';
    });
    html += '</div>';
  }
  if (d.can_review) {
    html += '<div class="rv-form">' +
      '<div class="rv-form-title">给本次交易打个分</div>' +
      '<div class="rv-pick" id="rv-pick">' +
        [1, 2, 3, 4, 5].map(function (i) {
          return '<span class="rv-star" data-star="' + i + '" onclick="setReviewStar(' + i + ')">☆</span>';
        }).join('') +
        '<span class="rv-hint" id="rv-hint">点击星星选择评分</span>' +
      '</div>' +
      '<div class="rv-tags" id="rv-tags">' +
        (d.tags || []).map(function (t) {
          return '<button type="button" class="rv-tag-btn" onclick="setReviewTag(this, \'' + t + '\')">' + esc(t) + '</button>';
        }).join('') +
      '</div>' +
      '<textarea id="rv_content" class="inp" maxlength="300" placeholder="说说这次交易的体验（选填，最多 300 字）"></textarea>' +
      '<button class="btn-primary" onclick="submitReview()">提交评价</button>' +
      '</div>';
  } else if (d.my_review) {
    html += '<div class="rv-mine">你已评价：<span class="rv-stars">' + stars(d.my_review.rating) + '</span></div>';
  }
  zone.innerHTML = html;
}

function setReviewStar(n) {
  pendingRating = n;
  document.querySelectorAll("#rv-pick .rv-star").forEach(function (el) {
    const i = Number(el.dataset.star);
    el.textContent = i <= n ? "★" : "☆";
    el.classList.toggle("on", i <= n);
  });
  const labels = ["", "很不满意", "不太满意", "一般", "比较满意", "非常满意"];
  const hint = $("rv-hint");
  if (hint) hint.textContent = labels[n];
}

function setReviewTag(btn, tag) {
  pendingTag = (pendingTag === tag) ? "" : tag;
  document.querySelectorAll("#rv-tags .rv-tag-btn").forEach(function (b) {
    b.classList.toggle("on", b.textContent === pendingTag);
  });
}

function submitReview() {
  if (!pendingReviewOrder) return;
  if (!pendingRating) { toast("提交失败", "请先选择星级", "error"); return; }
  const content = $("rv_content") ? $("rv_content").value.trim() : "";
  reviewApi("/order/" + pendingReviewOrder, {
    method: "POST",
    body: JSON.stringify({ rating: pendingRating, tag: pendingTag, content: content })
  }, "提交评价").then(async function (r) {
    if (r.res && r.res.ok && r.data.code === 0) {
      const me = await api("/me", { silent: true }, "获取信息");
      if (me.res && me.res.ok && me.data.code === 0) { setAuth(getToken(), me.data.data); renderUser(me.data.data); }
      loadOrderReviews(pendingReviewOrder);
    }
  });
}

/* ============================================================
 * 消息中心：订单会话 + 买卖双方沟通 + 未读提醒
 * ============================================================ */
let currentChatOrderId = null;
let lastUnread = 0;

async function refreshUnread(showToast) {
  const r = await messageApi("/unread", { silent: true }, "未读消息");
  if (!r.res || !r.res.ok || r.data.code !== 0) return;
  const n = (r.data.data && r.data.data.unread) || 0;
  const badge = $("msg-badge");
  if (n > 0) {
    badge.textContent = n > 99 ? "99+" : String(n);
    badge.classList.remove("hidden");
    if (showToast) {
      toast("📬 新消息", "你有 " + n + " 条未读消息，点击「消息中心」查看", "success");
    } else if (n > lastUnread) {
      toast("📬 收到新消息", "有 " + (n - lastUnread) + " 条新消息", "success");
    }
  } else {
    badge.classList.add("hidden");
  }
  lastUnread = n;
}

async function loadConversations() {
  const r = await messageApi("/conversations", { silent: true }, "加载会话");
  const box = $("conv-list");
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    box.innerHTML = '<div class="conv-empty">会话加载失败</div>';
    return;
  }
  const items = r.data.data.items || [];
  if (!items.length) {
    box.innerHTML = '<div class="conv-empty">暂无会话<br /><span>下单后会自动创建与对方的会话</span></div>';
    return;
  }
  box.innerHTML = "";
  items.forEach(function (c) {
    const el = document.createElement("div");
    el.className = "conv-item" + (c.order_id === currentChatOrderId ? " active" : "");
    const last = c.last_message
      ? (c.last_message.msg_type === "system" ? "🔔 " + c.last_message.content : c.last_message.content)
      : "暂无消息，打个招呼吧";
    el.innerHTML =
      '<div class="conv-top"><span class="conv-name">' + esc((c.counterparty && c.counterparty.nickname) || "用户") + '</span>' +
        (c.unread > 0 ? '<span class="conv-unread">' + c.unread + '</span>' : '') + '</div>' +
      '<div class="conv-book">《' + esc(c.book_title || "书籍") + '》 · ' + (ORDER_LABEL[c.order_status] || c.order_status) + '</div>' +
      '<div class="conv-last">' + esc(last) + '</div>';
    el.onclick = function () { openChat(c.order_id); };
    box.appendChild(el);
  });
}

async function openChat(orderId) {
  const r = await messageApi("/orders/" + orderId + "/messages", { silent: true }, "加载消息");
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    toast("打开失败", (r.data && r.data.msg) || "无法加载会话", "error");
    return;
  }
  currentChatOrderId = orderId;
  const d = r.data.data;
  const cp = (d.counterparty && d.counterparty.nickname) || "对方";
  $("chat-head").innerHTML = '与 <b>' + esc(cp) + '</b> 沟通 · 《' + esc(d.book_title || "书籍") + '》';
  renderChat(d.items || []);
  $("chat-input").classList.remove("hidden");
  loadConversations();   // 刷新选中态与未读数
  refreshUnread(false);
}

function renderChat(items) {
  const box = $("chat-body");
  const me = getUser() || {};
  box.innerHTML = "";
  if (!items.length) {
    box.innerHTML = '<div class="chat-empty">还没有消息，打个招呼吧 👋</div>';
    return;
  }
  items.forEach(function (m) {
    if (m.msg_type === "system") {
      const el = document.createElement("div");
      el.className = "chat-sys";
      el.innerHTML = '<span>' + esc(m.content) + '</span>';
      box.appendChild(el);
      return;
    }
    const mine = m.sender_id === me.id;
    const el = document.createElement("div");
    el.className = "chat-row" + (mine ? " mine" : "");
    el.innerHTML =
      '<div class="chat-bubble">' + esc(m.content) + '</div>' +
      '<div class="chat-time">' + (mine ? "我" : esc(m.sender_name)) + ' · ' +
        esc((m.created_at || "").replace("T", " ").slice(5, 16)) + '</div>';
    box.appendChild(el);
  });
  box.scrollTop = box.scrollHeight;
  lastChatCount = items.length ? (items[items.length - 1].id || 0) : 0;
}

async function sendChat() {
  const inp = $("chat_text");
  const content = inp.value.trim();
  if (!content) return;
  if (!currentChatOrderId) { toast("发送失败", "请先选择会话", "error"); return; }
  const r = await messageApi("/orders/" + currentChatOrderId + "/messages",
    { method: "POST", silent: true, body: JSON.stringify({ content: content }) }, "发送消息");
  if (r.res && r.res.ok && r.data.code === 0) {
    inp.value = "";
    const g = await messageApi("/orders/" + currentChatOrderId + "/messages", { silent: true }, "刷新消息");
    if (g.res && g.res.ok && g.data.code === 0) renderChat(g.data.data.items || []);
    loadConversations();
  } else {
    toast("发送失败", (r.data && r.data.msg) || "请稍后重试", "error");
  }
}

/* 订单详情弹窗里的「与对方沟通」 */
async function contactCounterpart(orderId) {
  closeOrderModal();
  switchView("message");
  await loadConversations();
  await openChat(orderId);
}

/* ============================================================
 * 管理员数据看板（图表渲染见 charts.js）
 * ============================================================ */
async function loadDashboard() {
  const r = await statsApi("/overview", { silent: true }, "加载看板");
  if (r.res && r.res.ok && r.data.code === 0) {
    const old = $("dash-error");
    if (old) old.remove();
    renderDashboard(r.data.data);
    return;
  }
  // 失败时只插一条提示，不破坏图表容器（之后恢复权限仍可正常渲染）
  let err = $("dash-error");
  if (!err) {
    err = document.createElement("div");
    err.id = "dash-error";
    err.className = "placeholder";
    $("admin-dash").insertBefore(err, $("admin-dash").firstChild);
  }
  err.textContent = (r.res && r.res.status === 403)
    ? "🔒 您不是管理员，无权限查看数据看板"
    : "数据加载失败，请稍后重试";
}

function switchAdminTab(tab) {
  currentAdminTab = tab;
  $("tab-dash").classList.toggle("active", tab === "dash");
  $("tab-verify").classList.toggle("active", tab === "verify");
  $("tab-users").classList.toggle("active", tab === "users");
  $("admin-dash").classList.toggle("hidden", tab !== "dash");
  $("admin-verify").classList.toggle("hidden", tab !== "verify");
  $("admin-users").classList.toggle("hidden", tab !== "users");
  $("dash-refresh").classList.toggle("hidden", tab !== "dash");
  if (tab === "dash") loadDashboard();
  else if (tab === "users") loadAdminUsers();
  else loadAdmin();
}

/* ============================================================
 * 管理员 · 用户管理
 * ============================================================ */
async function loadAdminUsers() {
  const q = ($("user-q") && $("user-q").value || "").trim();
  const r = await adminApi("/users" + (q ? "?q=" + encodeURIComponent(q) : ""),
    { silent: true }, "用户列表");
  const box = $("user-rows");
  if (!box) return;
  if (!r.res || !r.res.ok || r.data.code !== 0) {
    box.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#e03131;padding:28px;">' +
      esc(r.data.msg || "加载失败（需要管理员权限）") + '</td></tr>';
    $("users-count").textContent = "";
    return;
  }
  const items = r.data.data.items || [];
  $("users-count").textContent = "共 " + r.data.data.total + " 位用户 · " + r.data.data.admin_count + " 位管理员";
  if (!items.length) {
    box.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#9aa4b2;padding:28px;">没有匹配的用户</td></tr>';
    return;
  }
  box.innerHTML = items.map(function (u) {
    const roleTag = u.is_admin
      ? '<span class="pill pill-admin">★ 管理员</span>'
      : '<span class="pill">普通用户</span>';
    const verifyTag = u.is_student_verified
      ? '<span class="pill pill-ok">已认证</span>'
      : '<span class="pill pill-muted">未认证</span>';
    const statusTag = u.status === "disabled"
      ? '<span class="pill pill-danger">已禁用</span>'
      : '<span class="pill pill-ok">正常</span>';
    const ops = u.is_self
      ? '<span class="users-note">（自己）</span>'
      : '<button class="btn-mini" onclick="setUserAdmin(' + u.id + ',' + (u.is_admin ? "false" : "true") + ')">' +
          (u.is_admin ? "撤销管理员" : "设为管理员") + '</button> ' +
        '<button class="btn-mini ' + (u.status === "disabled" ? "" : "danger") + '" onclick="setUserStatus(' + u.id + ',\'' +
          (u.status === "disabled" ? "active" : "disabled") + '\')">' +
          (u.status === "disabled" ? "启用" : "禁用") + '</button>';
    return '<tr>' +
      '<td>#' + u.id + '</td>' +
      '<td><b>' + esc(u.nickname) + '</b></td>' +
      '<td>' + esc(u.student_id) + '<br><span class="users-note">' + esc(u.email) + '</span></td>' +
      '<td>' + roleTag + '</td>' +
      '<td>' + verifyTag + '</td>' +
      '<td>' + u.book_count + ' / ' + u.buy_order_count + ' / ' + u.sell_order_count + '</td>' +
      '<td>' + statusTag + '</td>' +
      '<td>' + ops + '</td>' +
      '</tr>';
  }).join("");
}

async function setUserAdmin(uid, flag) {
  const r = await adminApi("/users/" + uid + "/admin",
    { method: "POST", body: JSON.stringify({ is_admin: flag }) }, "设置管理员");
  if (r.res && r.res.ok && r.data.code === 0) loadAdminUsers();
}

async function setUserStatus(uid, status) {
  if (status === "disabled" && !confirm("确定禁用该账号？该用户将无法登录。")) return;
  const r = await adminApi("/users/" + uid + "/status",
    { method: "POST", body: JSON.stringify({ status: status }) }, "修改状态");
  if (r.res && r.res.ok && r.data.code === 0) loadAdminUsers();
}

/* ============================================================
 * 我的收藏
 * ============================================================ */
async function loadFavoriteIds() {
  const r = await favApi("/ids", { silent: true }, "收藏状态");
  if (r.res && r.res.ok && r.data.code === 0) {
    favoriteIds = new Set(r.data.data.ids || []);
  }
}

async function toggleFavorite(bookId) {
  const r = await favApi("/" + bookId + "/toggle", { method: "POST", body: "{}" }, "收藏");
  if (!r.res || !r.res.ok || r.data.code !== 0) return;
  const on = !!(r.data.data && r.data.data.favorited);
  if (on) favoriteIds.add(bookId); else favoriteIds.delete(bookId);

  document.querySelectorAll('.fav-btn[data-book="' + bookId + '"]').forEach(function (btn) {
    btn.classList.toggle("on", on);
    btn.textContent = on ? "★" : "☆";
    btn.title = on ? "取消收藏" : "加入收藏";
  });
  const dbtn = $("detail-fav-btn");
  if (dbtn) dbtn.textContent = on ? "★ 已收藏（点击取消）" : "☆ 加入收藏";

  // 在「我的收藏」页取消时，同步刷新列表
  const favView = $("view-favorite");
  if (!on && favView && favView.classList.contains("active")) loadFavorites();
}

async function loadFavorites() {
  const r = await favApi("/mine", { silent: true }, "加载收藏");
  const box = $("favorite-list");
  if (r.res && r.res.ok && r.data.code === 0) {
    const items = r.data.data.items || [];
    if (!items.length) {
      box.innerHTML = '<div class="empty">还没有收藏任何书籍，去「浏览书籍」点 ☆ 收藏吧</div>';
      return;
    }
    renderBooks("favorite-list", items, "favorite");
  } else {
    box.innerHTML = '<div class="empty">收藏加载失败，请稍后重试</div>';
  }
}

/* ============================================================
 * 聊天自动刷新：仅在消息中心视图且已打开会话时生效
 * ============================================================ */
async function autoRefreshChat() {
  const view = $("view-message");
  if (!view || !view.classList.contains("active") || !currentChatOrderId) return;
  const r = await messageApi("/orders/" + currentChatOrderId + "/messages",
    { silent: true }, "刷新消息");
  if (!r.res || !r.res.ok || r.data.code !== 0) return;
  const items = r.data.data.items || [];
  const lastId = items.length ? (items[items.length - 1].id || 0) : 0;
  if (lastId === lastChatCount) return;   // 没有新消息就不重绘，避免闪烁
  renderChat(items);                      // renderChat 内会更新 lastChatCount
  loadConversations();
  refreshUnread(false);
}
