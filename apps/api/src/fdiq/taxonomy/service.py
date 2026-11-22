from uuid import UUID

from fdiq.errors import Conflict, InvalidOperation, NotFound
from fdiq.models import TaxonomyNode
from fdiq.taxonomy.repo import TaxonomyRepo
from fdiq.taxonomy.schemas import TaxonomyNodeCreate, TaxonomyNodeUpdate

TAXONOMY_KINDS = frozenset({"skill", "domain", "product", "role"})
PARENT_KINDS: dict[str, frozenset[str]] = {
    "skill": frozenset({"domain", "skill"}),
    "domain": frozenset({"domain"}),
    "product": frozenset({"product"}),
    "role": frozenset({"role"}),
}


class TaxonomyService:
    def __init__(self, repository: TaxonomyRepo) -> None:
        self._repo = repository

    async def list_nodes(
        self, kind: str | None, *, include_inactive: bool = False
    ) -> list[TaxonomyNode]:
        if kind is not None and kind not in TAXONOMY_KINDS:
            raise InvalidOperation("Taxonomy kind must be skill, domain, product, or role.")
        return await self._repo.list_nodes(kind, include_inactive=include_inactive)

    async def get_node(self, node_id: UUID) -> TaxonomyNode:
        node = await self._repo.get(node_id)
        if node is None:
            raise NotFound("The taxonomy node does not exist.")
        return node

    async def create(self, body: TaxonomyNodeCreate) -> TaxonomyNode:
        if body.kind not in TAXONOMY_KINDS:
            raise InvalidOperation("Taxonomy kind must be skill, domain, product, or role.")
        if body.parent_id is not None:
            parent = await self._repo.get(body.parent_id)
            if parent is None:
                raise NotFound("The parent taxonomy node does not exist.")
            if not parent.is_active:
                raise InvalidOperation("An inactive taxonomy node cannot be a parent.")
            if parent.kind not in PARENT_KINDS[body.kind]:
                raise InvalidOperation(
                    "The selected taxonomy node cannot be a parent of this kind."
                )
        node = await self._repo.get_by_slug(body.slug)
        if node is not None:
            raise Conflict("A taxonomy node with this slug already exists.")
        name = body.name.strip()
        if len(name) < 2:
            raise InvalidOperation("Taxonomy names must contain at least two non-space characters.")
        synonyms = _clean_synonyms(body.synonyms)
        return await self._repo.create(
            kind=body.kind,
            parent_id=body.parent_id,
            slug=body.slug,
            name=name,
            description=body.description.strip(),
            synonyms=synonyms,
        )

    async def update(self, node_id: UUID, body: TaxonomyNodeUpdate) -> TaxonomyNode:
        node = await self.get_node(node_id)
        if "name" in body.model_fields_set and body.name is not None:
            name = body.name.strip()
            if len(name) < 2:
                raise InvalidOperation(
                    "Taxonomy names must contain at least two non-space characters."
                )
            node.name = name
        if "description" in body.model_fields_set and body.description is not None:
            node.description = body.description.strip()
        if "synonyms" in body.model_fields_set and body.synonyms is not None:
            node.synonyms = _clean_synonyms(body.synonyms)
        if "is_active" in body.model_fields_set and body.is_active is not None:
            node.is_active = body.is_active
        return node


def _clean_synonyms(synonyms: list[str]) -> list[str]:
    cleaned = list(dict.fromkeys(value.strip() for value in synonyms if value.strip()))
    if any(len(value) > 160 for value in cleaned):
        raise InvalidOperation("Taxonomy synonyms must be 160 characters or fewer.")
    return cleaned
