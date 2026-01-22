"""
Model Discovery and Selection Script for RISC-V LLM Extractor

This script discovers available models from configured providers (OpenAI, Gemini),
allows user selection, and saves the configuration to models.json.
"""

import os
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime

# Load environment variables from .env file
from dotenv import load_dotenv
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s' , filename='logs/model_discovery.log')
logger = logging.getLogger(__name__)


# Provider SDK imports
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    logger.warning("openai package not installed. Run: pip install openai")

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    logger.warning("google-generativeai package not installed. Run: pip install google-generativeai")


# =============================================================================
# CONFIGURATION
# =============================================================================

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent
MODELS_JSON_PATH = PROJECT_ROOT / "all_models.json"
RESULTS_DIR = PROJECT_ROOT / "results"
ENV_PATH = PROJECT_ROOT / ".env"


@dataclass
class ModelInfo:
    """Information about a single model."""
    id: str
    name: str
    provider: str
    context_length: Optional[int] = None
    description: Optional[str] = None
    supports_chat: bool = True
    supports_completion: bool = False
    input_token_limit: Optional[int] = None
    output_token_limit: Optional[int] = None


@dataclass 
class ProviderConfig:
    """Configuration for a provider."""
    name: str
    api_key_env: str
    api_key: Optional[str] = None
    available: bool = False
    models: List[ModelInfo] = None
    
    def __post_init__(self):
        if self.models is None:
            self.models = []


# =============================================================================
# MODEL DISCOVERY
# =============================================================================

