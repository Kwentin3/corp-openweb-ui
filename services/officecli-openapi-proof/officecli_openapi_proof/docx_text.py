"""Compare the native DOCX text before and after requested formatting."""
from collections import Counter
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.dom import minidom
from xml.etree import ElementTree
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile

from .officecli import OfficeCliFailure

WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
WORD_NS = WORD[1:-1]


def require_docx_package(path: Path) -> None:
    """Confirm the actual Word main part, independently of a caller filename."""
    try:
        with ZipFile(path) as package:
            relationships = ElementTree.fromstring(package.read('_rels/.rels'))
            office = [part for part in relationships if part.get('Type') in {
                'http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument',
                'http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument',
            }]
            if (len(office) != 1 or office[0].get('TargetMode') == 'External'
                    or office[0].get('Target', '').lstrip('/') != 'word/document.xml'):
                raise ValueError('not a DOCX main document relationship')
            types = ElementTree.fromstring(package.read('[Content_Types].xml'))
            main = [part for part in types if part.get('PartName') == '/word/document.xml']
            if len(main) != 1 or main[0].get('ContentType') != (
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
            ):
                raise ValueError('not a DOCX Word main part')
            if ElementTree.fromstring(package.read('word/document.xml')).tag != WORD + 'document':
                raise ValueError('not a Word document root')
    except (BadZipFile, KeyError, ElementTree.ParseError, ValueError) as error:
        raise OfficeCliFailure('native Word text response requires actual DOCX bytes') from error


