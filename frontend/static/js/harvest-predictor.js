/**
 * Hasat Tarihi Tahmini - Frontend
 */

function authHeaders(extra) {
  const headers = Object.assign({ "Content-Type": "application/json" }, extra || {});
  const token =
    localStorage.getItem("token") ||
    localStorage.getItem("access_token") ||
    "";
  if (token) headers["Authorization"] = "Bearer " + token;
  return headers;
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("harvestForm");
  const result = document.getElementById("harvestResult");
  if (!form) return;

  form.addEventListener("submit", async (e) => {
    e.preventDefault();

    const payload = {
      crop_type: document.getElementById("crop_type").value,
      planting_date: document.getElementById("planting_date").value,
      weather_condition: document.getElementById("weather_condition").value,
      field_id: document.getElementById("field_id").value,
    };

    try {
      const res = await fetch("/api/harvest/predict", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        alert("Hata: " + (data.error || "Bilinmeyen hata"));
        return;
      }

      document.getElementById("harvDate").textContent = data.estimated_harvest_date;
      document.getElementById("harvDays").textContent = data.days_until_harvest + " gün";
      document.getElementById("harvProgress").textContent = data.progress_percent + "%";
      document.getElementById("harvWindowStart").textContent = data.harvest_window_start;
      document.getElementById("harvWindowEnd").textContent = data.harvest_window_end;
      document.getElementById("harvTotalDays").textContent = data.total_days;
      document.getElementById("harvStatus").textContent = data.status_tr;
      document.getElementById("harvRecommendation").textContent = data.recommendation;

      const stagesEl = document.getElementById("harvStages");
      if (stagesEl) {
        stagesEl.innerHTML = (data.growth_stages || [])
          .map(
            (s) =>
              "<div class='mb-2'><strong>" +
              s.stage +
              "</strong>: " +
              s.start_date +
              " → " +
              s.end_date +
              " (" +
              s.duration_days +
              " gün)</div>"
          )
          .join("");
      }

      result.style.display = "block";
      result.scrollIntoView({ behavior: "smooth" });
    } catch (err) {
      console.error(err);
      alert("Sunucuya bağlanılamadı.");
    }
  });
});
