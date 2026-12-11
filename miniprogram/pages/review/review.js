const api = require('../../utils/api.js');

const TAGS = ['书况相符', '交易爽快', '沟通及时', '按时面交', '包装仔细', '有待改进'];

Page({
  data: {
    oid: null, uid: null, title: '收到的评价',
    stars: [1, 2, 3, 4, 5], rating: 5, tags: TAGS, selTag: '', content: '',
    items: [], loading: false, busy: false
  },
  onLoad: function (opt) {
    if (opt.oid) this.setData({ oid: Number(opt.oid) });
    if (opt.uid) {
      this.setData({
        uid: Number(opt.uid),
        title: (opt.name ? decodeURIComponent(opt.name) : '对方') + '的评价'
      });
    }
    this.load();
  },
  load: function () {
    const self = this;
    if (!this.data.oid) {
      if (!this.data.uid) return;
      this.setData({ loading: true });
      api.review.user(this.data.uid).then(function (d) {
        self.setData({ items: self.mapItems(d.items || []), loading: false });
      }).catch(function () { self.setData({ loading: false }); });
      return;
    }
    this.setData({ loading: true });
    api.review.status(this.data.oid).then(function (d) {
      const items = (d.items || []).slice();
      if (d.my_review) items.unshift(d.my_review);
      const uid = self.data.uid || d.target_id;
      if (uid) {
        self.setData({ uid: uid, title: '这笔交易的评价' });
        api.review.user(uid).then(function (u) {
          self.setData({ items: self.mapItems(u.items || []) });
        }).catch(function () {});
      }
      self.setData({ items: self.mapItems(items), loading: false });
    }).catch(function () { self.setData({ loading: false }); });
  },
  mapItems: function (rows) {
    return rows.map(function (r) {
      return {
        id: r.id,
        reviewer: (r.rater && r.rater.nickname) || (r.rater_role === 'buyer' ? '买家' : '卖家'),
        starText: '★★★★★'.slice(0, r.rating) + '☆☆☆☆☆'.slice(0, 5 - r.rating),
        tag: r.tag || '',
        content: r.content || '',
        timeText: (r.created_at || '').replace('T', ' ').slice(0, 16)
      };
    });
  },
  tapStar: function (e) { this.setData({ rating: Number(e.currentTarget.dataset.n) }); },
  tapTag: function (e) {
    const t = e.currentTarget.dataset.tag;
    this.setData({ selTag: this.data.selTag === t ? '' : t });
  },
  onContent: function (e) { this.setData({ content: e.detail.value }); },
  doSubmit: function () {
    const self = this;
    if (!this.data.oid) return;
    this.setData({ busy: true });
    api.review.submit(this.data.oid, {
      rating: this.data.rating,
      tag: this.data.selTag,
      content: this.data.content
    }).then(function () {
      self.setData({ busy: false });
      wx.showToast({ title: '评价成功', icon: 'success' });
      setTimeout(function () { wx.navigateBack(); }, 800);
    }).catch(function () { self.setData({ busy: false }); });
  }
});
