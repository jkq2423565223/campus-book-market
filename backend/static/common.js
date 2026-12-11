/* ============================================================
 * 校园二手书交易平台 · 前端公共脚本
 * 被 index.html 与 app.html 共用
 *
 * 前后端分离：前端是纯静态工程，后端只提供 /api/* JSON 接口。
 * 支持两种部署方式，前端代码一份都不用改：
 *   1) 同源模式（默认）：页面由 Flask 的 /static/ 提供，API_BASE 为空，
 *      所有请求走相对路径 /api/...，和以前完全一致。
 *   2) 独立前端模式：用 frontend_server.py 把 static/ 单独跑在 8080，
 *      本脚本检测到端口不是 5000，自动把请求指向 http://<host>:5000。
 * 若后端部署在别的机器/端口，可在页面里提前注入：
 *   <script>window.CUSTOM_API_BASE = "http://192.168.1.20:5000";</script>
 * ============================================================ */

const BACKEND_PORT = (typeof window !== "undefined" && window.CUSTOM_API_PORT) || "5000";
const API_BASE = (typeof window !== "undefined" && typeof window.CUSTOM_API_BASE === "string")
  ? window.CUSTOM_API_BASE.replace(/\/+$/, "")
  : ((location.port && location.port !== BACKEND_PORT)
      ? (location.protocol + "//" + location.hostname + ":" + BACKEND_PORT)
      : "");

const AUTH_API = API_BASE + "/api/auth";
const BOOKS_API = API_BASE + "/api/books";
const VERIFY_API = API_BASE + "/api/verify";
const TRADE_API = API_BASE + "/api/trade";
const MESSAGE_API = API_BASE + "/api/message";
const FAVORITE_API = API_BASE + "/api/favorite";
const STATS_API = API_BASE + "/api/stats";
const ADMIN_API = API_BASE + "/api/admin";
const UPLOAD_API = API_BASE + "/api/upload";
const REVIEW_API = API_BASE + "/api/review";
const AI_API = API_BASE + "/api/ai";

/** 静态资源（封面图等）：分离部署时也指向后端所在主机 */
function assetUrl(u) {
  if (!u) return u;
  if (/^(https?:)?\/\//i.test(u) || u.indexOf("data:") === 0) return u;
  return API_BASE + (u.charAt(0) === "/" ? u : "/" + u);
}

/* ---------- 本地存储（容错） ---------- */
function lsGet(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
function lsDel(k) { try { localStorage.removeItem(k); } catch (e) {} }

let _token = lsGet("cb_token");
let _user = (function () { try { return JSON.parse(lsGet("cb_user") || "null"); } catch (e) { return null; } })();

function getToken() { return _token || lsGet("cb_token"); }
function getUser() { return _user; }
function setAuth(token, user) {
  _token = token;
  if (user) _user = user;
  lsSet("cb_token", token);
  if (user) lsSet("cb_user", JSON.stringify(user));
}
function clearAuth() { _token = ""; _user = null; lsDel("cb_token"); lsDel("cb_user"); }

/* ---------- 浮层弹窗 ---------- */
function toast(title, msg, type) {
  type = type || "success";
  let box = document.getElementById("toast-box");
  if (!box) { box = document.createElement("div"); box.id = "toast-box"; document.body.appendChild(box); }
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.innerHTML = '<div class="t-title">' + title + '</div>' + (msg ? '<div class="t-msg">' + msg + '</div>' : '');
  box.appendChild(el);
  requestAnimationFrame(function () { el.classList.add("show"); });
  setTimeout(function () { el.classList.remove("show"); setTimeout(function () { el.remove(); }, 300); }, 2600);
}

/* ---------- 通用请求封装 ---------- */
async function core(url, opts, okTitle) {
  opts = opts || {};
  // silent=true 用于轮询/加载类请求：不弹成功或失败提示，由调用方自行处理
  const silent = !!opts.silent;
  const fetchOpts = Object.assign({}, opts);
  delete fetchOpts.silent;
  const headers = Object.assign({ "Content-Type": "application/json" }, fetchOpts.headers || {});
  const tk = getToken();
  // 用自定义头传 JWT：部分分享链接网关会注入自己的 Authorization，
  // 后端在鉴权前把 X-App-Token 写回标准头，两种方式都兼容。
  if (tk) headers["X-App-Token"] = "Bearer " + tk;
  let data = {};
  try {
    const res = await fetch(url, Object.assign({ headers: headers }, fetchOpts));
    try { data = await res.json(); } catch (e) {}
    // 后端返回结构：{code, msg, data:{access_token, user}}
    const payload = data.data || data;
    if (payload && payload.access_token) setAuth(payload.access_token, payload.user || _user);
    if (res.ok && data.code === 0) {
      if (!silent) toast(okTitle, data.msg || "", "success");
    } else if (!silent) {
      let m = data.msg || ("HTTP " + res.status);
      if (m.indexOf("Missing Authorization") >= 0 || m.indexOf("缺失") >= 0 ||
          m.indexOf("Signature verification failed") >= 0) m = "请先登录或重新登录";
      else if (res.status === 401) m = "登录已失效，请重新登录";
      toast(okTitle + "失败", m, "error");
    }
    return { res: res, data: data };
  } catch (err) {
    if (!silent) toast(okTitle + "失败", "网络错误：" + err.message, "error");
    return { res: null, data: data };
  }
}
function api(path, opts, okTitle) { return core(AUTH_API + path, opts, okTitle || "成功"); }
function bkApi(path, opts, okTitle) { return core(BOOKS_API + path, opts, okTitle || "成功"); }
function verifyApi(path, opts, okTitle) { return core(VERIFY_API + path, opts, okTitle || "成功"); }
function tradeApi(path, opts, okTitle) { return core(TRADE_API + path, opts, okTitle || "成功"); }
function messageApi(path, opts, okTitle) { return core(MESSAGE_API + path, opts, okTitle || "成功"); }
function favApi(path, opts, okTitle) { return core(FAVORITE_API + path, opts, okTitle || "成功"); }
function statsApi(path, opts, okTitle) { return core(STATS_API + path, opts, okTitle || "成功"); }
function adminApi(path, opts, okTitle) { return core(ADMIN_API + path, opts, okTitle || "成功"); }
function upApi(path, opts, okTitle) { return core(UPLOAD_API + path, opts, okTitle || "成功"); }
function reviewApi(path, opts, okTitle) { return core(REVIEW_API + path, opts, okTitle || "成功"); }
function aiApi(path, opts, okTitle) { return core(AI_API + path, opts, okTitle || "成功"); }

/* ---------- 工具函数 ---------- */
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, function (m) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m];
  });
}
function money(n) { return "¥" + (n == null ? "" : Number(n).toFixed(2)); }
function $(id) { return document.getElementById(id); }
/** 页面内跳转保留当前查询串（在线分享链接的 sharecode 门禁参数） */
function pageUrl(name) { return name + ((typeof location !== "undefined" && location.search) || ""); }
