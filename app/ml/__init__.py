"""Machine Learning (ML) modulu — ML katman hiyerarsisi.

Tekillestirme sonrasi ML ile ilgili kodun resmi duzeni:

1. ``ai/``                  — egitim pipeline'i, model registry, egitilmis modeller
                              (scikit-learn; surumlenmis .pkl dosyalari)
2. ``app/services/ml_service.py``   — servis katmani: YieldPredictor,
                              DiseaseRiskAnalyzer, IrrigationOptimizer
                              (/api/ml blueprint'i kullanir)
3. ``app/services/ml_predictor.py`` — servis katmani: CropYieldPredictor,
                              DiseaseDetector, IrrigationOptimizer (dashboard kullanir)
4. ``app/ml/``              — API katmani: blueprint'ler (routes.py, predictions.py)
                              ve /api/ml/anomaly icin CropPredictor (predictor.py)

NOT: Bu refactorda olusu (hicbir yerden import edilmeyen) tekrarlayan moduller
silindi: app/services/ml.py, app/ml/crop_predictor.py,
app/ml/disease_detector.py, app/ml/recommendation_engine.py.

Yeni ML kodu eklerken once dogru katmani secin: model egitimi -> ``ai/``,
is mantigi/servis -> ``app/services/``, HTTP uc noktasi -> ``app/ml/``.
"""
