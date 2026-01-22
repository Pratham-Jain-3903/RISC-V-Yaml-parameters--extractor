"""
Multi-model extraction runner.

Runs the RISC-V parameter extraction pipeline for multiple models defined in models.json.
"""

import json
import logging
from pathlib import Path
from main import LLMConfig, RISCVExtractor, Snippets

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent
MODELS_JSON_PATH = PROJECT_ROOT / "models.json"


def load_models_config():
    """Load all available models from models.json."""
    if not MODELS_JSON_PATH.exists():
        logger.error(f"models.json not found at {MODELS_JSON_PATH}")
        return None
    
    with open(MODELS_JSON_PATH, 'r') as f:
        return json.load(f)


def extract_models_to_run(config):
    """
    Extract list of (provider, model_id, model_name, context_length) tuples from config.
    
    :param config: Loaded models.json config
    :return: List of (provider, model_id, model_name, context_length) tuples
    """
    models_to_run = []
    
    for provider_name, provider_data in config.get('providers', {}).items():
        if not provider_data.get('available', False):
            logger.info(f"Skipping {provider_name} - not available")
            continue
        
        models = provider_data.get('models', [])
        for model in models:
            models_to_run.append({
                'provider': provider_name,
                'id': model.get('id'),
                'name': model.get('name'),
                'context_length': model.get('context_length', 4096)
            })
    
    return models_to_run


def run_extraction_for_model(provider, model_id, model_name, context_length):
    """
    Run extraction pipeline for a single model.
    
    :param provider: Provider name (openai, gemini)
    :param model_id: Model ID from models.json
    :param model_name: Model display name
    :param context_length: Context length of the model
    """
    logger.info("=" * 80)
    logger.info(f"Running extraction for {provider.upper()}: {model_name}")
    logger.info("=" * 80)
    
    try:
        # Initialize LLM config
        llm = LLMConfig(
            name=model_id,
            provider=provider,
            context_length=context_length,
            from_config=False  # Don't load from models.json, use params directly
        )
        
        # Create extractor
        extractor = RISCVExtractor(llm)
        
        # Load specification
        extractor.load_specification()
        logger.info(f"✓ Loaded specification")
        
        # Extract parameters with cross-references
        logger.info(f"→ Extracting parameters with cross-section resolution...")
        results = extractor.extract_with_cross_references()
        logger.info(f"✓ Extracted {len(results.get('results', []))} parameters")
        
        # Export results
        output_dir = PROJECT_ROOT / "results" / provider / model_id.replace('/', '_').replace(':', '_')
        output_dir.mkdir(parents=True, exist_ok=True)
        
        output_file = output_dir / "extraction_results.yaml"
        extractor.extracted_parameters = results.get('results', [])
        extractor.export_results(str(output_file), format="yaml")
        logger.info(f"✓ Results exported to {output_file}")
        
        # Generate spec delta
        logger.info(f"→ Generating spec delta...")
        version_comparison = extractor.compare_versions()
        compliance_impact = version_comparison.get('compliance_impact', {})
        
        if compliance_impact.get('has_breaking_changes'):
            logger.warning(f"⚠ Breaking changes detected: {compliance_impact.get('breaking_change_count')} changes")
        else:
            logger.info(f"✓ No breaking changes")
        
        logger.info(f"  - Added freedoms: {compliance_impact.get('added_freedoms', 0)}")
        logger.info(f"  - Removed freedoms: {compliance_impact.get('removed_freedoms', 0)}")
        
        logger.info(f"✓ {provider.upper()}: {model_name} - COMPLETED")
        return True
        
    except Exception as e:
        logger.error(f"✗ {provider.upper()}: {model_name} - FAILED")
        logger.error(f"  Error: {str(e)}")
        return False


def main():
    """
    Main entry point - run extraction for all configured models.
    """
    logger.info("\n" + "=" * 80)
    logger.info("RISC-V Parameter Extraction - Multi-Model Runner")
    logger.info("=" * 80 + "\n")
    
    # Load models configuration
    config = load_models_config()
    if not config:
        logger.error("Failed to load models configuration")
        return
    
    # Get models to run
    models = extract_models_to_run(config)
    if not models:
        logger.error("No models configured to run")
        return
    
    logger.info(f"Found {len(models)} models to process:\n")
    for model in models:
        logger.info(f"  • {model['provider'].upper()}: {model['name']} ({model['context_length']} tokens)")
    
    logger.info("\n" + "-" * 80 + "\n")
    
    # Run extraction for each model
    results = {}
    for model in models:
        success = run_extraction_for_model(
            model['provider'],
            model['id'],
            model['name'],
            model['context_length']
        )
        results[f"{model['provider']}:{model['id']}"] = success
        print()  # Empty line separator
    
    # Summary
    logger.info("=" * 80)
    logger.info("SUMMARY")
    logger.info("=" * 80)
    
    successful = sum(1 for v in results.values() if v)
    failed = len(results) - successful
    
    logger.info(f"✓ Successful: {successful}/{len(results)}")
    logger.info(f"✗ Failed: {failed}/{len(results)}")
    
    if failed > 0:
        logger.info("\nFailed models:")
        for model_name, success in results.items():
            if not success:
                logger.info(f"  - {model_name}")
    
    logger.info("\n" + "=" * 80)


if __name__ == "__main__":
    main()
