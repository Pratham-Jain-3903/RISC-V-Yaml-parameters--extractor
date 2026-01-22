"""
Pytest configuration and shared fixtures for RISC-V LLM Extractor tests.
"""

import sys
import pytest
from pathlib import Path

# Add app directory to Python path
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "api: marks tests that require API keys and make API calls (deselect with '-m \"not api\"')"
    )
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests"
    )


@pytest.fixture(scope="session")
def project_root():
    """Get the project root directory."""
    return Path(__file__).parent.parent


@pytest.fixture(scope="session")
def models_json_path(project_root):
    """Get the path to models.json."""
    return project_root / "models.json"


@pytest.fixture(scope="session")
def results_dir(project_root):
    """Get the results directory."""
    return project_root / "results"


@pytest.fixture
def sample_snippet():
    """Provide a sample RISC-V specification snippet for testing."""
    return """Privileged Spec 19.3.1: 
Caches organize copies of data into cache blocks, each of which represents a contiguous, naturally aligned power-of-two (or NAPOT) range of memory locations. A cache block is identified by any of the physical addresses corresponding to the underlying memory locations. The capacity and organization of a cache and the size of a cache block are both implementation-specific, and the execution environment provides software a means to discover information about the caches and cache blocks in a system. In the initial set of CMO extensions, the size of a cache block shall be uniform throughout the system."""
