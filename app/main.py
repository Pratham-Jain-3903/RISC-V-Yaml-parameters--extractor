

"""
Docstring for app.main

AI-assisted extraction of architectural parameters from RISC-V specifications
Develop prompts which extract the parameters from the snippets of text from the ISA Manual. Usually, usage of following words implies a parameter: "may/might/should," "optional/optionally" and "implementation defined” or “implementation specific".
Please submit the following information:
Details about the LLM(s) used (name, version, context length etc.)
Prompts: Especially how you developed and refined the prompt, dealt with model hallucinations etc.
Results formatted as a YAML file with fields for name, description, type and constraints etc.

Features:
- Automatic Cross-Section Reference Resolution
- Machine-Checkable Spec Delta Between Versions
- Multi-provider support (OpenAI, Gemini)
- Structured results storage
"""

import os
import re
import yaml
import json
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum
from difflib import SequenceMatcher

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
except ImportError:
    pass

# Project paths
PROJECT_ROOT = Path(__file__).parent.parent
MODELS_JSON_PATH = PROJECT_ROOT / "models.json"
RESULTS_DIR = PROJECT_ROOT / "results"

import logging
# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', filename='logs/app.log', filemode='a')
logger = logging.getLogger(__name__)

# =============================================================================
# CROSS-SECTION REFERENCE RESOLUTION
# =============================================================================

class ReferencePattern:
    """Patterns for detecting cross-section references in spec text."""
    
    PATTERNS = [
        # "see Section 19.3.1"
        r'(?:see|See)\s+Section\s+(\d+(?:\.\d+)*)',
        # "as defined in Section 3.2"
        r'(?:as\s+)?defined\s+in\s+Section\s+(\d+(?:\.\d+)*)',
        # "as described in Section 4.1"
        r'(?:as\s+)?described\s+in\s+Section\s+(\d+(?:\.\d+)*)',
        # "described in §4.1" or "see §4.1"
        r'(?:see|described\s+in|defined\s+in)\s+§\s*(\d+(?:\.\d+)*)',
        # "refer to Section 2.1"
        r'refer(?:s)?\s+to\s+Section\s+(\d+(?:\.\d+)*)',
        # "Section 2.1 describes"
        r'Section\s+(\d+(?:\.\d+)*)\s+(?:describes|defines|specifies)',
        # "per Section 2.1"
        r'per\s+Section\s+(\d+(?:\.\d+)*)',
        # "in accordance with Section 2.1"
        r'in\s+accordance\s+with\s+Section\s+(\d+(?:\.\d+)*)',
    ]
    
    @classmethod
    def find_references(cls, text: str) -> List[str]:
        """
        Extract all section references from text.
        
        :param text: Input text to scan for references.
        :return: List of unique section identifiers (e.g., ["19.3.1", "2.1"]).
        """
        references = set()
        for pattern in cls.PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            references.update(matches)
        return list(references)


@dataclass
class SectionContent:
    """Represents a section of the specification."""
    section_id: str
    title: Optional[str]
    text: str
    source_document: str
    references: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        """Auto-detect references in the section text."""
        self.references = ReferencePattern.find_references(self.text)


class SectionIndex:
    """
    Index of specification sections for cross-reference resolution.
    Maps section IDs to their content for quick lookup.
    """
    
    def __init__(self, source_document: str = "unknown"):
        """
        Initialize the section index.
        
        :param source_document: Name/version of the source specification document.
        """
        self.source_document = source_document
        self.sections: Dict[str, SectionContent] = {}
        self._section_pattern = re.compile(
            r'(?:^|\n)(?:Privileged\s+Spec\s+)?(\d+(?:\.\d+)*)[:\s]+(.+?)(?=(?:\n(?:Privileged\s+Spec\s+)?\d+(?:\.\d+)*[:\s])|$)',
            re.DOTALL | re.IGNORECASE
        )
    
    def add_section(self, section_id: str, text: str, title: Optional[str] = None):
        """
        Add a section to the index.
        
        :param section_id: Section identifier (e.g., "19.3.1").
        :param text: Full text content of the section.
        :param title: Optional title of the section.
        """
        self.sections[section_id] = SectionContent(
            section_id=section_id,
            title=title,
            text=text,
            source_document=self.source_document
        )
    
    def get_section(self, section_id: str) -> Optional[SectionContent]:
        """
        Retrieve a section by ID.
        
        :param section_id: Section identifier.
        :return: SectionContent if found, None otherwise.
        """
        return self.sections.get(section_id)
    
    def parse_document(self, document_text: str):
        """
        Parse a full specification document and index all sections.
        
        :param document_text: Full text of the specification document.
        """
        # Pattern to match section headers like "19.3.1:" or "Privileged Spec 19.3.1:"
        header_pattern = re.compile(
            r'(?:Privileged\s+Spec\s+)?(\d+(?:\.\d+)*)[:\s]*\n?',
            re.IGNORECASE
        )
        
        # Split document by section headers
        parts = header_pattern.split(document_text)
        
        # parts[0] is text before first section, then alternating section_id, content
        for i in range(1, len(parts) - 1, 2):
            section_id = parts[i]
            content = parts[i + 1].strip() if i + 1 < len(parts) else ""
            if content:
                self.add_section(section_id, content)
    
    def get_referenced_sections(self, section_id: str, depth: int = 2) -> List[SectionContent]:
        """
        Get all sections referenced by a given section, with recursion depth limit.
        
        :param section_id: Starting section identifier.
        :param depth: Maximum recursion depth for following references.
        :return: List of referenced SectionContent objects.
        """
        visited = set()
        result = []
        
        def _resolve(sid: str, current_depth: int):
            if current_depth <= 0 or sid in visited:
                return
            visited.add(sid)
            
            section = self.get_section(sid)
            if section:
                result.append(section)
                for ref in section.references:
                    _resolve(ref, current_depth - 1)
        
        # Start from the given section's references
        start_section = self.get_section(section_id)
        if start_section:
            for ref in start_section.references:
                _resolve(ref, depth)
        
        return result
    
    def list_sections(self) -> List[str]:
        """Return all indexed section IDs."""
        return list(self.sections.keys())


@dataclass
class LinkedConstraint:
    """Represents a constraint linked from another section."""
    source_section: str
    constraint_text: str
    normative_strength: str  # shall, must, may, etc.
    parameter_affected: str


