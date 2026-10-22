import sys
sys.path.insert(0, '.')
from ai.services.irrigation_predictor import IrrigationPredictor
p = IrrigationPredictor()
with open('capsule.txt', 'w') as f:
    for m in dir(p):
        if not m.startswith('__'):
            f.write(m + '\n')
print('written')