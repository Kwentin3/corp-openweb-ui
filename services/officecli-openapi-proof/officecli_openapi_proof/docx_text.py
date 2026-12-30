"""Compare the native DOCX text before and after requested formatting."""
from collections import Counter
from itertools import product
import re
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


# Exact native operation published by the approved template guide. This grants
# no general XML editing authority during final restoration.
FORMTEXT_LOCK_COMMAND = {
    'command': 'raw-set', 'part': '/document',
    'xpath': '/w:document/w:body//w:fldChar[w:ffData]',
    'action': 'setattr', 'xml': 'w:fldLock=true',
}


CANONICAL_CACHED_TEXT_PATH = (
    r"/w:document/w:body/(?:w:p\[[1-9][0-9]*\]|"
    r"w:tbl\[[1-9][0-9]*\]/w:tr\[[1-9][0-9]*\]/w:tc\[[1-9][0-9]*\]/w:p\[[1-9][0-9]*\])"
    r"/w:r\[[1-9][0-9]*\]/w:t"
)
# Omitted ordinals are admitted only when the actual source owner binds them
# to one same-name child below the known simple body/table grammar.
_INDEX = r"(?:\[[1-9][0-9]*\])?"
CACHED_TEXT_PATH = (rf"/w:document/w:body/(?:w:p{_INDEX}|"
                    rf"w:tbl{_INDEX}/w:tr{_INDEX}/w:tc{_INDEX}/w:p{_INDEX})/w:r{_INDEX}/w:t")



def is_cached_text_replacement(command) -> bool:
    """The existing generic API reserves only this exact plain-text shape for caches."""
    if (not isinstance(command, dict)
            or set(command) != {'command', 'part', 'xpath', 'action', 'xml'}
            or command['command'] != 'raw-set' or command['part'] != '/document'
            or command['action'] != 'replace' or not isinstance(command['xpath'], str)
            or re.fullmatch(CACHED_TEXT_PATH, command['xpath']) is None
            or not isinstance(command['xml'], str) or '<!' in command['xml'] or '<?' in command['xml']):
        return False
    try:
        element = minidom.parseString(command['xml']).documentElement
        return (element.tagName == 'w:t' and element.namespaceURI == WORD_NS
                and dict(element.attributes.items()) == {
                    'xmlns:w': WORD_NS, 'xml:space': 'preserve'}
                and all(node.nodeType == node.TEXT_NODE for node in element.childNodes))
    except (ExpatError, ValueError):
        return False


def _cached_text_nodes(document):
    bodies = document.getElementsByTagNameNS(WORD_NS, 'body')
    if len(bodies) != 1:
        raise ValueError('missing native body')
    targets = {}
    for begin, separate, end in _body_fields(bodies[0]):
        metadata = begin.getElementsByTagNameNS(WORD_NS, 'ffData')
        if len(metadata) != 1 or len(metadata[0].getElementsByTagNameNS(WORD_NS, 'textInput')) != 1:
            continue
        runs = list(begin.parentNode.parentNode.childNodes)
        first, split, last = (runs.index(node.parentNode) for node in (begin, separate, end))
        instruction = ''.join(node.firstChild.data if node.firstChild else ''
            for run in runs[first + 1:split] if run.nodeType == run.ELEMENT_NODE
            for node in run.getElementsByTagNameNS(WORD_NS, 'instrText'))
        if instruction.strip() != 'FORMTEXT':
            continue
        for run in runs[split + 1:last]:
            if run.nodeType != run.ELEMENT_NODE:
                continue
            texts = [node for node in run.childNodes if node.nodeType == node.ELEMENT_NODE
                     and node.namespaceURI == WORD_NS and node.localName == 't']
            if len(texts) != 1:
                continue
            node, steps = texts[0], [('w:t',)]
            parent = node.parentNode
            while parent.nodeType == parent.ELEMENT_NODE:
                if parent.namespaceURI != WORD_NS:
                    raise ValueError('foreign native target namespace')
                if parent.localName in ('document', 'body'):
                    steps.append(('w:' + parent.localName,))
                else:
                    siblings = [child for child in parent.parentNode.childNodes
                                if child.nodeType == child.ELEMENT_NODE
                                and child.namespaceURI == WORD_NS and child.localName == parent.localName]
                    explicit = 'w:' + parent.localName + '[' + str(siblings.index(parent) + 1) + ']'
                    steps.append((explicit, 'w:' + parent.localName) if len(siblings) == 1 else (explicit,))
                parent = parent.parentNode
            path = '/' + '/'.join(step[0] for step in reversed(steps))
            # Reject deep/nested/foreign layouts before generating the bounded aliases.
            if re.fullmatch(CANONICAL_CACHED_TEXT_PATH, path) is None:
                continue
            for alias in product(*reversed(steps)):
                selected = '/' + '/'.join(alias)
                if selected in targets and targets[selected] is not node:
                    raise ValueError('ambiguous native cached target')
                targets[selected] = node
    return targets


