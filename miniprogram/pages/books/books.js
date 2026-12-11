const api = require('../../utils/api.js');

const CONDITION = { new: '全新', like_new: '几乎全新', good: '良好', fair: '一般', used: '有使用痕迹',
  '全新': '全新', '几乎全新': '几乎全新', '轻度使用': '轻度使用', '明显使用痕迹': '明显使用痕迹', '破损或缺页': '破损或缺页' };

Page({
  data: {
    books: [], categories: [], keyword: '', catId: 0, sort: 'newest',
    page: 1, hasMore: false, loading: false, loadingMore: false,
    aiMode: false
  },
  toggleAi: function () {
    const next = !this.data.aiMode;
    this.setData({ aiMode: next });
    if (next && this.data.keyword) this.doSearch();
  },
  onLoad: function () {
    this.loadCategories();
    this.loadBooks(true);
  },
  onPullDownRefresh: function () {
    this.loadBooks(true, function () { wx.stopPullDownRefresh(); });
  },
  onReachBottom: function () {
    if (this.data.hasMore) this.loadMore();
  },
  loadCategories: function () {
    const self = this;
    api.books.categories().then(function (d) {
      self.setData({ categories: d.items || d || [] });
    }).catch(function () {});
  },
  loadBooks: function (reset, cb) {
    const self = this;
    if (this.data.aiMode) return this.aiSearch(cb);
    if (reset) this.setData({ page: 1, loading: true });
    const d = {
      page: reset ? 1 : this.data.page,
      per_page: 20,
      keyword: this.data.keyword,
      category_id: this.data.catId || undefined,
      sort: this.data.sort
    };
    api.books.list(d).then(function (data) {
      const items = (data.items || []).map(function (b) {
        return {
          id: b.id, title: b.title, author: b.author,
          priceText: Number(b.price).toFixed(2),
          conditionLabel: CONDITION[b.condition] || b.condition || '二手',
          sellerName: b.seller && b.seller.nickname,
          coverImage: api.img(b.cover_url || b.cover || '')
        };
      });
      self.setData({
        books: items,
        hasMore: (data.page || 1) < (data.pages || 1),
        page: data.page || 1,
        loading: false
      });
      if (cb) cb();
    }).catch(function () {
      self.setData({ loading: false });
      if (cb) cb();
    });
  },
  loadMore: function () {
    const self = this;
    if (this.data.loadingMore || !this.data.hasMore) return;
    this.setData({ loadingMore: true, page: this.data.page + 1 });
    api.books.list({ page: this.data.page, per_page: 20, keyword: this.data.keyword, category_id: this.data.catId || undefined, sort: this.data.sort })
      .then(function (data) {
        const more = (data.items || []).map(function (b) {
          return {
            id: b.id, title: b.title, author: b.author,
            priceText: Number(b.price).toFixed(2),
            conditionLabel: CONDITION[b.condition] || b.condition || '二手',
            sellerName: b.seller && b.seller.nickname,
            coverImage: api.img(b.cover_url || b.cover || '')
          };
        });
        self.setData({
          books: self.data.books.concat(more),
          hasMore: (data.page || 1) < (data.pages || 1),
          loadingMore: false
        });
      }).catch(function () { self.setData({ loadingMore: false }); });
  },
  mapBooks: function (items) {
    return (items || []).map(function (b) {
      return {
        id: b.id, title: b.title, author: b.author,
        priceText: Number(b.price).toFixed(2),
        conditionLabel: CONDITION[b.condition] || b.condition || '二手',
        sellerName: b.seller && b.seller.nickname,
        coverImage: api.img(b.cover_url || b.cover || ''),
        matchText: b.match_percent != null ? ('语义 ' + b.match_percent + '%') : ''
      };
    });
  },
  aiSearch: function (cb) {
    const self = this;
    if (!this.data.keyword) {
      self.setData({ books: [], loading: false });
      if (cb) cb();
      return;
    }
    this.setData({ loading: true, hasMore: false });
    api.ai.search(this.data.keyword).then(function (data) {
      self.setData({ books: self.mapBooks(data.items), loading: false });
      wx.showToast({ title: 'AI 找到 ' + (data.items || []).length + ' 本', icon: 'none' });
      if (cb) cb();
    }).catch(function () {
      self.setData({ loading: false });
      if (cb) cb();
    });
  },
  onKeyword: function (e) { this.setData({ keyword: e.detail.value }); },
  doSearch: function () { this.loadBooks(true); },
  pickCat: function (e) {
    this.setData({ catId: Number(e.currentTarget.dataset.id) });
    this.loadBooks(true);
  },
  pickSort: function (e) {
    this.setData({ sort: e.currentTarget.dataset.sort });
    this.loadBooks(true);
  },
  loadRecommend: function () {
    const self = this;
    if (!api.getToken()) {
      wx.showToast({ title: '登录后可用推荐', icon: 'none' });
      return;
    }
    wx.showLoading({ title: '推荐中' });
    api.books.recommend().then(function (data) {
      wx.hideLoading();
      const items = (data.items || data || []).map(function (b) {
        return {
          id: b.id, title: b.title, author: b.author,
          priceText: Number(b.price).toFixed(2),
          conditionLabel: CONDITION[b.condition] || b.condition || '二手',
          sellerName: b.seller && b.seller.nickname,
          coverImage: api.img(b.cover_url || b.cover || '')
        };
      });
      if (items.length) {
        self.setData({ books: items, hasMore: false });
        wx.showToast({ title: '已为你推荐 ' + items.length + ' 本', icon: 'none' });
      } else {
        wx.showToast({ title: '暂无推荐，先逛逛吧', icon: 'none' });
      }
    }).catch(function () { wx.hideLoading(); });
  },
  goDetail: function (e) {
    wx.navigateTo({ url: '/pages/detail/detail?id=' + e.currentTarget.dataset.id });
  },
  goPublish: function () {
    if (!api.getToken()) {
      wx.showToast({ title: '请先登录', icon: 'none' });
      setTimeout(function () { wx.navigateTo({ url: '/pages/login/login' }); }, 800);
      return;
    }
    wx.navigateTo({ url: '/pages/publish/publish' });
  }
});
