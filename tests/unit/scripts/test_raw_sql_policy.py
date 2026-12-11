from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from scripts.lint.py.architecture.raw_sql_policy.checker import check_file, run_check


def _check(tmp_path: Path, source: str) -> list[str]:
    target = tmp_path / "sample.py"
    target.write_text(dedent(source), encoding="utf-8")
    return [str(issue) for issue in check_file(Path("sample.py"), tmp_path)]


def test_detects_literal_fstring_concatenation_format_and_text_variable(tmp_path: Path) -> None:
    issues = _check(
        tmp_path,
        """
        from sqlalchemy import text

        db.execute("SELECT 1")
        db.execute(f"SELECT {value}")
        db.execute("SELECT " + value)
        db.execute("SELECT %s" % value)
        db.execute("SELECT {}".format(value))
        query = "SELECT 1"
        db.execute(text(query))
        """,
    )
    assert len(issues) == 6


def test_allows_expressions_variables_metadata_and_call_results(tmp_path: Path) -> None:
    assert (
        _check(
            tmp_path,
            """
        from sqlalchemy import Index, select, text

        session.execute(select(Model))
        session.execute(statement)
        session.execute(make_statement())
        Index("active_idx", Model.id, postgresql_where=text("active"))
        """,
        )
        == []
    )


def test_accepts_concrete_call_or_loop_exemption_and_rejects_empty_or_generic(tmp_path: Path) -> None:
    issues = _check(
        tmp_path,
        """
        # lint: raw-sql-exempt - PostgreSQL SET LOCAL ROLE requires a role identifier.
        db.execute(f"SET LOCAL ROLE {role}")

        # lint: raw-sql-exempt -
        db.execute("SELECT 1")

        # lint: raw-sql-exempt - PostgreSQL
        db.execute("SELECT 2")

        # lint: raw-sql-exempt - PostgreSQL advisory lock serializes role updates.
        for query in queries:
            db.execute(query.format(name=name))

        # lint: raw-sql-exempt - PostgreSQL catalog inspection requires vendor-specific SQL.
        def use_function_scope_reason(db):
            db.execute("SELECT current_user")
        """,
    )
    assert len(issues) == 3


def test_covers_driver_apis_and_ignores_non_string_variables(tmp_path: Path) -> None:
    issues = _check(
        tmp_path,
        """
        connection.exec_driver_sql("SELECT 1")
        connection.executemany(f"INSERT INTO x VALUES ({value})")
        connection.fetch("SELECT 1")
        connection.fetchrow("SELECT 1")
        connection.fetchval("SELECT 1")
        connection.execute(sql_value)
        connection.execute(build_query())
        other.execute("SELECT 1")
        """,
    )
    assert len(issues) == 6


def test_migration_sql_is_checked_and_metadata_text_is_not_execution(tmp_path: Path) -> None:
    source = tmp_path / "database_migrations" / "versions" / "new_revision.py"
    source.parent.mkdir(parents=True)
    source.write_text(
        dedent(
            """
            from sqlalchemy import Index, text

            Index("active_idx", "active", postgresql_where=text("active"))

            def upgrade(connection):
                connection.execute("CREATE TABLE new_table (id integer)")
            """
        ),
        encoding="utf-8",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert issues[0].path == Path("database_migrations/versions/new_revision.py")
    assert issues[0].line == 7
