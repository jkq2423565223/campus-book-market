/* 登录 / 注册页逻辑 */

// 已登录则直接进入应用页
if (getToken()) {
  location.href = pageUrl("app.html");
}

function switchTab(tab) {
  document.querySelectorAll(".tab").forEach(function (t) {
    t.classList.toggle("active", t.dataset.tab === tab);
  });
  $("form-login").classList.toggle("hidden", tab !== "login");
  $("form-register").classList.toggle("hidden", tab !== "register");
}

async function doLogin(e) {
  e.preventDefault();
  const id = $("login_id").value.trim();
  const pwd = $("login_pwd").value;
  if (!id || !pwd) { toast("登录失败", "请填写账号和密码", "error"); return false; }
  const r = await api("/login", {
    method: "POST",
    body: JSON.stringify({ identifier: id, password: pwd })
  }, "登录");
  if (r.res && r.res.ok && r.data.code === 0) {
    setAuth(r.data.data.access_token, r.data.data.user);
    setTimeout(function () { location.href = pageUrl("app.html"); }, 600);
  }
  return false;
}

async function doRegister(e) {
  e.preventDefault();
  const body = {
    student_id: $("reg_sid").value.trim(),
    nickname: $("reg_name").value.trim(),
    email: $("reg_email").value.trim(),
    password: $("reg_pwd").value
  };
  if (!body.student_id || !body.nickname || !body.email || !body.password) {
    toast("注册失败", "请完整填写所有信息", "error");
    return false;
  }
  const r = await api("/register", { method: "POST", body: JSON.stringify(body) }, "注册");
  if (r.res && r.res.ok && r.data.code === 0) {
    setAuth(r.data.data.access_token, r.data.data.user);
    setTimeout(function () { location.href = pageUrl("app.html"); }, 600);
  }
  return false;
}
