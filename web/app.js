const HISTORY = 90;          // 90 点 × 2s ≈ 3 分钟
const readHist = [];
const writeHist = [];
let lastData = null;

const $ = (id) => document.getElementById(id);

const fmtBytes = (b, digits = 1) => {
  if (b === null || b === undefined || isNaN(b)) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, v = Number(b);
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i >= 3 ? digits : 0)} ${units[i]}`;
};

const speedParts = (bps) => {
  if (!isFinite(bps)) return ["—", "MB/s"];
  const mb = bps / 1048576;
  if (mb >= 1024) return [(mb / 1024).toFixed(2), "GB/s"];
  return [mb.toFixed(1), "MB/s"];
};

const fmtUptime = (s) => {
  if (!s) return "—";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d} 天 ${h} 小时`;
  if (h > 0) return `${h} 小时 ${m} 分`;
  return `${m} 分`;
};

const sevOf = (pct) => (pct >= 92 ? "danger" : pct >= 80 ? "warn" : "");

function ring(pct, color) {
  const r = 36, c = 2 * Math.PI * r;
  const off = c * (1 - Math.min(pct, 100) / 100);
  return `<svg width="84" height="84" viewBox="0 0 84 84">
    <circle class="bg" cx="42" cy="42" r="${r}" fill="none" stroke-width="8"/>
    <circle class="fg" cx="42" cy="42" r="${r}" fill="none" stroke-width="8"
      stroke="${color}" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/>
  </svg>`;
}

function renderVolumes(vols) {
  const host = $("volumes");
  let totalAll = 0, freeAll = 0;
  vols.forEach((v) => { totalAll += v.total; freeAll += v.free; });

  host.innerHTML = vols.map((v) => {
    const pct = v.total ? (1 - v.free / v.total) * 100 : 0;
    const sev = sevOf(pct);
    const color = sev === "danger" ? "#ff5468" : sev === "warn" ? "#ffb547" : "#3ee0c0";
    return `<div class="vol">
      <div class="ring">${ring(pct, color)}<div class="ring-label"><b>${pct.toFixed(1)}%</b><span>已用</span></div></div>
      <div class="vol-info">
        <div class="vol-name">${v.letter} <span class="badge">${v.label || v.fs || ""}</span></div>
        <div class="vol-line">可用 ${fmtBytes(v.free)} / 共 ${fmtBytes(v.total)}</div>
        <div class="vol-free" style="color:${sev === "danger" ? "#ff5468" : sev === "warn" ? "#ffb547" : "#8593a6"}">
          剩余空间 <b>${fmtBytes(v.free)}</b>
        </div>
        <div class="meter"><div class="meter-fill ${sev}" style="width:${pct.toFixed(1)}%"></div></div>
      </div>
    </div>`;
  }).join("");

  $("volTotal").textContent = `合计 ${fmtBytes(totalAll)} · 可用 ${fmtBytes(freeAll)}`;

  const allPct = totalAll ? (1 - freeAll / totalAll) * 100 : 0;
  $("vsText").textContent = `共 ${fmtBytes(totalAll, 0)} · 已用 ${allPct.toFixed(1)}% · 剩余 ${fmtBytes(freeAll)}`;
  const vsBar = $("vsBar");
  vsBar.style.width = `${allPct.toFixed(1)}%`;
  vsBar.className = "meter-fill " + sevOf(allPct);
}

