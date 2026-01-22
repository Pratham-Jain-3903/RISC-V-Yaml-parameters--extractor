# RISC-V-Yaml-parameters--extractor
see repo at https://github.com/Pratham-Jain-3903/RISC-V-Yaml-parameters--extractor.git 

Based on the takeaway assessment at https://docs.google.com/document/dIbOHtC-BbKbRd_3a6rB_8158IF9iR7Pi/edit , for the AI‑assisted extraction of architectural parameters from RISC‑V specifications under the Linux Foundation mentorship, we adopted a pragmatic approach. Starting with OOP‑based modeling, I combined this with prompt engineering strategies sourced from communities like /promptengineering and r/ChatGPTPromptGenius. The crafted prompt emphasized implementation choices rather than mere descriptions, ensuring that parameters were separated from their constraints, each reference was traceable back to the specification, and uncertainty was explicitly flagged.

The outputs were organized into clean YAML files stored in results folders, covering four widely used LLMs from Google and OpenAI. This structure made it easier to compare consistency across models and highlight divergences in interpretation.

To validate the robustness of the pipeline, I incorporated pytest for automated checks


I also considered these edge cases:

### 1. Mixed Definitions and Rules

Specs often combine definitions, options, and requirements in one paragraph.

**Example:**
> "The cache block size is implementation-specific. Under CMO extensions, it must be uniform throughout the system."

**Our approach:**
Extracts `cache_block_size` as a parameter and `cache_block_size_uniform` as a constraint, then links them. This tells tools what's configurable versus what's mandatory.

**Why it matters:**
A core generator can catch invalid configurations, like allowing different block sizes when CMO requires uniformity.

---

### 2. Capability Guarantees

Sometimes specs guarantee a capability exists without defining its mechanism.

**Example:**
> "The execution environment provides software a means to discover cache parameters."

**Our approach:**
Models this as a boolean capability (`cache_discoverability: true`).

**Why it matters:**
OS tools know the feature exists, while hardware tools don't have to invent fake implementation details.

---

### 3. Repeated Rules

The same rule often appears in multiple sections.

**Example:**
CSR address encoding appears in both section 2.1 and section 2.2.9.

**Our approach:**
Extracts identical parameters and reports them as having no actual difference.

**Why it matters:**
Reviewers see which sections are just explanatory, and tools avoid counting the same rule twice.

---

### 4. Cross-Reference Constraints

A parameter declared in one place gets restricted later.

**Example:**
Section 19.3.1 says cache block size is implementation-specific. Section 19.4.x says under CMO, it must be uniform.

**Our approach:**
Extracts both statements and links the constraint to the parameter during post-processing.

**Why it matters:**
Prevents missing important restrictions and enables proper compliance checking.

---

### 5. Changing Requirements

Specifications evolve—what was optional can become mandatory.

**Example:**
Version 1.12: "Cache block size may be uniform."
Version 1.13: "Cache block size shall be uniform."

**Our approach:**
Tracks normative strength and flags when constraints tighten.

**Why it matters:**
Implementers immediately see what behavior must change, and CI systems can catch outdated configurations.

---

### 6. Unknown Implementation Details

Specs often leave implementation choices completely open.

**Example:**
> "Organization of a cache is implementation-specific."

**Our approach:**
Sets parameter type to `unknown` and leaves constraints empty, while lowering confidence scores.

**Why it matters:**
Reviewers see the uncertainty explicitly, and the system doesn't invent details that aren't in the spec.

---

## What We're Not Doing

* Inferring undocumented behavior
* Replacing the official ISA specification
* Generating speculative APIs

---

## Example Output