def synchronize_formtext_defaults(path: Path, officecli) -> None:
    """Freeze completed FORMTEXT values for Word's open/F9, which uses ffData defaults.

    OfficeCLI 1.0.152 writes only the result cache. Native query owns reading that
    cache; this compatibility step changes only the corresponding default attrs.
    Header/nested fields are refused rather than guessing the native ordinal.
    """
    failure = 'FORMTEXT final restoration requires unambiguous native body field bindings'
    temporary = None
    try:
        with ZipFile(path) as package:
            document = minidom.parseString(package.read('word/document.xml'))
            wrappers = document.getElementsByTagNameNS(WORD_NS, 'ffData')
            if not wrappers:
                return
            body = document.getElementsByTagNameNS(WORD_NS, 'body')
            if len(body) != 1 or list(wrappers) != list(body[0].getElementsByTagNameNS(WORD_NS, 'ffData')):
                raise ValueError('non-body form field')
            for name in package.namelist():
                if name.startswith('word/') and name.endswith('.xml') and name != 'word/document.xml':
                    if minidom.parseString(package.read(name)).getElementsByTagNameNS(WORD_NS, 'ffData'):
                        raise ValueError('form field outside the body')
            # Confirm simple, same-paragraph field boundaries, not their results.
            opened, separated = None, False
            for field in body[0].getElementsByTagNameNS(WORD_NS, 'fldChar'):
                paragraph = field.parentNode.parentNode
                if paragraph.namespaceURI != WORD_NS or paragraph.localName != 'p':
                    raise ValueError('unsupported field wrapper')
                kind = field.getAttributeNS(WORD_NS, 'fldCharType')
                if kind == 'begin' and opened is None:
                    opened, separated = paragraph, False
                elif kind == 'separate' and opened is paragraph and not separated:
                    separated = True
                elif kind == 'end' and opened is paragraph and separated:
                    opened = None
                else:
                    raise ValueError('nested or malformed field boundary')
            if opened is not None:
                raise ValueError('unclosed field')

            result = json.loads(officecli.run('query', str(path), 'formfield', '--json').text)
            rows = result.get('data', {}).get('results')
            if (result.get('success') is not True or not isinstance(rows, list)
                    or len(rows) != len(wrappers) or result['data'].get('matches') != len(rows)):
                raise ValueError('native field enumeration differs')
            changed = False
            for index, (wrapper, row) in enumerate(zip(wrappers, rows), 1):
                elements = [child for child in wrapper.childNodes if child.nodeType == child.ELEMENT_NODE]
                names = [child for child in elements if child.namespaceURI == WORD_NS and child.localName == 'name']
                types = [child for child in elements if child.namespaceURI == WORD_NS
                         and child.localName in ('textInput', 'checkBox', 'ddList')]
                if len(names) > 1 or len(types) != 1:
                    raise ValueError('ambiguous form field metadata')
                field_type = {'textInput': 'text', 'checkBox': 'checkbox', 'ddList': 'dropdown'}[types[0].localName]
                defaults = [child for child in types[0].childNodes if child.nodeType == child.ELEMENT_NODE
                            and child.namespaceURI == WORD_NS and child.localName == 'default']
                if len(defaults) > 1 or (defaults and not defaults[0].hasAttributeNS(WORD_NS, 'val')):
                    raise ValueError('ambiguous form field default')
                old = defaults[0].getAttributeNS(WORD_NS, 'val') if defaults else None
                if old is not None and field_type == 'checkbox':
                    if old not in ('true', 'false', '1', '0', 'on', 'off'):
                        raise ValueError('unsupported checkbox default')
                    old = old in ('true', '1', 'on')
                if old is not None and field_type == 'dropdown':
                    old = int(old)
                metadata = row.get('format', {})
                if (row.get('path') != f'/formfield[{index}]' or row.get('type') != 'formfield'
                        or not isinstance(row.get('text'), str) or not isinstance(metadata, dict)
                        or metadata.get('type') != field_type
                        or metadata.get('name', '') != (names[0].getAttributeNS(WORD_NS, 'val') if names else '')
                        or metadata.get('default') != old):
                    raise ValueError('native field identity differs')
                if field_type != 'text' or old == row['text']:
                    continue
                if defaults:
                    defaults[0].getAttributeNodeNS(WORD_NS, 'val').value = row['text']
                else:
                    if not types[0].prefix:
                        raise ValueError('unprefixed default insertion is unsupported')
                    default = document.createElementNS(WORD_NS, types[0].prefix + ':default')
                    following = next((child for child in types[0].childNodes if child.nodeType == child.ELEMENT_NODE
                                      and child.localName != 'type'), None)
                    types[0].insertBefore(default, following)
                    default.setAttributeNS(WORD_NS, types[0].prefix + ':val', row['text'])
                changed = True
            if not changed:
                return
            with NamedTemporaryFile(dir=path.parent, prefix='formtext-final-', suffix='.docx', delete=False) as output:
                temporary = Path(output.name)
            with ZipFile(temporary, 'w') as output:
                output.comment = package.comment
                for item in package.infolist():
                    output.writestr(item, document.toxml(encoding='utf-8', standalone=document.standalone)
                                    if item.filename == 'word/document.xml' else package.read(item.filename))
        os.replace(temporary, path)
    except (BadZipFile, KeyError, ValueError, TypeError, AttributeError, ExpatError) as error:
        raise OfficeCliFailure(failure) from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def body_paragraphs(path: Path) -> tuple[str, ...]:
    try:
        with ZipFile(path) as package:
            document = ElementTree.fromstring(package.read('word/document.xml'))
        body = document.find(WORD + 'body')
        if body is None:
            raise ValueError('missing body')
        return tuple(text for paragraph in body.iter(WORD + 'p')
                     if (text := ''.join(part.text or '' for part in paragraph.iter(WORD + 't'))).strip())
    except (BadZipFile, KeyError, ElementTree.ParseError, ValueError) as error:
        raise OfficeCliFailure('native DOCX text could not be checked') from error


def require_preserved_text(source: tuple[str, ...], result: tuple[str, ...]) -> None:
    """Formatting may insert requested fields, preserving every source paragraph in order."""
    if not source:
        raise OfficeCliFailure('native source import produced no document text')
    failure = ('formatting changed, removed, reordered or duplicated prepared text; '
               'use formatting properties and append the requested fields; no document was published')
    result_counts = Counter(result)
    if any(result_counts[text] != count for text, count in Counter(source).items()):
        raise OfficeCliFailure(failure)
    position = 0
    for text in source:
        try:
            position = result.index(text, position) + 1
        except ValueError as error:
            raise OfficeCliFailure(failure) from error
