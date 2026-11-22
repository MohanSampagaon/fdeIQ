from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fdiq.errors import InvalidOperation, RateLimited
from fdiq.models import Requirement, RequirementSummary, RequirementTurn
from fdiq.providers import LLMProvider
from fdiq.requirements.repo import RequirementRepo
from fdiq.requirements.schemas import (
    CapabilityTagRead,
    ClarificationEvent,
    ClarificationQuestion,
    RequirementSummaryRead,
)

PROMPT_VERSION = "v1"
MAX_DAILY_ORG_REQUESTS = 200
PROMPT = Path(__file__).parent / "prompts" / PROMPT_VERSION / "clarification.txt"


class SummaryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    problem: str = Field(min_length=10, max_length=4000)
    outcome: str = Field(min_length=10, max_length=4000)
    scope: str = Field(min_length=10, max_length=4000)
    constraints: str = Field(min_length=5, max_length=4000)


class CapabilityPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    taxonomy_id: UUID
    confidence: float = Field(ge=0, le=1)


class ClarificationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_question: str | None = Field(default=None, min_length=10, max_length=800)
    summary: SummaryPayload | None = None
    capability_tags: list[CapabilityPayload] = Field(
        default_factory=lambda: list[CapabilityPayload](), max_length=40
    )


class AIService:
    def __init__(
        self,
        repository: RequirementRepo,
        provider: LLMProvider,
        *,
        provider_name: str,
        model_name: str,
    ) -> None:
        self._repo = repository
        self._provider = provider
        self._provider_name = provider_name
        self._model_name = model_name
        self.simulated = bool(getattr(provider, "simulated", False))

    async def clarify(
        self,
        requirement: Requirement,
        actor_id: UUID,
        turns: list[RequirementTurn],
        *,
        force_summary: bool = False,
    ) -> ClarificationEvent:
        from datetime import UTC, datetime, timedelta

        since = datetime.now(UTC) - timedelta(days=1)
        if await self._repo.usage_since(requirement.org_id, since) >= MAX_DAILY_ORG_REQUESTS:
            raise RateLimited("This organization has reached its daily AI request limit.")

        candidates = await self._repo.taxonomy_candidates()
        data: dict[str, object] = {
            "action": "summary" if force_summary else "clarify",
            "problem": requirement.problem,
            "answers": [
                {"question": turn.question, "answer": turn.answer or "", "skipped": turn.skipped}
                for turn in turns
            ],
            "candidates": [
                {
                    "id": str(node.id),
                    "kind": node.kind,
                    "name": node.name,
                    "synonyms": node.synonyms,
                }
                for node in candidates
            ],
        }
        prompt = PROMPT.read_text(encoding="utf-8")
        started = time.perf_counter()
        completion = await self._provider.complete_json(prompt, data)
        latency_ms = int((time.perf_counter() - started) * 1000)
        try:
            output: ClarificationPayload = ClarificationPayload.model_validate(completion.payload)
        except ValidationError as exc:
            raise InvalidOperation(
                "The AI response did not match the clarification schema."
            ) from exc

        valid_ids = {node.id for node in candidates}
        tags: dict[UUID, float] = {}
        for tag in output.capability_tags:
            if tag.taxonomy_id not in valid_ids:
                raise InvalidOperation("The AI response referenced an unknown taxonomy capability.")
            tags[tag.taxonomy_id] = max(tags.get(tag.taxonomy_id, 0), tag.confidence)
        await self._repo.set_tags(requirement.id, tags)
        await self._repo.record_ai_usage(
            org_id=requirement.org_id,
            requirement_id=requirement.id,
            actor_id=actor_id,
            provider=self._provider_name,
            model=self._model_name,
            input_tokens=completion.input_tokens,
            output_tokens=completion.output_tokens,
            estimated_cost_usd=completion.estimated_cost_usd,
            latency_ms=latency_ms,
            simulated=completion.simulated,
        )

        if force_summary:
            if output.summary is None or output.next_question is not None:
                raise InvalidOperation("The AI response did not contain the requested summary.")
            summary = await self._repo.create_summary(
                requirement,
                actor_id=actor_id,
                problem=output.summary.problem,
                outcome=output.summary.outcome,
                scope=output.summary.scope,
                constraints=output.summary.constraints,
                ai_generated=True,
                simulated=completion.simulated,
            )
            requirement.status = "summary_review"
            requirement.version += 1
            await self._repo.commit()
            return ClarificationEvent(
                kind="summary",
                requirement_version=requirement.version,
                summary=await self.summary_read(summary, requirement.id),
                simulated=completion.simulated,
            )

        if output.next_question is None or output.summary is not None:
            raise InvalidOperation("The AI response did not contain exactly one question.")
        turn = await self._repo.add_turn(
            requirement,
            len(turns) + 1,
            output.next_question,
            simulated=completion.simulated,
        )
        await self._repo.commit()
        return ClarificationEvent(
            kind="question",
            requirement_version=requirement.version,
            question=ClarificationQuestion.model_validate(turn),
            simulated=completion.simulated,
        )

    async def summary_read(
        self, summary: RequirementSummary, requirement_id: UUID
    ) -> RequirementSummaryRead:
        tags = await self._repo.tags(requirement_id)
        return RequirementSummaryRead(
            version=summary.version,
            problem=summary.problem,
            outcome=summary.outcome,
            scope=summary.scope,
            constraints=summary.constraints,
            confirmed_at=summary.confirmed_at,
            ai_generated=summary.ai_generated,
            simulated=summary.simulated,
            tags=[
                CapabilityTagRead(
                    taxonomy_id=tag.taxonomy_id,
                    name=node.name,
                    confidence=tag.confidence,
                )
                for tag, node in tags
            ],
        )