```
lmm_meta:
  model: gpt-4.1-nano
  version: latest
  context_length: 8192
results:
- name: cache_block_size
  source_excerpt: The capacity and organization of a cache and the size of a cache
    block are both implementation-specific
  spec_section: 19.3.1
  description: Size of a cache block, implementation-specific, representing contiguous
    memory range.
  type: integer
  default: null
  constraints:
    min: null
    max: null
    enum: null
  notes: Implementation-defined parameter for cache block size, no explicit bounds
    provided.
  cue_words:
  - implementation-specific
  confidence: 0.75
  rationale: The text explicitly states that the cache block size is implementation-specific,
    with no bounds or default values specified.
- name: cache_capacity
  source_excerpt: The capacity and organization of a cache ... are both implementation-specific
  spec_section: 19.3.1
  description: Cache capacity, implementation-specific, representing total size of
    cache.
  type: integer
  default: null
  constraints:
    min: null
    max: null
    enum: null
  notes: Implementation-defined total cache size, no explicit bounds provided.
  cue_words:
  - implementation-specific
  confidence: 0.75
  rationale: Explicitly described as implementation-specific with no explicit size
    bounds.
- name: cache_organization
  source_excerpt: The capacity and organization of a cache ...
  spec_section: 19.3.1
  description: Cache organization, implementation-specific, including structure and
    layout.
  type: string
  default: null
  constraints:
    min: null
    max: null
    enum: null
  notes: Implementation-defined cache organization details.
  cue_words:
  - implementation-specific
  confidence: 0.75
  rationale: Described as implementation-specific, with no details given, hence a
    general string with unknown specifics.
- name: cache_block_range_type
  source_excerpt: each of which represents a contiguous, naturally aligned power-of-two
    (or NAPOT) range
  spec_section: 19.3.1
  description: Range representation type for cache blocks, either power-of-two or
    NAPOT.
  type: enum
  default: null
  constraints:
    min: null
    max: null
    enum:
    - power-of-two
    - NAPOT
  notes: Enumeration specifying the range representation method.
  cue_words:
  - power-of-two
  - NAPOT
  confidence: 1.0
  rationale: Explicitly states the range types as 'power-of-two' or 'NAPOT', indicating
    an enum parameter.
- name: csr_address_space_bits
  source_excerpt: The standard RISC-V ISA sets aside a 12-bit encoding space (csr[11:0])
    for up to 4,096 CSRs.
  spec_section: null
  description: Number of bits in the CSR address space, defining the total addressable
    CSR range.
  type: integer
  default: 12
  constraints:
    min: 1
    max: 32
  enum: null
  pattern: null
  notes: Explicitly specified as 12 bits in the snippet.
  cue_words:
  - sets aside
  - 12-bit encoding space
  confidence: 1.0
  rationale: The snippet explicitly states a 12-bit encoding space for CSRs, defining
    the address width.
- name: csr_count
  source_excerpt: The standard RISC-V ISA sets aside a 12-bit encoding space (csr[11:0])
    for up to 4,096 CSRs.
  spec_section: null
  description: Maximum number of CSRs supported based on address space size.
  type: integer
  default: 4096
  constraints:
    min: 1
    max: 4096
  enum: null
  pattern: null
  notes: Derived from the address space size; explicitly mentions 4096 CSRs.
  cue_words:
  - sets aside
  - 12-bit encoding space
  confidence: 1.0
  rationale: Explicitly derived from the 12-bit address space, which can encode up
    to 4096 CSRs.
- name: csr_address_encoding_bits
  source_excerpt: The upper 4 bits of the CSR address (csr[11:8]) are used to encode
    accessibility according to privilege level.
  spec_section: null
  description: Number of bits used to encode privilege-level accessibility in CSR
    address.
  type: integer
  default: 4
  constraints:
    min: 1
    max: 4
  enum: null
  pattern: null
  notes: Explicitly states upper 4 bits (csr[11:8]) used for privilege encoding.
  cue_words:
  - upper 4 bits
  - encode
  confidence: 1.0
  rationale: The snippet explicitly states that bits 11-8 (4 bits) are used for this
    purpose.
- name: csr_read_accessibility_encoding
  source_excerpt: The top two bits (csr[11:10]) indicate whether the register is read/write
    (00,01, or 10) or read-only (11).
  spec_section: null
  description: Encoding of read/write accessibility via the top two bits of CSR address.
  type: enum
  default: null
  constraints:
    min: null
    max: null
  enum:
  - read/write
  - read-only
  pattern: null
  notes: Explicitly states bits 11 and 10 encode access rights.
  cue_words:
  - top two bits
  - indicate
  confidence: 1.0
  rationale: The description specifies bits 11 and 10 as the access indicator with
    explicit values for read/write and read-only.
- name: csr_access_level_encoding
  source_excerpt: The next two bits (csr[9:8]) encode the lowest privilege level that
    can access the CSR.
  spec_section: null
  description: Encoding of privilege level required to access the CSR via bits 9 and
    8.
  type: enum
  default: null
  constraints:
    min: null
    max: null
  enum: null
  pattern: null
  notes: Explicitly states bits 9 and 8 encode the privilege level.
  cue_words:
  - next two bits
  - encode
  confidence: 1.0
  rationale: The snippet explicitly states bits 9 and 8 encode the privilege level.
- name: csr_privilege_levels
  source_excerpt: The bits (csr[9:8]) encode the lowest privilege level that can access
    the CSR.
  spec_section: null
  description: Privilege levels permitted for CSR access, as encoded in bits 9 and
    8.
  type: list
  default: null
  constraints:
    min: null
    max: null
  enum: null
  pattern: null
  notes: Encoding of privilege levels; actual privilege levels not explicitly enumerated
    here.
  cue_words:
  - encode
  - privilege level
  confidence: 0.8
  rationale: While explicitly states encoding, the specific privilege levels (e.g.,
    user, supervisor) are not detailed, leading to slightly lower confidence.

```
