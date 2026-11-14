/**
 * Tarla Dönüşü Planlayıcısı - Frontend JavaScript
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
  const form = document.getElementById("rotationForm");
  const result = document.getElementById("rotationResult");
  const historyContainer = document.getElementById("rotHistory");
  const addHistoryForm = document.getElementById("addHistoryForm");
  const histFieldId = document.getElementById("histFieldId");

  // Sayfa yüklendiğinde geçmişi çek
  const fieldId = document.getElementById("field_id").value;
  histFieldId.value = fieldId;
  loadHistory(fieldId);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();

    const fieldId = document.getElementById("field_id").value;
    const currentCrop = document.getElementById("current_crop").value;

    // Önce geçmişi çek
    try {
      const histRes = await fetch("/api/crop-rotation/history/" + fieldId, {
        headers: authHeaders(),
      });
      const histData = await histRes.json();
      const history = histData.history || [];

      const res = await fetch("/api/crop-rotation/suggest", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ field_id: fieldId, current_crop: currentCrop, history: history }),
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

  async function loadHistory(fieldId) {
    try {
      const res = await fetch("/api/crop-rotation/history/" + fieldId, {
        headers: authHeaders(),
      });
      const data = await res.json();
      renderHistory(data.history || []);
    } catch (e) {
      console.error("Geçmiş yüklenemedi:", e);
    }
  }

  function renderHistory(history) {
    if (history.length === 0) {
      historyContainer.innerHTML = "<p class='text-muted'>Henüz geçmiş veri yok.</p>";
      return;
    }
    historyContainer.innerHTML = history
      .map((c, i) => "<span class='badge bg-secondary me-1 mb-1'>" + (i + 1) + ". " + c + "</span>")
      .join("");
  }

  function renderResult(data) {
    // Temel bilgiler
    document.getElementById("rotFieldId").textContent = data.field_id;
    document.getElementById("rotCurrentCrop").textContent = data.current_crop;
    document.getElementById("rotFamily").textContent = data.current_family;
    document.getElementById("rotNBoost").textContent = data.nitrogen_boost ? "Evet (azot ekler)" : "Hayır";
    document.getElementById("rotBreakYears").textContent = data.break_years_suggested + " yıl";
    document.getElementById("rotNotRecommended").textContent = data.not_recommended.join(", ") || "Yok";

    // Önerilenler
    const recContainer = document.getElementById("rotRecommended");
    recContainer.innerHTML = data.recommended_next_crops
      .map((c) => "<span class='badge bg-success me-1 mb-1'>✓ " + c + "</span>")
      .join("") || "<span class='text-muted'>Öneri yok</span>";

    // Önerilmeyenler
    const notRecContainer = document.getElementById("rotNotRecommendedList");
    notRecContainer.innerHTML = data.not_recommended
      .map((c) => "<span class='badge bg-danger me-1 mb-1'>✗ " + c + "</span>")
      .join("") || "<span class='text-muted'>Yok</span>";

    // Gerekçe
    const reasoningContainer = document.getElementById("rotReasoning");
    reasoningContainer.innerHTML = Object.entries(data.reasoning)
      .map(([key, val]) => "<li><strong>" + key + ":</strong> " + val + "</li>")
      .join("");

    result.style.display = "block";
    result.scrollIntoView({ behavior: "smooth" });
  }

  // Yeni geçmiş ekle
  addHistoryForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const crop = document.getElementById("newCrop").value.trim();
    if (!crop) return;

    try {
      const res = await fetch("/api/crop-rotation/history/" + fieldId, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ crop: crop }),
      });
      const data = await res.json();
      renderHistory(data.history);
      document.getElementById("newCrop").value = "";
    } catch (err) {
      console.error("Geçmiş eklenemedi:", err);
      alert("Hata oluştu.");
    }
  });
});