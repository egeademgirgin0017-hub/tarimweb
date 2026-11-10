# Implementation Plan

## Overview
The goal is to achieve 85% code coverage across the `app` and `ai` packages by developing comprehensive tests for three critical zero/low coverage modules: `app/services/optimization.py` (0%), `ai/services/yield_predictor.py` (~15%), and `app/services/scheduler.py` (~11%). This plan outlines test development strategies, test structure, and validation approaches to reach the CI threshold.

## Scope
This implementation expands existing test coverage in `tests/test_new_coverage.py` to include structural and functional tests for the three identified critical modules. The existing test suite already covers `rate_limiter`, `Session`, and `users/schemas` with 18 tests. New tests will follow the same patterns (pytest, unittest.mock, marshmallow) while addressing the specific concerns of each module. Branch coverage requirements will be addressed by testing both happy paths and error conditions.

## Type System Changes
No new type definitions or interfaces are required. Existing type annotations in the target modules will be leveraged directly in tests. Tests will use type hints from the source modules to ensure consistency.

## Files

### New Files
- `tests/test_optimization.py` - Tests for `app/services/optimization.py` (QueryOptimizer class)
- `tests/test_yield_predictor.py` - Tests for `ai/services/yield_predictor.py` (YieldPredictor class)
- `tests/test_scheduler.py` - Tests for `app/services/scheduler.py` (Background scheduler jobs)

### Existing Files to Modify
- `tests/test_new_coverage.py` - Add import-only coverage tests for new modules

### Files NOT Modified
- Target module files - No changes needed to source code

### Configuration Updates
- No configuration changes required; coverage threshold is managed by CI pipeline
## Implementation Order

### Phase 1: Optimization Module Tests (app/services/optimization.py)
1. Create `tests/test_optimization.py` with import verification tests
2. Add `TestQueryOptimizer` class with pagination, bulk upsert, and search tests
3. Add `test_timed_query_decorator` tests for metrics integration
4. Run tests and verify coverage increase for optimization.py

### Phase 2: Yield Predictor Tests (ai/services/yield_predictor.py)
1. Create `tests/test_yield_predictor.py` with import verification tests
2. Add `TestYieldPredictor` class with predict tests for all crop types
3. Add `_score_range` and `_generate_recommendations` tests
4. Add `test_predict_batch` and `test_crop_profiles_exists` tests
5. Run tests and verify coverage increase for yield_predictor.py

### Phase 3: Scheduler Tests (app/services/scheduler.py)
1. Create `tests/test_scheduler.py` with import verification tests
2. Add scheduler initialization and job registration tests
3. Add individual job function tests with mocked app context
4. Test each scheduled task (_cleanup_expired_tokens, _cleanup_old_sensor_data, etc.)
5. Run tests and verify coverage increase for scheduler.py

### Phase 4: Integration and Final Validation
1. Run full test suite including all new test files
2. Verify overall coverage reaches 85%+ threshold
3. Ensure all existing tests (18 from test_new_coverage.py + new tests) pass
4. Validate branch coverage requirements are met across all three modules
## Testing

### Test Approach

**1. Pure Python Logic Tests (no DB required):**
- `test_import_* functions` - Import verification (similar to existing test_new_coverage.py)
- `test_*_pure` classes - Test constants, type structures, and pure logic
- Mock-dependent tests where DB interactions are not essential for coverage

**2. MongoDB Interaction Tests (with mocks):**
- `optimization.py` tests will use `unittest.mock` to patch collection objects
- Focus on testing the pipeline logic rather than actual DB operations
- Verify method signatures, return structures, and edge cases

**3. Scheduler Tests:**
- Use `unittest.mock` to patch `BackgroundScheduler`
- Verify job registration, trigger configuration, and scheduler startup
- Test individual job functions in isolation with mocked app context

**4. Yield Predictor Tests:**
- Pure Python dict-based testing
- Test all crop type profiles (buğday, mısır, domates, patates, soğan, biber)
- Test edge cases: invalid inputs, boundary values, missing fields

### Existing Test Modifications
- `tests/test_new_coverage.py` will remain unchanged (already covers rate_limiter, session, schemas)
- New dedicated test files: `test_optimization.py`, `test_yield_predictor.py`, `test_scheduler.py`

