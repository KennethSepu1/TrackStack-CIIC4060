"""Static checks for graded project rules.

The Streamlit app must get all data through the REST API, so web_application/
may not import a database driver, an ORM or the backend package, and may not
contain SQL or connection strings. matplotlib and ORMs are banned everywhere.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_APP = ROOT / "web_application"

ORMS = {"sqlalchemy", "sqlmodel", "peewee", "pony", "tortoise", "django", "mongoengine"}
BANNED_EVERYWHERE = ORMS | {"matplotlib"}
DATABASE_DRIVERS = {"psycopg", "psycopg2", "psycopg_pool", "asyncpg", "pg8000", "sqlite3"}
BANNED_IN_WEB_APP = BANNED_EVERYWHERE | DATABASE_DRIVERS | {"backend"}

# SQL in this project is written in upper case, so these stay clear of UI text such as "Selected ping".
DATABASE_TEXT = [
    r"\bSELECT\b[^;]{0,200}?\bFROM\b",
    r"\bINSERT\s+INTO\b",
    r"\bUPDATE\s+\w+\s+SET\b",
    r"\bDELETE\s+FROM\b",
    r"\b(CREATE|DROP|ALTER)\s+TABLE\b",
    r"postgres(ql)?://",
    r"\bDATABASE_URL\b",
    r"projectfall2026",
    r"psycopg",
    r"matplotlib|pyplot",
]


def project_files(folder, pattern):
    """Files under folder, skipping virtual environments, caches and hidden folders."""
    return sorted(
        path for path in folder.rglob(pattern)
        if not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(folder).parts[:-1])
    )


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0]


def requirement_names(path):
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line and not line.startswith("-"):
            names.add(re.split(r"[\[<>=!~;\s]", line, maxsplit=1)[0].lower().replace("-", "_"))
    return names


def test_web_application_imports_no_database_driver_orm_or_backend_code():
    files = project_files(WEB_APP, "*.py")
    assert files, "web_application/ has no Python files to check"

    found = [
        f"{path.relative_to(ROOT)} imports {module}"
        for path in files
        for module in imported_modules(path)
        if module in BANNED_IN_WEB_APP
    ]

    assert found == []


def test_web_application_contains_no_sql_or_database_settings():
    # README.md is skipped: its prose says the app never connects to the database.
    files = project_files(WEB_APP, "*.py") + [WEB_APP / ".streamlit" / "secrets.toml.example"]

    found = [
        f"{path.relative_to(ROOT)} matches {pattern}"
        for path in files
        for pattern in DATABASE_TEXT
        if re.search(pattern, path.read_text(encoding="utf-8"))
    ]

    assert found == []


def test_web_application_requirements_have_no_database_driver_orm_or_matplotlib():
    names = requirement_names(WEB_APP / "requirements.txt")

    assert names
    assert names & (BANNED_IN_WEB_APP | {"psycopg_binary", "psycopg2_binary"}) == set()


def test_no_orm_or_matplotlib_anywhere_in_the_project():
    imports = [
        f"{path.relative_to(ROOT)} imports {module}"
        for path in project_files(ROOT, "*.py")
        for module in imported_modules(path)
        if module in BANNED_EVERYWHERE
    ]
    requirements = [
        f"{path.relative_to(ROOT)} lists {name}"
        for path in project_files(ROOT, "*requirements*.txt")
        for name in requirement_names(path)
        if name in BANNED_EVERYWHERE
    ]

    assert imports == []
    assert requirements == []
