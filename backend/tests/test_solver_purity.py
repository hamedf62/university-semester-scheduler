import pathlib

FORBIDDEN = ("sqlmodel", "fastapi", "sqlalchemy", "app.db", "app.api")


def test_solver_package_has_no_io_dependencies():
    solver_dir = pathlib.Path(__file__).resolve().parents[1] / "app" / "solver"
    offenders = []
    for path in solver_dir.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if f"import {token}" in text or f"from {token}" in text:
                offenders.append((path.name, token))
    assert offenders == []
