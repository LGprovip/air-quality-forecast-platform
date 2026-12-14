let chartInstance = null;
let selectedStation = "";

async function getJSON(url) {
  const res = await fetch(url);
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  return res.json();
}

function renderChart(records) {
  const ctx = document.getElementById("forecastChart");
  if (!ctx || typeof Chart === "undefined") return;

  const labels = records.map((r) =>
    new Date(r.forecast_time).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })
  );
  const obsSeries = records.map((r) => r.observed_pm25);
  const predSeries = records.map((r) => r.predicted_pm25);

  if (chartInstance) {
    chartInstance.data.labels = labels;
    chartInstance.data.datasets[0].data = obsSeries;
    chartInstance.data.datasets[1].data = predSeries;
    chartInstance.update();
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
          borderWidth: 2,
          tension: 0.25,
        },
        {
          label: "PM2.5 dự báo (µg/m³)",
          data: predSeries,
          borderWidth: 2,
          borderDash: [6, 4],
          tension: 0.25,
        },
      ],
    },
    options: {
      responsive: true,
      animation: false,
    },
  });
}

async function refreshDashboard() {
  try {
    const [health, latest, modelInfo] = await Promise.all([
      getJSON("/health"),
      getJSON("/api/v1/forecasts/latest"),
      getJSON("/api/v1/model"),
    ]);

    document.getElementById("connStatus").textContent = health.consumer_connected
      ? "Đang kết nối"
      : "Đang kết nối lại";
    document.getElementById("sessionId").textContent = health.source_session_id || "--";
    document.getElementById("seqNum").textContent =
      health.last_sequence !== null && health.last_sequence !== undefined
        ? health.last_sequence
        : "--";
    document.getElementById("readyStations").textContent =
      `${health.buffer_ready_stations ?? 0}/${health.total_stations ?? 12}`;
    document.getElementById("modelVersion").textContent = modelInfo.model_version || "--";

    const warmupBanner = document.getElementById("warmupBanner");
    const forecasts = latest.forecasts || [];
    warmupBanner.hidden = forecasts.length > 0;

    const selectEl = document.getElementById("stationSelect");
    const stations = forecasts.map((f) => f.station);
    if (stations.length > 0) {
      if (!selectedStation || !stations.includes(selectedStation)) {
        selectedStation = stations[0];
      }
      selectEl.innerHTML = stations
        .map((st) => `<option value="${st}" ${st === selectedStation ? "selected" : ""}>${st}</option>`)
        .join("");
    }

    const active = forecasts.find((f) => f.station === selectedStation) || forecasts[0];
    document.getElementById("observedPm25").textContent =
      active && active.observed_pm25 !== null && active.observed_pm25 !== undefined
        ? Number(active.observed_pm25).toFixed(1)
        : "--";
    document.getElementById("predictedPm25").textContent =
      active ? Number(active.predicted_pm25).toFixed(1) : "--";
    document.getElementById("horizonHours").textContent =
      active ? active.horizon_hours : modelInfo.horizon_hours || "--";

    const testOverall = modelInfo.metrics?.test_overall;
    if (testOverall) {
      document.getElementById("modelMetric").textContent =
        `${testOverall.rmse} / ${testOverall.mae}`;
      document.getElementById("modelR2").textContent = `R²: ${testOverall.r2}`;
    }

    const tbody = document.getElementById("forecastTable");
    if (forecasts.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4">Đang thu thập dữ liệu realtime từ simulator...</td></tr>`;
    } else {
      tbody.innerHTML = forecasts
        .map(
          (item) => `
          <tr>
            <td>${item.station}</td>
            <td>${item.observed_pm25 !== null && item.observed_pm25 !== undefined ? Number(item.observed_pm25).toFixed(1) : "--"}</td>
            <td>${Number(item.predicted_pm25).toFixed(1)}</td>
            <td>${new Date(item.forecast_time).toLocaleString("vi-VN")}</td>
          </tr>
        `
        )
        .join("");
    }

    const historyRes = await getJSON(
      `/api/v1/history/forecasts?station=${encodeURIComponent(selectedStation || "ALL")}&limit=30`
    );
    renderChart(historyRes.records || []);
  } catch (err) {
    console.error(err);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("stationSelect").addEventListener("change", (e) => {
    selectedStation = e.target.value;
    refreshDashboard();
  });
  document.getElementById("refreshBtn").addEventListener("click", refreshDashboard);
  document.getElementById("logoutBtn").addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  refreshDashboard();
  setInterval(refreshDashboard, 5000);
});