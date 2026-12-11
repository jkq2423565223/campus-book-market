// 统一 API 请求层：对接现有网站后端，复用同一套账号/书籍/订单/评价数据
// 线上网关需要 sharecode 门禁参数；鉴权走自定义头 X-App-Token（避免被网关覆盖 Authorization）

const API_BASE = 'https://campus-book-market-57403.app.workbuddy.host';
const SHARE_CODE = 'JH4POZYY7Y';

function withGate(path) {
  const sep = path.indexOf('?') >= 0 ? '&' : '?';
  return path + sep + 'sharecode=' + SHARE_CODE;
}

function getToken() {
  try {
    return wx.getStorageSync('app_token') || '';
  } catch (e) {
    return '';
  }
}

function setToken(token, user) {
  try {
    wx.setStorageSync('app_token', token || '');
    if (user) wx.setStorageSync('app_user', user);
  } catch (e) {}
}

function clearAuth() {
  try {
    wx.removeStorageSync('app_token');
    wx.removeStorageSync('app_user');
  } catch (e) {}
}

function getCachedUser() {
  try {
    return wx.getStorageSync('app_user') || null;
  } catch (e) {
    return null;
  }
}

// 统一请求。opts: { method, data, auth, silent }
function request(path, opts) {
  opts = opts || {};
  const method = opts.method || 'GET';
  const header = { 'Content-Type': 'application/json' };
  if (opts.auth !== false) {
    const tk = getToken();
    if (tk) header['X-App-Token'] = 'Bearer ' + tk;
  }
  return new Promise(function (resolve, reject) {
    wx.request({
      url: withGate(API_BASE + path),
      method: method,
      data: opts.data || {},
      header: header,
      timeout: 20000,
      success: function (res) {
        const body = res.data;
        if (res.statusCode >= 200 && res.statusCode < 300 && body && body.code === 0) {
          resolve(body.data !== undefined ? body.data : {});
          return;
        }
        let msg = (body && body.msg) || '请求失败';
        if (res.statusCode === 401) msg = '请先登录';
        else if (res.statusCode === 403) msg = '没有权限或已被禁用';
        else if (res.statusCode === 0 || res.statusCode >= 500) msg = '服务暂时不可用，请稍后再试';
        if (res.statusCode === 401 && opts.auth !== false) {
          clearAuth();
        }
        if (!opts.silent) {
          wx.showToast({ title: msg, icon: 'none', duration: 2000 });
        }
        reject({ code: body && body.code, status: res.statusCode, msg: msg });
      },
      fail: function () {
        if (!opts.silent) wx.showToast({ title: '网络异常，请检查网络', icon: 'none' });
        reject({ code: -1, status: 0, msg: '网络异常' });
      }
    });
  });
}

function img(url) {
  if (!url) return '';
  if (/^https?:\/\//.test(url)) return withGate(url);
  return withGate(API_BASE + (url.startsWith('/') ? url : '/' + url));
}

const auth = {
  login: function (d) { return request('/api/auth/login', { method: 'POST', data: d, auth: false }); },
  register: function (d) { return request('/api/auth/register', { method: 'POST', data: d, auth: false }); },
  me: function () { return request('/api/auth/me'); }
};

const books = {
  list: function (d) { return request('/api/books', { data: d, auth: false }); },
  categories: function () { return request('/api/books/categories', { auth: false }); },
  detail: function (id) { return request('/api/books/' + id, { auth: false }); },
  recommend: function () { return request('/api/books/recommend', { auth: false }); },
  mine: function () { return request('/api/books/mine'); },
  create: function (d) { return request('/api/books', { method: 'POST', data: d }); }
};

const trade = {
  createOrder: function (bookId, opts) {
    var d = Object.assign({ book_id: bookId }, opts || {});
    return request('/api/trade/order', { method: 'POST', data: d });
  },
  orders: function (role) { return request('/api/trade/orders', { data: { role: role || 'buyer' } }); },
  detail: function (id) { return request('/api/trade/orders/' + id); },
  offer: function (id, price) { return request('/api/trade/orders/' + id + '/offer', { method: 'POST', data: { price: price } }); },
  accept: function (id) { return request('/api/trade/orders/' + id + '/accept', { method: 'POST' }); },
  finish: function (id) { return request('/api/trade/orders/' + id + '/finish', { method: 'POST' }); },
  setDrop: function (id, d) { return request('/api/trade/orders/' + id + '/drop', { method: 'POST', data: d }); },
  cancel: function (id) { return request('/api/trade/orders/' + id + '/cancel', { method: 'POST' }); }
};

const review = {
  status: function (oid) { return request('/api/review/order/' + oid, { silent: true }); },
  submit: function (oid, d) { return request('/api/review/order/' + oid, { method: 'POST', data: d }); },
  user: function (uid) { return request('/api/review/user/' + uid, { auth: false, silent: true }); }
};

const favorite = {
  ids: function () { return request('/api/favorite/ids', { silent: true }); },
  toggle: function (id) { return request('/api/favorite/' + id + '/toggle', { method: 'POST' }); },
  mine: function () { return request('/api/favorite/mine'); }
};

const message = {
  conversations: function () { return request('/api/message/conversations', { silent: true }); },
  unread: function () { return request('/api/message/unread', { silent: true }); },
  list: function (oid) { return request('/api/message/orders/' + oid + '/messages', { silent: true }); },
  send: function (oid, content) {
    return request('/api/message/orders/' + oid + '/messages',
      { method: 'POST', data: { content: content } });
  }
};

// AI 智能书童：语义搜索 / 智能分类 / 智能估价
const ai = {
  search: function (q) { return request('/api/ai/search', { method: 'POST', data: { q: q, limit: 20 }, silent: true }); },
  classify: function (d) { return request('/api/ai/classify', { method: 'POST', data: d, silent: true }); },
  price: function (d) { return request('/api/ai/price', { method: 'POST', data: d, silent: true }); }
};

module.exports = {
  request: request,
  img: img,
  getToken: getToken,
  setToken: setToken,
  clearAuth: clearAuth,
  getCachedUser: getCachedUser,
  auth: auth,
  books: books,
  trade: trade,
  review: review,
  favorite: favorite,
  message: message,
  ai: ai
};
