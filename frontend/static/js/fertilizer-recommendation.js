/**
 * Gübre Öneri Sistemi - Frontend JavaScript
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
  const form = document.getElementById("fertilizerForm");
  const resultContainer = document.getElementById("resultContainer");
  const cropList = document.getElementById("cropList");

  // Ürün listesini yükle
  async function loadCrops() {
    try {
      const res = await fetch("/api/fertilizer/crops", { headers: authHeaders() });
      const data = await res.json();
      cropList.innerHTML = data.crops
        .map((c) => `<li class="list-inline-item badge bg-light text-dark me-2">${c}</li>`)
        .join("");
    } catch (e) {
      console.error("Ürün listesi yüklenemedi:", e);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();

    const formData = {
      crop_type: document.getElementById("crop_type").value,
      soil_n: parseFloat(document.getElementById("soil_n").value),
      soil_p: parseFloat(document.getElementById("soil_p").value),
      soil_k: parseFloat(document.getElementById("soil_k").value),
      ph: parseFloat(document.getElementById("ph").value),
      field_size_da: parseFloat(document.getElementById("field_size_da").value),
    };

    try {
      const res = await fetch("/api/fertilizer/recommend", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(formData),
      });

      if (!res.ok) {
        const err = await res.json();
        alert("Hata: " + (err.error || "Bilinmeyen hata"));
        return;
      }

      const data = await res.json();
      renderResult(data);
    } catch (err) {
      console.error("İstek hatası:", err);
      alert("Sunucuya bağlanılamadı.");
    }
  });

  function renderResult(data) {
    // Gübre miktarları
    document.getElementById("fertN").textContent = data.fertilizer_needs_kg_per_da.nitrogen + " kg/da";
    document.getElementById("fertP").textContent = data.fertilizer_needs_kg_per_da.phosphorus + " kg/da";
    document.getElementById("fertK").textContent = data.fertilizer_needs_kg_per_da.potassium + " kg/da";

    // Toplam ve maliyet
    const totalKg = data.total_fertilizer_kg.nitrogen + data.total_fertilizer_kg.phosphorus + data.total_fertilizer_kg.potassium;
    document.getElementById("fertTotal").textContent = totalKg.toFixed(1) + " kg";
    document.getElementById("fertCost").textContent = data.estimated_cost_tl + " TL";

    // pH durumu
    const phNote = data.ph_correction.note || "";
    document.getElementById("fertPh").innerHTML = data.soil_analysis.ph + " <small class='text-muted'>(" + phNote + ")</small>";

    // Öneriler
    const recList = document.getElementById("fertRecommendations");
    recList.innerHTML = data.recommendations.map((r) => "<li>" + r + "</li>").join("");

    resultContainer.style.display = "block";
    resultContainer.scrollIntoView({ behavior: "smooth" });
  }

  loadCrops();
});