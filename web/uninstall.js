const $ = (id) => document.getElementById(id);
const state = { apps: [], selected: new Set(), batchId: null, timer: null, hideSystem: true };

const fmtBytes = (b) => {
  if (!b) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, v = Number(b);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i >= 3 ? 2 : 0)} ${u[i]}`;
};

const initialOf = (name) => {
  const m = (name || "?").match(/[\u4e00-\u9fa5A-Za-z0-9]/);
  return (m ? m[0] : "?").toUpperCase();
};

const iconHtml = (a) => a.icon
  ? `<img class="app-icon" src="${a.icon}" alt="" data-name="${encodeURIComponent(a.name)}">`
  : `<span class="app-icon letter">${initialOf(a.name)}</span>`;

function bindIconFallback(root) {
  root.querySelectorAll("img.app-icon").forEach((img) => {
    img.addEventListener("error", () => {
      const chip = document.createElement("span");
      chip.className = "app-icon letter";
      chip.textContent = initialOf(decodeURIComponent(img.dataset.name || ""));
      img.replaceWith(chip);
    }, { once: true });
  });
}

function render() {
  const q = $("q").value.trim().toLowerCase();
  const matched = state.apps.filter((a) =>
    !q || a.name.toLowerCase().includes(q) || (a.publisher || "").toLowerCase().includes(q));
  const list = matched.filter((a) => !(state.hideSystem && a.system));
  const hiddenSys = matched.length - list.length;

  const rows = $("rows");
  if (!list.length) {
    rows.innerHTML = `<tr><td colspan="6" class="empty">没有匹配的应用</td></tr>`;
  } else {
    rows.innerHTML = list.map((a) => `
      <tr data-id="${encodeURIComponent(a.id)}">
        <td><input type="checkbox" class="pick" ${state.selected.has(a.id) ? "checked" : ""}></td>
        <td class="name">
          <div class="app-cell">
            ${iconHtml(a)}
            <div class="app-text">
              <b title="${a.name}">${a.system ? `<span class="sys-badge">${a.system}</span>` : ""}${a.name}</b>
              <span>${a.publisher || "未知发行商"}</span>
            </div>
          </div>
        </td>
        <td class="num">${a.version || "—"}</td>
        <td class="num">${a.size ? fmtBytes(a.size) : "—"}</td>
        <td class="num" data-residue="1">未检测</td>
        <td><button class="btn sm ghost scan">预览残留</button></td>
      </tr>`).join("");
    bindIconFallback(rows);
  }

  const total = list.reduce((s, a) => s + (a.size || 0), 0);
  $("sum").textContent = `显示 ${list.length} 个应用 · 体积 ${fmtBytes(total)}` +
    (hiddenSys > 0 ? ` · 已隐藏 ${hiddenSys} 个系统组件` : "");
  updateCount();
}

function updateCount() {
  const n = state.selected.size;
  $("cnt").textContent = n;
  $("run").disabled = n === 0;
  const visible = [...document.querySelectorAll(".pick")];
  $("headBox").checked = visible.length > 0 && visible.every((c) => c.checked);
}

async function load() {
  try {
    const r = await fetch("/api/apps").then((x) => x.json());
    state.apps = r.apps || [];
    render();
  } catch (e) {
    $("rows").innerHTML = `<tr><td colspan="6" class="empty">读取失败：${e.message}</td></tr>`;
  }
}

async function scanOne(id) {
  const res = await fetch("/api/scan", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id }),
  }).then((r) => r.json());
  return res;
}

document.addEventListener("click", async (e) => {
  const btn = e.target.closest(".scan");
  if (btn) {
    const tr = btn.closest("tr");
    const id = decodeURIComponent(tr.dataset.id);
    btn.textContent = "检测中…"; btn.disabled = true;
    try {
      const r = await scanOne(id);
      const cell = tr.querySelector("[data-residue]");
      const n = r.residue ? (r.residue.dirs.length + r.residue.shortcuts.length) : 0;
      cell.textContent = n ? `${n} 处 · ${fmtBytes(r.residue.totalSize)}` : "无残留";
      cell.style.color = n ? "#ffb547" : "#8593a6";
      showPreview(r);
    } catch (err) {
      btn.textContent = "预览残留"; btn.disabled = false;
    }
    return;
  }
});

document.addEventListener("change", (e) => {
  if (e.target.classList.contains("pick")) {
    const id = decodeURIComponent(e.target.closest("tr").dataset.id);
    if (e.target.checked) state.selected.add(id); else state.selected.delete(id);
    updateCount();
  }
});

$("q").addEventListener("input", render);

$("hideSys").addEventListener("change", (e) => {
  state.hideSystem = e.target.checked;
  render();
});

$("headBox").addEventListener("change", (e) => {
  document.querySelectorAll(".pick").forEach((c) => {
    c.checked = e.target.checked;
    const id = decodeURIComponent(c.closest("tr").dataset.id);
    if (e.target.checked) state.selected.add(id); else state.selected.delete(id);
  });
  updateCount();
});

$("selectAll").addEventListener("click", () => {
  state.apps.forEach((a) => state.selected.add(a.id));
  document.querySelectorAll(".pick").forEach((c) => (c.checked = true));
  updateCount();
});

$("clear").addEventListener("click", () => {
  state.selected.clear();
  document.querySelectorAll(".pick").forEach((c) => (c.checked = false));
  updateCount();
});

/* ---------- 弹窗 ---------- */
function showPreview(r) {
  const app = r.app, res = r.residue;
  $("mTitle").textContent = `残留预览 · ${app.name}`;
  $("mSub").textContent = `安装目录与用户数据合计约 ${fmtBytes(res.totalSize)}，仅预览，不会删除任何内容。`;
  document.querySelector("#mask .notice").innerHTML =
    "以上为卸载完成后会被清理的内容。现在只是预览，不会改动任何文件。";
  const items = [
    ...res.dirs.map((d) => `<div class="m-item"><div class="m-top"><span>${d.label}</span><span class="m-tag">${d.files} 个文件 · ${fmtBytes(d.size)}</span></div><div class="m-path">${d.path}</div></div>`),
    ...res.shortcuts.map((s) => `<div class="m-item"><div class="m-top"><span>快捷方式</span><span class="m-tag">文件</span></div><div class="m-path">${s.path}</div></div>`),
    ...res.registry.map((g) => `<div class="m-item reg"><div class="m-top"><span>${g.label}</span><span class="m-tag">注册表</span></div><div class="m-path">${g.path}</div></div>`),
  ];
  $("mList").innerHTML = items.length ? items.join("") : `<div class="empty">没有发现残留</div>`;
  $("mOk").style.display = "none";
  $("mCancel").textContent = "关闭";
  $("mask").classList.add("show");
}

function closeModal() {
  $("mask").classList.remove("show");
  $("mOk").style.display = "";
  $("mCancel").textContent = "取消";
}

$("mCancel").addEventListener("click", closeModal);
$("mask").addEventListener("click", (e) => { if (e.target === $("mask")) closeModal(); });

/* ---------- 执行 ---------- */
$("run").addEventListener("click", async () => {
  const ids = [...state.selected];
  if (!ids.length) return;
  const names = state.apps.filter((a) => state.selected.has(a.id));

  $("mTitle").textContent = `确认连续卸载 ${ids.length} 个应用`;
  $("mSub").textContent = "将按下列顺序逐个静默卸载，每个卸载完成后立刻清理它的残留。";
  const sysCount = names.filter((a) => a.system).length;
  const notice = document.querySelector("#mask .notice");
  notice.innerHTML = sysCount
    ? `<b>注意：所选应用中有 ${sysCount} 个是系统组件（运行库 / 驱动 / 更新）</b>，卸载后可能导致其他软件无法启动，强烈建议保留。`
    : "卸载不可撤销。将在卸载程序结束后删除下列目录与快捷方式，并移除卸载注册表项（注册表会先导出备份到 backups/）。";
  $("mList").innerHTML = names.map((a, i) => `
    <div class="m-item"><div class="m-top"><span>${i + 1}. ${a.name}</span><span class="m-tag">${a.size ? fmtBytes(a.size) : "未知体积"}</span></div>
    <div class="m-path">${a.publisher || ""} ${a.version ? "· v" + a.version : ""}</div></div>`).join("");
  $("mask").classList.add("show");
  $("mOk").style.display = "";
  $("mCancel").textContent = "取消";
});

$("mOk").addEventListener("click", async () => {
  const ids = [...state.selected];
  const clean = $("clean").checked;
  closeModal();
  const r = await fetch("/api/uninstall", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids, clean }),
  }).then((x) => x.json());
  if (!r.batchId) return;
  state.batchId = r.batchId;
  $("batchWrap").style.display = "";
  $("batch").innerHTML = "";
  $("log").textContent = "已排队，开始执行…";
  state.selected.clear();
  updateCount();
  pollBatch();
  state.timer = setInterval(pollBatch, 1500);
});

async function pollBatch() {
  if (!state.batchId) return;
  try {
    const r = await fetch(`/api/batch/${state.batchId}`).then((x) => x.json());
    const b = r.batch;
    if (!b) return;
    $("batchState").textContent = b.status === "done" ? "已完成" : `执行中 ${b.items.length}/${b.total}`;
    $("batch").innerHTML = b.items.map((it) => `
      <div class="b-item ${it.status}">
        <i class="st"></i>
        <span class="b-name">${it.name}</span>
        <span class="b-state">${it.status === "done" ? `已卸载 · 释放 ${fmtBytes(it.freed)}` : "处理中"}</span>
      </div>`).join("");

    const last = b.items[b.items.length - 1];
    if (last) $("log").textContent = last.steps.join("\n");
    $("log").scrollTop = $("log").scrollHeight;

    if (b.status === "done") {
      clearInterval(state.timer);
      $("log").textContent += "\n\n全部完成，可回到「存储概览」查看空间变化。";
      load();
    }
  } catch (e) { /* 忽略瞬时错误 */ }
}

load();
