"""Simple test runner for irrigation predictor"""
import sys
sys.path.insert(0, '.')
from ai.services.irrigation_predictor import IrrigationPredictor

def main():
    # Test import
    pred = IrrigationPredictor()
    assert pred is not None
    assert hasattr(pred, 'predict')
    assert hasattr(pred, '_load_models')
    
    # Test predict returns dict
    pred2 = IrrigationPredictor()
    result = pred2.predict({"temperature": 30, "humidity": 80, "rainfall": 0})
    assert isinstance(result, dict)
    assert "needs_irrigation" in result
    assert "confidence" in result
    assert "reason" in result
    assert "features" in result
    
    # Test dry conditions
    pred3 = IrrigationPredictor()
    result = pred3.predict({"temperature": 35, "humidity": 20, "rainfall": 0})
    assert result["needs_irrigation"] is False
    
    # Test wet conditions
    pred4 = IrrigationPredictor()
    result = pred4.predict({"temperature": 20, "humidity": 90, "rainfall": 10})
    assert result["needs_irrigation"] is False
    
    print("All irrigation predictor tests passed!")

if __name__ == "__main__":
    main()