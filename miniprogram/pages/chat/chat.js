const api = require('../../utils/api.js');
const app = getApp();

const STATUS = {
  pending: '待确认', accepted: '待交付', completed: '已完成',
  cancelled: '已取消', rejected: '已拒绝'
};

Page({
  data: {
    logged: false,
    loading: false,
    conversations: [],
    activeOrderId: null,
    chatTitle: '',
    messages: [],
    input: '',
    sending: false,
    meId: null,
    scrollTop: 0
  },

  onLoad: function (options) {
    const me = api.getCachedUser() || {};
    this.setData({ logged: !!api.getToken(), meId: me.id || null });
    // 从订单页「沟通」按钮跳进来时带上订单号，加载完会话后直接打开
    if (options && options.order_id) this.pendingOrderId = Number(options.order_id);
    // 订单页通过 switchTab 跳来时，订单号放在全局状态里
    if (app.globalData.pendingChatOrderId) {
      this.pendingOrderId = app.globalData.pendingChatOrderId;
      app.globalData.pendingChatOrderId = null;
    }
  },

  onShow: function () {
    // tabBar 页面切回来不触发 onLoad，每次显示都重新同步登录态
    const logged = !!api.getToken();
    if (logged !== this.data.logged) {
      const me = api.getCachedUser() || {};
      this.setData({ logged: logged, meId: me.id || null });
    }
    if (!logged) return;
    // 订单页通过 switchTab 跳来时订单号放在全局状态；tabBar 页缓存后 onLoad 不再执行，
    // 所以必须在 onShow 里读，否则第二次之后点「沟通」不会自动打开对应会话。
    if (app.globalData.pendingChatOrderId) {
      this.pendingOrderId = app.globalData.pendingChatOrderId;
      app.globalData.pendingChatOrderId = null;
    }
    this.loadConversations();
    // 停留在消息页时每 5 秒自动刷新，对方发消息无需手动进入
    this.stopPolling();
    this.pollTimer = setInterval(() => {
      if (this.data.activeOrderId) this.loadMessages(true);
      else this.loadConversations(true);
    }, 5000);
  },

  onHide: function () { this.stopPolling(); },
  onUnload: function () { this.stopPolling(); },
  stopPolling: function () {
    if (this.pollTimer) { clearInterval(this.pollTimer); this.pollTimer = null; }
  },

  goLogin: function () { wx.navigateTo({ url: '/pages/login/login' }); },

  loadConversations: function (silent) {
    const self = this;
    if (!silent) this.setData({ loading: true });
    api.message.conversations().then(function (d) {
      self.setData({
        loading: false,
        conversations: (d.items || []).map(function (c) {
          const last = c.last_message;
          return {
            orderId: c.order_id,
            title: (c.counterparty && c.counterparty.nickname) || '对方',
            bookTitle: c.book_title || '书籍',
            statusText: STATUS[c.order_status] || c.order_status,
            lastText: last ? (last.msg_type === 'system' ? '🔔 ' + last.content : last.content) : '暂无消息，打个招呼吧',
            unread: c.unread || 0,
            cover: api.img(c.book_cover || '')
          };
        })
      });
      if (self.pendingOrderId && !self.data.activeOrderId) {
        const oid = self.pendingOrderId;
        self.pendingOrderId = null;
        self.openChatById(oid);
      }
    }).catch(function () { self.setData({ loading: false }); });
  },

  openChat: function (e) { this.openChatById(Number(e.currentTarget.dataset.id)); },

  openChatById: function (oid) {
    const c = (this.data.conversations || []).find(function (x) { return x.orderId === oid; });
    this.setData({
      activeOrderId: oid,
      chatTitle: (c && c.title) || '沟通',
      messages: [],
      scrollTop: 0
    });
    this.loadMessages(false);
  },

  backToList: function () {
    this.setData({ activeOrderId: null, messages: [] });
    this.loadConversations(true);
  },

  loadMessages: function (silent) {
    const self = this;
    const oid = this.data.activeOrderId;
    if (!oid) return;
    api.message.list(oid).then(function (d) {
      const cp = (d.counterparty && d.counterparty.nickname) || '对方';
      self.setData({
        chatTitle: cp + ' · 《' + (d.book_title || '书籍') + '》',
        messages: (d.items || []).map(function (m) {
          return {
            id: m.id,
            system: m.msg_type === 'system',
            mine: m.sender_id != null && m.sender_id === self.data.meId,
            senderName: m.sender_name || '对方',
            content: m.content,
            timeText: (m.created_at || '').replace('T', ' ').slice(5, 16)
          };
        })
      }, function () {
        // 渲染完成后滚到底部
        const q = wx.createSelectorQuery();
        q.select('#msg-list').boundingClientRect();
        q.select('#msg-bottom').boundingClientRect();
        q.exec(function (res) {
          if (res && res[0] && res[1]) {
            self.setData({ scrollTop: Math.max(0, res[1].bottom - res[0].bottom + 40) });
          }
        });
      });
    }).catch(function () {});
  },

  onInput: function (e) { this.setData({ input: e.detail.value }); },

  sendMessage: function () {
    const self = this;
    const content = (this.data.input || '').trim();
    const oid = this.data.activeOrderId;
    if (!content) return;
    if (!oid) { wx.showToast({ title: '请先选择会话', icon: 'none' }); return; }
    if (self.data.sending) return;
    this.setData({ sending: true });
    api.message.send(oid, content).then(function () {
      self.setData({ input: '', sending: false });
      self.loadMessages(true);
      self.loadConversations(true);
    }).catch(function () { self.setData({ sending: false }); });
  }
});
