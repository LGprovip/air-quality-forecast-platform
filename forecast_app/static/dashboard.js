let chartInstance = null;
let selectedStation = "";
let latestForecastsCache = [];
let latestHistoryCache = [];
let autoRefreshEnabled = true;
let pollTimer = null;
let lastChartStation = "";
let lastChartSignature = "";

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function initParticles() {
  const canvas = document.getElementById("particleCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const particles = [];
  const count = 32;

  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  window.addEventListener("resize", resize);
  resize();

  for (let i = 0; i < count; i++) {
    particles.push({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      r: Math.random() * 2 + 0.6,
      vx: (Math.random() - 0.5) * 0.35,
      vy: (Math.random() - 0.5) * 0.35,
      alpha: Math.random() * 0.45 + 0.15,
    });
  }

  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < particles.length; i++) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      if (p.x < 0 || p.x > canvas.width) p.vx *= -1;
      if (p.y < 0 || p.y > canvas.height) p.vy *= -1;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(56, 189, 248, ${p.alpha})`;
      ctx.fill();
    }
    requestAnimationFrame(draw);
  }
  draw();
}

async function getJSON(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} on ${url}`);
  }
  return res.json();
}

function renderChart(records) {
  const ctx = document.getElementById("forecastChart");
  if (!ctx || typeof Chart === "undefined") return;

  const box = ctx.parentElement;
  const chartHeight = box && box.clientHeight > 0 ? box.clientHeight : 360;
  const chartCtx = ctx.getContext("2d");

  const obsGrad = chartCtx.createLinearGradient(0, 0, 0, chartHeight);
  obsGrad.addColorStop(0, "rgba(56, 189, 248, 0.30)");
  obsGrad.addColorStop(1, "rgba(56, 189, 248, 0.0)");

  const predGrad = chartCtx.createLinearGradient(0, 0, 0, chartHeight);
  predGrad.addColorStop(0, "rgba(244, 114, 182, 0.24)");
  predGrad.addColorStop(1, "rgba(244, 114, 182, 0.0)");

  const safeRecords = Array.isArray(records) ? records : [];
  const labels = safeRecords.map((r) => {
    const d = new Date(r.forecast_time);
    const day = d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
    const time = d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    return `${day} ${time}`;
  });
  const obsSeries = safeRecords.map((r) =>
    r.observed_pm25 !== null && r.observed_pm25 !== undefined ? Number(r.observed_pm25) : null
  );
  const predSeries = safeRecords.map((r) =>
    r.predicted_pm25 !== null && r.predicted_pm25 !== undefined ? Number(r.predicted_pm25) : null
  );

  const signature = JSON.stringify({
    st: selectedStation,
    l: labels,
    o: obsSeries,
    p: predSeries,
  });
  const stationChanged = lastChartStation !== selectedStation;
  const dataChanged = lastChartSignature !== signature;
  lastChartStation = selectedStation;
  lastChartSignature = signature;

  if (chartInstance) {
    if (!dataChanged) return;
    chartInstance.data.labels = labels;
    chartInstance.data.datasets[0].data = obsSeries;
    chartInstance.data.datasets[0].backgroundColor = obsGrad;
    chartInstance.data.datasets[1].data = predSeries;
    chartInstance.data.datasets[1].backgroundColor = predGrad;
    chartInstance.update(stationChanged ? "default" : "active");
    return;
  }

  chartInstance = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "PM2.5 quan trắc (µg/m³)",
          data: obsSeries,
          borderColor: "#38bdf8",
          backgroundColor: obsGrad,
          pointBackgroundColor: "#38bdf8",
          pointHoverBackgroundColor: "#ffffff",
          pointHoverBorderColor: "#38bdf8",
          pointRadius: 3,
          pointHoverRadius: 6,
          fill: true,
          borderWidth: 2.5,
          tension: 0.35,
        },
        {
          label: "PM2.5 dự báo (µg/m³)",
          data: predSeries,
          borderColor: "#f472b6",
          backgroundColor: predGrad,
          pointBackgroundColor: "#f472b6",
          pointHoverBackgroundColor: "#ffffff",
          pointHoverBorderColor: "#f472b6",
          pointRadius: 3,
          pointHoverRadius: 6,
          fill: true,
          borderWidth: 2.5,
          borderDash: [6, 4],
          tension: 0.35,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 600,
        easing: "easeOutQuart",
      },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "top",
          align: "end",
          labels: {
            color: "#e2e8f0",
            usePointStyle: true,
            pointStyle: "circle",
            padding: 16,
            font: { size: 12.5, weight: "500" },
          },
        },
        tooltip: {
          backgroundColor: "rgba(15, 23, 42, 0.94)",
          titleColor: "#f8fafc",
          bodyColor: "#cbd5e1",
          borderColor: "rgba(56, 189, 248, 0.35)",
          borderWidth: 1,
          padding: 12,
          cornerRadius: 10,
        },
      },
      scales: {
        x: {
          ticks: {
            color: "#94a3b8",
            autoSkip: true,
            maxTicksLimit: 8,
            maxRotation: 0,
            padding: 6,
          },
          grid: { color: "rgba(148, 163, 184, 0.08)" },
        },
        y: {
          beginAtZero: false,
          grace: "8%",
          ticks: { color: "#94a3b8", padding: 8 },
          grid: { color: "rgba(148, 163, 184, 0.1)" },
        },
      },
    },
  });
}