def _xml_signature(node):
    """Compare namespace bindings and equivalent native table-style flag representations."""
    if node.nodeType == node.ELEMENT_NODE:
        attrs = []
        for item in node.attributes.values():
            if item.namespaceURI == 'http://www.w3.org/2000/xmlns/':
                parent, inherited = node.parentNode, None
                while parent is not None and parent.nodeType == parent.ELEMENT_NODE:
                    if parent.hasAttribute(item.name):
                        inherited = parent.getAttribute(item.name)
                        break
                    parent = parent.parentNode
                if inherited == item.value:
                    continue
            attrs.append((item.namespaceURI or '', item.name, item.value))
        if (node.namespaceURI == WORD_NS and node.localName == 'tblLook'
                and node.parentNode is not None and node.parentNode.nodeType == node.ELEMENT_NODE
                and node.parentNode.namespaceURI == WORD_NS and node.parentNode.localName in ('tblPr', 'tblPrEx')):
            # SDK3.4.1 TableLook.StrictTranslateAttribute (ISO29500-4§14.4.11)
            # folds complete, consistent flags into val. Word reads val only
            # without explicit flags (MS-OI29500§2.1.160c). Keep every unknown
            # bit/attribute; partial or contradictory flags are not equivalent.
            value = node.getAttributeNS(WORD_NS, 'val')
            if re.fullmatch(r'[0-9a-fA-F]{4}', value):
                bits = {'firstRow': 0x20, 'lastRow': 0x40, 'firstColumn': 0x80,
                        'lastColumn': 0x100, 'noHBand': 0x200, 'noVBand': 0x400}
                present = {name: node.getAttributeNS(WORD_NS, name) for name in bits
                           if node.hasAttributeNS(WORD_NS, name)}
                mask = int(value, 16)
                for name, flag in present.items():
                    if flag not in ('0', '1', 'true', 'false', 'on', 'off') or (
                            flag in ('1', 'true', 'on')) != bool(mask & bits[name]):
                        raise ValueError('native table style flags contradict their bitmask')
                attrs = [(namespace, name, val.upper() if namespace == WORD_NS and name.split(':')[-1] == 'val' else val)
                         for namespace, name, val in attrs
                         if not (len(present) == len(bits) and namespace == WORD_NS and name.split(':')[-1] in bits)]
        return (node.namespaceURI, node.tagName, tuple(sorted(attrs)),
                tuple(_xml_signature(child) for child in node.childNodes))
    return (node.nodeType, node.nodeValue)


def require_cached_text_replacements(source: Path, commands, result: Path | None = None) -> None:
    """Bind each actual source cache before CLI and verify only those native nodes changed."""
    try:
        with ZipFile(source) as before:
            document = minidom.parseString(before.read('word/document.xml'))
            targets = _cached_text_nodes(document)
            for command in commands:
                if not is_cached_text_replacement(command) or command['xpath'] not in targets:
                    raise ValueError('replacement is not an existing native FORMTEXT cache')
                old = targets[command['xpath']]
                expected = document.importNode(minidom.parseString(command['xml']).documentElement, deep=True)
                old.parentNode.replaceChild(expected, old)
                # Canonical and omitted-index aliases must follow the replacement node.
                for alias, target in list(targets.items()):
                    if target is old:
                        targets[alias] = expected
            if result is None:
                # Reject contradictory native metadata before the CLI effect.
                _xml_signature(document.documentElement)
                return
            with ZipFile(result) as after:
                actual = minidom.parseString(after.read('word/document.xml'))
                if _xml_signature(document.documentElement) != _xml_signature(actual.documentElement):
                    raise ValueError('native draft changed text or metadata outside the selected cache')
                parts = {name for name in before.namelist() if name.startswith('word/') and name != 'word/document.xml'}
                if (parts != {name for name in after.namelist() if name.startswith('word/') and name != 'word/document.xml'}
                        or any(before.read(name) != after.read(name) for name in parts)):
                    raise ValueError('native draft changed another Word part')
    except (BadZipFile, KeyError, ValueError, TypeError, AttributeError, ExpatError) as error:
        raise OfficeCliFailure('plain cached-text draft requires actual unchanged native form-field targets') from error


