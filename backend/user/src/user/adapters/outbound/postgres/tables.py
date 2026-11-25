from sqlalchemy import Column, DateTime, MetaData, Table, Text, Uuid

metadata = MetaData()

profiles = Table(
    "profiles",
    metadata,
    Column("user_id", Uuid, primary_key=True),
    Column("display_name", Text, nullable=False),
    Column("bio", Text, nullable=False),
    Column("avatar_key", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
