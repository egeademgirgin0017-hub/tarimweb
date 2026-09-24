"""
ML Model Eğitimi (Pure Python)
==============================
scikit-learn/scipy olmadan çalışan basit ML modelleri.
"""

import math
import os
import pickle
import random

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
IRRIGATION_MODEL = os.path.join(MODEL_DIR, "irrigation_model.pkl")
DURATION_MODEL = os.path.join(MODEL_DIR, "duration_model.pkl")


class SimpleDecisionTree:
    """Basit karar ağacı - sınıflandırma."""

    def __init__(self, max_depth=5):
        self.max_depth = max_depth
        self.tree = None

    def _gini(self, labels):
        if not labels:
            return 0
        counts = {}
        for l in labels:
            counts[l] = counts.get(l, 0) + 1
        gini = 1
        for count in counts.values():
            p = count / len(labels)
            gini -= p * p
        return gini

    def _split(self, data, feature_idx, threshold):
        left = [d for d in data if d[0][feature_idx] <= threshold]
        right = [d for d in data if d[0][feature_idx] > threshold]
        return left, right

    def _best_split(self, data):
        best_gini = float("inf")
        best_idx = 0
        best_threshold = 0
        n_features = len(data[0][0])
        for feature_idx in range(n_features):
            values = sorted(set(d[0][feature_idx] for d in data))
            for i in range(len(values) - 1):
                threshold = (values[i] + values[i + 1]) / 2
                left, right = self._split(data, feature_idx, threshold)
                if not left or not right:
                    continue
                gini = (
                    len(left) * self._gini([d[1] for d in left])
                    + len(right) * self._gini([d[1] for d in right])
                ) / len(data)
                if gini < best_gini:
                    best_gini = gini
                    best_idx = feature_idx
                    best_threshold = threshold
        return best_idx, best_threshold

    def fit(self, X, y):
        data = list(zip(X, y))
        self.tree = self._build_tree(data, 0)

    def _build_tree(self, data, depth):
        labels = [d[1] for d in data]
        if depth >= self.max_depth or len(set(labels)) == 1 or len(data) < 5:
            counts = {}
            for l in labels:
                counts[l] = counts.get(l, 0) + 1
            return {
                "leaf": True,
                "class": max(counts, key=counts.get),
                "prob": max(counts.values()) / len(labels),
            }
        feature_idx, threshold = self._best_split(data)
        left, right = self._split(data, feature_idx, threshold)
        if not left or not right:
            counts = {}
            for l in labels:
                counts[l] = counts.get(l, 0) + 1
            return {
                "leaf": True,
                "class": max(counts, key=counts.get),
                "prob": max(counts.values()) / len(labels),
            }
        return {
            "leaf": False,
            "feature_idx": feature_idx,
            "threshold": threshold,
            "left": self._build_tree(left, depth + 1),
            "right": self._build_tree(right, depth + 1),
        }

    def predict_one(self, x):
        node = self.tree
        while not node["leaf"]:
            if x[node["feature_idx"]] <= node["threshold"]:
                node = node["left"]
            else:
                node = node["right"]
        return node["class"]

    def predict(self, X):
        return [self.predict_one(x) for x in X]

    def predict_proba(self, X):
        probabilities = []
        for x in X:
            node = self.tree
            while not node["leaf"]:
                if x[node["feature_idx"]] <= node["threshold"]:
                    node = node["left"]
                else:
                    node = node["right"]
            probabilities.append([1 - node["prob"], node["prob"]])
        return probabilities


