from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Protocol

import httpx


def native_file_content_path(file_id: str) -> str:
    """Public native content route for an authorized file identity."""
    return f"/api/v1/files/{file_id}/content"


class OpenWebUiFailure(RuntimeError):
    pass


class OpenWebUiUnauthorized(OpenWebUiFailure):
    """The forwarded OpenWebUI session was rejected by its native owner."""


class OpenWebUiAmbiguousAttachment(OpenWebUiFailure):
    """The current native message has more than one possible DOCX source."""


@dataclass(frozen=True)
class NativeAttachment:
    file_id: str
    name: str


@dataclass(frozen=True)
class NativeTextSource:
    message_id: str
    text: str


@dataclass(frozen=True)
class NativeNoteTextSource:
    note_id: str
    text: str


class OpenWebUiClient(Protocol):
    def verify_session(self, authorization: str) -> None: ...

    def resolve_previous_assistant_text(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeTextSource: ...

    def resolve_completed_assistant_text(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeTextSource: ...

    def resolve_note_text(
        self, note_id: str, authorization: str
    ) -> NativeNoteTextSource: ...

    def resolve_nearest_docx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str: ...

    def resolve_nearest_xlsx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str: ...

    def resolve_nearest_pptx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str: ...

    def has_nearest_pptx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> bool: ...

    def resolve_nearest_image_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeAttachment: ...

    def download(self, file_id: str, authorization: str, destination: Path) -> None: ...

    def upload(
        self, source: Path, output_name: str, authorization: str, content_type: str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ) -> dict[str, Any]: ...

    def attach(
        self, chat_id: str, message_id: str, native_file: dict[str, Any], authorization: str,
        fallback_name: str = "updated.docx", content_type: str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ) -> None: ...

    def delete(self, file_id: str, authorization: str) -> None: ...


class HttpOpenWebUiClient:
    """Public, caller-authorized OpenWebUI Files and chat-event API adapter."""

    def __init__(self, base_url: str, timeout_seconds: int) -> None:
        self._base_url = base_url
        self._timeout_seconds = timeout_seconds

    def _headers(self, authorization: str) -> dict[str, str]:
        return {"Authorization": authorization}

    def _request(self, method: str, path: str, authorization: str, **kwargs: Any) -> httpx.Response:
        if not self._base_url:
            raise OpenWebUiFailure("OPENWEBUI_BASE_URL is required for document operations")
        try:
            response = httpx.request(
                method,
                f"{self._base_url}{path}",
                headers=self._headers(authorization),
                timeout=self._timeout_seconds,
                follow_redirects=False,
                **kwargs,
            )
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {401, 403}:
                raise OpenWebUiUnauthorized("forwarded OpenWebUI session was rejected") from error
            raise OpenWebUiFailure(f"OpenWebUI public API {method} {path} failed") from error
        except httpx.HTTPError as error:
            raise OpenWebUiFailure(f"OpenWebUI public API {method} {path} failed") from error

    def verify_session(self, authorization: str) -> None:
        """Verify the caller through the native endpoint supporting sessions and subagents."""
        self._request("GET", "/api/v1/users/permissions", authorization)

    def download(self, file_id: str, authorization: str, destination: Path) -> None:
        response = self._request("GET", native_file_content_path(file_id), authorization)
        destination.write_bytes(response.content)

    def resolve_previous_assistant_text(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeTextSource:
        """Bind the prepared answer through the current turn's native parent IDs."""
        messages = self._native_messages(chat_id, authorization)
        current = messages.get(message_id)
        if not isinstance(current, dict) or current.get("role") != "assistant":
            raise OpenWebUiFailure("current native assistant message is unavailable")
        question_id = current.get("parentId")
        question = messages.get(question_id) if isinstance(question_id, str) else None
        if not isinstance(question, dict) or question.get("role") != "user":
            raise OpenWebUiFailure("current native user message is unavailable")
        source_id = question.get("parentId")
        return self._completed_assistant_source(messages, source_id)

    def resolve_completed_assistant_text(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeTextSource:
        """Resolve the exact completed message selected by the native Action."""
        return self._completed_assistant_source(self._native_messages(chat_id, authorization), message_id)

    def resolve_note_text(self, note_id: str, authorization: str) -> NativeNoteTextSource:
        """Read the canonical Markdown through the caller-authorized Notes API."""
        if not re.fullmatch(r"[A-Za-z0-9-]{1,128}", note_id):
            raise OpenWebUiFailure("source_note_id must be an opaque native note id")
        note = self._request("GET", f"/api/v1/notes/{note_id}", authorization).json()
        if not isinstance(note, dict) or note.get("id") != note_id:
            raise OpenWebUiFailure("native note identity does not match source_note_id")
        data = note.get("data")
        content = data.get("content") if isinstance(data, dict) else None
        text = content.get("md") if isinstance(content, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise OpenWebUiFailure("native note has no prepared Markdown text")
        return NativeNoteTextSource(note_id=note_id, text=text)

    @staticmethod
    def _completed_assistant_source(messages: dict[str, Any], source_id: Any) -> NativeTextSource:
        source = messages.get(source_id) if isinstance(source_id, str) else None
        if not isinstance(source, dict) or source.get("role") != "assistant" or source.get("done") is not True:
            raise OpenWebUiFailure("selected completed assistant message is unavailable")
        text = source.get("content")
        if not isinstance(text, str) or not text.strip():
            raise OpenWebUiFailure("previous assistant message has no prepared text")
        return NativeTextSource(message_id=source_id, text=text)

    def resolve_nearest_docx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str:
        return self._resolve_nearest_attachment(
            chat_id, message_id, authorization, (".docx",)
        ).file_id

    def resolve_nearest_xlsx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str:
        return self._resolve_nearest_attachment(
            chat_id, message_id, authorization, (".xlsx",)
        ).file_id

    def resolve_nearest_pptx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> str:
        return self._resolve_nearest_attachment(
            chat_id, message_id, authorization, (".pptx",)
        ).file_id

    def has_nearest_pptx_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> bool:
        return bool(self._resolve_nearest_attachments(
            chat_id, message_id, authorization, (".pptx",)
        ))

    def resolve_nearest_image_attachment(
        self, chat_id: str, message_id: str, authorization: str
    ) -> NativeAttachment:
        return self._resolve_nearest_attachment(
            chat_id, message_id, authorization, (".png", ".jpg", ".jpeg", ".webp")
        )

    def _resolve_nearest_attachment(
        self, chat_id: str, message_id: str, authorization: str, suffixes: tuple[str, ...]
    ) -> NativeAttachment:
        matches = self._resolve_nearest_attachments(chat_id, message_id, authorization, suffixes)
        if not matches:
            label = "image" if len(suffixes) > 1 else suffixes[0][1:].upper()
            raise OpenWebUiFailure(f"no {label} attachment exists in the native message ancestry")
        if len(matches) != 1:
            label = "image" if len(suffixes) > 1 else suffixes[0][1:].upper()
            raise OpenWebUiAmbiguousAttachment(
                f"multiple {label} attachments exist in the nearest native message; use an explicit file_id"
            )
        return matches[0]

    def _native_messages(self, chat_id: str, authorization: str) -> dict[str, Any]:
        response = self._request("GET", f"/api/v1/chats/{chat_id}", authorization)
        try:
            chat_record = response.json()
            messages = chat_record["chat"]["history"]["messages"]
        except (KeyError, TypeError, ValueError) as error:
            raise OpenWebUiFailure("OpenWebUI chat did not contain native message history") from error
        if not isinstance(messages, dict):
            raise OpenWebUiFailure("OpenWebUI chat message history was not an object")
        return messages

    def _resolve_nearest_attachments(
        self, chat_id: str, message_id: str, authorization: str, suffixes: tuple[str, ...],
    ) -> list[NativeAttachment]:
        messages = self._native_messages(chat_id, authorization)

        visited: set[str] = set()
        current_id: str | None = message_id
        while current_id and current_id not in visited:
            visited.add(current_id)
            message = messages.get(current_id)
            if not isinstance(message, dict):
                raise OpenWebUiFailure("OpenWebUI chat ancestry contains a missing native message")
            files = message.get("files", [])
            if isinstance(files, list):
                matching_files: list[NativeAttachment] = []
                for native_file in files:
                    if not isinstance(native_file, dict):
                        continue
                    name = native_file.get("name") or native_file.get("filename") or ""
                    file_id = native_file.get("id") or native_file.get("url")
                    if (
                        isinstance(name, str)
                        and name.lower().endswith(suffixes)
                        and isinstance(file_id, str)
                        and all(existing.file_id != file_id for existing in matching_files)
                    ):
                        matching_files.append(NativeAttachment(file_id=file_id, name=name))
                if matching_files:
                    return matching_files
            parent_id = message.get("parentId")
            current_id = parent_id if isinstance(parent_id, str) else None

        if current_id:
            raise OpenWebUiFailure("OpenWebUI chat ancestry contains a cycle")
        return []

    def upload(
        self, source: Path, output_name: str, authorization: str, content_type: str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ) -> dict[str, Any]:
        with source.open("rb") as document:
            response = self._request(
                "POST",
                "/api/v1/files/?process=false",
                authorization,
                files={
                    "file": (
                        output_name,
                        document,
                        content_type,
                    )
                },
            )
        try:
            native_file = response.json()
        except ValueError as error:
            raise OpenWebUiFailure("OpenWebUI upload returned invalid JSON") from error
        if not isinstance(native_file, dict) or not isinstance(native_file.get("id"), str):
            raise OpenWebUiFailure("OpenWebUI upload did not return a native file id")
        return native_file

    def attach(
        self, chat_id: str, message_id: str, native_file: dict[str, Any], authorization: str,
        fallback_name: str = "updated.docx", content_type: str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ) -> None:
        file_id = native_file.get("id")
        if not isinstance(file_id, str) or not file_id:
            raise OpenWebUiFailure("OpenWebUI upload did not return a native file id")

        metadata = native_file.get("meta")
        metadata = metadata if isinstance(metadata, dict) else {}
        filename = native_file.get("filename")
        filename = filename if isinstance(filename, str) and filename else fallback_name
        chat_file = {
            "type": "file",
            "file": native_file,
            "id": file_id,
            "url": file_id,
            "name": filename,
            "status": "uploaded",
            "size": metadata.get("size"),
            "content_type": metadata.get(
                "content_type",
                content_type,
            ),
        }
        event_path = f"/api/v1/chats/{chat_id}/messages/{message_id}/event"
        event_data = {"files": [chat_file]}
        # In the pinned OpenWebUI runtime, ``files`` persists the attachment in
        # the native message history, while ``chat:message:files`` updates the
        # active chat. Both are native events with distinct responsibilities.
        self._request("POST", event_path, authorization, json={"type": "files", "data": event_data})
        self._request(
            "POST",
            event_path,
            authorization,
            json={"type": "chat:message:files", "data": event_data},
        )

    def delete(self, file_id: str, authorization: str) -> None:
        self._request("DELETE", f"/api/v1/files/{file_id}", authorization)
