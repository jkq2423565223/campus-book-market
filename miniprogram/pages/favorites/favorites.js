const api = require('../../utils/api.js');

const CONDITION = {
  '全新': '全新', '几乎全新': '几乎全新', '轻度使用': '轻度使用',
  '明显使用痕迹': '明显使用痕迹', '破损或缺页': '破损或缺页'
};

Page({
  data: {
    items: [], loading: true, total: 0
  },
  onLoad: function () {
    // 加载统一放在 onShow，避免首次进入加载两次
  },
  onShow: function () {
    // 每次显示都刷新：首次进入加载，从详情页返回时取消收藏的书能即时消失
    if (!api.getToken()) {
      wx.showToast({ title: '请先登录', icon: 'none' });
      setTimeout(function () { wx.navigateBack(); }, 600);
      return;
    }
    this.load();
  },
  onPullDownRefresh: function () {
    const self = this;
    this.load(function () { wx.stopPullDownRefresh(); });
  },
  load: function (cb) {
    const self = this;
    api.favorite.mine().then(function (d) {
      const items = (d.items || []).map(function (b) {
        return {
          id: b.id,
          title: b.title,
          author: b.author || '佚名',
          priceText: Number(b.price || 0).toFixed(2),
          conditionLabel: CONDITION[b.condition] || b.condition || '二手',
          sellerName: (b.seller || {}).nickname || '匿名',
          coverImage: api.img(b.cover_url || b.cover || ''),
          favoritedAt: b.favorited_at ? b.favorited_at.slice(0, 10) : ''
        };
      });
      self.setData({ items: items, total: items.length, loading: false });
      if (cb) cb();
    }).catch(function () {
      self.setData({ loading: false });
      if (cb) cb();
    });
  },
  goDetail: function (e) {
    wx.navigateTo({ url: '/pages/detail/detail?id=' + e.currentTarget.dataset.id });
  },
  goBooks: function () {
    wx.switchTab({ url: '/pages/books/books' });
  }
});
