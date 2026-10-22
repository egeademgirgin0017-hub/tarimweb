"""Run coverage for irrigation_predictor and decision_engine tests."""
import subprocess
import sys

def main():
    # Run pytest with coverage for the two test files
    result = subprocess.run([
        sys.executable,
        '-m', 'pytest',
        'tests/test_irrigation_predictor.py',
        'tests/test_decision_engine.py',
        '--cov=ai',
        '--cov-report', 'term-missing',
        '-q', '--no-header'
    ], capture_output=True, text=True, cwd='C:/Users/egead/PycharmProjects/tarimplatform')
    
    print("=== STDOUT ===")
    print(result.stdout[-2000:])
    print("=== STDERR ===")
    print(result.stderr[-2000:])
    print("=== EXIT CODE ===")
    print(result.returncode)

if __name__ == '__main__':
    main()