from app.database.sql_script import split_sql


def test_splits_plain_statements() -> None:
    assert split_sql("select 1; select 2;\n") == ["select 1", "select 2"]


def test_semicolons_inside_function_bodies_are_kept() -> None:
    script = """
    create function f() returns int language plpgsql as $$
    begin
        perform 1; return 2;
    end;
    $$;
    create function g() returns text language sql as $body$ select 'a;b' $body$;
    """
    statements = split_sql(script)
    assert len(statements) == 2
    assert "perform 1; return 2;" in statements[0]
    assert statements[1].endswith("$body$ select 'a;b' $body$")


def test_quotes_and_comments() -> None:
    script = "insert into t values ('it''s; fine'); -- trailing; comment\n/* block; */ select \"a;b\" from t;"
    assert split_sql(script) == [
        "insert into t values ('it''s; fine')",
        "-- trailing; comment\n/* block; */ select \"a;b\" from t",
    ]


def test_comment_only_chunks_dropped() -> None:
    assert split_sql("-- just a comment\n;\n  ;") == []


def test_real_migration_splits_cleanly() -> None:
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).parents[1] / "migrations" / "versions" / "0002_identity_and_tenancy.py"
    spec = importlib.util.spec_from_file_location("m0002", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]

    import re

    statements = split_sql(module.UPGRADE_SQL)
    code = [re.sub(r"^(\s*--[^\n]*\n)*\s*", "", s) for s in statements]  # drop leading comments
    creates = [s for s in code if s.lower().startswith("create function")]
    assert len(creates) == 7
    assert all(s.rstrip().endswith("$$") for s in creates)
    assert not any(s.count("$$") % 2 for s in statements)
