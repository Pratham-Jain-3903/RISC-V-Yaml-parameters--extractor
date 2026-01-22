# Testing Guide for RISC-V LLM Extractor

This project uses pytest for testing with a comprehensive test suite covering unit, integration, and end-to-end tests.

## Test Structure

```
tests/
├── __init__.py           # Package marker
├── conftest.py          # Shared pytest configuration and fixtures
├── test_unit.py         # Unit tests for individual components
└── test_end_to_end.py   # Integration and end-to-end tests
```

## Running Tests

### Run All Tests (excluding API tests)
```bash
pytest tests/ -m "not api"
```

### Run All Tests (including API tests)
```bash
# Requires API keys in .env
pytest tests/
```

### Run Only Unit Tests
```bash
pytest tests/test_unit.py
```

### Run Only Integration Tests
```bash
pytest tests/test_end_to_end.py -m "not api"
```

### Run Specific Test
```bash
pytest tests/test_unit.py::TestReferencePattern::test_find_references_simple
```

### Run with Verbose Output
```bash
pytest tests/ -v
```

### Run with Coverage (requires pytest-cov)
```bash
pip install pytest-cov
pytest tests/ --cov=app --cov-report=html
```

## Test Markers

Tests are organized using markers for selective execution:

- `@pytest.mark.api` - Tests that require API keys and make actual API calls
- `@pytest.mark.slow` - Tests that take significant time to run
- `@pytest.mark.integration` - Integration tests testing multiple components
- `@pytest.mark.unit` - Unit tests for individual components

### Using Markers

Run only API tests:
```bash
pytest -m api
```

Skip slow tests:
```bash
pytest -m "not slow"
```

Run integration tests without API calls:
```bash
pytest -m "integration and not api"
```

## Test Coverage

### Unit Tests (`test_unit.py`)

- **ReferencePattern**: Tests section reference detection and parsing
  - Simple references (e.g., "Section 19.3.1")
  - Multiple references in one text
  - Section symbol references (e.g., "§4.1")
  - No references edge case

- **SectionIndex**: Tests section indexing and retrieval
  - Adding and getting sections
  - Listing all sections
  - Getting referenced sections

- **SpecDelta**: Tests specification delta tracking
  - Initialization
  - Adding changes
  - Conversion to dictionary

- **SpecDeltaGenerator**: Tests delta generation between spec versions
  - Detecting added parameters
  - Detecting removed parameters
  - Detecting type changes
  - Identifying breaking changes

### End-to-End Tests (`test_end_to_end.py`)

- **LLM Configuration**: Tests multi-provider configuration loading
- **Specification Loading**: Tests RISC-V spec parsing and indexing
- **Cross-Reference Resolution**: Tests section reference resolution
- **Parameter Extraction** (API required): Tests actual LLM extraction
- **Version Comparison** (API required): Tests spec delta generation
- **Results Export**: Tests YAML/JSON export functionality
- **Full Analysis** (API required): Tests complete pipeline
- **Directory Structure**: Tests results directory organization

## Fixtures

Shared fixtures are defined in `conftest.py`:

- `project_root` - Path to project root directory
- `models_json_path` - Path to models.json configuration
- `results_dir` - Path to results directory
- `sample_snippet` - Sample RISC-V specification text for testing
- `llm_config` - Configured LLMConfig instance
- `extractor` - Configured RISCVExtractor instance

## Environment Setup

For API tests, you need a `.env` file with:

```env
OPENAI_API_KEY=your_openai_key_here
GEMINI_API_KEY=your_gemini_key_here
```

## Continuous Integration

To run tests in CI without API keys:

```bash
pytest tests/ -m "not api" --tb=short
```

This will skip all tests that require actual API calls while still validating:
- Configuration loading
- Specification parsing
- Cross-reference resolution
- Delta generation logic
- Export functionality
- Directory structure creation

## Writing New Tests

### Unit Test Example

```python
def test_my_feature():
    """Test description."""
    # Arrange
    input_data = "test input"
    
    # Act
    result = my_function(input_data)
    
    # Assert
    assert result == expected_output
```

### Integration Test Example

```python
@pytest.mark.integration
def test_full_workflow(llm_config, extractor):
    """Test complete workflow."""
    extractor.load_specification()
    # ... test logic
    assert condition
```

### API Test Example

```python
@pytest.mark.api
@pytest.mark.skip(reason="Requires API key and makes actual API calls")
def test_with_api(llm_config):
    """Test that calls external API."""
    result = llm_config.extract_parameters(snippet)
    assert 'parameters' in result
```

## Best Practices

1. **Use fixtures** for shared setup (defined in conftest.py)
2. **Mark API tests** with `@pytest.mark.api` and skip them by default
3. **Use tmp_path** fixture for file operations in tests
4. **Write descriptive test names** that explain what is being tested
5. **Include docstrings** explaining test purpose
6. **Use proper assertions** with helpful error messages
7. **Keep tests independent** - each test should work in isolation

## Troubleshooting

### Tests fail with import errors
Make sure you're running from the project root:
```bash
cd /mnt/d/2026/RISC-V-LLM-Extractor
pytest tests/
```

### API tests won't skip
Make sure pytest.ini is present and run with:
```bash
pytest -m "not api"
```

### Fixtures not found
Ensure `conftest.py` is in the tests/ directory and pytest can discover it.

## Additional Resources

- [pytest documentation](https://docs.pytest.org/)
- [pytest fixtures](https://docs.pytest.org/en/stable/fixture.html)
- [pytest markers](https://docs.pytest.org/en/stable/mark.html)
