const api = require('../../utils/api.js');
const app = getApp();

const LABEL = {
  pending: '待卖家确认', accepted: '待交付', completed: '已完成',
  cancelled: '已取消', rejected: '已拒绝'
};
const CLASS = {
  pending: 'orange', accepted: 'green', completed: 'gray', cancelled: 'gray', rejected: 'red'
};

Page({
  data: { logged: false, role: 'buyer', orders: [], loading: false },
  onLoad: function () {
    this.setData({ logged: !!api.getToken() });
  },
  // tabBar 页面切回来不触发 onLoad，每次显示都重新读一次登录态
  onShow: function () {
    const logged = !!api.getToken();
    if (logged !== this.data.logged) this.setData({ logged: logged });
    if (logged) this.load();
  },
  onPullDownRefresh: function () {
    if (this.data.logged) this.load(function () { wx.stopPullDownRefresh(); });
    else wx.stopPullDownRefresh();
  },
  setRole: function (e) {
    this.setData({ role: e.currentTarget.dataset.role });
    this.load();
  },
  load: function (cb) {
    const self = this;
    this.setData({ loading: true });
    api.trade.orders(this.data.role).then(function (d) {
      const role = self.data.role;
      const items = (d.items || []).map(function (o) {
        const book = o.book || {};
        const cp = o.counterparty || {};
        return {
          id: o.id,
          timeText: (o.created_at || '').replace('T', ' ').slice(0, 16),
          statusText: LABEL[o.status] || o.status,
          statusClass: CLASS[o.status] || 'gray',
          bookTitle: book.title || '书籍',
          coverImage: api.img(book.cover_url || book.cover || ''),
          counterpartyName: cp.nickname || '对方',
          priceText: Number(o.price).toFixed(2),
          isDrop: o.delivery_method === 'drop',
          deliveryLabel: o.delivery_method === 'drop' ? '📦 不见面给' : '🤝 见面给',
          dropLocation: o.drop_location || '',
          deliveryNote: o.delivery_note || '',
          canAccept: role === 'seller' && o.status === 'pending',
          canOffer: o.status === 'pending' || o.status === 'accepted',
          canFinish: o.status === 'accepted',
          canSetDrop: !!(role === 'seller' && o.status === 'accepted' && o.delivery_method === 'drop'),
          canCancel: o.status === 'pending',
          canReview: o.status === 'completed'
        };
      });
      self.setData({ orders: items, loading: false });
      if (cb) cb();
    }).catch(function () {
      self.setData({ loading: false });
      if (cb) cb();
    });
  },
  doAction: function (e) {
    const self = this;
    const id = e.currentTarget.dataset.id;
    const act = e.currentTarget.dataset.act;
    const title = act === 'accept' ? '确认接单' : '取消订单';
    wx.showModal({
      title: title, content: '确定要' + title + '吗？',
      success: function (r) {
        if (!r.confirm) return;
        wx.showLoading({ title: '处理中' });
        const p = act === 'accept' ? api.trade.accept(id) : api.trade.cancel(id);
        p.then(function () {
          wx.hideLoading(); wx.showToast({ title: '操作成功', icon: 'success' });
          self.load();
        }).catch(function () { wx.hideLoading(); });
      }
    });
  },
  doOffer: function (e) {
    const self = this;
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: '议价', content: '请输入你期望的成交价（数字）', editable: true, placeholderText: '例如 25.5',
      success: function (r) {
        if (!r.confirm || !r.content) return;
        const price = Number(r.content);
        if (!price || price <= 0) { wx.showToast({ title: '价格无效', icon: 'none' }); return; }
        wx.showLoading({ title: '提交中' });
        api.trade.offer(id, price).then(function () {
          wx.hideLoading(); wx.showToast({ title: '已发出议价', icon: 'success' }); self.load();
        }).catch(function () { wx.hideLoading(); });
      }
    });
  },
  doFinish: function (e) {
    const self = this;
    const id = e.currentTarget.dataset.id;
    const isBuyer = self.data.role === 'buyer';
    wx.showModal({
      title: isBuyer ? '确认收货' : '确认完成',
      content: isBuyer ? '确认已经拿到书了吗？' : '确认书已经交付给买家了吗？',
      success: function (r) {
        if (!r.confirm) return;
        wx.showLoading({ title: '提交中' });
        api.trade.finish(id).then(function () {
          wx.hideLoading(); wx.showToast({ title: '交易完成', icon: 'success' }); self.load();
        }).catch(function () { wx.hideLoading(); });
      }
    });
  },
  doSetDrop: function (e) {
    const self = this;
    const id = e.currentTarget.dataset.id;
    wx.showModal({
      title: '放置地点', content: '把书放在哪里？（如 6号楼一楼大厅）', editable: true,
      placeholderText: '例如 6号楼一楼大厅',
      success: function (r) {
        if (!r.confirm || !(r.content || '').trim()) return;
        wx.showLoading({ title: '提交中' });
        api.trade.setDrop(id, { location: r.content.trim() }).then(function () {
          wx.hideLoading(); wx.showToast({ title: '已通知买家', icon: 'success' }); self.load();
        }).catch(function () { wx.hideLoading(); });
      }
    });
  },
  goReview: function (e) {
    wx.navigateTo({ url: '/pages/review/review?oid=' + e.currentTarget.dataset.id });
  },
  goLogin: function () { wx.navigateTo({ url: '/pages/login/login' }); },
  goChat: function (e) {
    // chat 是 tabBar 页，只能用 switchTab 且不能带参数，通过全局状态传递要打开的订单
    app.globalData.pendingChatOrderId = Number(e.currentTarget.dataset.id);
    wx.switchTab({ url: '/pages/chat/chat' });
  }
});
