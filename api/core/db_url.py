"""Assemble a DATABASE_URL from discrete parts (how Secrets Manager hands them to ECS)."""

from urllib.parse import quote


def build(*, host: str, port: str | int | None, name: str, user: str, password: str) -> str:
    return (
        f"postgres://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port or 5432}/{name}"
    )
