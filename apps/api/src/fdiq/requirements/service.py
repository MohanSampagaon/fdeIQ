from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import PurePath
from uuid import UUID, uuid4

from fdiq.ai.service import AIService
from fdiq.audit import service as audit_service
from fdiq.audit.repo import AuditRepo
from fdiq.errors import Conflict, Forbidden, InvalidOperation, NotFound
from fdiq.identity.policy import Actor, require_org_role, require_platform_role
from fdiq.models import Requirement, RequirementAttachment
from fdiq.providers import EmailProvider, StorageProvider
from fdiq.requirements.repo import RequirementRepo
from fdiq.requirements.schemas import (
    ClarificationAnswer,
    ClarificationEvent,
    ClarificationQuestion,
    RequirementCommentCreate,
    RequirementCommentRead,
    RequirementCreate,
    RequirementListItem,
    RequirementRead,
    RequirementReview,
    RequirementSummaryUpdate,
)

MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png", "text/plain"})
SUMMARY_SECTIONS = frozenset({"problem", "outcome", "scope", "constraints"})


class RequirementService:
    def __init__(
        self,
        repository: RequirementRepo,
        audit_repository: AuditRepo,
        ai: AIService,
        storage: StorageProvider,
        email: EmailProvider,
        *,
        model_name: str,
    ) -> None:
        self._repo = repository
        self._audit = audit_repository
        self._ai = ai
        self._storage = storage
        self._email = email
        self._model_name = model_name

    async def create(
        self,
        actor: Actor,
        org_id: UUID,
        body: RequirementCreate,
        request_id: str,
        idempotency_key: str | None,
    ) -> RequirementRead:
        await self._set_customer_context(actor, org_id)
        if idempotency_key:
            existing = await self._repo.by_idempotency_key(org_id, idempotency_key)
            if existing is not None:
                return await self._read(existing)
        requester_email, preferences = await self._repo.user_notification_details(actor.id)
        problem = body.problem.strip()
        requirement = await self._repo.create(
            org_id=org_id,
            actor_id=actor.id,
            requester_email=requester_email,
            email_notifications=preferences.get("email", True),
            problem=problem,
            title=body.title.strip() or problem[:200],
            idempotency_key=idempotency_key,
        )
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.created",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before=None,
            after={"status": requirement.status, "title": requirement.title},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement, actor_id=actor.id)

    async def list_for_org(
        self, actor: Actor, org_id: UUID, *, include_archived: bool = False
    ) -> list[RequirementListItem]:
        await self._set_customer_context(actor, org_id)
        return [
            RequirementListItem.model_validate(requirement)
            for requirement in await self._repo.list_for_org(
                org_id, include_archived=include_archived
            )
        ]

    async def get(self, actor: Actor, org_id: UUID, requirement_id: UUID) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id)
        return await self._read(requirement, actor_id=actor.id)

    async def edit_problem(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        problem: str,
        title: str,
        expected_version: int,
        request_id: str,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status in {"in_validation", "validated", "archived"}:
            raise Conflict("This requirement cannot be edited in its current state.")
        before = {"problem": requirement.problem, "title": requirement.title}
        if requirement.status == "clarifying":
            await self._repo.delete_turns(requirement.id)
            requirement.active_question_id = None
        await self._repo.save_problem(
            requirement, problem.strip(), title.strip() or problem.strip()[:200]
        )
        requirement.version += 1
        if requirement.status in {"confirmed", "changes_requested"}:
            requirement.status = "summary_review"
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.edited",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before=before,
            after={"problem": requirement.problem, "title": requirement.title},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement)

    async def resume(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        expected_version: int,
        request_id: str,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status not in {"clarifying", "summary_review", "changes_requested"}:
            raise Conflict("Only an unfinished requirement can be resumed.")
        previous_status = requirement.status
        if requirement.status == "changes_requested":
            requirement.status = "summary_review"
            requirement.version += 1
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.resumed",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before={"status": previous_status},
            after={"status": requirement.status},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement)

    async def archive(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        expected_version: int,
        request_id: str,
    ) -> None:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status == "archived":
            return
        requirement.status = "archived"
        requirement.archived_at = datetime.now(UTC)
        requirement.version += 1
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.archived",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before={"status": "active"},
            after={"status": "archived"},
            request_id=request_id,
        )
        await self._repo.commit()

    async def next_clarification(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        expected_version: int,
    ) -> ClarificationEvent:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status not in {"clarifying", "summary_review"}:
            raise Conflict("Clarification is unavailable in this requirement state.")
        turns = await self._repo.turns(requirement.id)
        unanswered = next((turn for turn in reversed(turns) if turn.answer is None), None)
        if unanswered:
            return ClarificationEvent(
                kind="question",
                requirement_version=requirement.version,
                question=ClarificationQuestion.model_validate(unanswered),
                simulated=unanswered.ai_simulated,
            )
        latest = await self._repo.latest_summary(requirement.id)
        if len(turns) >= 3:
            if latest is not None and requirement.status == "summary_review":
                return ClarificationEvent(
                    kind="summary",
                    requirement_version=requirement.version,
                    summary=await self._ai.summary_read(latest, requirement.id),
                    simulated=latest.simulated,
                )
            result = await self._ai.clarify(requirement, actor.id, turns, force_summary=True)
        else:
            result = await self._ai.clarify(requirement, actor.id, turns)
        return result

    async def answer(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        turn_id: UUID,
        body: ClarificationAnswer,
        expected_version: int,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status != "clarifying" or requirement.active_question_id != turn_id:
            raise Conflict("Only the current clarification question can be answered.")
        if not body.skip and not body.answer.strip():
            raise InvalidOperation("Provide an answer or explicitly skip the question.")
        turn = await self._repo.turn(requirement.id, turn_id)
        if turn is None:
            raise NotFound("The clarification question does not exist.")
        await self._repo.answer_turn(
            turn, answer=None if body.skip else body.answer.strip(), skipped=body.skip
        )
        requirement.active_question_id = None
        requirement.version += 1
        await self._repo.commit()
        return await self._read(requirement)

    async def edit_answer(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        turn_id: UUID,
        answer: ClarificationAnswer,
        expected_version: int,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status in {"in_validation", "validated", "archived"}:
            raise Conflict("Answers cannot be edited in this requirement state.")
        turn = await self._repo.turn(requirement.id, turn_id)
        if turn is None:
            raise NotFound("The clarification question does not exist.")
        if not answer.skip and not answer.answer.strip():
            raise InvalidOperation("Provide an answer or explicitly skip the question.")
        await self._repo.delete_turns_after(requirement.id, turn.sequence)
        await self._repo.answer_turn(
            turn,
            answer=None if answer.skip else answer.answer.strip(),
            skipped=answer.skip,
        )
        requirement.active_question_id = None if answer.skip or answer.answer.strip() else turn.id
        requirement.status = "clarifying"
        requirement.version += 1
        await self._repo.commit()
        return await self._read(requirement)

    async def edit_summary(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        body: RequirementSummaryUpdate,
        expected_version: int,
        request_id: str,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status not in {
            "summary_review",
            "confirmed",
            "changes_requested",
        }:
            raise Conflict("The summary cannot be edited in this requirement state.")
        summary = await self._repo.create_summary(
            requirement,
            actor_id=actor.id,
            problem=body.problem.strip(),
            outcome=body.outcome.strip(),
            scope=body.scope.strip(),
            constraints=body.constraints.strip(),
            ai_generated=False,
            simulated=False,
        )
        requirement.status = "summary_review"
        requirement.version += 1
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.summary_edited",
            entity_type="requirement_summary",
            entity_id=f"{requirement.id}:{summary.version}",
            before=None,
            after={"summary_version": summary.version, "status": requirement.status},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement)

    async def confirm_summary(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        expected_version: int,
        request_id: str,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status not in {"summary_review", "changes_requested"}:
            raise Conflict("Only a reviewed summary can be confirmed.")
        summary = await self._repo.latest_summary(requirement.id)
        if summary is None:
            raise Conflict("Generate or edit the summary before confirming it.")
        await self._repo.confirm_summary(summary)
        requirement.status = "confirmed"
        requirement.version += 1
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.confirmed",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before={"status": "summary_review"},
            after={"status": "confirmed", "summary_version": summary.version},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement)

    async def submit_for_validation(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        expected_version: int,
        request_id: str,
    ) -> RequirementRead:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status != "confirmed":
            raise Conflict("Confirm the summary before submitting it for validation.")
        requirement.status = "in_validation"
        requirement.version += 1
        sla_due_at = datetime.now(UTC) + timedelta(hours=48)
        requirement.sla_due_at = sla_due_at
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="requirement.submitted_for_validation",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before={"status": "confirmed"},
            after={"status": "in_validation", "sla_due_at": sla_due_at.isoformat()},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement)

    async def expert_queue(self, actor: Actor) -> list[RequirementListItem]:
        self._require_reviewer(actor)
        return [
            RequirementListItem.model_validate(item) for item in await self._repo.expert_queue()
        ]

    async def assign_to_self(
        self, actor: Actor, requirement_id: UUID, request_id: str, expected_version: int
    ) -> RequirementRead:
        self._require_reviewer(actor)
        requirement = await self._repo.get(requirement_id, lock=True)
        if requirement is None:
            raise NotFound("The requirement does not exist.")
        self._check_version(requirement, expected_version)
        if requirement.status != "in_validation":
            raise Conflict("Only submitted requirements can be assigned.")
        if requirement.assigned_expert_user_id not in {None, actor.id}:
            raise Conflict("This requirement is assigned to another reviewer.")
        await self._repo.set_assignment(requirement, actor.id)
        requirement.version += 1
        await audit_service.record_change(
            self._audit,
            org_id=requirement.org_id,
            actor_user_id=actor.id,
            action="requirement.assigned",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before=None,
            after={"assigned_expert_user_id": str(actor.id)},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._read(requirement, actor_id=actor.id)

    async def expert_get(self, actor: Actor, requirement_id: UUID) -> RequirementRead:
        self._require_reviewer(actor)
        requirement = await self._repo.get(requirement_id)
        if requirement is None:
            raise NotFound("The requirement does not exist.")
        return await self._read(requirement, actor_id=actor.id)

    async def add_comment(
        self,
        actor: Actor,
        requirement_id: UUID,
        body: RequirementCommentCreate,
    ) -> RequirementCommentRead:
        self._require_reviewer(actor)
        requirement = await self._repo.get(requirement_id)
        if requirement is None:
            raise NotFound("The requirement does not exist.")
        if requirement.status != "in_validation":
            raise Conflict("Comments are available only during expert validation.")
        if requirement.assigned_expert_user_id != actor.id:
            raise Forbidden("Assign this requirement to yourself before adding review comments.")
        summary = await self._repo.latest_summary(requirement.id)
        if summary is None:
            raise Conflict("This requirement has no summary to comment on.")
        comment = await self._repo.add_comment(
            requirement_id=requirement.id,
            summary_version=summary.version,
            section=body.section,
            body=body.body.strip(),
            actor_id=actor.id,
        )
        await self._repo.commit()
        return RequirementCommentRead.model_validate(comment)

    async def comments_for_customer(
        self, actor: Actor, org_id: UUID, requirement_id: UUID
    ) -> list[RequirementCommentRead]:
        requirement = await self._customer_requirement(actor, org_id, requirement_id)
        return [
            RequirementCommentRead.model_validate(comment)
            for comment in await self._repo.comments(requirement.id)
        ]

    async def comments_for_expert(
        self, actor: Actor, requirement_id: UUID
    ) -> list[RequirementCommentRead]:
        self._require_reviewer(actor)
        requirement = await self._repo.get(requirement_id)
        if requirement is None:
            raise NotFound("The requirement does not exist.")
        return [
            RequirementCommentRead.model_validate(comment)
            for comment in await self._repo.comments(requirement.id)
        ]

    async def review(
        self,
        actor: Actor,
        requirement_id: UUID,
        body: RequirementReview,
        request_id: str,
        expected_version: int,
    ) -> RequirementRead:
        self._require_reviewer(actor)
        requirement = await self._repo.get(requirement_id, lock=True)
        if requirement is None:
            raise NotFound("The requirement does not exist.")
        self._check_version(requirement, expected_version)
        if requirement.status != "in_validation" or requirement.assigned_expert_user_id != actor.id:
            raise Forbidden("Assign this submitted requirement to yourself before reviewing it.")
        summary = await self._repo.latest_summary(requirement.id)
        if summary is None:
            raise Conflict("This requirement has no summary to validate.")
        if body.notes.strip():
            await self._repo.add_comment(
                requirement_id=requirement.id,
                summary_version=summary.version,
                section="general",
                body=body.notes.strip(),
                actor_id=actor.id,
            )
        previous_status = requirement.status
        requirement.status = body.decision
        requirement.version += 1
        await self._repo.add_notification(
            org_id=requirement.org_id,
            requirement_id=requirement.id,
            recipient_id=requirement.created_by_user_id,
            message=(
                "Your requirement has been validated."
                if body.decision == "validated"
                else "An expert requested changes to your requirement."
            ),
        )
        await audit_service.record_change(
            self._audit,
            org_id=requirement.org_id,
            actor_user_id=actor.id,
            action=f"requirement.{body.decision}",
            entity_type="requirement",
            entity_id=str(requirement.id),
            before={"status": previous_status},
            after={"status": body.decision},
            request_id=request_id,
        )
        await self._repo.commit()
        if requirement.requester_email and requirement.requester_email_notifications:
            await self._email.send(
                requirement.requester_email,
                "FDIQ requirement review update",
                f"Your requirement “{requirement.title}” status is now {body.decision}.",
            )
        return await self._read(requirement, actor_id=actor.id)

    async def upload_attachment(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        filename: str,
        content_type: str,
        data: bytes,
        expected_version: int,
    ) -> RequirementAttachment:
        requirement = await self._customer_requirement(actor, org_id, requirement_id, lock=True)
        self._check_version(requirement, expected_version)
        if requirement.status in {"validated", "archived"}:
            raise Conflict("Attachments cannot be added to a validated or archived requirement.")
        if not data or len(data) > MAX_ATTACHMENT_SIZE:
            raise InvalidOperation("Attachments must be non-empty and no larger than 10 MB.")
        if content_type not in ALLOWED_ATTACHMENT_TYPES:
            raise InvalidOperation("Attach a PDF, PNG, JPEG, or plain-text file.")
        safe_name = _safe_filename(filename)
        object_key = f"requirements/{org_id}/{requirement.id}/{uuid4()}"
        await self._storage.upload(object_key, data, content_type)
        try:
            entry = await self._repo.add_attachment(
                requirement_id=requirement.id,
                actor_id=actor.id,
                object_key=object_key,
                filename=safe_name,
                content_type=content_type,
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
            requirement.version += 1
            await self._repo.commit()
        except Exception:
            await self._storage.delete(object_key)
            raise
        return entry

    async def list_attachments(
        self, actor: Actor, org_id: UUID, requirement_id: UUID
    ) -> list[RequirementAttachment]:
        requirement = await self._customer_requirement(actor, org_id, requirement_id)
        return await self._repo.attachments(requirement.id)

    async def download_attachment(
        self, actor: Actor, org_id: UUID, requirement_id: UUID, attachment_id: UUID
    ) -> tuple[bytes, str, str]:
        requirement = await self._customer_requirement(actor, org_id, requirement_id)
        attachment = await self._repo.attachment(attachment_id)
        if attachment is None or attachment.requirement_id != requirement.id:
            raise NotFound("The requirement attachment does not exist.")
        data = await self._storage.download(attachment.object_key)
        return data, attachment.content_type, attachment.filename

    async def notifications(self, actor: Actor) -> list[dict[str, object]]:
        return [
            {
                "id": item.id,
                "requirement_id": item.requirement_id,
                "message": item.message,
                "created_at": item.created_at,
                "read_at": item.read_at,
            }
            for item in await self._repo.notifications(actor.id)
        ]

    async def _customer_requirement(
        self,
        actor: Actor,
        org_id: UUID,
        requirement_id: UUID,
        *,
        lock: bool = False,
    ) -> Requirement:
        await self._set_customer_context(actor, org_id)
        requirement = await self._repo.get(requirement_id, lock=lock)
        if requirement is None or requirement.org_id != org_id:
            raise NotFound("The requirement does not exist.")
        return requirement

    async def _set_customer_context(self, actor: Actor, org_id: UUID) -> None:
        membership = await self._repo.membership(org_id, actor.id)
        if membership is None:
            raise NotFound("The organization does not exist.")
        require_org_role(membership.role, frozenset({"owner", "member"}))
        await self._repo.set_org_context(org_id, membership.role)

    async def _read(
        self, requirement: Requirement, *, actor_id: UUID | None = None
    ) -> RequirementRead:
        turns = await self._repo.turns(requirement.id)
        summary_row = await self._repo.latest_summary(requirement.id)
        summary = (
            await self._ai.summary_read(summary_row, requirement.id)
            if summary_row is not None
            else None
        )
        return RequirementRead(
            id=requirement.id,
            org_id=requirement.org_id,
            created_by_user_id=requirement.created_by_user_id,
            title=requirement.title,
            problem=requirement.problem,
            status=requirement.status,  # type: ignore[arg-type]
            version=requirement.version,
            active_question_id=requirement.active_question_id,
            assigned_expert_user_id=requirement.assigned_expert_user_id,
            assigned_to_me=requirement.assigned_expert_user_id == actor_id
            if actor_id is not None
            else False,
            sla_due_at=requirement.sla_due_at,
            created_at=requirement.created_at,
            updated_at=requirement.updated_at,
            questions=[ClarificationQuestion.model_validate(turn) for turn in turns],
            summary=summary,
        )

    @staticmethod
    def _check_version(requirement: Requirement, expected_version: int) -> None:
        if requirement.version != expected_version:
            raise Conflict("The requirement changed; reload it before saving.")

    @staticmethod
    def _require_reviewer(actor: Actor) -> None:
        if "admin" in actor.roles:
            require_platform_role(actor, "admin")
        else:
            require_platform_role(actor, "expert")


def _safe_filename(value: str) -> str:
    filename = PurePath(value.replace("\\", "/")).name
    cleaned = "".join(character for character in filename if character.isprintable()).strip(" .")
    if not cleaned:
        raise InvalidOperation("A valid attachment filename is required.")
    return cleaned[:255]
