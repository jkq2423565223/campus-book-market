/* ============================================================
 * 管理员数据看板图表（纯 SVG / HTML 绘制，零第三方依赖，离线可用）
 * 依赖 common.js 的 $()、esc()、money()
 * ============================================================ */

const CH = {
  blue: "#4c6ef5", green: "#12b886", orange: "#fa8c16", pink: "#e64980",
  purple: "#7950f2", cyan: "#15aabf", gray: "#adb5bd", grid: "#e9edf4",
  text: "#6b7280", dark: "#343a40"
};
const CH_RAMP = [CH.blue, CH.green, CH.orange, CH.purple, CH.cyan, CH.pink];
const STATUS_COLOR = {
  pending: CH.orange, accepted: CH.blue, completed: CH.green,
  cancelled: CH.gray, rejected: CH.pink
};

function chColor(i) { return CH_RAMP[i % CH_RAMP.length]; }

/* ---------- 折线图：支持多系列 ---------- */
function svgLine(rows, series) {
  rows = rows || [];
  const W = 640, H = 220, L = 40, R = 16, T = 24, B = 34;
  const iw = W - L - R, ih = H - T - B;
  let max = 1;
  rows.forEach(function (r) {
    series.forEach(function (s) { max = Math.max(max, Number(r[s.key]) || 0); });
  });
  max = Math.max(1, Math.ceil(max * 1.25));
  const X = function (i) { return L + (rows.length <= 1 ? iw / 2 : iw * i / (rows.length - 1)); };
  const Y = function (v) { return T + ih - (Number(v) / max) * ih; };

  let out = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" class="chart-svg" role="img">';
  for (let k = 0; k <= 4; k++) {
    const v = max * k / 4, y = Y(v);
    out += '<line x1="' + L + '" y1="' + y + '" x2="' + (W - R) + '" y2="' + y +
           '" stroke="' + CH.grid + '" stroke-width="1"/>';
    out += '<text x="' + (L - 8) + '" y="' + (y + 4) + '" text-anchor="end" font-size="11" fill="' +
           CH.gray + '">' + Math.round(v) + '</text>';
  }
  rows.forEach(function (r, i) {
    out += '<text x="' + X(i) + '" y="' + (H - 12) + '" text-anchor="middle" font-size="11" fill="' +
           CH.text + '">' + esc(r.label) + '</text>';
  });
  series.forEach(function (s) {
    const pts = rows.map(function (r, i) { return X(i) + ',' + Y(r[s.key] || 0); }).join(" ");
    out += '<polyline points="' + pts + '" fill="none" stroke="' + s.color +
           '" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>';
    rows.forEach(function (r, i) {
      const v = Number(r[s.key]) || 0;
      out += '<circle cx="' + X(i) + '" cy="' + Y(v) + '" r="3.5" fill="#fff" stroke="' +
             s.color + '" stroke-width="2"><title>' + esc(r.label) + ' · ' + esc(s.name) +
             ' ' + v + '</title></circle>';
      if (v > 0) {
        out += '<text x="' + X(i) + '" y="' + (Y(v) - 9) + '" text-anchor="middle" font-size="10" fill="' +
               s.color + '">' + v + '</text>';
      }
    });
  });
  let lx = L + 4;
  series.forEach(function (s) {
    out += '<rect x="' + lx + '" y="4" width="10" height="10" rx="2" fill="' + s.color + '"/>';
    out += '<text x="' + (lx + 15) + '" y="13" font-size="11" fill="' + CH.text + '">' + esc(s.name) + '</text>';
    lx += 22 + String(s.name).length * 12;
  });
  return out + '</svg>';
}