class ModelDiscovery:
    """Discovers available models from configured providers."""
    
    def __init__(self):
        """Initialize model discovery with environment variables."""
        load_dotenv(ENV_PATH)
        
        self.providers: Dict[str, ProviderConfig] = {
            'openai': ProviderConfig(
                name='OpenAI',
                api_key_env='OPENAI_API_KEY',
                api_key=os.getenv('OPENAI_API_KEY'),
                available=OPENAI_AVAILABLE and bool(os.getenv('OPENAI_API_KEY'))
            ),
            'gemini': ProviderConfig(
                name='Google Gemini',
                api_key_env='GEMINI_API_KEY',
                api_key=os.getenv('GEMINI_API_KEY'),
                available=GEMINI_AVAILABLE and bool(os.getenv('GEMINI_API_KEY'))
            )
        }
        
        self.discovered_models: Dict[str, List[ModelInfo]] = {}
    
    def discover_openai_models(self) -> List[ModelInfo]:
        """
        Discover available OpenAI models.
        
        :return: List of available OpenAI models.
        """
        models = []
        provider = self.providers['openai']
        
        if not provider.available:
            logger.warning("OpenAI: Not available (missing API key or package)")
            return models
        
        try:
            client = openai.OpenAI(api_key=provider.api_key)
            response = client.models.list()
            
            # Filter for relevant models (GPT models for text generation)
            relevant_prefixes = ('gpt-4', 'gpt-3.5', 'o1', 'o3')
            
            for model in response.data:
                if any(model.id.startswith(prefix) for prefix in relevant_prefixes):
                    # Determine context length based on model name
                    context_length = self._estimate_openai_context(model.id)
                    
                    models.append(ModelInfo(
                        id=model.id,
                        name=model.id,
                        provider='openai',
                        context_length=context_length,
                        description=f"OpenAI {model.id}",
                        supports_chat=True,
                        supports_completion='instruct' in model.id.lower()
                    ))
            
            # Sort by model name
            models.sort(key=lambda m: m.id)
            logger.info(f"OpenAI: Discovered {len(models)} models")
            
        except Exception as e:
            logger.error(f"OpenAI: Error discovering models - {e}")
        
        return models
    
    def _estimate_openai_context(self, model_id: str) -> int:
        """Estimate context length for OpenAI models."""
        if 'gpt-4o' in model_id:
            return 128000
        elif 'gpt-4-turbo' in model_id or 'gpt-4-1106' in model_id:
            return 128000
        elif 'gpt-4-32k' in model_id:
            return 32768
        elif 'gpt-4' in model_id:
            return 8192
        elif 'gpt-3.5-turbo-16k' in model_id:
            return 16384
        elif 'gpt-3.5' in model_id:
            return 4096
        elif 'o1' in model_id or 'o3' in model_id:
            return 128000
        return 4096
    
    def discover_gemini_models(self) -> List[ModelInfo]:
        """
        Discover available Google Gemini models.
        
        :return: List of available Gemini models.
        """
        models = []
        provider = self.providers['gemini']
        
        if not provider.available:
            logger.warning("Gemini: Not available (missing API key or package)")
            return models
        
        try:
            genai.configure(api_key=provider.api_key)
            
            # List available models
            for model in genai.list_models():
                # Filter for generative models
                if 'generateContent' in model.supported_generation_methods:
                    model_info = ModelInfo(
                        id=model.name,
                        name=model.display_name or model.name,
                        provider='gemini',
                        context_length=model.input_token_limit if hasattr(model, 'input_token_limit') else None,
                        description=model.description if hasattr(model, 'description') else None,
                        supports_chat=True,
                        input_token_limit=model.input_token_limit if hasattr(model, 'input_token_limit') else None,
                        output_token_limit=model.output_token_limit if hasattr(model, 'output_token_limit') else None
                    )
                    models.append(model_info)
            
            # Sort by model name
            models.sort(key=lambda m: m.id)
            logger.info(f"Gemini: Discovered {len(models)} models")
            
        except Exception as e:
            logger.error(f"Gemini: Error discovering models - {e}")
        
        return models
    
    def discover_all(self) -> Dict[str, List[ModelInfo]]:
        """
        Discover models from all configured providers.
        
        :return: Dictionary mapping provider name to list of models.
        """
        logger.info("\n" + "=" * 60)
        logger.info("Discovering Available Models...")
        logger.info("=" * 60 + "\n")
        
        self.discovered_models = {}
        
        # OpenAI
        if self.providers['openai'].available:
            openai_models = self.discover_openai_models()
            if openai_models:
                self.discovered_models['openai'] = openai_models
                self.providers['openai'].models = openai_models
        
        # Gemini
        if self.providers['gemini'].available:
            gemini_models = self.discover_gemini_models()
            if gemini_models:
                self.discovered_models['gemini'] = gemini_models
                self.providers['gemini'].models = gemini_models
        
        return self.discovered_models
    
    def save_models_json(self, selected_model: Optional[ModelInfo] = None) -> Path:
        """
        Save discovered models to models.json.
        
        :param selected_model: Optionally mark a model as selected.
        :return: Path to saved file.
        """
        data = {
            'last_updated': datetime.now().isoformat(),
            'providers': {},
            'selected_model': None
        }
        
        for provider_key, models in self.discovered_models.items():
            provider = self.providers[provider_key]
            data['providers'][provider_key] = {
                'name': provider.name,
                'available': provider.available,
                'models': [asdict(m) for m in models]
            }
        
        if selected_model:
            data['selected_model'] = {
                'provider': selected_model.provider,
                'model_id': selected_model.id,
                'model_name': selected_model.name,
                'context_length': selected_model.context_length
            }
        
        with open(MODELS_JSON_PATH, 'w') as f:
            json.dump(data, f, indent=2)
        
        logger.info(f"\nSaved models configuration to: {MODELS_JSON_PATH}")
        return MODELS_JSON_PATH
    
    def display_models(self) -> None:
        """Display discovered models in a formatted table."""
        logger.info("\n" + "=" * 80)
        logger.info("Available Models")
        logger.info("=" * 80)
        
        model_index = 1
        self._model_list = []  # Store for selection
        
        for provider_key, models in self.discovered_models.items():
            provider = self.providers[provider_key]
            logger.info(f"\n[{provider.name}]")
            logger.info("-" * 40)
            
            for model in models:
                ctx = f"{model.context_length:,}" if model.context_length else "N/A"
                logger.info(f"  {model_index:3}. {model.id:<40} (ctx: {ctx})")
                self._model_list.append(model)
                model_index += 1
        
        logger.info("\n" + "=" * 80)
    
    def prompt_user_selection(self) -> Optional[ModelInfo]:
        """
        Prompt user to select a model.
        
        :return: Selected ModelInfo or None if cancelled.
        """
        if not self._model_list:
            logger.warning("No models available for selection.")
            return None
        
        logger.info("\nEnter model number to select (or 'q' to quit):")
        
        while True:
            try:
                choice = input("> ").strip()
                
                if choice.lower() == 'q':
                    logger.info("Selection cancelled.")
                    return None
                
                index = int(choice) - 1
                if 0 <= index < len(self._model_list):
                    selected = self._model_list[index]
                    logger.info(f"\nSelected: {selected.name} ({selected.provider})")
                    return selected
                else:
                    logger.warning(f"Invalid selection. Please enter 1-{len(self._model_list)}")
            
            except ValueError:
                logger.warning("Please enter a valid number or 'q' to quit.")
            except KeyboardInterrupt:
                logger.info("Selection cancelled.")
                return None


# =============================================================================
# RESULTS DIRECTORY MANAGEMENT
# =============================================================================