def _body_fields(body):
    """Existing simple native body field binding, shared by both finalizers."""
    fields, opened, separated = [], None, None
    for field in body.getElementsByTagNameNS(WORD_NS, 'fldChar'):
        paragraph = field.parentNode.parentNode
        if paragraph.namespaceURI != WORD_NS or paragraph.localName != 'p':
            raise ValueError('unsupported field wrapper')
        kind = field.getAttributeNS(WORD_NS, 'fldCharType')
        if kind == 'begin' and opened is None:
            opened, separated = field, None
        elif (kind == 'separate' and opened is not None
              and opened.parentNode.parentNode is paragraph and separated is None):
            separated = field
        elif (kind == 'end' and opened is not None
              and opened.parentNode.parentNode is paragraph and separated is not None):
            fields.append((opened, separated, field))
            opened = separated = None
        else:
            raise ValueError('nested or malformed field boundary')
    if opened is not None:
        raise ValueError('unclosed field')
    return fields


def require_locked_formtext(source: Path, result: Path, commands) -> None:
    """Verify native CLI locked only the actual form fields and retained their data."""
    def fields(package):
        document = minidom.parseString(package.read('word/document.xml'))
        bodies = document.getElementsByTagNameNS(WORD_NS, 'body')
        if len(bodies) != 1:
            raise ValueError('missing native body')
        records = []
        for begin, separate, end in _body_fields(bodies[0]):
            runs = list(begin.parentNode.parentNode.childNodes)
            first, split, last = (runs.index(node.parentNode) for node in (begin, separate, end))
            if not first < split < last:
                raise ValueError('ambiguous native field runs')
            metadata = begin.getElementsByTagNameNS(WORD_NS, 'ffData')
            span = tuple(_xml_signature(node) for node in runs[first:last + 1])
            cached = ''.join(text.firstChild.data if text.firstChild else ''
                for run in runs[split + 1:last] if run.nodeType == run.ELEMENT_NODE
                for text in run.getElementsByTagNameNS(WORD_NS, 't'))
            identity = begin.cloneNode(deep=True)
            if identity.hasAttributeNS(WORD_NS, 'fldLock'):
                identity.removeAttributeNS(WORD_NS, 'fldLock')
            records.append((bool(metadata), _xml_signature(identity), cached, span,
                            begin.getAttributeNS(WORD_NS, 'fldLock')))
        if (sum(item[0] for item in records) != len(bodies[0].getElementsByTagNameNS(WORD_NS, 'ffData'))
                or not any(item[0] for item in records)):
            raise ValueError('ambiguous or absent native form fields')
        return records

    try:
        with ZipFile(source) as before, ZipFile(result) as after:
            old, new = fields(before), fields(after)
            if len(old) != len(new):
                raise ValueError('native field inventory changed')
            for left, right in zip(old, new):
                if left[0] != right[0]:
                    raise ValueError('native field identity changed')
                if not left[0]:
                    if left[3] != right[3]:
                        raise ValueError('PAGE or other non-form field changed')
                    continue
                expected = left[2]
                for command in commands[:-1]:
                    expected = expected.replace(command['props']['find'], command['props']['replace'])
                if left[1] != right[1] or right[4] != 'true' or right[2] != expected:
                    raise ValueError('form metadata, lock or cached value differs')
            # The prescribed command targets only the body. Header/footer PAGE
            # fields and all other Word parts remain the original bytes.
            parts = {name for name in before.namelist() if name.startswith('word/') and name != 'word/document.xml'}
            if parts != {name for name in after.namelist() if name.startswith('word/') and name != 'word/document.xml'}:
                raise ValueError('Word part inventory changed')
            if any(before.read(name) != after.read(name) for name in parts):
                raise ValueError('non-body Word part changed')
    except (BadZipFile, KeyError, ValueError, TypeError, AttributeError, ExpatError) as error:
        raise OfficeCliFailure('locked FORMTEXT restoration changed native fields or preserved metadata') from error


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
            if not main:  # OPC Override takes precedence, even when it is invalid.
                main = [part for part in types if part.tag == (
                    '{http://schemas.openxmlformats.org/package/2006/content-types}Default'
                ) and part.get('Extension', '').lower() == 'xml']
            if len(main) != 1 or main[0].get('ContentType') != (
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
            ):
                raise ValueError('not a DOCX Word main part')
            if ElementTree.fromstring(package.read('word/document.xml')).tag != WORD + 'document':
                raise ValueError('not a Word document root')
    except (BadZipFile, KeyError, ElementTree.ParseError, ValueError) as error:
        raise OfficeCliFailure('native Word text response requires actual DOCX bytes') from error


