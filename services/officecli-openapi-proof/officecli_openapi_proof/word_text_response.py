"""Representation of OfficeCLI 1.0.152 Word inspection --json output.

Source owner: iOfficeAI/OfficeCLI commit ffa8a0afbe2e9686abd636368e3da38c50f22131,
WordHandler.View.cs:914-963 (outline), text producer, and Core/OutputFormatter.cs:55-74,181-194.
These types describe member positions, never grant trust to document values.
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel, ConfigDict, Field, JsonValue, SerializeAsAny, WrapValidator,
    StrictBool, StrictInt, StrictStr, field_validator, model_validator,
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


class OfficeCliWordOutlineHeading(_NativeObject):
    line: StrictInt
    text: StrictStr
    style: StrictStr
    level: StrictInt


class OfficeCliWordOutlineData(_NativeObject):
    # No Body produces an empty object; populated output has these six members.
    fileName: StrictStr = Field(default=None)
    paragraphs: StrictInt = Field(default=None)
    tables: StrictInt = Field(default=None)
    images: StrictInt = Field(default=None)
    equations: StrictInt = Field(default=None)
    headings: list[OfficeCliWordOutlineHeading] = Field(default=None)
    oleObjects: StrictInt = Field(default=None)
    formfields: StrictInt = Field(default=None)
    contentControls: StrictInt = Field(default=None)
    watermark: StrictStr = Field(default=None)
    headers: list[StrictStr] = Field(default=None)
    footers: list[StrictStr] = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def native_body_members(cls, value):
        if isinstance(value, dict) and value and not {
            "fileName", "paragraphs", "tables", "images", "equations", "headings"
        } <= value.keys():
            raise ValueError("native Word outline body is incomplete")
        return value


class OfficeCliWordOutlineEnvelope(OfficeCliWordTextEnvelope):
    data: OfficeCliWordOutlineData


class OfficeCliWordStatsCount(_NativeObject):
    label: StrictStr
    count: StrictInt


class OfficeCliWordStatsData(_NativeObject):
    # Pinned ViewAsStatsJson: six counters and three document-label histograms.
    paragraphs: StrictInt = Field(default=None)
    words: StrictInt = Field(default=None)
    totalCharacters: StrictInt = Field(default=None)
    emptyParagraphs: StrictInt = Field(default=None)
    consecutiveSpaces: StrictInt = Field(default=None)
    oleObjects: StrictInt = Field(default=None)
    styleDistribution: list[OfficeCliWordStatsCount] = Field(default=None)
    fontUsage: list[OfficeCliWordStatsCount] = Field(default=None)
    fontSizeUsage: list[OfficeCliWordStatsCount] = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def native_body_members(cls, value):
        if isinstance(value, dict) and value and not cls.model_fields.keys() <= value.keys():
            raise ValueError("native Word stats body is incomplete")
        return value

    @field_validator("styleDistribution", "fontUsage", "fontSizeUsage", mode="before")
    @classmethod
    def histogram_labels_are_data(cls, value):
        return [{"label": label, "count": count} for label, count in value.items()] if isinstance(value, dict) else value


class OfficeCliWordStatsEnvelope(OfficeCliWordTextEnvelope):
    data: OfficeCliWordStatsData


class OfficeCliDocumentNode(_NativeObject):
    # Native Core/DocumentNode.cs. Nested format maps remain document data.
    path: StrictStr
    type: StrictStr
    text: StrictStr = Field(default=None)
    preview: StrictStr = Field(default=None)
    style: StrictStr = Field(default=None)
    childCount: StrictInt
    format: dict[str, JsonValue]
    children: list[JsonValue]


class OfficeCliDocumentChildren(OfficeCliDocumentNode):
    children: list[OfficeCliDocumentNode]


class OfficeCliDocumentTree(OfficeCliDocumentNode):
    # Native inspect depth is already bounded to two; no recursive schema ref.
    children: list[OfficeCliDocumentChildren]


class OfficeCliFormFieldFormat(_NativeObject):
    # Pinned FormFieldToNode emits this optional boolean; other keys stay data.
    calcOnExit: StrictBool = Field(default=None)


class OfficeCliFormFieldNode(OfficeCliDocumentNode):
    type: Literal["formfield"]
    childCount: StrictInt = Field(ge=0, le=0)
    format: OfficeCliFormFieldFormat
    children: list[JsonValue] = Field(max_length=0)


class OfficeCliTableFormat(_NativeObject):
    tblLook: StrictStr = Field(default=None)
    firstRow: StrictBool = Field(default=None)
    firstCol: StrictBool = Field(default=None)
    bandedRows: StrictBool = Field(default=None)
    colWidths: StrictStr = Field(default=None)


class OfficeCliCellFormat(_NativeObject):
    hideMark: StrictBool = Field(default=None)


class OfficeCliTableCell(OfficeCliDocumentNode):
    type: Literal["cell"]
    format: OfficeCliCellFormat


class OfficeCliTableRow(OfficeCliDocumentChildren):
    type: Literal["row"]
    children: list[OfficeCliTableCell]


class OfficeCliTableNode(OfficeCliDocumentTree):
    type: Literal["table"]
    format: OfficeCliTableFormat
    children: list[OfficeCliTableRow]


class OfficeCliWordNodesData(_NativeObject):
    matches: StrictInt = Field(ge=0)
    results: list[OfficeCliFormFieldNode] | list[OfficeCliTableNode] | list[OfficeCliDocumentTree]


class OfficeCliNodePagination(_NativeObject):
    # Existing HTTP bounded_result fields; native matches remains untouched.
    offset: StrictInt
    returned: StrictInt
    total: StrictInt
    complete: StrictBool
    next_offset: StrictInt | None


class OfficeCliWordNodesEnvelope(OfficeCliWordTextEnvelope):
    # Native query and non-root get share OutputFormatter.NodesResult.
    data: OfficeCliWordNodesData
    pagination: OfficeCliNodePagination = Field(default=None)


class OfficeCliWordRootFormat(_NativeObject):
    # app.openapi() supplies property positions from installed CLI help.
    # No property value acquires a public role.
    __pydantic_extra__: dict[str, JsonValue] = Field(init=False)


class OfficeCliWordRootNode(OfficeCliDocumentNode):
    path: Literal["/"]
    type: Literal["document"]
    format: OfficeCliWordRootFormat
    children: list[OfficeCliDocumentNode]


class OfficeCliWordGetData(_NativeObject):
    matches: StrictInt = Field(ge=1, le=1)
    results: list[OfficeCliWordRootNode] = Field(min_length=1, max_length=1)


class OfficeCliWordGetEnvelope(OfficeCliWordTextEnvelope):
    data: OfficeCliWordGetData


# Public schema retains the typed branch, serialization retains actual JSON.
# Applicability ALSO requires the actual native inspect_office_document call,
# view text/outline or native NodesResult from get/query, version=1.0.152.
# Other shapes remain opaque JsonValue, including unselected JSON fragments.
def _unchanged_json(value, handler):
    return value

OfficeCliDocumentResult = SerializeAsAny[
    Annotated[OfficeCliWordTextEnvelope | OfficeCliWordOutlineEnvelope | OfficeCliWordStatsEnvelope | OfficeCliWordGetEnvelope | OfficeCliWordNodesEnvelope | JsonValue,
              WrapValidator(_unchanged_json)]
]


def validate_word_result(result, *, version: str, command: str, mode: str = "annotated",
                         path: str | None = None, source: Path):
    """Validate pinned Word output; stats labels become ordinary data values."""
    if version != "1.0.152":
        return result
    nodes = command == "query" or command == "get" and isinstance(path, str) and path.startswith("/") and path != "/"
    stats = command == "view" and mode == "stats"
    if (nodes or stats) and (not isinstance(result, dict) or result.get("success") is not True):
        return result  # Other native outcomes keep the existing opaque JSON path.
    model = ({"text": OfficeCliWordTextEnvelope, "outline": OfficeCliWordOutlineEnvelope, "stats": OfficeCliWordStatsEnvelope}.get(mode)
             if command == "view" else OfficeCliWordGetEnvelope if command == "get" and path == "/"
             else OfficeCliWordNodesEnvelope if nodes else None)
    if model is not None:
        require_docx_package(source)
        validated = model.model_validate(result, strict=True)
        if stats:
            # The raw CLI bytes stay unchanged; only this HTTP representation
            # moves native dynamic labels from machine keys to string values.
            return validated.model_dump(mode="json", exclude_unset=True)
    return result