function renderDisk(d) {
  if (!d) return;
  $("diskModel").textContent = d.model || "未知磁盘";
  $("diskType").textContent = d.mediaType || "—";
  $("diskBus").textContent = d.busType || "—";
  $("diskSize").textContent = fmtBytes(d.size, 0);
  $("diskHours").textContent = d.powerOnHours ? `${Number(d.powerOnHours).toLocaleString()} 小时` : "—";

  const healthy = /healthy|ok/i.test(d.health || "");
  const pill = $("diskHealth");
  pill.textContent = healthy ? "健康" : (d.health || "未知");
  pill.classList.toggle("bad", !healthy);

  const temp = d.temperature;
  const hasTemp = temp !== null && temp !== undefined && !isNaN(temp);
  $("diskTemp").textContent = hasTemp ? Math.round(temp) : "—";

  const arc = $("tempArc");
  const pct = hasTemp ? Math.min(Math.max((temp - 20) / 60, 0), 1) : 0;
  arc.style.strokeDashoffset = (214 * (1 - pct)).toFixed(1);
  arc.style.stroke = !hasTemp ? "#3a4655" : temp >= 75 ? "#ff5468" : temp >= 60 ? "#ffb547" : "#3ee0c0";
  arc.style.transition = "stroke-dashoffset .8s ease, stroke .3s ease";

  const wear = d.wear;
  const hasWear = wear !== null && wear !== undefined && !isNaN(wear);
  $("wearVal").textContent = hasWear ? `${wear}%` : "—";
  const wearBar = $("wearBar");
  wearBar.style.width = hasWear ? `${Math.min(wear, 100)}%` : "0%";
  wearBar.className = "meter-fill " + (!hasWear ? "" : wear >= 80 ? "danger" : wear >= 50 ? "warn" : "");
  $("wearNote").textContent = !hasWear ? "该磁盘未提供磨损数据"
    : wear >= 80 ? "剩余寿命偏低，建议尽快备份并更换"
    : wear < 10 ? "几乎全新，寿命充足"
    : "状态正常";
}

function renderKPIs(d) {
  const cpu = d.cpuLoad ?? 0;
  $("cpuLoad").textContent = Math.round(cpu);
  $("cpuCores").textContent = `${d.cpuCores || "—"} 核`;
  $("cpuName").textContent = (d.cpuName || "").replace(/\(R\)|\(TM\)|CPU|@.*$/g, "").trim();
  const cpuBar = $("cpuBar");
  cpuBar.style.width = `${Math.min(cpu, 100)}%`;
  cpuBar.className = "meter-fill " + (cpu >= 85 ? "danger" : cpu >= 65 ? "warn" : "");

  const usedPct = d.memTotal ? ((d.memTotal - d.memFree) / d.memTotal) * 100 : 0;
  $("memUsed").textContent = ((d.memTotal - d.memFree) / 1073741824).toFixed(1);
  $("memPct").textContent = `${usedPct.toFixed(0)}%`;
  $("memFoot").textContent = `可用 ${fmtBytes(d.memFree)} / 共 ${fmtBytes(d.memTotal, 0)}`;
  const memBar = $("memBar");
  memBar.style.width = `${Math.min(usedPct, 100)}%`;
  memBar.className = "meter-fill " + (usedPct >= 90 ? "danger" : usedPct >= 75 ? "warn" : "");

  const [rv, ru] = speedParts(d.readBps || 0);
  const [wv, wu] = speedParts(d.writeBps || 0);
  $("readSpeed").textContent = rv; $("readUnit").textContent = ru;
  $("writeSpeed").textContent = wv; $("writeUnit").textContent = wu;

  const rPeak = Math.max(...readHist, 1);
  const wPeak = Math.max(...writeHist, 1);
  $("readPeak").textContent = fmtBytes(rPeak) + "/s";
  $("writePeak").textContent = fmtBytes(wPeak) + "/s";
  $("readBar").style.width = `${Math.min((d.readBps / rPeak) * 100, 100)}%`;
  $("writeBar").style.width = `${Math.min((d.writeBps / wPeak) * 100, 100)}%`;

  $("host").textContent = d.host || "—";
  $("os").textContent = (d.os || "").replace("Microsoft ", "");
  $("uptime").textContent = fmtUptime(d.uptime);
}

function renderProcs(procs) {
  if (!procs || !procs.length) return;
  const max = Math.max(...procs.map((p) => p.mem), 1);
  $("procs").innerHTML = procs.map((p) => `
    <div class="proc">
      <div class="proc-top"><span>${p.name}.exe</span><b>${fmtBytes(p.mem)}</b></div>
      <div class="meter"><div class="meter-fill cyan" style="width:${((p.mem / max) * 100).toFixed(1)}%"></div></div>
    </div>`).join("");
}

