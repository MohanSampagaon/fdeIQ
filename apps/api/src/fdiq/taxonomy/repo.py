from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.models import TaxonomyNode


class TaxonomyRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_nodes(
        self, kind: str | None = None, *, include_inactive: bool = False
    ) -> list[TaxonomyNode]:
        statement = select(TaxonomyNode)
        if not include_inactive:
            statement = statement.where(TaxonomyNode.is_active.is_(True))
        if kind is not None:
            statement = statement.where(TaxonomyNode.kind == kind)
        result = await self._session.scalars(
            statement.order_by(TaxonomyNode.kind, TaxonomyNode.name)
        )
        return list(result)

    async def get(self, node_id: UUID) -> TaxonomyNode | None:
        return await self._session.get(TaxonomyNode, node_id)

    async def get_by_slug(self, slug: str) -> TaxonomyNode | None:
        return await self._session.scalar(select(TaxonomyNode).where(TaxonomyNode.slug == slug))

    async def create(
        self,
        *,
        kind: str,
        parent_id: UUID | None,
        slug: str,
        name: str,
        description: str,
        synonyms: list[str],
    ) -> TaxonomyNode:
        node = TaxonomyNode(
            kind=kind,
            parent_id=parent_id,
            slug=slug,
            name=name,
            description=description,
            synonyms=synonyms,
        )
        self._session.add(node)
        await self._session.flush()
        return node

    async def commit(self) -> None:
        await self._session.commit()