class SimpleLinearRegression:
    """Basit doğrusal regresyon."""

    def __init__(self):
        self.weights = None
        self.bias = 0

    def fit(self, X, y):
        X_b = [[1] + list(x) for x in X]
        Xt = list(zip(*X_b))
        XtX = [
            [sum(a * b for a, b in zip(Xt_row, X_b_col)) for X_b_col in zip(*X_b)]
            for Xt_row in Xt
        ]
        Xty = [sum(a * b for a, b in zip(Xt_row, y)) for Xt_row in Xt]
        n = len(XtX)
        for i in range(n):
            max_row = max(range(i, n), key=lambda r: abs(XtX[r][i]))
            XtX[i], XtX[max_row] = XtX[max_row], XtX[i]
            Xty[i], Xty[max_row] = Xty[max_row], Xty[i]
            for j in range(i + 1, n):
                factor = XtX[j][i] / XtX[i][i]
                for k in range(i, n):
                    XtX[j][k] -= factor * XtX[i][k]
                Xty[j] -= factor * Xty[i]
        weights = [0] * n
        for i in range(n - 1, -1, -1):
            weights[i] = (
                Xty[i] - sum(XtX[i][j] * weights[j] for j in range(i + 1, n))
            ) / XtX[i][i]
        self.bias = weights[0]
        self.weights = weights[1:]

    def predict(self, X):
        predictions = []
        for x in X:
            pred = self.bias + sum(w * xi for w, xi in zip(self.weights, x))
            predictions.append(pred)
        return predictions


def generate_training_data(n_samples=1000):
    """Sentetik eğitim verisi üret."""
    random.seed(42)
    X = []
    y_needs = []
    y_duration = []
    for _ in range(n_samples):
        soil_moisture = random.uniform(10, 90)
        temperature = random.uniform(5, 45)
        humidity = random.uniform(20, 90)
        light = random.uniform(100, 80000)
        wind_speed = random.uniform(0, 20)
        X.append([soil_moisture, temperature, humidity, light, wind_speed])
        needs = 1 if (soil_moisture < 40 or temperature > 30 or humidity < 35) else 0
        y_needs.append(needs)
        if needs:
            duration = max(
                10, min(60, 20 + (50 - soil_moisture) * 0.5 + (temperature - 25) * 0.3)
            )
        else:
            duration = 0
        y_duration.append(duration)
    return X, y_needs, y_duration


def train_irrigation_model():
    """Sulama sınıflandırma modelini eğit."""
    X, y_needs, _ = generate_training_data(2000)
    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y_needs[:split], y_needs[split:]
    model = SimpleDecisionTree(max_depth=6)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    accuracy = sum(1 for a, b in zip(y_test, y_pred) if a == b) / len(y_test)
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(IRRIGATION_MODEL, "wb") as f:
        pickle.dump(model, f)
    _register_training("irrigation_model", {"accuracy": round(accuracy, 4)})
    return {"accuracy": accuracy, "model": "SimpleDecisionTree"}


def train_duration_model():
    """Süre regresyon modelini eğit."""
    X, y_needs, y_duration = generate_training_data(2000)
    X_irr = [x for x, n in zip(X, y_needs) if n == 1]
    y_dur = [d for d, n in zip(y_duration, y_needs) if n == 1]
    if not X_irr:
        return {"error": "Yeterli veri yok"}
    split = int(len(X_irr) * 0.8)
    X_train, X_test = X_irr[:split], X_irr[split:]
    y_train, y_test = y_dur[:split], y_dur[split:]
    model = SimpleLinearRegression()
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    rmse = math.sqrt(sum((a - b) ** 2 for a, b in zip(y_test, y_pred)) / len(y_test))
    with open(DURATION_MODEL, "wb") as f:
        pickle.dump(model, f)
    _register_training("duration_model", {"rmse": round(rmse, 4)})
    return {"rmse": rmse, "model": "SimpleLinearRegression"}


def _register_training(model_name: str, metrics: dict) -> None:
    """Egitim sonucunu registry dosyasina yazar (surum takibi)."""
    from datetime import UTC
    from datetime import datetime

    from ai.services.model_registry import save_model_registry

    version = datetime.now(UTC).strftime("%Y.%m.%d.%H%M%S")
    try:
        save_model_registry(
            model_name,
            version,
            metrics,
            extra={
                "features": [
                    "soil_moisture",
                    "temperature",
                    "humidity",
                    "light",
                    "wind_speed",
                ]
            },
        )
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        pass  # registry yazilamazsa egitim durmaz


if __name__ == "__main__":
    print("Sulama modeli eğitiliyor...")
    result1 = train_irrigation_model()
    print(f"  Dogruluk: {result1['accuracy']:.2%}")
    print("Sure modeli egitiliyor...")
    result2 = train_duration_model()
    print(f"  RMSE: {result2['rmse']:.2f}")
    print("Modeller kaydedildi!")
