from datetime import datetime

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import UuidPkMixin


class NetworkRateHit(UuidPkMixin, Base):
    __tablename__ = "network_rate_hits"
    __table_args__ = (Index("ix_network_rate_hits_scope_host_created", "scope", "client_host", "created_at"),)

    scope: Mapped[str] = mapped_column(String(40), nullable=False)
    client_host: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