function renderStationsTable() {
  const tbody = document.getElementById("forecastTable");
  if (!tbody) return;

  if (!latestForecastsCache.length) {
    tbody.innerHTML = `<tr><td colspan="4" class="empty-cell">Đang thu thập dữ liệu realtime từ simulator...</td></tr>`;
    return;
  }

  const query = (document.getElementById("stationSearch")?.value || "").trim().toLowerCase();
  const sortBy = document.getElementById("sortBySelect")?.value || "station-asc";

  const filtered = latestForecastsCache.filter((item) => {
    return !query || String(item.station || "").toLowerCase().includes(query);
  });

  filtered.sort((a, b) => {
    const predA = Number(a.predicted_pm25);
    const predB = Number(b.predicted_pm25);
    const obsA = a.observed_pm25 !== null && a.observed_pm25 !== undefined ? Number(a.observed_pm25) : -Infinity;
    const obsB = b.observed_pm25 !== null && b.observed_pm25 !== undefined ? Number(b.observed_pm25) : -Infinity;

    if (sortBy === "pred-desc") return (Number.isFinite(predB) ? predB : -Infinity) - (Number.isFinite(predA) ? predA : -Infinity);
    if (sortBy === "obs-desc") return (Number.isFinite(obsB) ? obsB : -Infinity) - (Number.isFinite(obsA) ? obsA : -Infinity);
    return String(a.station || "").localeCompare(String(b.station || ""));
  });

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="4" class="empty-cell">Không tìm thấy trạm phù hợp.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((item) => {
      const obsText =
        item.observed_pm25 !== null && item.observed_pm25 !== undefined
          ? Number(item.observed_pm25).toFixed(1)
          : "--";
      const predText =
        item.predicted_pm25 !== null && item.predicted_pm25 !== undefined
          ? Number(item.predicted_pm25).toFixed(1)
          : "--";
      const timeText = item.forecast_time
        ? new Date(item.forecast_time).toLocaleString("vi-VN")
        : "--";
      const isSelected = item.station === selectedStation ? "selected-row" : "";

      return `
        <tr class="${isSelected}" data-station="${item.station}">
          <td><strong>${item.station}</strong></td>
          <td>${obsText}</td>
          <td><strong>${predText}</strong></td>
          <td>${timeText}</td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll("tr[data-station]").forEach((tr) => {
    tr.addEventListener("click", () => {
      const st = tr.dataset.station;
      if (st && st !== selectedStation) {
        selectedStation = st;
        const selectEl = document.getElementById("stationSelect");
        if (selectEl) selectEl.value = st;
        refreshDashboard();
      }
    });
  });
}

function exportHistoryCsv() {
  const rows = latestHistoryCache;
  if (!rows || !rows.length) {
    alert("Chưa có dữ liệu lịch sử trong SQL để xuất CSV.");
    return;
  }
  const headers = [
    "id",
    "station",
    "observation_time",
    "forecast_time",
    "observed_pm25",
    "predicted_pm25",
    "horizon_hours",
    "model_version",
  ];
  const csvLines = [
    headers.join(","),
    ...rows.map((r) =>
      [
        r.id ?? "",
        `"${r.station ?? ""}"`,
        `"${r.observation_time ?? ""}"`,
        `"${r.forecast_time ?? ""}"`,
        r.observed_pm25 ?? "",
        r.predicted_pm25 ?? "",
        r.horizon_hours ?? "",
        `"${r.model_version ?? ""}"`,
      ].join(",")
    ),
  ];

  const blob = new Blob(["\uFEFF" + csvLines.join("\n")], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const stName = selectedStation || "ALL";
  a.href = url;
  a.download = `pm25_forecast_${stName}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

async function refreshDashboard() {
  try {
    const [health, latest, modelInfo] = await Promise.all([
      getJSON("/health"),
      getJSON("/api/v1/forecasts/latest"),
      getJSON("/api/v1/model"),
    ]);

    setText(
      "connStatus",
      health.consumer_connected ? "Đang kết nối" : "Đang kết nối lại"
    );
    setText("sessionId", health.source_session_id || "--");
    setText(
      "seqNum",
      health.last_sequence !== null && health.last_sequence !== undefined
        ? String(health.last_sequence)
        : "--"
    );
    setText(
      "readyStations",
      `${health.buffer_ready_stations ?? 0}/${health.total_stations ?? 12}`
    );
    setText("modelVersion", modelInfo.model_version || "--");

    const forecasts = Array.isArray(latest.forecasts) ? latest.forecasts : [];
    latestForecastsCache = forecasts;

    const warmupBanner = document.getElementById("warmupBanner");
    if (warmupBanner) {
      warmupBanner.hidden = forecasts.length > 0;
    }

    const selectEl = document.getElementById("stationSelect");
    const stations = forecasts.map((f) => f.station).filter(Boolean);
    if (stations.length > 0 && selectEl) {
      if (!selectedStation || !stations.includes(selectedStation)) {
        selectedStation = stations[0];
      }
      selectEl.innerHTML = stations
        .map(
          (st) =>
            `<option value="${st}" ${st === selectedStation ? "selected" : ""}>${st}</option>`
        )
        .join("");
    }

    const active = forecasts.find((f) => f.station === selectedStation) || forecasts[0];
    setText(
      "observedPm25",
      active && active.observed_pm25 !== null && active.observed_pm25 !== undefined
        ? Number(active.observed_pm25).toFixed(1)
        : "--"
    );
    setText(
      "predictedPm25",
      active && active.predicted_pm25 !== null && active.predicted_pm25 !== undefined
        ? Number(active.predicted_pm25).toFixed(1)
        : "--"
    );
    setText(
      "horizonHours",
      active ? active.horizon_hours : modelInfo.horizon_hours || "--"
    );

    const testOverall = modelInfo.metrics?.test_overall;
    if (testOverall) {
      setText("modelMetric", `${testOverall.rmse} / ${testOverall.mae}`);
      setText("modelR2", `R²: ${testOverall.r2}`);
    }

    renderStationsTable();

    const historyRes = await getJSON(
      `/api/v1/history/forecasts?station=${encodeURIComponent(selectedStation || "ALL")}&limit=30`
    );
    latestHistoryCache = Array.isArray(historyRes.records) ? historyRes.records : [];
    renderChart(latestHistoryCache);
  } catch (err) {
    console.error(err);
  }
}

function resetAutoRefreshTimer() {
  if (pollTimer) clearInterval(pollTimer);
  if (autoRefreshEnabled) {
    pollTimer = setInterval(refreshDashboard, 5000);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initParticles();

  document.getElementById("stationSelect")?.addEventListener("change", (e) => {
    selectedStation = e.target.value;
    refreshDashboard();
  });

  document.getElementById("stationSearch")?.addEventListener("input", renderStationsTable);
  document.getElementById("sortBySelect")?.addEventListener("change", renderStationsTable);
  document.getElementById("exportCsvBtn")?.addEventListener("click", exportHistoryCsv);

  const autoBtn = document.getElementById("autoRefreshBtn");
  autoBtn?.addEventListener("click", () => {
    autoRefreshEnabled = !autoRefreshEnabled;
    autoBtn.classList.toggle("active", autoRefreshEnabled);
    autoBtn.textContent = autoRefreshEnabled ? "Auto: 5s (Bật)" : "Auto: Tắt";
    resetAutoRefreshTimer();
  });

  document.getElementById("refreshBtn")?.addEventListener("click", refreshDashboard);
  document.getElementById("logoutBtn")?.addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  refreshDashboard();
  resetAutoRefreshTimer();
});