def synchronize_formtext_defaults(path: Path, officecli, field_paths: set[str] | None = None, *,
                                  expected_text: dict[str, str] | None = None) -> None:
    """Keep edited FORMTEXT values durable across Word's open/F9.

    OfficeCLI 1.0.152 writes only the result cache. Native query owns reading that
    cache; this compatibility step changes only the corresponding default attrs.
    With selected body paths, other fields retain their original defaults.
    Complete synchronization refuses fields outside the body. When completing
    ordinary edits, confirm their exact native text before changing defaults.
    """
    failure = 'FORMTEXT synchronization requires unambiguous native body field bindings'
    temporary = None
    try:
        with ZipFile(path) as package:
            document = minidom.parseString(package.read('word/document.xml'))
            wrappers = document.getElementsByTagNameNS(WORD_NS, 'ffData')
            if not wrappers:
                if expected_text:
                    raise ValueError('ordinary edit did not reach a body text field')
                return
            body = document.getElementsByTagNameNS(WORD_NS, 'body')
            if len(body) != 1 or list(wrappers) != list(body[0].getElementsByTagNameNS(WORD_NS, 'ffData')):
                raise ValueError('non-body form field')
            if field_paths is None:
                for name in package.namelist():
                    if name.startswith('word/') and name.endswith('.xml') and name != 'word/document.xml':
                        if minidom.parseString(package.read(name)).getElementsByTagNameNS(WORD_NS, 'ffData'):
                            raise ValueError('form field outside the body')
            _body_fields(body[0])

            result = json.loads(officecli.run('query', str(path), 'formfield', '--json').text)
            rows = result.get('data', {}).get('results')
            if (result.get('success') is not True or not isinstance(rows, list)
                    or result['data'].get('matches') != len(rows) or len(rows) < len(wrappers)
                    or (field_paths is None and len(rows) != len(wrappers))):
                raise ValueError('native field enumeration differs')
            changed = False
            remaining = set(expected_text or {})
            # Native formfield ordinals enumerate the body before headers/footers.
            for index, (wrapper, row) in enumerate(zip(wrappers, rows), 1):
                field_path = f'/formfield[{index}]'
                if field_paths is not None and field_path not in field_paths:
                    continue
                elements = [child for child in wrapper.childNodes if child.nodeType == child.ELEMENT_NODE]
                names = [child for child in elements if child.namespaceURI == WORD_NS and child.localName == 'name']
                types = [child for child in elements if child.namespaceURI == WORD_NS
                         and child.localName in ('textInput', 'checkBox', 'ddList')]
                if len(names) > 1 or len(types) != 1:
                    raise ValueError('ambiguous form field metadata')
                field_type = {'textInput': 'text', 'checkBox': 'checkbox', 'ddList': 'dropdown'}[types[0].localName]
                if field_paths is not None and field_type != 'text':
                    continue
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
                if (row.get('path') != field_path or row.get('type') != 'formfield'
                        or not isinstance(row.get('text'), str) or not isinstance(metadata, dict)
                        or metadata.get('type') != field_type
                        or metadata.get('name', '') != (names[0].getAttributeNS(WORD_NS, 'val') if names else '')
                        or metadata.get('default') != old):
                    raise ValueError('native field identity differs')
                if field_path in remaining:
                    if field_type != 'text' or row['text'] != expected_text[field_path]:
                        raise ValueError('ordinary edit did not produce the requested text')
                    remaining.remove(field_path)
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
            if remaining:
                raise ValueError('ordinary edit did not reach a selected body field')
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
