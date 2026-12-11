const api = require('../../utils/api.js');
const app = getApp();

Page({
  data: {
    mode: 'login', identifier: '', studentId: '', nickname: '', email: '', password: '', busy: false
  },
  setMode: function (e) { this.setData({ mode: e.currentTarget.dataset.mode, password: '' }); },
  onInput: function (e) {
    const k = e.currentTarget.dataset.k;
    const d = {}; d[k] = e.detail.value;
    this.setData(d);
  },
  doLogin: function () {
    const self = this;
    if (!this.data.identifier || !this.data.password) {
      wx.showToast({ title: '请填写账号和密码', icon: 'none' }); return;
    }
    this.setData({ busy: true });
    api.auth.login({ identifier: this.data.identifier, password: this.data.password })
      .then(function (d) {
        self.setData({ busy: false });
        // 后端异常时可能返回空 data，必须确认 token 真的拿到再提示成功，避免出现"假登录成功"
        const token = d && d.access_token;
        if (!token) {
          wx.showToast({ title: '登录异常，请重试', icon: 'none' });
          return;
        }
        api.setToken(token, d.user);
        app.setUser(d.user, token);
        wx.showToast({ title: '登录成功', icon: 'success' });
        setTimeout(function () { wx.switchTab({ url: '/pages/books/books' }); }, 700);
      }).catch(function () { self.setData({ busy: false }); });
  },
  doRegister: function () {
    const self = this;
    const d = this.data;
    if (!d.studentId || !d.nickname || !d.email || !d.password) {
      wx.showToast({ title: '请填写完整信息', icon: 'none' }); return;
    }
    this.setData({ busy: true });
    api.auth.register({ student_id: d.studentId, nickname: d.nickname, email: d.email, password: d.password })
      .then(function (r) {
        self.setData({ busy: false });
        const token = r && r.access_token;
        if (!token) {
          wx.showToast({ title: '注册异常，请重试', icon: 'none' });
          return;
        }
        api.setToken(token, r.user);
        app.setUser(r.user, token);
        wx.showToast({ title: '注册成功', icon: 'success' });
        setTimeout(function () { wx.switchTab({ url: '/pages/books/books' }); }, 700);
      }).catch(function () { self.setData({ busy: false }); });
  }
});
