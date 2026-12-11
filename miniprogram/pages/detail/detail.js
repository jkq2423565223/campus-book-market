const api = require('../../utils/api.js');

const CONDITION = { new: '全新', like_new: '几乎全新', good: '良好', fair: '一般', used: '有使用痕迹',
  '全新': '全新', '几乎全新': '几乎全新', '轻度使用': '轻度使用', '明显使用痕迹': '明显使用痕迹', '破损或缺页': '破损或缺页' };

Page({
  data: { id: null, book: null, isFav: false, aiPriceText: '' },
  onLoad: function (opt) {
    this.setData({ id: opt.id });
    this.load();
  },
  load: function () {
    const self = this;
    const uid = (api.getCachedUser() || {}).id;
    api.books.detail(this.data.id).then(function (b) {
      const seller = b.seller || {};
      self.setData({
        book: {
          id: b.id, title: b.title, author: b.author, isbn: b.isbn,
          description: b.description,
          priceText: Number(b.price).toFixed(2),
          conditionLabel: CONDITION[b.condition] || b.condition || '二手',
          categoryName: b.category && b.category.name,
          statusText: b.status === 'on_sale' ? '在售' : (b.status === 'sold' ? '已售出' : '已下架'),
          coverImage: api.img(b.cover_url || b.cover || ''),
          sellerId: seller.id, sellerName: seller.nickname,
          sellerCredit: seller.credit_score != null ? seller.credit_score : '—',
          sellerVerified: !!seller.is_student_verified,
          mine: uid && seller.id === uid
        }
      });
      wx.setNavigationBarTitle({ title: b.title || '书籍详情' });
      self.checkFav();
      self.loadAiPrice(b);
    }).catch(function () {});
  },
  loadAiPrice: function (b) {
    const self = this;
    api.ai.price({
      title: b.title, category_id: b.category_id,
      condition: b.condition, original_price: b.original_price
    }).then(function (d) {
      self.setData({ aiPriceText: 'AI 估价参考 ¥' + d.low + ' – ' + d.high + '（同类 ' + d.sample_count + ' 本）' });
    }).catch(function () {});
  },
  checkFav: function () {
    const self = this;
    if (!api.getToken()) return;
    api.favorite.status(this.data.id).then(function (d) {
      self.setData({ isFav: !!(d.favorited || d.is_favorite || d) });
    }).catch(function () {});
  },
  toggleFav: function () {
    const self = this;
    if (!api.getToken()) { wx.showToast({ title: '请先登录', icon: 'none' }); return; }
    api.favorite.toggle(this.data.id).then(function (d) {
      const fav = d.favorited !== undefined ? d.favorited : (d.is_favorite !== undefined ? d.is_favorite : !self.data.isFav);
      self.setData({ isFav: !!fav });
      wx.showToast({ title: fav ? '已收藏' : '已取消', icon: 'none' });
    }).catch(function () {});
  },
  doOrder: function () {
    const self = this;
    if (!api.getToken()) { wx.showToast({ title: '请先登录', icon: 'none' }); return; }
    if (this.data.book.mine) return;
    // 第一步：选交付方式（只有两种，不需要任何取件码）
    wx.showActionSheet({
      itemList: ['🤝 见面给', '📦 不见面给（放到约定地点自取）'],
      success: function (res) {
        const method = res.tapIndex === 1 ? 'drop' : 'face';
        if (method === 'drop') self.confirmDropOrder();
        else self.submitOrder({ delivery_method: 'face' });
      }
    });
  },
  confirmDropOrder: function () {
    const self = this;
    wx.showModal({
      title: '不见面给',
      content: '交付备注（选填，如 希望放在 6号楼一楼）',
      editable: true, placeholderText: '例如 希望放在 6号楼一楼',
      success: function (r) {
        if (!r.confirm) return;
        self.submitOrder({ delivery_method: 'drop', delivery_note: (r.content || '').trim() });
      }
    });
  },
  submitOrder: function (opts) {
    const self = this;
    wx.showLoading({ title: '提交中' });
    api.trade.createOrder(self.data.id, opts).then(function () {
      wx.hideLoading();
      wx.showToast({ title: '下单成功', icon: 'success' });
      setTimeout(function () { wx.switchTab({ url: '/pages/orders/orders' }); }, 800);
    }).catch(function () { wx.hideLoading(); });
  },
  goSellerReviews: function () {
    const id = this.data.book.sellerId;
    if (id) wx.navigateTo({ url: '/pages/review/review?uid=' + id + '&name=' + encodeURIComponent(this.data.book.sellerName || '卖家') });
  }
});