/* ---------- 柱状图 ---------- */
function svgBars(items, color) {
  items = items || [];
  const W = 360, H = 210, L = 32, R = 10, T = 22, B = 36;
  const iw = W - L - R, ih = H - T - B;
  const max = Math.max(1, ...items.map(function (x) { return Number(x.value) || 0; }));
  const step = iw / Math.max(1, items.length);
  const bw = Math.min(38, step * 0.55);
  let out = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" class="chart-svg" role="img">';
  for (let k = 0; k <= 4; k++) {
    const v = max * k / 4, y = T + ih - (v / max) * ih;
    out += '<line x1="' + L + '" y1="' + y + '" x2="' + (W - R) + '" y2="' + y +
           '" stroke="' + CH.grid + '" stroke-width="1"/>';
    out += '<text x="' + (L - 7) + '" y="' + (y + 4) + '" text-anchor="end" font-size="11" fill="' +
           CH.gray + '">' + Math.round(v) + '</text>';
  }
  items.forEach(function (it, i) {
    const v = Number(it.value) || 0;
    const h = (v / max) * ih;
    const x = L + step * i + (step - bw) / 2;
    const y = T + ih - h;
    out += '<rect x="' + x + '" y="' + y + '" width="' + bw + '" height="' + Math.max(0, h) +
           '" rx="4" fill="' + color + '" opacity="0.88"><title>' + esc(it.label) + '：' + v + '</title></rect>';
    if (v > 0) {
      out += '<text x="' + (x + bw / 2) + '" y="' + (y - 6) + '" text-anchor="middle" font-size="11" fill="' +
             CH.dark + '">' + v + '</text>';
    }
    out += '<text x="' + (x + bw / 2) + '" y="' + (H - 12) + '" text-anchor="middle" font-size="10" fill="' +
           CH.text + '">' + esc(it.label) + '</text>';
  });
  return out + '</svg>';
}

/* ---------- 环形图 ---------- */
function svgDonut(items) {
  items = items || [];
  const total = items.reduce(function (a, b) { return a + (Number(b.count) || 0); }, 0);
  if (!total) return '<div class="chart-empty">暂无订单数据</div>';
  const W = 320, H = 210, cx = 100, cy = 105, R = 66, sw = 26;
  const C = 2 * Math.PI * R;
  let acc = 0;
  let out = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" class="chart-svg" role="img">';
  out += '<circle cx="' + cx + '" cy="' + cy + '" r="' + R + '" fill="none" stroke="' +
         CH.grid + '" stroke-width="' + sw + '"/>';
  items.forEach(function (it) {
    const n = Number(it.count) || 0;
    if (!n) return;
    const len = n / total * C;
    out += '<circle cx="' + cx + '" cy="' + cy + '" r="' + R + '" fill="none" stroke="' + it.color +
           '" stroke-width="' + sw + '" stroke-dasharray="' + Math.max(0, len - 2) + ' ' + (C - len + 2) +
           '" stroke-dashoffset="' + (-acc) + '" transform="rotate(-90 ' + cx + ' ' + cy + ')">' +
           '<title>' + esc(it.label) + '：' + n + '</title></circle>';
    acc += len;
  });
  out += '<text x="' + cx + '" y="' + (cy - 2) + '" text-anchor="middle" font-size="26" font-weight="600" fill="' +
         CH.dark + '">' + total + '</text>';
  out += '<text x="' + cx + '" y="' + (cy + 18) + '" text-anchor="middle" font-size="11" fill="' +
         CH.gray + '">订单总数</text>';
  let ly = 44;
  items.forEach(function (it) {
    out += '<rect x="196" y="' + (ly - 9) + '" width="10" height="10" rx="2" fill="' + it.color + '"/>';
    out += '<text x="212" y="' + ly + '" font-size="11" fill="' + CH.text + '">' + esc(it.label) + '</text>';
    out += '<text x="308" y="' + ly + '" text-anchor="end" font-size="11" fill="' + CH.dark + '">' +
           (it.count || 0) + '</text>';
    ly += 25;
  });
  return out + '</svg>';
}

/* ---------- 水平条形（分类分布） ---------- */
function hBars(items) {
  items = items || [];
  if (!items.length) return '<div class="chart-empty">暂无分类数据</div>';
  const max = Math.max(1, ...items.map(function (x) { return x.total || 0; }));
  return '<div class="hbar-list">' + items.map(function (it, i) {
    const pct = (it.total / max * 100).toFixed(1);
    return '<div class="hbar-row">' +
      '<div class="hbar-name" title="' + esc(it.name) + '">' + esc(it.name) + '</div>' +
      '<div class="hbar-track"><div class="hbar-fill" style="width:' + pct + '%;background:' + chColor(i) + '"></div></div>' +
      '<div class="hbar-num">' + it.total + '<span class="hbar-sub">在售 ' + it.on_sale + '</span></div>' +
      '</div>';
  }).join("") + '</div>';
}

