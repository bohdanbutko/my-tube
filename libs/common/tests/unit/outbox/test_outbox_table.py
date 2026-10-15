from sqlalchemy import BigInteger, DateTime, MetaData, Table, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from mytube_common.outbox import outbox_table


def make() -> Table:
    return outbox_table(MetaData())


def test_the_table_is_called_outbox_and_is_added_to_the_given_metadata():
    metadata = MetaData()

    table = outbox_table(metadata)

    assert table.name == "outbox"
    assert metadata.tables["outbox"] is table


def test_the_table_has_the_expected_columns():
    columns = make().c

    assert list(columns.keys()) == [
        "seq",
        "id",
        "topic",
        "type",
        "source",
        "key",
        "time",
        "payload",
        "published_at",
    ]
    assert isinstance(columns.seq.type, BigInteger)
    assert isinstance(columns.id.type, Uuid)
    assert isinstance(columns.payload.type, JSONB)
    for name in ("time", "published_at"):
        column_type = columns[name].type
        assert isinstance(column_type, DateTime)
        assert column_type.timezone is True


def test_seq_is_the_primary_key_and_the_id_is_unique():
    table = make()

    assert [column.name for column in table.primary_key.columns] == ["seq"]
    assert table.c.id.unique is True


def test_only_published_at_may_be_empty():
    nullable = [column.name for column in make().c if column.nullable]

    assert nullable == ["published_at"]


def test_unpublished_rows_have_a_partial_index_on_seq():
    (index,) = make().indexes

    assert [column.name for column in index.columns] == ["seq"]
    assert str(index.dialect_options["postgresql"]["where"]) == "published_at IS NULL"
