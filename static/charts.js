const activity = document.querySelector("[data-activity]");
const plot = document.getElementById("activity-chart");
const statusChart = document.getElementById("status-chart");
if (typeof Chart !== "undefined") {
  Chart.defaults.font.family = '"DM Sans", sans-serif';
  Chart.defaults.color = "#536776";
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (activity && plot) {
    const data = JSON.parse(activity.dataset.activity);
    const set = (label, values, color) => ({
      label,
      data: values,
      backgroundColor: color,
      borderRadius: 4,
      maxBarThickness: 26,
    });
    const selections = {
      revenue: [set("Billed", data.billed, "#13775c"), set("Collected", data.collected, "#5989ad")],
      energy: [set("Energy (kWh)", data.energy, "#13775c")],
      sessions: [set("Sessions", data.sessions, "#5989ad")],
    };
    const chart = new Chart(plot, {
      type: "bar",
      data: { labels: data.labels, datasets: selections.revenue },
      options: {
        maintainAspectRatio: false,
        animation: reducedMotion ? false : { duration: 250 },
        interaction: { intersect: false, mode: "index" },
        plugins: { legend: { labels: { usePointStyle: true, boxWidth: 7 } } },
        scales: {
          x: { grid: { display: false } },
          y: { beginAtZero: true, grid: { color: "#e7eeed" } },
        },
      },
    });
    document.getElementById("activity-metric").addEventListener("change", event => {
      chart.data.datasets = selections[event.target.value];
      chart.update();
    });
  }
  if (statusChart) {
    const values = JSON.parse(statusChart.closest("[data-statuses]").dataset.statuses);
    new Chart(statusChart, {
      type: "doughnut",
      data: {
        labels: ["Available", "Occupied", "Maintenance", "Offline"],
        datasets: [{
          data: values,
          backgroundColor: ["#158263", "#4381ad", "#cf8d35", "#72848c"],
          borderWidth: 2,
          hoverOffset: 4,
        }],
      },
      options: {
        maintainAspectRatio: false,
        cutout: "69%",
        animation: reducedMotion ? false : { duration: 250 },
        plugins: { legend: { display: false } },
      },
    });
  }
}
