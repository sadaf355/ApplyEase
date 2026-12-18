"""Static check (no database, no Alembic needed): the migrations describe the same tables and columns as the models.

If this fails, someone changed app/models.py without adding a migration (or the reverse).
"""
import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def model_columns() -> dict[str, dict[str, bool]]:
    tree = ast.parse((BACKEND / "app" / "models.py").read_text())
    tables: dict[str, dict[str, bool]] = {}
    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        name = None
        cols: dict[str, bool] = {}
        for stmt in cls.body:
            if isinstance(stmt, ast.Assign) and any(getattr(t, "id", "") == "__tablename__" for t in stmt.targets):
                name = ast.literal_eval(stmt.value)
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.value, ast.Call) and getattr(stmt.value.func, "id", "") == "mapped_column":
                col = stmt.target.id
                annotation = ast.unparse(stmt.annotation)
                explicit = {k.arg: k.value for k in stmt.value.keywords}
                nullable = "None" in annotation
                if "nullable" in explicit:
                    nullable = ast.literal_eval(explicit["nullable"])
                if "primary_key" in explicit:
                    nullable = False
                cols[col] = nullable
        if name:
            tables[name] = cols
    return tables


def migration_columns() -> dict[str, dict[str, bool]]:
    tables: dict[str, dict[str, bool]] = {}
    for path in sorted((BACKEND / "migrations" / "versions").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "op.create_table":
                name = ast.literal_eval(node.args[0])
                cols: dict[str, bool] = {}
                for arg in node.args[1:]:
                    if isinstance(arg, ast.Call) and ast.unparse(arg.func) == "sa.Column":
                        kw = {k.arg: ast.literal_eval(k.value) for k in arg.keywords if isinstance(k.value, ast.Constant)}
                        cols[ast.literal_eval(arg.args[0])] = bool(kw.get("nullable", True))
                tables[name] = cols
    return tables


def test_every_model_table_has_a_migration_and_vice_versa():
    assert set(model_columns()) == set(migration_columns())


def test_columns_and_nullability_match():
    models, migrations = model_columns(), migration_columns()
    for table, cols in models.items():
        assert set(cols) == set(migrations[table]), f"{table}: columns differ"
        for col, nullable in cols.items():
            assert migrations[table][col] == nullable, f"{table}.{col}: nullable differs"