class ResultsManager:
    """Manages structured output in results directory."""
    
    def __init__(self, base_dir: Path = RESULTS_DIR):
        """
        Initialize results manager.
        
        :param base_dir: Base directory for results.
        """
        self.base_dir = base_dir
    
    def setup_model_directory(self, model_info: ModelInfo) -> Path:
        """
        Create directory structure for a model's results.
        
        :param model_info: Model information.
        :return: Path to model's results directory.
        """
        # Create provider/model directory structure
        # e.g., results/openai/gpt-4o/
        safe_model_id = model_info.id.replace('/', '_').replace(':', '_')
        model_dir = self.base_dir / model_info.provider / safe_model_id
        
        # Create subdirectories
        subdirs = [
            'extractions',      # Raw extraction outputs
            'deltas',           # Version comparison deltas
            'compliance',       # Compliance check reports
            'cross_references', # Cross-section resolution outputs
            'logs'              # Execution logs
        ]
        
        for subdir in subdirs:
            (model_dir / subdir).mkdir(parents=True, exist_ok=True)
        
        # Create model info file
        info_file = model_dir / 'model_info.json'
        with open(info_file, 'w') as f:
            json.dump(asdict(model_info), f, indent=2)
        
        logger.info(f"Created results directory: {model_dir}")
        return model_dir
    
    def get_output_path(
        self, 
        model_info: ModelInfo, 
        output_type: str, 
        filename: str
    ) -> Path:
        """
        Get path for an output file.
        
        :param model_info: Model information.
        :param output_type: Type of output (extractions, deltas, etc.).
        :param filename: Name of the output file.
        :return: Full path for the output file.
        """
        safe_model_id = model_info.id.replace('/', '_').replace(':', '_')
        return self.base_dir / model_info.provider / safe_model_id / output_type / filename
    
    def list_results(self, provider: Optional[str] = None) -> Dict[str, Any]:
        """
        List all results in the results directory.
        
        :param provider: Optional filter by provider.
        :return: Dictionary of results structure.
        """
        results = {}
        
        if not self.base_dir.exists():
            return results
        
        for provider_dir in self.base_dir.iterdir():
            if provider_dir.is_dir():
                if provider and provider_dir.name != provider:
                    continue
                
                results[provider_dir.name] = {}
                
                for model_dir in provider_dir.iterdir():
                    if model_dir.is_dir():
                        model_results = {}
                        for output_type_dir in model_dir.iterdir():
                            if output_type_dir.is_dir():
                                files = list(output_type_dir.glob('*'))
                                model_results[output_type_dir.name] = [f.name for f in files]
                        results[provider_dir.name][model_dir.name] = model_results
        
        return results


# =============================================================================
# CONFIGURATION LOADER (for main.py)
# =============================================================================

def load_models_config() -> Dict[str, Any]:
    """
    Load models configuration from models.json.
    
    :return: Configuration dictionary.
    """
    if not MODELS_JSON_PATH.exists():
        return {}
    
    with open(MODELS_JSON_PATH, 'r') as f:
        return json.load(f)


def get_selected_model() -> Optional[Dict[str, Any]]:
    """
    Get the currently selected model from models.json.
    
    :return: Selected model info or None.
    """
    config = load_models_config()
    return config.get('selected_model')


def get_available_models(provider: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get list of available models, optionally filtered by provider.
    
    :param provider: Optional provider filter.
    :return: List of model dictionaries.
    """
    config = load_models_config()
    models = []
    
    for prov_key, prov_data in config.get('providers', {}).items():
        if provider and prov_key != provider:
            continue
        for model in prov_data.get('models', []):
            model['provider'] = prov_key
            models.append(model)
    
    return models


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def main():
    """Main entry point for model discovery and selection."""
    logger.info("\n" + "=" * 60)
    logger.info("RISC-V LLM Extractor - Model Discovery")
    logger.info("=" * 60)
    
    # Check for .env file
    if not ENV_PATH.exists():
        logger.error(f"\nError: .env file not found at {ENV_PATH}")
        logger.error("Please create a .env file with your API keys:")
        logger.error("  OPENAI_API_KEY=your_key_here")
        logger.error("  GEMINI_API_KEY=your_key_here")
        sys.exit(1)
    
    # Initialize discovery
    discovery = ModelDiscovery()
    
    # Show provider status
    logger.info("\nProvider Status:")
    for key, provider in discovery.providers.items():
        status = "✓ Available" if provider.available else "✗ Not configured"
        logger.info(f"  {provider.name}: {status}")
    
    # Discover models
    discovery.discover_all()
    
    if not discovery.discovered_models:
        logger.warning("\nNo models discovered. Please check your API keys.")
        sys.exit(1)
    
    # Display models
    discovery.display_models()
    
    # Prompt for selection
    selected = discovery.prompt_user_selection()
    
    # Save configuration
    discovery.save_models_json(selected)
    
    # Setup results directory if model selected
    if selected:
        results_manager = ResultsManager()
        model_dir = results_manager.setup_model_directory(selected)
        
        logger.info(f"\n✓ Configuration saved!")
        logger.info(f"  Selected model: {selected.name}")
        logger.info(f"  Provider: {selected.provider}")
        logger.info(f"  Results directory: {model_dir}")
        logger.info(f"\nYou can now run main.py to start extraction.")
    
    return selected


if __name__ == "__main__":
    main()