function renderAlerts(d) {
  const list = [];
  (d.volumes || []).forEach((v) => {
    const pct = v.total ? (1 - v.free / v.total) * 100 : 0;
    if (pct >= 95) list.push(["danger", `<b>${v.letter}</b> 空间严重不足：仅剩 <b>${fmtBytes(v.free)}</b>（已用 ${pct.toFixed(1)}%），建议立即清理。`]);
    else if (pct >= 85) list.push(["warn", `<b>${v.letter}</b> 空间偏紧：剩余 <b>${fmtBytes(v.free)}</b>（已用 ${pct.toFixed(1)}%）。`]);
  });
  if (d.disk && d.disk.temperature) {
    if (d.disk.temperature >= 75) list.push(["danger", `SSD 温度 <b>${d.disk.temperature}°C</b> 偏高，注意散热。`]);
    else if (d.disk.temperature >= 60) list.push(["warn", `SSD 温度 <b>${d.disk.temperature}°C</b>，略高但仍在安全范围。`]);
  }
  const memPct = d.memTotal ? ((d.memTotal - d.memFree) / d.memTotal) * 100 : 0;
  if (memPct >= 90) list.push(["warn", `内存可用仅 <b>${fmtBytes(d.memFree)}</b>（占用 ${memPct.toFixed(0)}%），可考虑关闭闲置程序。`]);

  $("alerts").innerHTML = list.map(([sev, html]) => `<div class="alert ${sev}">${html}</div>`).join("");
}

/* ---------- chart ---------- */
const canvas = $("chart");
const ctx = canvas.getContext("2d");

function drawChart() {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = 220;
  if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
    canvas.width = w * dpr; canvas.height = h * dpr;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const padL = 8, padR = 68, padT = 14, padB = 22;
  const cw = w - padL - padR, ch = h - padT - padB;
  const peak = Math.max(...readHist, ...writeHist, 1048576);

  // 网格
  ctx.strokeStyle = "rgba(255,255,255,0.055)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = padT + (ch / 4) * i;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + cw, y); ctx.stroke();
  }
  // Y 轴刻度（右侧留白区）
  ctx.fillStyle = "#5b6b7d"; ctx.font = "10px system-ui"; ctx.textAlign = "left";
  for (let i = 0; i <= 4; i++) {
    const val = peak * (1 - i / 4);
    ctx.fillText(fmtBytes(val) + "/s", padL + cw + 9, padT + (ch / 4) * i + 3);
  }

  const line = (arr, stroke, fill) => {
    if (arr.length < 2) return;
    const stepX = cw / (HISTORY - 1);
    const offset = HISTORY - arr.length;          // 最新点贴右边缘，数据从左侧生长
    const pts = arr.map((v, i) => [padL + (offset + i) * stepX, padT + ch - Math.min(v / peak, 1) * ch]);
    const grad = ctx.createLinearGradient(0, padT, 0, padT + ch);
    grad.addColorStop(0, fill); grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.beginPath();
    ctx.moveTo(pts[0][0], padT + ch);
    pts.forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.lineTo(pts[pts.length - 1][0], padT + ch);
    ctx.closePath();
    ctx.fillStyle = grad; ctx.fill();

    ctx.beginPath();
    pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.strokeStyle = stroke; ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.stroke();

    const [lx, ly] = pts[pts.length - 1];
    ctx.beginPath(); ctx.arc(lx, ly, 3, 0, Math.PI * 2);
    ctx.fillStyle = stroke; ctx.fill();
  };

  line(readHist, "#4cc9f0", "rgba(76,201,240,0.22)");
  line(writeHist, "#ffb547", "rgba(255,181,71,0.20)");
}

/* ---------- loop ---------- */
async function tick() {
  try {
    const res = await fetch("/api/snapshot", { cache: "no-store" });
    const payload = await res.json();
    const err = $("footErr");

    if (!payload.data) {
      $("liveText").textContent = "等待数据";
      err.textContent = payload.error ? `采集失败：${payload.error}` : "";
      return;
    }
    const d = payload.data;
    if (lastData && lastData.ts === d.ts) {
      $("liveText").textContent = "实时";
    }
    lastData = d;

    readHist.push(d.readBps || 0);
    writeHist.push(d.writeBps || 0);
    while (readHist.length > HISTORY) readHist.shift();
    while (writeHist.length > HISTORY) writeHist.shift();

    renderKPIs(d);
    renderVolumes(d.volumes || []);
    renderDisk(d.disk);
    renderProcs(d.procs);
    renderAlerts(d);
    drawChart();

    $("stamp").textContent = new Date(d.ts).toLocaleTimeString("zh-CN", { hour12: false });
    err.textContent = payload.error ? `上次采集异常：${payload.error}` : "";
  } catch (e) {
    $("liveText").textContent = "连接中断";
  }
}

window.addEventListener("resize", drawChart);
tick();
setInterval(tick, 2000);