/* ---------- 热门书籍 Top5 ---------- */
function topTable(items) {
  items = items || [];
  if (!items.length) return '<div class="chart-empty">暂无书籍</div>';
  return '<div class="rank-list">' + items.map(function (b, i) {
    const cover = b.cover_url
      ? '<img class="rank-cover" src="' + esc(typeof assetUrl === "function" ? assetUrl(b.cover_url) : b.cover_url) + '" onerror="this.style.visibility=\'hidden\'">'
      : '<div class="rank-cover rank-none">无封面</div>';
    return '<div class="rank-row">' +
      '<span class="rank-no r' + (i + 1) + '">' + (i + 1) + '</span>' + cover +
      '<div class="rank-info"><div class="rank-title">' + esc(b.title) + '</div>' +
        '<div class="rank-sub">' + esc(b.category_name) + ' · ' +
        (b.status === "on_sale" ? "在售" : "已售/下架") + '</div></div>' +
      '<div class="rank-views">' + (b.views || 0) + ' 次浏览</div>' +
      '<div class="rank-price">' + money(b.price) + '</div>' +
      '</div>';
  }).join("") + '</div>';
}

/* ---------- 最近订单 ---------- */
function recentTable(items) {
  items = items || [];
  if (!items.length) return '<div class="chart-empty">暂无订单</div>';
  let html = '<table class="dash-table"><thead><tr><th>订单号</th><th>书籍</th><th>买家 → 卖家</th>' +
             '<th>金额</th><th>状态</th><th>下单时间</th></tr></thead><tbody>';
  items.forEach(function (o) {
    html += '<tr><td>#' + o.id + '</td><td>' + esc(o.book_title) + '</td><td>' +
      esc(o.buyer) + ' → ' + esc(o.seller) + '</td><td>' + money(o.price) +
      '</td><td><span class="order-status st-' + esc(o.status) + '">' + esc(o.status_label) +
      '</span></td><td>' + esc(String(o.created_at || "").replace("T", " ").slice(0, 16)) + '</td></tr>';
  });
  return html + '</tbody></table>';
}

/* ---------- 看板总入口：由 app.js 的 loadDashboard() 调用 ---------- */
function renderDashboard(d) {
  const ov = d.overview || {};
  const kpis = [
    { label: "注册用户", value: ov.users || 0, sub: "已认证 " + (ov.verified_users || 0), color: CH.blue, icon: "👤" },
    { label: "上架书籍", value: ov.books || 0, sub: "在售 " + (ov.on_sale || 0) + " · 已售 " + (ov.sold || 0), color: CH.green, icon: "📚" },
    { label: "交易订单", value: ov.orders || 0, sub: "已完成 " + (ov.completed_orders || 0), color: CH.orange, icon: "📑" },
    { label: "成交总额", value: money(ov.total_amount || 0), sub: "仅统计已完成订单", color: CH.pink, icon: "¥" },
    { label: "待审认证", value: ov.pending_verify || 0, sub: "校园卡申请", color: CH.purple, icon: "🎓" },
    { label: "站内消息", value: ov.messages || 0, sub: "收藏 " + (ov.favorites || 0) + " 次", color: CH.cyan, icon: "💬" }
  ];
  $("kpi-row").innerHTML = kpis.map(function (k) {
    return '<div class="kpi-card" style="border-left:3px solid ' + k.color + '">' +
      '<div class="kpi-top"><span class="kpi-icon">' + k.icon + '</span><span class="kpi-label">' + k.label + '</span></div>' +
      '<div class="kpi-value" style="color:' + k.color + '">' + k.value + '</div>' +
      '<div class="kpi-sub">' + k.sub + '</div></div>';
  }).join("");

  $("chart-trend").innerHTML = svgLine(d.trend_daily, [
    { key: "orders", name: "新增订单", color: CH.blue },
    { key: "books", name: "新增书籍", color: CH.green }
  ]);
  $("chart-donut").innerHTML = svgDonut((d.order_status || []).map(function (x, i) {
    return { label: x.label, count: x.count, color: STATUS_COLOR[x.status] || chColor(i) };
  }));
  $("chart-category").innerHTML = hBars(d.category_distribution || []);
  $("chart-price").innerHTML = svgBars((d.price_distribution || []).map(function (x) {
    return { label: x.label.replace("元", ""), value: x.count };
  }), CH.purple);
  $("chart-monthly").innerHTML = svgBars((d.trend_monthly || []).map(function (x) {
    return { label: x.label, value: x.orders };
  }), CH.cyan);
  $("chart-top").innerHTML = topTable(d.top_books || []);
  $("chart-recent").innerHTML = recentTable(d.recent_orders || []);
  $("dash-generated").textContent = "数据实时统计 · " + new Date().toLocaleString("zh-CN") + " · 刷新可获取最新数据";
}
