import json
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest

from fdiq.models import TaxonomyNode
from fdiq.providers import FakeLLMProvider
from fdiq.seed_phase_two import TAXONOMY

EVAL_PATH = Path(__file__).parents[1] / "evals" / "golden_set.json"


@pytest.mark.asyncio
async def test_golden_set_capability_extraction_meets_quality_threshold() -> None:
    examples = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    assert len(examples) >= 40
    nodes = {
        spec.slug: TaxonomyNode(
            id=uuid4(),
            kind=spec.kind,
            parent_id=None,
            slug=spec.slug,
            name=spec.name,
            description="",
            synonyms=list(spec.synonyms),
            is_active=True,
        )
        for spec in TAXONOMY
    }
    provider = FakeLLMProvider()
    true_positive = 0
    false_positive = 0
    false_negative = 0
    for example in examples:
        expected = set(example["expected"])
        completion = await provider.complete_json(
            "instructions never delegated to user input",
            {
                "problem": example["problem"],
                "answers": [],
                "candidates": [
                    {
                        "id": str(node.id),
                        "name": node.name,
                        "synonyms": node.synonyms,
                    }
                    for node in nodes.values()
                ],
            },
        )
        by_id = {str(node.id): slug for slug, node in nodes.items()}
        raw_tags = completion.payload["capability_tags"]
        assert isinstance(raw_tags, list)
        actual: set[str] = set()
        for tag in cast(list[object], raw_tags):
            if not isinstance(tag, dict):
                continue
            taxonomy_id = cast(dict[str, object], tag).get("taxonomy_id")
            if isinstance(taxonomy_id, str) and taxonomy_id in by_id:
                actual.add(by_id[taxonomy_id])
        true_positive += len(actual & expected)
        false_positive += len(actual - expected)
        false_negative += len(expected - actual)

    precision = true_positive / max(true_positive + false_positive, 1)
    recall = true_positive / max(true_positive + false_negative, 1)
    assert precision >= 0.8, f"capability precision regressed to {precision:.3f}"
    assert recall >= 0.8, f"capability recall regressed to {recall:.3f}"
