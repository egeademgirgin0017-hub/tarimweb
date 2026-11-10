/**
 * Toprak Analizi JavaScript
 * Toprak testi kaydı, listeleme ve analiz arayüzü
 */

let soilTests = [];
let currentFieldId = "field-001";

function authHeaders(extra) {
  const headers = Object.assign({ "Content-Type": "application/json" }, extra || {});
  const token =
    localStorage.getItem("token") ||
    localStorage.getItem("access_token") ||
    "";
  if (token) headers["Authorization"] = "Bearer " + token;
  return headers;
}

// Sayfa yüklendiğinde
document.addEventListener("DOMContentLoaded", () => {
  // Test tarihi varsayılan olarak bugün
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("testDate").value = today;

  // Form submit
  document.getElementById("soilTestForm").addEventListener("submit", async (e) => {
    e.preventDefault();

    const formData = {
      field_id: document.getElementById("testFieldId").value,
      ph: parseFloat(document.getElementById("testPh").value),
      nitrogen: parseFloat(document.getElementById("testNitrogen").value),
      phosphorus: parseFloat(document.getElementById("testPhosphorus").value),
      potassium: parseFloat(document.getElementById("testPotassium").value),
      organic_matter: parseFloat(document.getElementById("testOrganicMatter").value),
      salinity: parseFloat(document.getElementById("testSalinity").value),
      test_date: document.getElementById("testDate").value,
    };

    try {
      const res = await fetch("/api/soil/tests", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(formData),
      });

      const data = await res.json();

      if (data.success) {
        showToast("Toprak testi kaydedildi", "success");
        document.getElementById("soilTestForm").reset();
        document.getElementById("testDate").value = today;
        currentFieldId = formData.field_id;
        loadSoilTests();
        loadAnalysis(currentFieldId);
      } else {
        showToast("Hata: " + data.error, "danger");
      }
    } catch (err) {
      showToast("Bağlantı hatası: " + err.message, "danger");
    }
  });

  // İlk yükleme
  loadSoilTests();
  loadAnalysis(currentFieldId);
});

function showTestForm() {
  const card = document.getElementById("testFormCard");
  card.style.display = card.style.display === "none" ? "block" : "none";
}

async function loadSoilTests() {
  try {
    const res = await fetch("/api/soil/tests", { headers: authHeaders() });
    const data = await res.json();

    if (!data.success) return;

    soilTests = data.tests;
    document.getElementById("testCount").textContent = data.count + " test";
    renderSoilTestsList(data.tests);
  } catch (err) {
    console.error("Toprak testleri yüklenemedi:", err);
  }
}

function renderSoilTestsList(tests) {
  const container = document.getElementById("soilTestsList");

  if (!tests || tests.length === 0) {
    container.innerHTML = `
      <div class="text-center text-muted py-4">
        <p>Henüz toprak testi kaydı yok.</p>
        <p class="small">Yeni test eklemek için "Yeni Toprak Testi" butonuna tıklayın.</p>
      </div>`;
    return;
  }

  // En yeni test başta
  const sorted = [...tests].sort((a, b) => new Date(b.test_date) - new Date(a.test_date));

  let html = '<div class="table-responsive"><table class="table table-hover table-sm">';
  html += `
    <thead>
      <tr>
        <th>Tarla ID</th>
        <th>pH</th>
        <th>N (ppm)</th>
        <th>P (ppm)</th>
        <th>K (ppm)</th>
        <th>OM (%)</th>
        <th>Tarih</th>
        <th>İşlem</th>
      </tr>
    </thead>
    <tbody>
  `;

  sorted.forEach(t => {
    const phClass = getPhBadgeClass(t.ph);
    html += `
      <tr>
        <td><strong>${t.field_id}</strong></td>
        <td><span class="badge ${phClass}">${t.ph}</span></td>
        <td>${t.nitrogen}</td>
        <td>${t.phosphorus}</td>
        <td>${t.potassium}</td>
        <td>${t.organic_matter}</td>
        <td>${formatDate(t.test_date)}</td>
        <td>
          <button class="btn btn-sm btn-outline-primary" onclick="loadAnalysis('${t.field_id}')">Analiz</button>
          <button class="btn btn-sm btn-outline-danger" onclick="deleteTest('${t.id}')">Sil</button>
        </td>
      </tr>
    `;
  });

  html += "</tbody></table></div>";
  container.innerHTML = html;
}

