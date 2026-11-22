from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.models import (
    AIUsageEvent,
    Membership,
    Requirement,
    RequirementAttachment,
    RequirementComment,
    RequirementNotification,
    RequirementSummary,
    RequirementTag,
    RequirementTurn,
    TaxonomyNode,
    User,
)


class RequirementRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def set_org_context(self, org_id: UUID, role: str) -> None:
        await self._session.execute(
            text(
                "SELECT set_config('app.org_id', :org_id, true), "
                "set_config('app.org_role', :role, true)"
            ),
            {"org_id": str(org_id), "role": role},
        )

    async def membership(self, org_id: UUID, user_id: UUID) -> Membership | None:
        return await self._session.scalar(
            select(Membership).where(
                Membership.org_id == org_id,
                Membership.user_id == user_id,
            )
        )

    async def create(
        self,
        *,
        org_id: UUID,
        actor_id: UUID,
        requester_email: str | None,
        email_notifications: bool,
        problem: str,
        title: str,
        idempotency_key: str | None,
    ) -> Requirement:
        requirement = Requirement(
            org_id=org_id,
            created_by_user_id=actor_id,
            requester_email=requester_email,
            requester_email_notifications=email_notifications,
            problem=problem,
            title=title,
            status="clarifying",
            idempotency_key=idempotency_key,
        )
        self._session.add(requirement)
        await self._session.flush()
        return requirement

    async def by_idempotency_key(self, org_id: UUID, idempotency_key: str) -> Requirement | None:
        return await self._session.scalar(
            select(Requirement).where(
                Requirement.org_id == org_id,
                Requirement.idempotency_key == idempotency_key,
            )
        )

    async def get(self, requirement_id: UUID, *, lock: bool = False) -> Requirement | None:
        statement = select(Requirement).where(Requirement.id == requirement_id)
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def list_for_org(
        self, org_id: UUID, *, include_archived: bool = False
    ) -> list[Requirement]:
        statement = select(Requirement).where(Requirement.org_id == org_id)
        if not include_archived:
            statement = statement.where(Requirement.archived_at.is_(None))
        result = await self._session.scalars(
            statement.order_by(Requirement.updated_at.desc(), Requirement.id)
        )
        return list(result)

    async def expert_queue(self) -> list[Requirement]:
        result = await self._session.scalars(
            select(Requirement)
            .where(Requirement.status == "in_validation")
            .order_by(Requirement.sla_due_at, Requirement.created_at)
        )
        return list(result)

    async def turns(self, requirement_id: UUID) -> list[RequirementTurn]:
        result = await self._session.scalars(
            select(RequirementTurn)
            .where(RequirementTurn.requirement_id == requirement_id)
            .order_by(RequirementTurn.sequence)
        )
        return list(result)

    async def add_turn(
        self, requirement: Requirement, sequence: int, question: str, *, simulated: bool
    ) -> RequirementTurn:
        turn = RequirementTurn(
            requirement_id=requirement.id,
            sequence=sequence,
            question=question,
            answer=None,
            ai_simulated=simulated,
        )
        self._session.add(turn)
        await self._session.flush()
        requirement.active_question_id = turn.id
        requirement.version += 1
        await self._session.flush()
        return turn

    async def answer_turn(
        self, turn: RequirementTurn, *, answer: str | None, skipped: bool
    ) -> None:
        turn.answer = answer
        turn.skipped = skipped
        await self._session.flush()

    async def turn(self, requirement_id: UUID, turn_id: UUID) -> RequirementTurn | None:
        return await self._session.scalar(
            select(RequirementTurn).where(
                RequirementTurn.id == turn_id,
                RequirementTurn.requirement_id == requirement_id,
            )
        )

    async def delete_turns_after(self, requirement_id: UUID, sequence: int) -> None:
        await self._session.execute(
            delete(RequirementTurn).where(
                RequirementTurn.requirement_id == requirement_id,
                RequirementTurn.sequence > sequence,
            )
        )

    async def delete_turns(self, requirement_id: UUID) -> None:
        await self._session.execute(
            delete(RequirementTurn).where(RequirementTurn.requirement_id == requirement_id)
        )

    async def latest_summary(self, requirement_id: UUID) -> RequirementSummary | None:
        return await self._session.scalar(
            select(RequirementSummary)
            .where(RequirementSummary.requirement_id == requirement_id)
            .order_by(RequirementSummary.version.desc())
            .limit(1)
        )

    async def summary_by_version(
        self, requirement_id: UUID, version: int
    ) -> RequirementSummary | None:
        return await self._session.scalar(
            select(RequirementSummary).where(
                RequirementSummary.requirement_id == requirement_id,
                RequirementSummary.version == version,
            )
        )

    async def create_summary(
        self,
        requirement: Requirement,
        *,
        actor_id: UUID,
        problem: str,
        outcome: str,
        scope: str,
        constraints: str,
        ai_generated: bool,
        simulated: bool,
    ) -> RequirementSummary:
        latest = await self.latest_summary(requirement.id)
        summary = RequirementSummary(
            requirement_id=requirement.id,
            version=latest.version + 1 if latest else 1,
            problem=problem,
            outcome=outcome,
            scope=scope,
            constraints=constraints,
            ai_generated=ai_generated,
            simulated=simulated,
            edited_by_user_id=actor_id,
        )
        self._session.add(summary)
        await self._session.flush()
        return summary

    async def confirm_summary(self, summary: RequirementSummary) -> None:
        summary.confirmed_at = datetime.now(UTC)
        await self._session.flush()

    async def set_tags(self, requirement_id: UUID, tags: dict[UUID, float]) -> None:
        await self._session.execute(
            delete(RequirementTag).where(RequirementTag.requirement_id == requirement_id)
        )
        self._session.add_all(
            [
                RequirementTag(requirement_id=requirement_id, taxonomy_id=node_id, confidence=score)
                for node_id, score in tags.items()
            ]
        )
        await self._session.flush()

    async def tags(self, requirement_id: UUID) -> list[tuple[RequirementTag, TaxonomyNode]]:
        result = await self._session.execute(
            select(RequirementTag, TaxonomyNode)
            .join(TaxonomyNode, TaxonomyNode.id == RequirementTag.taxonomy_id)
            .where(RequirementTag.requirement_id == requirement_id)
            .order_by(TaxonomyNode.kind, TaxonomyNode.name)
        )
        return list(result.tuples())

    async def taxonomy_candidates(self, limit: int = 250) -> list[TaxonomyNode]:
        result = await self._session.scalars(
            select(TaxonomyNode)
            .where(TaxonomyNode.is_active.is_(True))
            .order_by(TaxonomyNode.kind, TaxonomyNode.name)
            .limit(limit)
        )
        return list(result)

    async def set_status(
        self, requirement: Requirement, status: str, expected_version: int | None = None
    ) -> bool:
        statement = update(Requirement).where(Requirement.id == requirement.id)
        if expected_version is not None:
            statement = statement.where(Requirement.version == expected_version)
        result = await self._session.execute(
            statement.values(
                status=status,
                version=Requirement.version + 1,
                updated_at=datetime.now(UTC),
            )
        )
        if result.rowcount != 1:
            return False
        await self._session.refresh(requirement)
        return True

    async def save_problem(self, requirement: Requirement, problem: str, title: str) -> None:
        requirement.problem = problem
        requirement.title = title
        await self._session.flush()

    async def set_assignment(
        self, requirement: Requirement, expert_id: UUID | None, *, sla_hours: int = 48
    ) -> None:
        requirement.assigned_expert_user_id = expert_id
        requirement.assigned_at = datetime.now(UTC) if expert_id else None
        requirement.sla_due_at = (
            datetime.now(UTC) + timedelta(hours=sla_hours) if expert_id else None
        )
        await self._session.flush()

    async def add_comment(
        self,
        *,
        requirement_id: UUID,
        summary_version: int,
        section: str,
        body: str,
        actor_id: UUID,
    ) -> RequirementComment:
        comment = RequirementComment(
            requirement_id=requirement_id,
            summary_version=summary_version,
            section=section,
            body=body,
            author_user_id=actor_id,
        )
        self._session.add(comment)
        await self._session.flush()
        return comment

    async def comments(self, requirement_id: UUID) -> list[RequirementComment]:
        result = await self._session.scalars(
            select(RequirementComment)
            .where(RequirementComment.requirement_id == requirement_id)
            .order_by(RequirementComment.created_at, RequirementComment.id)
        )
        return list(result)

    async def add_attachment(
        self,
        *,
        requirement_id: UUID,
        actor_id: UUID,
        object_key: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        sha256: str,
    ) -> RequirementAttachment:
        attachment = RequirementAttachment(
            requirement_id=requirement_id,
            uploaded_by_user_id=actor_id,
            object_key=object_key,
            filename=filename,
            content_type=content_type,
            size_bytes=size_bytes,
            sha256=sha256,
        )
        self._session.add(attachment)
        await self._session.flush()
        return attachment

    async def attachments(self, requirement_id: UUID) -> list[RequirementAttachment]:
        result = await self._session.scalars(
            select(RequirementAttachment)
            .where(RequirementAttachment.requirement_id == requirement_id)
            .order_by(RequirementAttachment.created_at)
        )
        return list(result)

    async def attachment(self, attachment_id: UUID) -> RequirementAttachment | None:
        return await self._session.get(RequirementAttachment, attachment_id)

    async def record_ai_usage(
        self,
        *,
        org_id: UUID,
        requirement_id: UUID,
        actor_id: UUID,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: float,
        latency_ms: int,
        simulated: bool,
    ) -> None:
        self._session.add(
            AIUsageEvent(
                org_id=org_id,
                requirement_id=requirement_id,
                actor_user_id=actor_id,
                provider=provider,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=estimated_cost_usd,
                latency_ms=latency_ms,
                simulated=simulated,
            )
        )
        await self._session.flush()

    async def usage_since(self, org_id: UUID, since: datetime) -> int:
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(AIUsageEvent)
                .where(
                    AIUsageEvent.org_id == org_id,
                    AIUsageEvent.created_at >= since,
                )
            )
            or 0
        )

    async def add_notification(
        self, *, org_id: UUID, requirement_id: UUID, recipient_id: UUID, message: str
    ) -> RequirementNotification:
        notification = RequirementNotification(
            org_id=org_id,
            requirement_id=requirement_id,
            recipient_user_id=recipient_id,
            message=message,
        )
        self._session.add(notification)
        await self._session.flush()
        return notification

    async def user_notification_details(self, user_id: UUID) -> tuple[str | None, dict[str, bool]]:
        user = await self._session.scalar(select(User).where(User.id == user_id))
        if user is None:
            return None, {}
        return user.email, user.notification_preferences

    async def notifications(self, user_id: UUID) -> list[RequirementNotification]:
        result = await self._session.scalars(
            select(RequirementNotification)
            .where(RequirementNotification.recipient_user_id == user_id)
            .order_by(RequirementNotification.created_at.desc())
            .limit(100)
        )
        return list(result)

    async def commit(self) -> None:
        await self._session.commit()