### Validation Strategies
1. Run pytest on each new test file individually
2. Run full test suite to verify coverage improvement
3. Verify branch coverage by testing both true and false paths in conditional logic
4. Ensure all 18 existing tests still pass
## Dependencies

### Test Dependencies (already in project)
- `pytest` - Test framework
- `unittest.mock` - Mocking library (built-in)
- `marshmallow` - Schema validation (already used in test_new_coverage.py)
- `bson` - ObjectId for MongoDB (already imported in test files)

### No New Package Requirements
All test modules can be written using existing project dependencies. No new packages need to be installed.

### Integration Points
- Tests for `optimization.py` will use MongoDB collection mocks (pymongo)
- Tests for `scheduler.py` will use `unittest.mock` to patch `BackgroundScheduler`
- Tests for `yield_predictor.py` are pure Python with no external dependencies beyond standard library
## Classes

### New Classes to Test

**QueryOptimizer (optimization.py):**
- `test_paginate()` - Tests pagination metadata calculation and item retrieval
- `test_bulk_upsert()` - Tests bulk write operations with matched/modified/upserted counts
- `test_get_user_entities()` - Tests user entity querying with filtering
- `test_search_text()` - Tests MongoDB text search capabilities
- `test_aggregate_time_series()` - Tests MongoDB aggregation for time-series data
- `test_timed_query()` - Tests the query timing decorator integration with metrics

**YieldPredictor (yield_predictor.py):**
- `test_predict()` - Tests the main prediction API with various crop types
- `test_predict_invalid()` - Tests input validation (humidity/temperature ranges)
- `test__score_range()` - Tests the static method for ideal range scoring
- `test__generate_recommendations()` - Tests recommendation generation based on score thresholds

**Scheduler (scheduler.py):**
- `test_start_scheduler()` - Tests BackgroundScheduler job registration and startup
- Background job test functions for each scheduled task
## Functions

### New Functions to Test

**optimization.py - QueryOptimizer:**
- `test_paginate_basic()` - Test basic pagination with default parameters
- `test_paginate_empty_results()` - Test pagination returning no items
- `test_paginate_with_projection()` - Test pagination with field projection
- `test_bulk_upsert_empty()` - Test bulk upsert with empty document list
- `test_bulk_upsert_with_docs()` - Test bulk upsert with valid documents
- `test_get_user_entities()` - Test user entity retrieval with pagination
- `test_search_text_basic()` - Test full-text search functionality
- `test_aggregate_time_series()` - Test time series aggregation pipeline
- `test_timed_query_decorator()` - Test the timed_query decorator timing functionality

**yield_predictor.py - YieldPredictor:**
- `test_predict_basic()` - Test basic yield prediction with default crop
- `test_predict_invalid_inputs()` - Test prediction with invalid humidity/temperature
- `test_predict_bughday()` - Test wheat yield prediction
- `test_predict_mısır()` - Test corn yield prediction
- `test_predict_domates()` - Test tomato yield prediction
- `test_predict_patates()` - Test potato yield prediction
- `test_predict_soğan()` - Test onion yield prediction
- `test_predict_biber()` - Test pepper yield prediction
- `test_predict_score_range()` - Test _score_range static method
- `test_predict__generate_recommendations()` - Test _generate_recommendations method
- `test_predict_batch()` - Test batch prediction functionality
- `test_crop_profiles_exists()` - Verify all crop profiles are defined

**scheduler.py - Scheduler functions:**
- `test_start_scheduler()` - Test scheduler initialization and job registration
- `test_cleanup_expired_tokens()` - Test token cleanup logic
- `test_cleanup_old_sensor_data()` - Test sensor data cleanup (90-day cutoff)
- `test_send_weekly_summaries()` - Test weekly summary scheduling (Monday 9 AM)
- `test_check_device_health()` - Test device health check interval
- `test_update_weather_cache()` - Test weather cache update interval (30 min)
- `test_generate_daily_reports()` - Test daily report generation at midnight
- `test_run_nightly_backup()` - Test nightly backup execution and retention