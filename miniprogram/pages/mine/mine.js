const api = require('../../utils/api.js');
const app = getApp();

Page({
  data: { logged: false, user: {}, myBooks: 0, avgRating: '' },
  onLoad: function () {
    this.setData({ logged: !!api.getToken() });
  },
  // tabBar 页面会被微信缓存，切回来不会重新执行 onLoad，
  // 所以登录状态必须在每次 onShow 时重新读取本地 token，否则登录后返回仍是"未登录"。
  onShow: function () {
    const logged = !!api.getToken();
    if (logged !== this.data.logged) this.setData({ logged: logged });
    if (!logged) return;
    const cached = api.getCachedUser() || {};
    this.setData({ user: cached });
    this.refresh();
  },
  refresh: function () {
    const self = this;
    api.auth.me().then(function (u) {
      api.setToken(api.getToken(), u);
      app.setUser(u);
      self.setData({ user: u });
    }).catch(function () {
      // token 过期/失效时 api 层已清除本地登录态，这里同步刷新页面显示
      if (!api.getToken()) self.setData({ logged: false, user: {} });
    });
    api.books.mine().then(function (d) {
      self.setData({ myBooks: d.total || (d.items || []).length });
    }).catch(function () {});
    if (this.data.user && this.data.user.id) {
      api.review.user(this.data.user.id).then(function (d) {
        self.setData({ avgRating: d.avg_rating || '' });
      }).catch(function () {});
    }
  },
  goLogin: function () { wx.navigateTo({ url: '/pages/login/login' }); },
  goChat: function () { wx.switchTab({ url: '/pages/chat/chat' }); },
  goMyBooks: function () {
    wx.showModal({
      title: '我发布的书', content: '网页版「我的书籍」可管理上下架；小程序暂以发布和浏览为主。',
      showCancel: false
    });
  },
  goFav: function () {
    if (!api.getToken()) {
      wx.showToast({ title: '请先登录', icon: 'none' });
      return;
    }
    wx.navigateTo({ url: '/pages/favorites/favorites' });
  },
  goMyReviews: function () {
    const uid = this.data.user.id;
    if (uid) wx.navigateTo({ url: '/pages/review/review?uid=' + uid + '&name=我' });
  },
  goPublish: function () { wx.navigateTo({ url: '/pages/publish/publish' }); },
  goVerify: function () {
    wx.showModal({
      title: '学生认证', content: '请到网页版「学生认证」上传学生证并完成审核，网页与小程序数据互通。',
      showCancel: false
    });
  },
  doLogout: function () {
    const self = this;
    wx.showModal({
      title: '退出登录', content: '确定退出吗？',
      success: function (r) {
        if (!r.confirm) return;
        app.logout();
        self.setData({ logged: false, user: {} });
        wx.showToast({ title: '已退出', icon: 'success' });
      }
    });
  }
});
