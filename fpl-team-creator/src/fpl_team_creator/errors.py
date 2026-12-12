"""User-facing errors — never leak stack traces to the default CLI."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError


class FplError(Exception):
    """Recoverable skill/CLI failure with a hint the user (or agent) can act on."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "fpl_error",
        hint: str | None = None,
        status: int = 1,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.hint = hint
        self.status = status

    def user_message(self) -> str:
        if self.hint:
            return f"{self}\nFix: {self.hint}"
        return str(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "schema_version": 1,
            "code": self.code,
            "error": str(self),
            "hint": self.hint,
        }


def format_validation_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc") or ()) or "input"
        parts.append(f"{loc}: {err.get('msg', 'invalid')}")
    return "Invalid input — " + "; ".join(parts[:8])
