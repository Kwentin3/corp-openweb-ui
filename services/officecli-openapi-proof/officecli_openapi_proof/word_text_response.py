"""Representation of OfficeCLI 1.0.152 Word view text --json output.

Source owner: iOfficeAI/OfficeCLI commit ffa8a0afbe2e9686abd636368e3da38c50f22131,
WordHandler.View.cs:1035-1171 and Core/OutputFormatter.cs:55-74,181-194.
These types describe member positions, never grant trust to document values.
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel, ConfigDict, Field, JsonValue, SerializeAsAny, WrapValidator,
    StrictInt, StrictStr, field_validator,
)

from .docx_text import require_docx_package


class _NativeObject(BaseModel):
    # Extra members survive unchanged; they are not declared structural positions.
    model_config = ConfigDict(strict=True, extra="allow")


class OfficeCliWarning(_NativeObject):
    message: StrictStr
    # Native WhenWritingNull omits these members. Defaults are only for
    # validation/schema; validated models never replace the original JSON.
    code: StrictStr = Field(default=None)
    suggestion: StrictStr = Field(default=None)
    kind: StrictStr = Field(default=None)
    key: StrictStr = Field(default=None)
    value: StrictStr = Field(default=None)
    available: list[StrictStr] = Field(default=None)


class OfficeCliWordTextFormField(_NativeObject):
    type: Literal["text", "checkbox", "dropdown"]
    value: StrictStr
    name: StrictStr = Field(default=None)


class OfficeCliWordTextElement(_NativeObject):
    path: StrictStr
    # Structural OOXML elements can use LocalName, beyond paragraph/table/equation.
    type: StrictStr
    text: StrictStr = Field(default=None)
    # SDT alias/tag is document content; without one the native producer emits true.
    sdt: StrictStr | Literal[True] = Field(default=None)
    formFields: list[OfficeCliWordTextFormField] = Field(default=None)

    @field_validator("sdt", mode="before")
    @classmethod
    def native_sdt_value(cls, value):
        if not isinstance(value, str) and value is not True:
            raise ValueError("native Word text sdt must be a string or true")
        return value


class OfficeCliWordTextData(_NativeObject):
    elements: list[OfficeCliWordTextElement]
    # Absent when the native document has no Body. Count precedes filtering.
    totalElements: StrictInt = Field(default=None)


class OfficeCliWordTextEnvelope(_NativeObject):
    model_config = ConfigDict(
        strict=True, extra="allow",
        json_schema_extra={"$id": "urn:officecli:1.0.152:word:view:text"},
    )
    success: Literal[True]
    data: OfficeCliWordTextData
    warnings: list[OfficeCliWarning] = Field(default=None)

    @field_validator("success", mode="before")
    @classmethod
    def native_success_value(cls, value):
        if value is not True:
            raise ValueError("native Word text inspection requires success=true")
        return value


# Public schema retains the typed branch, serialization retains actual JSON.
# Applicability ALSO requires the actual native inspect_office_document call,
# command=view, mode=text, version=1.0.152. Other outputs remain opaque JsonValue.
def _unchanged_json(value, handler):
    return value

OfficeCliDocumentResult = SerializeAsAny[
    Annotated[OfficeCliWordTextEnvelope | JsonValue, WrapValidator(_unchanged_json)]
]


def validate_word_text_result(result, *, version: str, command: str, mode: str, source: Path):
    """Validate the selected native producer branch without reserializing it."""
    if version == "1.0.152" and command == "view" and mode == "text":
        require_docx_package(source)
        OfficeCliWordTextEnvelope.model_validate(result, strict=True)
    return result