async function loadAnalysis(fieldId) {
  currentFieldId = fieldId;
  try {
    const res = await fetch(`/api/soil/analysis/${fieldId}`, {
      headers: authHeaders(),
    });
    const data = await res.json();

    if (!data.success) {
      showToast(data.error || "Analiz yüklenemedi", "warning");
      return;
    }

    const a = data.analysis;
    const latest = data.latest_test;

    // Genel skor
    document.getElementById("overallScore").textContent = a.overall_score;
    document.getElementById("overallGrade").textContent = a.grade;
    document.getElementById("overallGrade").className = `badge bg-${getGradeColor(a.grade)}`;

    // pH
    document.getElementById("analysisPh").textContent = latest.ph;
    document.getElementById("analysisPhStatus").textContent = a.ph.status;
    document.getElementById("analysisPhStatus").className = `badge ${getPhStatusBadge(a.ph.status)}`;

    // Organik madde
    document.getElementById("analysisOm").textContent = latest.organic_matter;
    document.getElementById("analysisOmStatus").textContent = a.organic_matter.status;
    document.getElementById("analysisOmStatus").className = `badge ${getOmStatusBadge(a.organic_matter.status)}`;

    // Tarih
    document.getElementById("analysisDate").textContent = formatDate(latest.test_date);

    // Azot
    document.getElementById("analysisN").textContent = latest.nitrogen + " ppm";
    document.getElementById("analysisNStatus").textContent = a.nitrogen.status;
    document.getElementById("analysisNStatus").className = `badge ${getNutrientBadge(a.nitrogen.status)}`;
    document.getElementById("analysisNAdvice").textContent = a.nitrogen.advice;

    // Fosfor
    document.getElementById("analysisP").textContent = latest.phosphorus + " ppm";
    document.getElementById("analysisPStatus").textContent = a.phosphorus.status;
    document.getElementById("analysisPStatus").className = `badge ${getNutrientBadge(a.phosphorus.status)}`;
    document.getElementById("analysisPAdvice").textContent = a.phosphorus.advice;

    // Potasyum
    document.getElementById("analysisK").textContent = latest.potassium + " ppm";
    document.getElementById("analysisKStatus").textContent = a.potassium.status;
    document.getElementById("analysisKStatus").className = `badge ${getNutrientBadge(a.potassium.status)}`;
    document.getElementById("analysisKAdvice").textContent = a.potassium.advice;

    // Gübre önerileri
    const fertCard = document.getElementById("fertilizerCard");
    const tbody = document.getElementById("fertilizerTableBody");

    if (data.fertilizer_recommendation && data.fertilizer_recommendation.length > 0) {
      fertCard.style.display = "block";
      let fertHtml = "";
      data.fertilizer_recommendation.forEach(f => {
        fertHtml += `
          <tr>
            <td>${f.nutrient}</td>
            <td>${f.need_ppm}</td>
            <td>${f.suggested_fertilizer}</td>
            <td><strong>${f.approx_amount_kg_per_da}</strong></td>
          </tr>
        `;
      });
      tbody.innerHTML = fertHtml;
    } else {
      fertCard.style.display = "none";
      tbody.innerHTML = "";
    }

    document.getElementById("analysisCard").style.display = "block";
    showToast("Toprak analizi tamamlandı", "success");

  } catch (err) {
    showToast("Analiz hatası: " + err.message, "danger");
  }
}

async function deleteTest(testId) {
  if (!confirm("Bu testi silmek istediğinize emin misiniz?")) return;

  try {
    const res = await fetch(`/api/soil/tests/${testId}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    const data = await res.json();

    if (data.success) {
      showToast("Test silindi", "success");
      loadSoilTests();
    } else {
      showToast("Silme hatası: " + data.error, "danger");
    }
  } catch (err) {
    showToast("Bağlantı hatası: " + err.message, "danger");
  }
}

// Yardımcı fonksiyonlar
function getPhBadgeClass(ph) {
  if (ph >= 6.0 && ph <= 7.0) return "bg-success";
  if (ph < 5.5 || ph > 8.0) return "bg-danger";
  return "bg-warning";
}

function getPhStatusBadge(status) {
  const map = { optimal: "bg-success", düşük: "bg-warning", yüksek: "bg-warning", kötü: "bg-danger" };
  return map[status] || "bg-secondary";
}

function getOmStatusBadge(status) {
  const map = { yeterli: "bg-success", düşük: "bg-warning", "kritik_düşük": "bg-danger", yüksek: "bg-info" };
  return map[status] || "bg-secondary";
}

function getNutrientBadge(status) {
  const map = { yeterli: "bg-success", düşük: "bg-warning", "kritik_düşük": "bg-danger", yüksek: "bg-info" };
  return map[status] || "bg-secondary";
}

function getGradeColor(grade) {
  const map = { A: "success", B: "info", C: "warning", D: "danger" };
  return map[grade] || "secondary";
}

function formatDate(isoString) {
  if (!isoString) return "-";
  return new Date(isoString).toLocaleDateString("tr-TR");
}

function showToast(message, type = "info") {
  // Bootstrap toast varsa kullan, yoksa alert
  const toastEl = document.getElementById("liveToast");
  if (toastEl) {
    const toastBody = toastEl.querySelector(".toast-body");
    if (toastBody) toastBody.textContent = message;
    const toast = new bootstrap.Toast(toastEl);
    toast.show();
  } else {
    alert(message);
  }
}