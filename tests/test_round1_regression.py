"""Run all seven original Round 1 tests unchanged from their relocated file."""
import importlib.util
import sys
from pathlib import Path

LEGAL = Path(__file__).resolve().parents[1] / "demos/legal_evidence_extractor"
sys.path.insert(0, str(LEGAL))
spec = importlib.util.spec_from_file_location("round1_original", LEGAL / "tests/test_extractor.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
LegalEvidenceExtractorTests = module.LegalEvidenceExtractorTests
