"""
Unit tests for individual components of the RISC-V LLM Extractor.
"""

import pytest
from pathlib import Path

from app.main import (
    ReferencePattern,
    SectionContent,
    SectionIndex,
    ChangeType,
    ParameterChange,
    SpecDelta,
    SpecDeltaGenerator
)


class TestReferencePattern:
    """Test reference pattern detection."""
    
    def test_find_references_simple(self):
        """Test finding simple section references."""
        text = "See Section 19.3.1 for more details."
        refs = ReferencePattern.find_references(text)
        assert "19.3.1" in refs
    
    def test_find_references_multiple(self):
        """Test finding multiple references."""
        text = "Defined in Section 2.1 and described in Section 3.2."
        refs = ReferencePattern.find_references(text)
        assert "2.1" in refs
        assert "3.2" in refs
    
    def test_find_references_section_symbol(self):
        """Test finding references with § symbol."""
        text = "See §4.1 for details."
        refs = ReferencePattern.find_references(text)
        assert "4.1" in refs
    
    def test_find_references_none(self):
        """Test text without references."""
        text = "This text has no section references."
        refs = ReferencePattern.find_references(text)
        assert len(refs) == 0


class TestSectionIndex:
    """Test section indexing."""
    
    def test_add_and_get_section(self):
        """Test adding and retrieving sections."""
        index = SectionIndex("test-spec-v1.0")
        index.add_section("1.2.3", "Test content", "Test Title")
        
        section = index.get_section("1.2.3")
        assert section is not None
        assert section.section_id == "1.2.3"
        assert section.text == "Test content"
        assert section.title == "Test Title"
    
    def test_list_sections(self):
        """Test listing all sections."""
        index = SectionIndex("test-spec-v1.0")
        index.add_section("1.1", "Content 1")
        index.add_section("1.2", "Content 2")
        index.add_section("2.1", "Content 3")
        
        sections = index.list_sections()
        assert len(sections) == 3
        assert "1.1" in sections
        assert "1.2" in sections
        assert "2.1" in sections
    
    def test_get_referenced_sections(self):
        """Test getting referenced sections."""
        index = SectionIndex("test-spec-v1.0")
        index.add_section("1.1", "Base section")
        index.add_section("2.1", "See Section 1.1 for details.")
        index.add_section("3.1", "Normal section")
        
        referenced = index.get_referenced_sections("2.1")
        assert len(referenced) == 1
        assert referenced[0].section_id == "1.1"


class TestSpecDelta:
    """Test spec delta generation."""
    
    def test_spec_delta_initialization(self):
        """Test SpecDelta initialization."""
        delta = SpecDelta(version_from="v1.0", version_to="v2.0")
        assert delta.version_from == "v1.0"
        assert delta.version_to == "v2.0"
        assert len(delta.changes) == 0
        assert len(delta.summary) == 0
    
    def test_add_change(self):
        """Test adding changes to delta."""
        delta = SpecDelta(version_from="v1.0", version_to="v2.0")
        
        change = ParameterChange(
            parameter_name="test_param",
            change_type=ChangeType.ADDED,
            spec_section="1.1",
            old_value=None,
            new_value="new"
        )
        
        delta.add_change(change)
        assert len(delta.changes) == 1
        assert delta.summary.get('added') == 1
    
    def test_to_dict(self):
        """Test converting delta to dictionary."""
        delta = SpecDelta(version_from="v1.0", version_to="v2.0")
        
        change = ParameterChange(
            parameter_name="test_param",
            change_type=ChangeType.ADDED,
            spec_section="1.1",
            old_value=None,
            new_value="new"
        )
        delta.add_change(change)
        
        delta_dict = delta.to_dict()
        assert 'spec_delta' in delta_dict
        assert delta_dict['spec_delta']['version_from'] == "v1.0"
        assert delta_dict['spec_delta']['version_to'] == "v2.0"
        assert delta_dict['spec_delta']['total_changes'] == 1


class TestSpecDeltaGenerator:
    """Test spec delta generator."""
    
    def test_detect_added_parameter(self):
        """Test detecting added parameters."""
        old_params = []
        new_params = [
            {
                'name': 'new_param',
                'spec_section': '1.1',
                'type': 'integer',
                'confidence': 0.9
            }
        ]
        
        generator = SpecDeltaGenerator("v1.0", "v2.0")
        delta = generator.generate_delta(old_params, new_params)
        
        assert len(delta.changes) == 1
        assert delta.changes[0].change_type == ChangeType.ADDED
        assert delta.changes[0].parameter_name == 'new_param'
    
    def test_detect_removed_parameter(self):
        """Test detecting removed parameters."""
        old_params = [
            {
                'name': 'old_param',
                'spec_section': '1.1',
                'type': 'integer',
                'confidence': 0.9
            }
        ]
        new_params = []
        
        generator = SpecDeltaGenerator("v1.0", "v2.0")
        delta = generator.generate_delta(old_params, new_params)
        
        assert len(delta.changes) == 1
        assert delta.changes[0].change_type == ChangeType.REMOVED
        assert delta.changes[0].parameter_name == 'old_param'
    
    def test_detect_type_change(self):
        """Test detecting type changes."""
        old_params = [
            {
                'name': 'param',
                'spec_section': '1.1',
                'type': 'unknown',
                'confidence': 0.8
            }
        ]
        new_params = [
            {
                'name': 'param',
                'spec_section': '1.1',
                'type': 'integer',
                'confidence': 0.9
            }
        ]
        
        generator = SpecDeltaGenerator("v1.0", "v2.0")
        delta = generator.generate_delta(old_params, new_params)
        
        # Should detect type change
        type_changes = [c for c in delta.changes if c.change_type == ChangeType.TYPE_CHANGED]
        assert len(type_changes) == 1
        assert type_changes[0].old_value == 'unknown'
        assert type_changes[0].new_value == 'integer'
    
    def test_get_breaking_changes(self):
        """Test identifying breaking changes."""
        old_params = [
            {
                'name': 'removed_param',
                'spec_section': '1.1',
                'type': 'integer',
                'confidence': 0.9
            }
        ]
        new_params = []
        
        generator = SpecDeltaGenerator("v1.0", "v2.0")
        delta = generator.generate_delta(old_params, new_params)
        
        breaking = generator.get_breaking_changes()
        assert len(breaking) == 1
        assert breaking[0].change_type == ChangeType.REMOVED