class CrossSectionResolver:
    """
    Resolves cross-section references and links constraints to parameters.
    """
    
    NORMATIVE_KEYWORDS = {
        'shall': 'mandatory',
        'must': 'mandatory', 
        'required': 'mandatory',
        'shall not': 'prohibited',
        'must not': 'prohibited',
        'should': 'recommended',
        'should not': 'not_recommended',
        'may': 'optional',
        'optional': 'optional',
        'implementation-defined': 'implementation_defined',
        'implementation specific': 'implementation_defined',
        'implementation-specific': 'implementation_defined',
    }
    
    def __init__(self, section_index: SectionIndex, llm_config: 'LLMConfig' = None):
        """
        Initialize the resolver.
        
        :param section_index: Indexed sections of the specification.
        :param llm_config: Optional LLM configuration for extraction.
        """
        self.section_index = section_index
        self.llm_config = llm_config
        self.linked_constraints: Dict[str, List[LinkedConstraint]] = {}
    
    def detect_normative_strength(self, text: str) -> str:
        """
        Detect the normative strength of a statement.
        
        :param text: Text to analyze.
        :return: Normative strength classification.
        """
        text_lower = text.lower()
        for keyword, strength in self.NORMATIVE_KEYWORDS.items():
            if keyword in text_lower:
                return strength
        return 'descriptive'
    
    def extract_constraints_from_section(self, section: SectionContent) -> List[Dict[str, Any]]:
        """
        Extract constraint statements from a section.
        
        :param section: SectionContent to analyze.
        :return: List of extracted constraints with metadata.
        """
        constraints = []
        
        # Split into sentences
        sentences = re.split(r'(?<=[.!?])\s+', section.text)
        
        for sentence in sentences:
            strength = self.detect_normative_strength(sentence)
            
            # Only extract if it's a normative statement
            if strength in ['mandatory', 'prohibited', 'recommended']:
                constraints.append({
                    'source_section': section.section_id,
                    'text': sentence.strip(),
                    'normative_strength': strength,
                    'source_document': section.source_document
                })
        
        return constraints
    
    def resolve_references(self, base_section_id: str, base_parameters: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Resolve cross-section references and link constraints to parameters.
        
        :param base_section_id: The section ID where parameters were extracted.
        :param base_parameters: List of extracted parameters from base section.
        :return: Enhanced parameters with linked constraints.
        """
        # Get referenced sections
        referenced_sections = self.section_index.get_referenced_sections(base_section_id)
        
        # Extract constraints from referenced sections
        all_constraints = []
        for section in referenced_sections:
            constraints = self.extract_constraints_from_section(section)
            all_constraints.extend(constraints)
        
        # Link constraints to parameters
        enhanced_parameters = []
        for param in base_parameters:
            param_copy = param.copy()
            param_name = param.get('name', '').lower().replace('_', ' ')
            
            linked = []
            for constraint in all_constraints:
                # Simple matching: check if parameter name appears in constraint text
                constraint_text_lower = constraint['text'].lower()
                
                # Check for semantic overlap
                if self._has_semantic_overlap(param_name, constraint_text_lower):
                    linked.append({
                        'from_section': constraint['source_section'],
                        'constraint': constraint['text'][:200],
                        'normative_strength': constraint['normative_strength']
                    })
            
            if linked:
                if 'constraints' not in param_copy:
                    param_copy['constraints'] = {}
                param_copy['constraints']['linked_from_sections'] = linked
                # Potentially boost confidence if normative constraints found
                if any(c['normative_strength'] == 'mandatory' for c in linked):
                    param_copy['constraints']['notes'] = (
                        param_copy.get('constraints', {}).get('notes', '') +
                        f" Additional mandatory constraints from sections: {', '.join(set(c['from_section'] for c in linked))}"
                    ).strip()
            
            enhanced_parameters.append(param_copy)
        
        return {
            'parameters': enhanced_parameters,
            'referenced_sections': [s.section_id for s in referenced_sections],
            'total_constraints_found': len(all_constraints)
        }
    
    def _has_semantic_overlap(self, param_name: str, constraint_text: str) -> bool:
        """
        Check if parameter name has semantic overlap with constraint text.
        
        :param param_name: Parameter name (space-separated).
        :param constraint_text: Constraint text to check.
        :return: True if there's meaningful overlap.
        """
        # Split param name into words
        param_words = set(param_name.split())
        
        # Remove common stop words
        stop_words = {'the', 'a', 'an', 'is', 'are', 'be', 'of', 'in', 'to', 'for'}
        param_words -= stop_words
        
        # Check if any significant word appears in constraint
        for word in param_words:
            if len(word) > 2 and word in constraint_text:
                return True
        
        return False


# =============================================================================
# SPEC DELTA GENERATION
# =============================================================================

class ChangeType(Enum):
    """Types of changes between spec versions."""
    ADDED = "added"
    REMOVED = "removed"
    CONSTRAINT_ADDED = "constraint_added"
    CONSTRAINT_REMOVED = "constraint_removed"
    CONSTRAINT_TIGHTENED = "constraint_tightened"  # may → shall
    CONSTRAINT_LOOSENED = "constraint_loosened"    # shall → may
    TYPE_CHANGED = "type_changed"
    CONFIDENCE_INCREASED = "confidence_increased"
    CONFIDENCE_DECREASED = "confidence_decreased"
    DESCRIPTION_CHANGED = "description_changed"
    CLARIFIED = "clarified"
    BOUNDS_CHANGED = "bounds_changed"


@dataclass
class ParameterChange:
    """Represents a single change to a parameter between versions."""
    parameter_name: str
    change_type: ChangeType
    spec_section: Optional[str]
    old_value: Any
    new_value: Any
    details: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for YAML serialization."""
        return {
            'parameter': self.parameter_name,
            'change_type': self.change_type.value,
            'spec_section': self.spec_section,
            'old_value': self.old_value,
            'new_value': self.new_value,
            'details': self.details
        }


@dataclass
class SpecDelta:
    """Complete delta between two specification versions."""
    version_from: str
    version_to: str
    changes: List[ParameterChange] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=dict)
    
    def __post_init__(self):
        self._compute_summary()
    
    def _compute_summary(self):
        """Compute change type counts."""
        self.summary = {}
        for change in self.changes:
            change_type = change.change_type.value
            self.summary[change_type] = self.summary.get(change_type, 0) + 1
    
    def add_change(self, change: ParameterChange):
        """Add a change and update summary."""
        self.changes.append(change)
        change_type = change.change_type.value
        self.summary[change_type] = self.summary.get(change_type, 0) + 1
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'spec_delta': {
                'version_from': self.version_from,
                'version_to': self.version_to,
                'summary': self.summary,
                'total_changes': len(self.changes),
                'changes': [c.to_dict() for c in self.changes]
            }
        }
    
    def to_yaml(self) -> str:
        """Export delta as YAML string."""
        return yaml.dump(self.to_dict(), default_flow_style=False, sort_keys=False)
    
    def to_json(self) -> str:
        """Export delta as JSON string."""
        return json.dumps(self.to_dict(), indent=2)


