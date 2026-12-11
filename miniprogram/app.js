const api = require('./utils/api.js');

App({
  globalData: {
    user: null,
    token: ''
  },
  onLaunch: function () {
    const user = api.getCachedUser();
    const token = api.getToken();
    if (user && token) {
      this.globalData.user = user;
      this.globalData.token = token;
    }
  },
  // 页面登录后同步全局状态
  setUser: function (user, token) {
    this.globalData.user = user;
    if (token) this.globalData.token = token;
  },
  logout: function () {
    api.clearAuth();
    this.globalData.user = null;
    this.globalData.token = '';
  }
});
