const api = require('../../utils/api.js');

const CONDITIONS = ['全新', '几乎全新', '轻度使用', '明显使用痕迹', '破损或缺页'];

Page({
  data: {
    form: { title: '', author: '', price: '', description: '' },
    conditions: CONDITIONS, condIndex: 1,
    categories: [], catNames: [], catIndex: 0, busy: false,
    aiBusy: false, aiResult: null, aiCatId: null, aiPrice: null
  },
  aiSuggest: function () {
    const self = this;
    const f = this.data.form;
    if (!f.title) { wx.showToast({ title: '先填书名，AI 才能分析', icon: 'none' }); return; }
    const payload = {
      title: f.title, author: f.author, description: f.description,
      condition: CONDITIONS[this.data.condIndex]
    };
    this.setData({ aiBusy: true, aiResult: null });
    Promise.all([api.ai.classify(payload), api.ai.price(payload)]).then(function (r) {
      const c = r[0], p = r[1];
      const cand = (c.candidates || []).map(function (x) {
        return x.category_name + ' ' + Math.round(x.confidence * 100) + '%';
      }).join(' · ');
      self.setData({
        aiBusy: false, aiCatId: c.category_id, aiPrice: p.suggested,
        aiResult: {
          cat: c.category_name,
          low: p.low, high: p.high, suggested: p.suggested,
          hint: '分类依据：' + cand + ' · 样本 ' + p.sample_count + ' 本'
        }
      });
    }).catch(function () {
      self.setData({ aiBusy: false });
      wx.showToast({ title: 'AI 分析失败，请重试', icon: 'none' });
    });
  },
  applyCat: function () {
    if (!this.data.aiCatId) return;
    const self = this;
    const at = this.data.categories.findIndex(function (c) { return c.id === self.data.aiCatId; });
    this.setData({ catIndex: at >= 0 ? at : 0 });
    wx.showToast({ title: '已采用 AI 分类', icon: 'none' });
  },
  applyPrice: function () {
    if (this.data.aiPrice == null) return;
    const form = Object.assign({}, this.data.form, { price: String(this.data.aiPrice) });
    this.setData({ form: form });
    wx.showToast({ title: '已采用 AI 建议价', icon: 'none' });
  },
  onLoad: function () {
    const self = this;
    api.books.categories().then(function (d) {
      const cats = d.items || d || [];
      self.setData({
        categories: cats,
        catNames: cats.map(function (c) { return c.name; })
      });
    }).catch(function () {});
  },
  onInput: function (e) {
    const k = e.currentTarget.dataset.k;
    const form = Object.assign({}, this.data.form);
    form[k] = e.detail.value;
    this.setData({ form: form });
  },
  onCondition: function (e) { this.setData({ condIndex: Number(e.detail.value) }); },
  onCategory: function (e) { this.setData({ catIndex: Number(e.detail.value) }); },
  doPublish: function () {
    const self = this;
    const f = this.data.form;
    if (!f.title || !f.price) { wx.showToast({ title: '书名和价格必填', icon: 'none' }); return; }
    const cat = this.data.categories[this.data.catIndex];
    const payload = {
      title: f.title,
      author: f.author,
      price: Number(f.price),
      condition: CONDITIONS[this.data.condIndex],
      category_id: cat ? cat.id : undefined,
      description: f.description
    };
    this.setData({ busy: true });
    api.books.create(payload).then(function () {
      self.setData({ busy: false });
      wx.showToast({ title: '发布成功', icon: 'success' });
      setTimeout(function () { wx.switchTab({ url: '/pages/books/books' }); }, 800);
    }).catch(function () { self.setData({ busy: false }); });
  }
});
