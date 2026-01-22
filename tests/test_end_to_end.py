#!/usr/bin/env python3
"""
End-to-end test for RISC-V LLM Extractor.
Tests specification loading, cross-reference resolution, extraction, and delta generation.
"""

import sys
import json
import pytest
from pathlib import Path

# Add app directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from app.main import LLMConfig, RISCVExtractor, Snippets


@pytest.fixture
def llm_config():
    """Fixture to create LLMConfig instance."""
    return LLMConfig()


@pytest.fixture
def extractor(llm_config):
    """Fixture to create RISCVExtractor instance."""
    return RISCVExtractor(llm_config)


def test_llm_config_initialization(llm_config):
    """Test that LLMConfig initializes correctly."""
    print(f"\n✓ LLMConfig initialized")
    print(f"  Provider: {llm_config.provider}")
    print(f"  Model: {llm_config.name}")
    print(f"  Context Length: {llm_config.context_length:,}")
    
    assert llm_config.provider is not None, "Provider should be set"
    assert llm_config.name is not None, "Model name should be set"
    assert llm_config.context_length > 0, "Context length should be positive"


def test_load_specification(extractor):
    """Test 1: Load specification and verify sections are indexed."""
    print("\n" + "=" * 80)
    print("TEST 1: LOAD SPECIFICATION")
    print("=" * 80)
    
    extractor.load_specification()
    sections = extractor.section_index.list_sections()
    
    print(f"\n✓ Loaded specification with {len(sections)} sections")
    for section_id in sections:
        print(f"  - Section {section_id}")
    
    assert len(sections) > 0, "Should have at least one section"
    assert extractor.section_index is not None, "Section index should be initialized"


def test_cross_section_reference_resolution(extractor):
    """Test 2: Cross-section reference resolution."""
    print("\n" + "=" * 80)
    print("TEST 2: CROSS-SECTION REFERENCE RESOLUTION")
    print("=" * 80)
    
    extractor.load_specification()
    referenced = extractor.section_index.get_referenced_sections("19.4.2")
    
    print(f"\n✓ Found {len(referenced)} referenced sections from 19.4.2:")
    for section in referenced:
        print(f"  - {section.section_id}: {section.text[:80]}...")
    
    assert isinstance(referenced, list), "Should return a list of sections"
    # Section 19.4.2 references 19.3.1
    if len(referenced) > 0:
        assert any(s.section_id == "19.3.1" for s in referenced), "Should reference section 19.3.1"


@pytest.mark.skip(reason="Requires API key and makes actual API calls")
def test_extraction_with_cross_references(extractor):
    """Test 3: Extract parameters with cross-references (requires API)."""
    print("\n" + "=" * 80)
    print("TEST 3: EXTRACTION WITH CROSS-REFERENCES")
    print("=" * 80)
    
    extraction_result = extractor.extract_with_cross_references()
    total_params = len(extraction_result.get('results', []))
    
    print(f"\n✓ Extracted {total_params} parameters with cross-references")
    if extraction_result.get('results'):
        first_param = extraction_result['results'][0]
        print(f"  Sample parameter:")
        print(f"    - Name: {first_param.get('name', 'N/A')}")
        print(f"    - Type: {first_param.get('type', 'N/A')}")
        print(f"    - Description: {str(first_param.get('description', 'N/A'))[:80]}...")
    
    assert 'results' in extraction_result, "Should have results key"
    assert isinstance(extraction_result['results'], list), "Results should be a list"


@pytest.mark.skip(reason="Requires API key and makes actual API calls")
def test_version_comparison_and_delta(extractor):
    """Test 4: Version comparison & delta generation (requires API)."""
    print("\n" + "=" * 80)
    print("TEST 4: VERSION COMPARISON & DELTA GENERATION")
    print("=" * 80)
    
    comparison = extractor.compare_versions()
    delta_info = comparison.get('delta', {})
    changes = delta_info.get('changes', [])
    
    print(f"\n✓ Generated delta with {len(changes)} changes")
    if changes:
        first_change = changes[0]
        print(f"  Sample change:")
        print(f"    - Parameter: {first_change.get('parameter_name', 'N/A')}")
        print(f"    - Change Type: {first_change.get('change_type', 'N/A')}")
    
    assert 'delta' in comparison, "Should have delta key"
    assert isinstance(changes, list), "Changes should be a list"


def test_export_results(extractor, llm_config, tmp_path):
    """Test 5: Export results to file."""
    print("\n" + "=" * 80)
    print("TEST 5: EXPORT RESULTS")
    print("=" * 80)
    
    # Use pytest's tmp_path fixture for temporary directory
    output_file = tmp_path / "test_results.yaml"
    
    # Export (will use empty results if no extraction was done)
    extractor.export_results(str(output_file), format="yaml")
    
    print(f"\n✓ Results exported to: {output_file}")
    if output_file.exists():
        print(f"  File size: {output_file.stat().st_size} bytes")
    
    assert output_file.exists(), "Output file should be created"
    assert output_file.stat().st_size > 0, "Output file should not be empty"


@pytest.mark.skip(reason="Requires API key and makes actual API calls")
def test_full_analysis(extractor):
    """Test 6: Full analysis (requires API)."""
    print("\n" + "=" * 80)
    print("TEST 6: FULL ANALYSIS")
    print("=" * 80)
    
    full_analysis = extractor.run_full_analysis()
    summary = full_analysis.get('summary', {})
    
    print(f"\n✓ Full analysis complete:")
    print(f"  - Total parameters extracted: {summary.get('total_parameters_extracted', 0)}")
    print(f"  - Sections analyzed: {summary.get('sections_analyzed', 0)}")
    print(f"  - Has breaking changes: {summary.get('has_breaking_changes', False)}")
    
    assert 'summary' in full_analysis, "Should have summary key"
    assert 'extraction' in full_analysis, "Should have extraction key"
    assert 'version_comparison' in full_analysis, "Should have version_comparison key"


def test_results_directory_structure(llm_config):
    """Test 7: Verify results directory structure is created correctly."""
    print("\n" + "=" * 80)
    print("TEST 7: RESULTS DIRECTORY CONTENTS")
    print("=" * 80)
    
    results_dir = Path(llm_config.results_dir)
    
    print(f"\n✓ Results directory: {results_dir}")
    
    # Check that required subdirectories exist
    expected_subdirs = ['extractions', 'deltas', 'compliance', 'cross_references', 'logs']
    for subdir in expected_subdirs:
        subdir_path = results_dir / subdir
        print(f"  - {subdir}: {'✓' if subdir_path.exists() else '✗'}")
        assert subdir_path.exists(), f"{subdir} directory should exist"
        assert subdir_path.is_dir(), f"{subdir} should be a directory"
    
    # List files if any
    all_files = list(results_dir.glob("**/*"))
    file_count = len([f for f in all_files if f.is_file()])
    if file_count > 0:
        print(f"\n  Contains {file_count} file(s):")
        for file_path in sorted([f for f in all_files if f.is_file()]):
            rel_path = file_path.relative_to(results_dir)
            size = file_path.stat().st_size
            print(f"    - {rel_path} ({size} bytes)")
