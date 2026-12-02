"""Errors people can read. The message is Vietnamese; the code is for the interface."""

from fastapi import HTTPException


class Problem(HTTPException):
    def __init__(
        self,
        status: int,
        code: str,
        message_vi: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            status_code=status,
            detail={"code": code, "message_vi": message_vi},
            headers=headers,
        )
        self.code, self.message_vi = code, message_vi