class SpecDeltaGenerator:
    """
    Generates machine-checkable deltas between specification versions.
    """
    
    # Normative strength ordering (higher = stricter)
    NORMATIVE_ORDER = {
        'shall': 5,
        'must': 5,
        'required': 4,
        'implementation-defined': 3,
        'should': 2,
        'may': 1,
        'optional': 1,
        'descriptive': 0,
        None: 0
    }
    
    def __init__(self, old_version: str, new_version: str):
        """
        Initialize the delta generator.
        
        :param old_version: Version identifier for the old spec.
        :param new_version: Version identifier for the new spec.
        """
        self.old_version = old_version
        self.new_version = new_version
        self.delta = SpecDelta(version_from=old_version, version_to=new_version)
    
    def generate_delta(
        self, 
        old_parameters: List[Dict[str, Any]], 
        new_parameters: List[Dict[str, Any]]
    ) -> SpecDelta:
        """
        Generate a complete delta between two sets of extracted parameters.
        
        :param old_parameters: Parameters extracted from old spec version.
        :param new_parameters: Parameters extracted from new spec version.
        :return: SpecDelta object with all detected changes.
        """
        # Build lookup dictionaries by (name, section) composite key
        old_lookup = self._build_parameter_lookup(old_parameters)
        new_lookup = self._build_parameter_lookup(new_parameters)
        
        old_keys = set(old_lookup.keys())
        new_keys = set(new_lookup.keys())
        
        # Detect added parameters
        for key in new_keys - old_keys:
            param = new_lookup[key]
            self.delta.add_change(ParameterChange(
                parameter_name=param.get('name', key[0]),
                change_type=ChangeType.ADDED,
                spec_section=param.get('spec_section'),
                old_value=None,
                new_value=param,
                details={'description': param.get('description', '')}
            ))
        
        # Detect removed parameters
        for key in old_keys - new_keys:
            param = old_lookup[key]
            self.delta.add_change(ParameterChange(
                parameter_name=param.get('name', key[0]),
                change_type=ChangeType.REMOVED,
                spec_section=param.get('spec_section'),
                old_value=param,
                new_value=None,
                details={'was_description': param.get('description', '')}
            ))
        
        # Detect changes in common parameters
        for key in old_keys & new_keys:
            old_param = old_lookup[key]
            new_param = new_lookup[key]
            self._detect_parameter_changes(old_param, new_param)
        
        # Try semantic matching for unmatched parameters
        self._attempt_semantic_matching(
            [old_lookup[k] for k in old_keys - new_keys],
            [new_lookup[k] for k in new_keys - old_keys]
        )
        
        self.delta._compute_summary()
        return self.delta
    
    def _build_parameter_lookup(self, parameters: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
        """
        Build a lookup dictionary keyed by (name, spec_section).
        
        :param parameters: List of parameter dictionaries.
        :return: Dictionary mapping (name, section) to parameter.
        """
        lookup = {}
        for param in parameters:
            name = param.get('name', '')
            section = param.get('spec_section', '')
            key = (name, section or 'unknown')
            lookup[key] = param
        return lookup
    
    def _detect_parameter_changes(self, old_param: Dict[str, Any], new_param: Dict[str, Any]):
        """
        Detect all changes between two versions of the same parameter.
        
        :param old_param: Parameter from old spec.
        :param new_param: Parameter from new spec.
        """
        param_name = new_param.get('name', old_param.get('name', 'unknown'))
        spec_section = new_param.get('spec_section')
        
        # Check type change
        old_type = old_param.get('type')
        new_type = new_param.get('type')
        if old_type != new_type:
            self.delta.add_change(ParameterChange(
                parameter_name=param_name,
                change_type=ChangeType.TYPE_CHANGED,
                spec_section=spec_section,
                old_value=old_type,
                new_value=new_type,
                details={'from_type': old_type, 'to_type': new_type}
            ))
        
        # Check confidence change
        old_conf = old_param.get('confidence', 0)
        new_conf = new_param.get('confidence', 0)
        if abs(old_conf - new_conf) > 0.1:  # Significant change threshold
            change_type = ChangeType.CONFIDENCE_INCREASED if new_conf > old_conf else ChangeType.CONFIDENCE_DECREASED
            self.delta.add_change(ParameterChange(
                parameter_name=param_name,
                change_type=change_type,
                spec_section=spec_section,
                old_value=old_conf,
                new_value=new_conf,
                details={'confidence_delta': round(new_conf - old_conf, 2)}
            ))
        
        # Check constraints changes
        old_constraints = old_param.get('constraints', {})
        new_constraints = new_param.get('constraints', {})
        self._detect_constraint_changes(param_name, spec_section, old_constraints, new_constraints)
        
        # Check description semantic change
        old_desc = old_param.get('description', '')
        new_desc = new_param.get('description', '')
        if old_desc and new_desc:
            similarity = SequenceMatcher(None, old_desc.lower(), new_desc.lower()).ratio()
            if similarity < 0.8:  # Significant description change
                self.delta.add_change(ParameterChange(
                    parameter_name=param_name,
                    change_type=ChangeType.DESCRIPTION_CHANGED,
                    spec_section=spec_section,
                    old_value=old_desc,
                    new_value=new_desc,
                    details={'similarity': round(similarity, 2)}
                ))
    
    def _detect_constraint_changes(
        self, 
        param_name: str, 
        spec_section: Optional[str],
        old_constraints: Dict[str, Any], 
        new_constraints: Dict[str, Any]
    ):
        """
        Detect changes in constraints.
        
        :param param_name: Name of the parameter.
        :param spec_section: Section identifier.
        :param old_constraints: Constraints from old spec.
        :param new_constraints: Constraints from new spec.
        """
        # Check min/max bounds
        for bound in ['min', 'max']:
            old_val = old_constraints.get(bound)
            new_val = new_constraints.get(bound)
            if old_val != new_val:
                self.delta.add_change(ParameterChange(
                    parameter_name=param_name,
                    change_type=ChangeType.BOUNDS_CHANGED,
                    spec_section=spec_section,
                    old_value=old_val,
                    new_value=new_val,
                    details={'bound': bound}
                ))
        
        # Check enum values
        old_enum = set(old_constraints.get('enum') or [])
        new_enum = set(new_constraints.get('enum') or [])
        if old_enum != new_enum:
            added_vals = new_enum - old_enum
            removed_vals = old_enum - new_enum
            if added_vals or removed_vals:
                self.delta.add_change(ParameterChange(
                    parameter_name=param_name,
                    change_type=ChangeType.CONSTRAINT_ADDED if added_vals else ChangeType.CONSTRAINT_REMOVED,
                    spec_section=spec_section,
                    old_value=list(old_enum),
                    new_value=list(new_enum),
                    details={
                        'added_values': list(added_vals),
                        'removed_values': list(removed_vals)
                    }
                ))
        
        # Check linked constraints (for cross-section resolution)
        old_linked = old_constraints.get('linked_from_sections', [])
        new_linked = new_constraints.get('linked_from_sections', [])
        if len(new_linked) > len(old_linked):
            self.delta.add_change(ParameterChange(
                parameter_name=param_name,
                change_type=ChangeType.CONSTRAINT_ADDED,
                spec_section=spec_section,
                old_value=len(old_linked),
                new_value=len(new_linked),
                details={'new_constraints_from_sections': [c.get('from_section') for c in new_linked]}
            ))
    
    def _attempt_semantic_matching(
        self, 
        unmatched_old: List[Dict[str, Any]], 
        unmatched_new: List[Dict[str, Any]]
    ):
        """
        Try to match parameters by semantic similarity when keys don't match.
        
        :param unmatched_old: Parameters from old spec without direct match.
        :param unmatched_new: Parameters from new spec without direct match.
        """
        for old_param in unmatched_old:
            old_desc = old_param.get('description', '') + ' ' + old_param.get('source_excerpt', '')
            best_match = None
            best_score = 0.6  # Minimum threshold
            
            for new_param in unmatched_new:
                new_desc = new_param.get('description', '') + ' ' + new_param.get('source_excerpt', '')
                score = SequenceMatcher(None, old_desc.lower(), new_desc.lower()).ratio()
                
                if score > best_score:
                    best_score = score
                    best_match = new_param
            
            if best_match:
                # Found a semantic match - likely a rename or clarification
                self.delta.add_change(ParameterChange(
                    parameter_name=f"{old_param.get('name')} → {best_match.get('name')}",
                    change_type=ChangeType.CLARIFIED,
                    spec_section=best_match.get('spec_section'),
                    old_value=old_param.get('name'),
                    new_value=best_match.get('name'),
                    details={
                        'semantic_similarity': round(best_score, 2),
                        'likely_same_parameter': True
                    }
                ))
    
    def get_breaking_changes(self) -> List[ParameterChange]:
        """
        Get changes that would break existing implementations.
        
        :return: List of breaking changes (constraint tightening, removals).
        """
        breaking_types = {
            ChangeType.REMOVED,
            ChangeType.CONSTRAINT_TIGHTENED,
        }
        return [c for c in self.delta.changes if c.change_type in breaking_types]
    
    def get_compliance_impact(self) -> Dict[str, Any]:
        """
        Analyze the compliance impact of the delta.
        
        :return: Dictionary with compliance impact analysis.
        """
        breaking = self.get_breaking_changes()
        return {
            'has_breaking_changes': len(breaking) > 0,
            'breaking_change_count': len(breaking),
            'breaking_parameters': [c.parameter_name for c in breaking],
            'total_changes': len(self.delta.changes),
            'added_freedoms': self.delta.summary.get('added', 0) + self.delta.summary.get('constraint_loosened', 0),
            'removed_freedoms': self.delta.summary.get('removed', 0) + self.delta.summary.get('constraint_tightened', 0),
            'clarifications': self.delta.summary.get('clarified', 0)
        }


# =============================================================================
# COMPLIANCE CHECKER (Bonus: Foundation for future compliance verification)
# =============================================================================

@dataclass
class ComplianceResult:
    """Result of checking a parameter against spec constraints."""
    parameter_name: str
    compliant: bool
    declared_value: Any
    spec_constraint: Dict[str, Any]
    violations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class ComplianceChecker:
    """
    Checks declared core parameters against extracted spec constraints.
    Foundation for full compliance verification.
    """
    
    def __init__(self, spec_parameters: List[Dict[str, Any]]):
        """
        Initialize with extracted spec parameters.
        
        :param spec_parameters: Parameters extracted from specification.
        """
        self.spec_params = {p.get('name'): p for p in spec_parameters}
    
    def check_parameter(self, name: str, declared_value: Any) -> ComplianceResult:
        """
        Check if a declared parameter value is compliant with spec.
        
        :param name: Parameter name.
        :param declared_value: Value declared by the implementation.
        :return: ComplianceResult with violations/warnings.
        """
        result = ComplianceResult(
            parameter_name=name,
            compliant=True,
            declared_value=declared_value,
            spec_constraint={}
        )
        
        spec_param = self.spec_params.get(name)
        if not spec_param:
            result.warnings.append(f"Parameter '{name}' not found in spec - may be implementation extension")
            return result
        
        result.spec_constraint = spec_param.get('constraints', {})
        constraints = result.spec_constraint
        
        # Check min bound
        if constraints.get('min') is not None and declared_value is not None:
            if declared_value < constraints['min']:
                result.compliant = False
                result.violations.append(
                    f"Value {declared_value} is below minimum {constraints['min']}"
                )
        
        # Check max bound
        if constraints.get('max') is not None and declared_value is not None:
            if declared_value > constraints['max']:
                result.compliant = False
                result.violations.append(
                    f"Value {declared_value} exceeds maximum {constraints['max']}"
                )
        
        # Check enum membership
        if constraints.get('enum') and declared_value is not None:
            if declared_value not in constraints['enum']:
                result.compliant = False
                result.violations.append(
                    f"Value {declared_value} not in allowed values: {constraints['enum']}"
                )
        
        # Check linked constraints (warnings only - need cross-section context)
        linked = constraints.get('linked_from_sections', [])
        for link in linked:
            if link.get('normative_strength') == 'mandatory':
                result.warnings.append(
                    f"Check mandatory constraint from Section {link.get('from_section')}: {link.get('constraint', '')[:100]}"
                )
        
        return result
    
    def check_core_declaration(self, core_params: Dict[str, Any]) -> Dict[str, ComplianceResult]:
        """
        Check an entire core's parameter declarations.
        
        :param core_params: Dictionary of parameter_name → declared_value.
        :return: Dictionary of parameter_name → ComplianceResult.
        """
        results = {}
        for name, value in core_params.items():
            results[name] = self.check_parameter(name, value)
        
        # Check for missing mandatory parameters
        for spec_name, spec_param in self.spec_params.items():
            if spec_name not in core_params:
                # Check if it's mandatory
                cue_words = spec_param.get('cue_words', [])
                if any(w in ['shall', 'must', 'required'] for w in cue_words):
                    result = ComplianceResult(
                        parameter_name=spec_name,
                        compliant=False,
                        declared_value=None,
                        spec_constraint=spec_param.get('constraints', {}),
                        violations=[f"Mandatory parameter '{spec_name}' not declared"]
                    )
                    results[spec_name] = result
        
        return results
    
    def generate_compliance_report(self, core_params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate a full compliance report.
        
        :param core_params: Dictionary of parameter_name → declared_value.
        :return: Complete compliance report.
        """
        results = self.check_core_declaration(core_params)
        
        compliant_count = sum(1 for r in results.values() if r.compliant)
        violation_count = sum(1 for r in results.values() if not r.compliant)
        warning_count = sum(len(r.warnings) for r in results.values())
        
        return {
            'compliance_report': {
                'total_parameters_checked': len(results),
                'compliant': compliant_count,
                'non_compliant': violation_count,
                'warnings': warning_count,
                'overall_compliant': violation_count == 0,
                'details': {
                    name: {
                        'compliant': r.compliant,
                        'declared_value': r.declared_value,
                        'violations': r.violations,
                        'warnings': r.warnings
                    }
                    for name, r in results.items()
                }
            }
        }


class Snippets:
    def __init__(self):
        """
        Docstring for __init__
        
        :param self: holds the demo scripts from Coding Challenges doc which serve as source material for generating various files.
                     and for testing extraction was successful.
        """
        self.snippets = [
                            """Privileged Spec 19.3.1: 
                Caches organize copies of data into cache blocks, each of which represents a contiguous, naturally aligned power-of-two (or NAPOT) range of memory locations. A cache block is identified by any of the physical addresses corresponding to the underlying memory locations. The capacity and organization of a cache and the size of a cache block are both implementation-specific, and the execution environment provides software a means to discover information about the caches and cache blocks in a system. In the initial set of CMO extensions, the size of a cache block shall be uniform throughout the system.""",

                            """Privileged Spec 2.1: 
                "Conventional" R/W accessibility of CSRs according to address mapping 
                The standard RISC-V ISA sets aside a 12-bit encoding space (csr[11:0]) for up to 4,096 CSRs. By convention, the upper 4 bits of the CSR address (csr[11:8]) are used to encode the read and write accessibility of the CSRs according to privilege level as shown in Table 1. The top two bits (csr[11:10]) indicate whether the register is read/write (00,01, or 10) or read-only (11). The next two bits (csr[9:8]) encode the lowest privilege level that can access the CSR.""",
                        
                            """Privileged Spec 19.4.2:
                Cache Management Operations (CMO) extend the base cache model defined in Section 19.3.1. Under the CMO extensions, the cache block size shall be uniform throughout the system. This uniformity requirement ensures that software can reliably perform cache maintenance operations without needing to query different cache block sizes for different caches. See Section 19.3.1 for the base definition of cache blocks."""     
                        ]
        
        # Version tracking for delta generation
        self.spec_version = "Privileged-1.13"
        
        # Previous version snippets for delta comparison
        self.previous_version_snippets = [
                            """Privileged Spec 19.3.1: 
                Caches organize copies of data into cache blocks. A cache block is identified by any of the physical addresses corresponding to the underlying memory locations. The capacity and organization of a cache and the size of a cache block are implementation-specific."""
                        ]
        self.previous_spec_version = "Privileged-1.12"
            
        # Initialize supported output formats which are typically used in documentation & data exchange.
        self.formats = ["YAML", "JSON", "XML", "CSV", "PDF", "TXT"]

    def get_snippets(self):
        """
        Docstring for get_snippets
        
        :param self: returns the list of RISC-V specification snippets.
        :return: List of RISC-V specification snippets.
        """
        return self.snippets
    
    def build_section_index(self) -> SectionIndex:
        """
        Build a section index from the snippets for cross-reference resolution.
        
        :return: SectionIndex containing all parsed sections.
        """
        index = SectionIndex(source_document=self.spec_version)
        
        for snippet in self.snippets:
            # Parse section ID from snippet
            match = re.match(r'Privileged\s+Spec\s+(\d+(?:\.\d+)*)[:\s]', snippet, re.IGNORECASE)
            if match:
                section_id = match.group(1)
                # Extract text after section header
                text = re.sub(r'^Privileged\s+Spec\s+\d+(?:\.\d+)*[:\s]*', '', snippet, flags=re.IGNORECASE).strip()
                index.add_section(section_id, text)
        
        return index
    
    def get_previous_version_snippets(self):
        """
        Get snippets from the previous specification version for delta comparison.
        
        :return: Tuple of (version_string, list_of_snippets).
        """
        return self.previous_spec_version, self.previous_version_snippets
    
    def generate_test_files(self):
        """
        Docstring for generate_test_files
        
        :param self: generates test files in various formats using the snippets.
        :return: None
        """
        # Ensure test directory exists
        os.makedirs("test", exist_ok=True)
        
        for fmt in self.formats:
            if fmt == "YAML":
                with open("test/test_snippets.yaml", "w") as f:
                    for i, snippet in enumerate(self.snippets):
                        f.write(f"- snippet_{i+1}:\n")
                        f.write(f"    text: |\n")
                        for line in snippet.splitlines():
                            f.write(f"      {line}\n")
            elif fmt == "JSON":
                data = {f"snippet_{i+1}": {"text": snippet} for i, snippet in enumerate(self.snippets)}
                with open("test/test_snippets.json", "w") as f:
                    json.dump(data, f, indent=4)
            elif fmt == "XML":
                with open("test/test_snippets.xml", "w") as f:
                    f.write("<snippets>\n")
                    for i, snippet in enumerate(self.snippets):
                        f.write(f"  <snippet id='{i+1}'>\n")
                        f.write(f"    <text>{snippet}</text>\n")
                        f.write(f"  </snippet>\n")
                    f.write("</snippets>\n")
            elif fmt == "CSV":
                import csv
                with open("test/test_snippets.csv", "w", newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(["id", "text"])
                    for i, snippet in enumerate(self.snippets):
                        writer.writerow([i+1, snippet])
            elif fmt == "PDF":
                from fpdf import FPDF
                pdf = FPDF()
                pdf.add_page()
                pdf.set_font("Arial", size=12)
                for i, snippet in enumerate(self.snippets):
                    pdf.cell(200, 10, text=f"Snippet {i+1}:", ln=True)
                    pdf.multi_cell(0, 10, text=snippet)
                    pdf.ln()
                pdf.output("test/test_snippets.pdf")        
            
        logger.info("Test files generation completed.")
    
class LLMConfig:
    """Multi-provider LLM configuration with support for OpenAI and Gemini."""
    
    def __init__(self, name=None, provider=None, version=None, context_length=None, from_config=True):
        """
        Initialize LLM configuration.
        
        :param name: Model name/ID.
        :param provider: Provider name (openai, gemini).
        :param version: Model version.
        :param context_length: Context length.
        :param from_config: If True, load from models.json if no params provided.
        """
        # Try to load from models.json if not provided
        if from_config and name is None:
            config = self._load_from_models_json()
            if config:
                name = config.get('model_id')
                provider = config.get('provider')
                context_length = config.get('context_length')
                version = 'latest'
        
        self.name = name
        self.provider = provider.lower() if provider else 'openai'
        self.version = version or 'latest'
        self.context_length = context_length or 4096
        self.max_tokens = min(int(self.context_length * 0.75),1024)
        
        # Get API key based on provider
        if self.provider == 'openai':
            self.api_key = os.getenv('OPENAI_API_KEY')
        elif self.provider == 'gemini':
            self.api_key = os.getenv('GEMINI_API_KEY')
        else:
            self.api_key = os.getenv(f'{self.provider.upper()}_API_KEY')
        
        self.client = self._make_client()
        
        # Results management
        self.results_dir = self._setup_results_dir()
    
    def _load_from_models_json(self) -> Optional[Dict[str, Any]]:
        """Load selected model from models.json."""
        if MODELS_JSON_PATH.exists():
            with open(MODELS_JSON_PATH, 'r') as f:
                config = json.load(f)
                return config.get('selected_model')
        return None
    
    def _make_client(self):
        """Create provider-specific client."""
        if self.provider == 'openai':
            try:
                import openai
                return openai.OpenAI(api_key=self.api_key)
            except ImportError:
                logger.warning("Warning: openai package not installed")
                return None
        elif self.provider == 'gemini':
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                model_name = self.name.replace('models/', '') if self.name else 'gemini-1.5-flash'
                return genai.GenerativeModel(model_name)
            except Exception as e:
                logger.warning(f"Warning: Could not initialize Gemini client: {e}")
                return None
        return None
    
    def _setup_results_dir(self) -> Path:
        """Setup results directory for this model."""
        if not self.name:
            return RESULTS_DIR
        
        safe_model_id = self.name.replace('/', '_').replace(':', '_')
        model_dir = RESULTS_DIR / self.provider / safe_model_id
        
        subdirs = ['extractions', 'deltas', 'compliance', 'cross_references', 'logs']
        for subdir in subdirs:
            (model_dir / subdir).mkdir(parents=True, exist_ok=True)
        
        return model_dir
    
    def get_output_path(self, output_type: str, filename: str) -> Path:
        """Get path for saving output."""
        return self.results_dir / output_type / filename
    
    def extract_parameters(self, snippet: str) -> str:
        """Extract parameters using the configured provider."""
        prompt = self._build_extraction_prompt(snippet)
        
        if self.provider == 'openai':
            return self._extract_openai(prompt)
        elif self.provider == 'gemini':
            return self._extract_gemini(prompt)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")
    
    def _extract_openai(self, prompt: str) -> str:
        """Extract using OpenAI API."""
        if not self.client:
            raise RuntimeError("OpenAI client not initialized. Check API key.")
        
        response = self.client.chat.completions.create(
            model=self.name if self.name else "gpt-4o",
            messages=[
                {"role": "system", "content": "You are an ISA-aware specification analyzer."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2000,
            temperature=0.7
        )
        return response.choices[0].message.content.strip()
    
    def _extract_gemini(self, prompt: str) -> str:
        """Extract using Gemini API."""
        if not self.client:
            raise RuntimeError("Gemini client not initialized. Check API key.")
        
        response = self.client.generate_content(prompt)
        return response.text.strip()
    
    
    def save_extraction_result(self, result: str, snippet_id: str) -> Path:
        """Save extraction result to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"extraction_{snippet_id}_{timestamp}.yaml"
        output_path = self.get_output_path('extractions', filename)
        
        with open(output_path, 'w') as f:
            f.write(result)
        
        return output_path
    
    # Legacy method for backwards compatibility
    def make_client_openapi(self):
        """Legacy: creates and returns an OpenAPI client."""
        import openai
        openai.api_key = self.api_key
        return openai
    
    def _build_extraction_prompt(self, snippet):
        """
        Load extraction prompt template from config file and format it with the snippet.
        
        :param snippet: RISC-V specification snippet to analyze.
        :return: Formatted extraction prompt.
        """
        # Load prompt template from config file
        prompt_config_path = PROJECT_ROOT / "prompts" / "llm_config.txt"
        
        if not prompt_config_path.exists():
            logger.warning(f"Prompt config not found at {prompt_config_path}, using inline prompt")
            return self._get_default_prompt(snippet)
        
        try:
            with open(prompt_config_path, 'r') as f:
                prompt_template = f.read()
            
            # Format template with snippet and model metadata
            prompt = prompt_template.format(
                snippet=snippet,
                model_name=self.name,
                provider=self.provider,
                context_length=self.context_length
            )
            
            return prompt
        except Exception as e:
            logger.error(f"Error loading prompt template: {e}")
            return self._get_default_prompt(snippet)

    def _get_default_prompt(self, snippet):
        """
        Fallback default prompt if config file is not available.
        
        :param snippet: RISC-V specification snippet.
        :return: Default extraction prompt.
        """
        return f"""
                    # RISC-V Architectural Parameter Extractor

                    You are an ISA-aware specification analyzer.
                    Your task is to extract architectural and implementation-defined parameters from RISC-V specification snippets.

                    ## Output Schema (YAML)
                    ```yaml
                    lmm_meta:
                    model: {self.name}
                    provider: {self.provider}
                    context_length: {self.context_length}

                    results:
                    - name: <parameter_name>
                        source_excerpt: <exact_text_from_snippet>
                        spec_section: <section_id>
                        description: <clear_description>
                        type: <boolean|enum|integer|string|unknown>
                        constraints: {{}}
                        confidence: <0.0-1.0>
                        cue_words: []
                    ```
    """

    def _extract_yaml_block(self, text: str) -> str:
        """
        Extract pure YAML from an LLM response that may include code fences
        or surrounding prose. Prefers ```yaml ... ``` blocks if present,
        otherwise returns the original text.
        """
        if not text:
            return ""

        # Try fenced YAML: ```yaml ... ```
        start = text.find("```yaml")
        if start != -1:
            start += len("```yaml")
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        # Try generic fenced block: ``` ... ```
        start = text.find("```")
        if start != -1:
            start += len("```")
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        # No fences; return as-is
        return text.strip()

    def _parse_llm_yaml(self, text: str) -> dict:
        """
        Clean and parse the LLM response into a dict. Returns {} on failure.
        """
        cleaned = self._extract_yaml_block(text)
        try:
            parsed = yaml.safe_load(cleaned) or {}
            return parsed if isinstance(parsed, dict) else {}
        except yaml.YAMLError:
            return {}

    def extract_parameters_with_cross_reference(
        self, 
        snippet: str, 
        section_index: SectionIndex
    ) -> Dict[str, Any]:
        """
        Extract parameters with automatic cross-section reference resolution.
        
        :param snippet: RISC-V specification snippet to analyze.
        :param section_index: SectionIndex for resolving cross-references.
        :return: Enhanced extraction results with linked constraints.
        """
        # Step 1: Extract base parameters
        base_result = self.extract_parameters(snippet)

        # Parse YAML result robustly
        parsed = self._parse_llm_yaml(base_result)
        if 'results' not in parsed or not isinstance(parsed.get('results'), list):
            parsed = {'results': []}
        
        base_parameters = parsed.get('results', [])
        
        # Step 2: Detect section ID from snippet
        section_match = re.match(r'Privileged\s+Spec\s+(\d+(?:\.\d+)*)[:\s]', snippet, re.IGNORECASE)
        section_id = section_match.group(1) if section_match else None
        
        if not section_id:
            return {
                'parameters': base_parameters,
                'cross_reference_resolution': {
                    'enabled': False,
                    'reason': 'Could not determine section ID from snippet'
                }
            }
        
        # Step 3: Create resolver and resolve references
        resolver = CrossSectionResolver(section_index, self)
        resolved = resolver.resolve_references(section_id, base_parameters)
        
        # Step 4: Add metadata
        resolved['cross_reference_resolution'] = {
            'enabled': True,
            'base_section': section_id,
            'referenced_sections': resolved.get('referenced_sections', []),
            'constraints_linked': resolved.get('total_constraints_found', 0)
        }
        
        return resolved
    
    def extract_all_with_cross_reference(self, snippets: Snippets) -> Dict[str, Any]:
        """
        Extract parameters from all snippets with cross-reference resolution.
        
        :param snippets: Snippets instance containing spec text.
        :return: Complete extraction results with cross-references resolved.
        """
        # Build section index
        section_index = snippets.build_section_index()
        
        all_parameters = []
        extraction_metadata = {
            'model': self.name,
            'version': self.version,
            'context_length': self.context_length,
            'sections_indexed': section_index.list_sections()
        }
        
        for snippet in snippets.get_snippets():
            result = self.extract_parameters_with_cross_reference(snippet, section_index)
            all_parameters.extend(result.get('parameters', []))
        
        return {
            'lmm_meta': extraction_metadata,
            'results': all_parameters,
            'cross_reference_summary': {
                'total_sections': len(section_index.list_sections()),
                'total_parameters': len(all_parameters)
            }
        }
    
    def generate_spec_delta(
        self, 
        old_results: List[Dict[str, Any]], 
        new_results: List[Dict[str, Any]],
        old_version: str = "unknown-old",
        new_version: str = "unknown-new"
    ) -> SpecDelta:
        """
        Generate a machine-checkable delta between two specification versions.
        
        :param old_results: Extracted parameters from old spec version.
        :param new_results: Extracted parameters from new spec version.
        :param old_version: Version identifier for old spec.
        :param new_version: Version identifier for new spec.
        :return: SpecDelta object with all detected changes.
        """
        generator = SpecDeltaGenerator(old_version, new_version)
        return generator.generate_delta(old_results, new_results)
    
    def extract_and_compare_versions(self, snippets: Snippets) -> Dict[str, Any]:
        """
        Extract parameters from current and previous versions and generate delta.
        
        :param snippets: Snippets instance containing both current and previous version texts.
        :return: Dictionary containing both extractions and the delta.
        """
        # Extract from current version
        current_params = []
        for snippet in snippets.get_snippets():
            result = self.extract_parameters(snippet)
            try:
                parsed = yaml.safe_load(result)
                if parsed and 'results' in parsed:
                    current_params.extend(parsed['results'])
            except yaml.YAMLError:
                pass
        
        # Extract from previous version
        prev_version, prev_snippets = snippets.get_previous_version_snippets()
        previous_params = []
        for snippet in prev_snippets:
            result = self.extract_parameters(snippet)
            try:
                parsed = yaml.safe_load(result)
                if parsed and 'results' in parsed:
                    previous_params.extend(parsed['results'])
            except yaml.YAMLError:
                pass
        
        # Generate delta
        delta = self.generate_spec_delta(
            previous_params, 
            current_params,
            prev_version,
            snippets.spec_version
        )
        
        # Get compliance impact
        generator = SpecDeltaGenerator(prev_version, snippets.spec_version)
        generator.delta = delta
        compliance_impact = generator.get_compliance_impact()
        
        return {
            'current_version': {
                'version': snippets.spec_version,
                'parameters': current_params
            },
            'previous_version': {
                'version': prev_version,
                'parameters': previous_params
            },
            'delta': delta.to_dict(),
            'compliance_impact': compliance_impact
        }


# =============================================================================
# MAIN ORCHESTRATOR
# =============================================================================

class RISCVExtractor:
    """
    Main orchestrator for RISC-V parameter extraction with cross-section
    resolution and spec delta generation.
    """
    
    def __init__(self, llm_config: LLMConfig):
        """
        Initialize the extractor.
        
        :param llm_config: LLM configuration for parameter extraction.
        """
        self.llm = llm_config
        self.snippets = Snippets()
        self.section_index: Optional[SectionIndex] = None
        self.extracted_parameters: List[Dict[str, Any]] = []
    
    def load_specification(self, document_text: Optional[str] = None):
        """
        Load and index a specification document.
        
        :param document_text: Full specification text, or None to use default snippets.
        """
        if document_text:
            self.section_index = SectionIndex(source_document="loaded-document")
            self.section_index.parse_document(document_text)
        else:
            self.section_index = self.snippets.build_section_index()
    
    def extract_with_cross_references(self) -> Dict[str, Any]:
        """
        Extract all parameters with cross-section reference resolution.
        
        :return: Extraction results with resolved cross-references.
        """
        if not self.section_index:
            self.load_specification()
        
        return self.llm.extract_all_with_cross_reference(self.snippets)
    
    def compare_versions(self) -> Dict[str, Any]:
        """
        Compare current and previous specification versions.
        
        :return: Version comparison with delta.
        """
        return self.llm.extract_and_compare_versions(self.snippets)
    
    def check_compliance(self, core_params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check core parameters against extracted spec constraints.
        
        :param core_params: Dictionary of parameter_name → declared_value.
        :return: Compliance report.
        """
        if not self.extracted_parameters:
            # Extract first if not done
            result = self.extract_with_cross_references()
            self.extracted_parameters = result.get('results', [])
        
        checker = ComplianceChecker(self.extracted_parameters)
        return checker.generate_compliance_report(core_params)
    
    def export_results(self, output_path: str, format: str = "yaml"):
        """
        Export extraction results to file.
        
        :param output_path: Path to output file.
        :param format: Output format ("yaml" or "json").
        """
        if not self.extracted_parameters:
            result = self.extract_with_cross_references()
            self.extracted_parameters = result.get('results', [])
        
        output_data = {
            'lmm_meta': {
                'model': self.llm.name,
                'version': self.llm.version,
                'context_length': self.llm.context_length
            },
            'results': self.extracted_parameters
        }
        
        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        
        with open(output_path, 'w') as f:
            if format.lower() == "yaml":
                yaml.dump(output_data, f, default_flow_style=False, sort_keys=False)
            else:
                json.dump(output_data, f, indent=2)
    
    def run_full_analysis(self) -> Dict[str, Any]:
        """
        Run complete analysis including extraction, cross-references, and version delta.
        
        :return: Complete analysis results.
        """
        # Step 1: Extract with cross-references
        extraction_result = self.extract_with_cross_references()
        self.extracted_parameters = extraction_result.get('results', [])
        
        # Step 2: Generate version delta
        version_comparison = self.compare_versions()
        
        return {
            'extraction': extraction_result,
            'version_comparison': version_comparison,
            'summary': {
                'total_parameters_extracted': len(self.extracted_parameters),
                'sections_analyzed': len(self.section_index.list_sections()) if self.section_index else 0,
                'has_breaking_changes': version_comparison.get('compliance_impact', {}).get('has_breaking_changes', False)
            }
        }


# =============================================================================
# EXAMPLE USAGE & DEMO
# =============================================================================

def demo_cross_section_resolution():
    """
    Demonstrate cross-section reference resolution.
    """
    logger.info("=" * 60)
    logger.info("DEMO: Cross-Section Reference Resolution")
    logger.info("=" * 60)
    
    snippets = Snippets()
    section_index = snippets.build_section_index()
    
    logger.info(f"\nIndexed {len(section_index.list_sections())} sections:")
    for sid in section_index.list_sections():
        section = section_index.get_section(sid)
        refs = section.references if section else []
        logger.info(f"  - Section {sid}")
        if refs:
            logger.info(f"    References: {', '.join(refs)}")
    
    # Show cross-reference resolution for section 19.4.2
    logger.info("\n--- Resolving references from Section 19.4.2 ---")
    referenced = section_index.get_referenced_sections("19.4.2")
    for ref_section in referenced:
        logger.info(f"  Found: Section {ref_section.section_id}")
        logger.info(f"  Text preview: {ref_section.text[:100]}...")
    
    # Extract constraints from referenced sections
    resolver = CrossSectionResolver(section_index)
    section_19_4_2 = section_index.get_section("19.4.2")
    if section_19_4_2:
        constraints = resolver.extract_constraints_from_section(section_19_4_2)
        logger.info(f"\n  Constraints extracted from 19.4.2:")
        for c in constraints:
            logger.info(f"    - [{c['normative_strength']}] {c['text'][:80]}...")
    
    logger.info("")

def demo_spec_delta():
    """
    Demonstrate spec delta generation between versions.
    """
    logger.info("=" * 60)
    logger.info("DEMO: Spec Delta Generation")
    logger.info("=" * 60)
    
    # Simulated old version parameters
    old_params = [
        {
            'name': 'cache_block_size',
            'spec_section': '19.3.1',
            'description': 'Size of a cache block is implementation-specific.',
            'type': 'unknown',
            'confidence': 0.85,
            'constraints': {},
            'cue_words': ['implementation-specific']
        }
    ]
    
    # Simulated new version parameters (with added constraint)
    new_params = [
        {
            'name': 'cache_block_size',
            'spec_section': '19.3.1',
            'description': 'Size of a cache block is implementation-specific, but shall be uniform under CMO.',
            'type': 'integer',
            'confidence': 0.90,
            'constraints': {
                'notes': 'Shall be uniform throughout system under CMO extensions'
            },
            'cue_words': ['implementation-specific', 'shall']
        },
        {
            'name': 'cache_block_size_uniform',
            'spec_section': '19.4.2',
            'description': 'Under CMO extensions, cache block size shall be uniform throughout the system.',
            'type': 'boolean',
            'default': True,
            'confidence': 0.95,
            'constraints': {},
            'cue_words': ['shall']
        }
    ]
    
    # Generate delta
    generator = SpecDeltaGenerator("Privileged-1.12", "Privileged-1.13")
    delta = generator.generate_delta(old_params, new_params)
    
    logger.info(f"\nDelta from {delta.version_from} to {delta.version_to}:")
    logger.info(f"  Total changes: {len(delta.changes)}")
    logger.info(f"  Summary: {delta.summary}")
    
    logger.info("\n  Changes:")
    for change in delta.changes:
        logger.info(f"    - {change.parameter_name}: {change.change_type.value}")
        if change.details:
            logger.info(f"      Details: {change.details}")
    
    # Compliance impact
    impact = generator.get_compliance_impact()
    logger.info(f"\n  Compliance Impact:")
    logger.info(f"    Has breaking changes: {impact['has_breaking_changes']}")
    logger.info(f"    Added freedoms: {impact['added_freedoms']}")
    logger.info(f"    Removed freedoms: {impact['removed_freedoms']}")
    
    # Export to YAML
    logger.info("\n  Delta YAML output:")
    logger.info(delta.to_yaml())


def demo_compliance_check():
    """
    Demonstrate compliance checking against spec constraints.
    """
    logger.info("=" * 60)
    logger.info("DEMO: Compliance Checking")
    logger.info("=" * 60)
    
    # Spec parameters with constraints
    spec_params = [
        {
            'name': 'cache_block_size',
            'type': 'integer',
            'constraints': {
                'min': 16,
                'max': 4096,
                'notes': 'Must be power of two'
            },
            'cue_words': ['implementation-specific']
        },
        {
            'name': 'csr_encoding_bits',
            'type': 'integer',
            'constraints': {
                'min': 12,
                'max': 12,
                'enum': [12]
            },
            'cue_words': ['shall']
        }
    ]
    
    checker = ComplianceChecker(spec_params)
    
    # Test with compliant core
    compliant_core = {
        'cache_block_size': 64,
        'csr_encoding_bits': 12
    }
    
    logger.info("\n--- Checking compliant core ---")
    report = checker.generate_compliance_report(compliant_core)
    logger.info(f"  Overall compliant: {report['compliance_report']['overall_compliant']}")
    logger.info(f"  Parameters checked: {report['compliance_report']['total_parameters_checked']}")
    
    # Test with non-compliant core
    non_compliant_core = {
        'cache_block_size': 8,  # Below minimum
        'csr_encoding_bits': 16  # Wrong value
    }
    
    logger.info("\n--- Checking non-compliant core ---")
    report = checker.generate_compliance_report(non_compliant_core)
    logger.info(f"  Overall compliant: {report['compliance_report']['overall_compliant']}")
    logger.info(f"  Violations: {report['compliance_report']['non_compliant']}")
    
    for name, details in report['compliance_report']['details'].items():
        if not details['compliant']:
            logger.info(f"    {name}:")
            for v in details['violations']:
                logger.info(f"      - {v}")
    
    logger.info("")

def main():
    """
    Main entry point demonstrating all features.
    """
    logger.info("\n" + "=" * 60)
    logger.info("RISC-V LLM Parameter Extractor")
    logger.info("With Cross-Section Resolution & Spec Delta Generation")
    logger.info("=" * 60 + "\n")
    
    # Run demos (these don't require LLM API)
    # demo_cross_section_resolution()
    # demo_spec_delta()
    # demo_compliance_check()
    
    # Example of full usage with LLM (requires API key)
    logger.info("=" * 60)
    logger.info("Full Usage Example (requires OPENAI_API_KEY)")
    logger.info("=" * 60)
    # logger.info("""
    # Initialize LLM config
    llm = LLMConfig(
        name="gpt-4",
        provider="openai",
        version="latest",
        context_length=8192
    )
    
    # Create extractor
    extractor = RISCVExtractor(llm)
    
    # Run full analysis
    results = extractor.run_full_analysis()
    
    # Export results
    extractor.export_results("output/parameters.yaml", format="yaml")
    
    # Check compliance
    core_params = {
        'cache_block_size': 64,
        'cache_block_size_uniform': True
    }
    compliance = extractor.check_compliance(core_params)
    print(compliance)
    # """)


if __name__ == "__main__":
    main()