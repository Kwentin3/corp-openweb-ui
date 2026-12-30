"""Local CPU NER provider from Docx Anonymizer v0.5.2.

Runtime portion of tools/ner-train/compare_natasha.py, common.py and src/core/ner/bio.js at
ef81e14bccf8aea13a95639579546ee012030316, Apache-2.0 (see docx-anonymizer-LICENSE.txt).
Upstream: https://github.com/argmaster-dev/docx-anonymizer
Modified: extract runtime-only inference, disable skipLowercaseWindows for
privacy coverage and verify the local immutable release pack.
"""

import hashlib
import json
import re
from pathlib import Path

import regex

LABELS = ["O", "B-PER", "I-PER", "B-ORG", "I-ORG", "B-LOC", "I-LOC"]
TYPES = ("PER", "ORG", "LOC")

MAX_LEN = 128
BATCH = 8



def softmax(x):
    import numpy as np
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def decode_word(p):
    """src/core/ner/bio.js decodeWord: (tag, type, prob) from the softmax vector of the first sub-token."""
    m = {"O": float(p[0]), "PER": float(p[1] + p[2]), "ORG": float(p[3] + p[4]), "LOC": float(p[5] + p[6])}
    b = {"PER": float(p[1]), "ORG": float(p[3]), "LOC": float(p[5])}
    best = "O"
    for k in TYPES:
        if m[k] > m[best]:
            best = k
    if best == "O":
        return "O", None, m["O"]
    return ("B" if b[best] * 2 >= m[best] else "I"), best, m[best]


def merge_bio(words):
    """words: list of (tag, type, prob) -> spans (type, start_word, end_word_excl, score); bio.js mergeBio."""
    spans, cur = [], None
    for i, (tag, typ, prob) in enumerate(words):
        if tag == "O":
            if cur:
                spans.append(cur); cur = None
            continue
        if tag == "B" or cur is None or cur[0] != typ:
            if cur:
                spans.append(cur)
            cur = [typ, i, i + 1, prob, 1]
        else:
            cur[2] = i + 1; cur[3] += prob; cur[4] += 1
    if cur:
        spans.append(cur)
    return [(t, a, b, s / n) for t, a, b, s, n in spans]



def ort_session(path, threads: int = 0):
    import onnxruntime as ort
    so = ort.SessionOptions()
    if threads:
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])



class OursText:
    """Our ONNX model on raw document text: lines -> sentences (as windows.js sentenceRanges, simplified) ->
    windows of <= MAX_LEN-2 sub-tokens cut on word boundaries (no stride overlap) -> batches of 8 -> char spans."""

    def __init__(self, onnx_path, vocab_path, threads=0):
        from tokenizers import BertWordPieceTokenizer
        self.sess = ort_session(onnx_path, threads=threads)
        self.tok = BertWordPieceTokenizer(str(vocab_path), lowercase=False, strip_accents=False, clean_text=True,
                                          handle_chinese_chars=True)
        self.cls, self.sep = self.tok.token_to_id("[CLS]"), self.tok.token_to_id("[SEP]")

    def words(self, line):
        enc = self.tok.encode(line, add_special_tokens=False)
        words = []  # [start, end, [ids]]
        prev = None
        for tid, wid, (a, b) in zip(enc.ids, enc.word_ids, enc.offsets):
            if wid != prev:
                words.append([a, b, [tid]])
            else:
                words[-1][1] = b; words[-1][2].append(tid)
            prev = wid
        return words

    @staticmethod
    def sentences(line, words, min_words=4):
        out, frm = [], 0
        letter = re.compile(r"[^\W\d_]")
        for i in range(1, len(words)):
            prev_txt = line[words[i - 1][0]:words[i - 1][1]]
            nxt = line[words[i][0]:words[i][1]]
            if prev_txt in (".", "!", "?", "…") and nxt[:1].isupper():
                n_letters = sum(1 for w in words[frm:i] if letter.search(line[w[0]:w[1]]))
                if n_letters >= min_words:
                    out.append((frm, i)); frm = i
        if words:
            out.append((frm, len(words)))
        return out

    def windows(self, text):
        wins = []  # (line_offset, words, word_from, word_to)
        pos = 0
        for line in text.split("\n"):
            ws = self.words(line)
            for a, b in self.sentences(line, ws):
                i = a
                while i < b:
                    n, j = 0, i
                    while j < b and (n + len(ws[j][2]) <= MAX_LEN - 2 or j == i):
                        n += len(ws[j][2]); j += 1
                    wins.append((pos, ws, i, j))
                    i = j
            pos += len(line) + 1
        return wins

    def run(self, wins):
        """-> list (per window) of word predictions [start, end, tag, type, prob] with absolute char offsets."""
        import numpy as np
        results = []
        for k in range(0, len(wins), BATCH):
            batch = wins[k:k + BATCH]
            seqs = []
            for _, ws, a, b in batch:
                ids = [self.cls] + [t for w in ws[a:b] for t in w[2]][:MAX_LEN - 2] + [self.sep]
                seqs.append(ids)
            L = max(len(s) for s in seqs)
            ids = np.zeros((len(seqs), L), np.int64)
            mask = np.zeros_like(ids)
            for j, s in enumerate(seqs):
                ids[j, :len(s)] = s; mask[j, :len(s)] = 1
            logits = self.sess.run(["logits"], {"input_ids": ids, "attention_mask": mask,
                                                "token_type_ids": np.zeros_like(ids)})[0]
            for j, (off, ws, a, b) in enumerate(batch):
                probs = softmax(logits[j])
                t, preds = 1, []
                for w in ws[a:b]:
                    tag, typ, prob = decode_word(probs[t]) if t < MAX_LEN - 1 else ("O", None, 1.0)
                    preds.append([off + w[0], off + w[1], tag, typ, prob])
                    t += len(w[2])
                results.append(preds)
        return results

    def spans(self, text, post=False):
        """-> (type, start, end, score). post=True adds the model-agnostic span-boundary steps of the extension:
        bio.js bridgePunct (hyphen/apostrophe without spaces, dot after a one-letter initial), joinAdjacent (same-type
        spans separated only by spaces/tabs, then split complete adjacent signatures) and the length/letter part of
        filterSpans."""
        out = []
        for preds in self.run(self.windows(text)):
            if post:
                bridge_punct(preds, text)
            out += [(typ, preds[a][0], preds[b - 1][1], sc)
                    for typ, a, b, sc in merge_bio([(p[2], p[3], p[4]) for p in preds])]
        if post:
            out = filter_spans(join_adjacent(out, text), text)
        return out


JOINERS = {"-", "\u2010", "\u2011", "'", "\u2019"}


def bridge_punct(preds, text):
    """bio.js bridgePunct on [start, end, tag, type, prob] word predictions (in place)."""
    for i in range(1, len(preds) - 1):
        w, prev, nxt = preds[i], preds[i - 1], preds[i + 1]
        if w[3] or not prev[3] or prev[3] != nxt[3]:
            continue
        ch = text[w[0]:w[1]]
        tight = prev[1] == w[0] and w[1] == nxt[0]
        initial = text[prev[0]:prev[1]]
        ok = (ch in JOINERS and tight) or (ch == "." and prev[1] == w[0] and len(initial) == 1 and initial.isupper())
        if ok:
            w[2], w[3], w[4] = "I", prev[3], (prev[4] + nxt[4]) / 2
            nxt[2] = "I"


GAP_INITIALS_RE = re.compile(r"(?:[ \t\u00a0]*[^\W\d_]\.)+[ \t\u00a0]*")
SURNAME = r"\p{Lu}\p{Ll}+(?:-\p{Lu}\p{Ll}+)?"
INITIALS = r"\p{Lu}\.(?:[ \u00a0]*\p{Lu}\.)?"
SIGNATURE_FORMS = tuple(
    (regex.compile(rf"{one}(?:[ \t\u00a0]*{one})+"), regex.compile(one))
    for one in (rf"{SURNAME}[ \u00a0]*{INITIALS}", rf"{INITIALS}[ \u00a0]*{SURNAME}")
)


def split_signatures(span, text):
    """bio.js splitSpan: split only a sequence of complete signatures of one form."""
    kind, start, end, score = span
    if kind == "PER":
        source = text[start:end]
        for whole, each in SIGNATURE_FORMS:
            if whole.fullmatch(source):
                return [(kind, start + match.start(), start + match.end(), score)
                        for match in each.finditer(source)]
    return [span]


def join_adjacent(spans, text):
    """bio.js joinAdjacent (version 0.5): same-type spans separated only by spaces/tabs/NBSP become one; PER spans also
    when they touch ("Комаров Р." + "А.") or are separated only by initials with a dot ("А." + "Иванов" in
    "А.А.Иванов"). Score: word-weighted mean (here weighted by span character length as a proxy)."""
    out = []
    for typ, a, b, sc in spans:
        gap = text[out[-1][2]:a] if out else "x"
        initials = typ == "PER" and (gap == "" or (GAP_INITIALS_RE.fullmatch(gap) and all(
            c.isupper() for c in re.findall(r"[^\W\d_]", gap))))
        if out and out[-1][0] == typ and (re.fullmatch(r"[ \t\u00a0]+", gap) or initials):
            t0, a0, b0, s0 = out[-1]
            n1, n2 = b0 - a0, b - a
            out[-1] = (typ, a0, b, (s0 * n1 + sc * n2) / (n1 + n2))
            continue
        out.append((typ, a, b, sc))
    return [part for span in out for part in split_signatures(span, text)]


def filter_spans(spans, text):
    """Length/letter part of bio.js filterSpans: spans shorter than 2 characters or without a letter are dropped."""
    return [s for s in spans if s[2] - s[1] >= 2 and re.search(r"[^\W\d_]", text[s[1]:s[2]])]

PACK_DIR = "rubert-tiny2-ner-ruen-1.2.1"
PACK_MANIFEST_SHA256 = "0d710abfa9509ee679141d8fa18e75db44a826ad9d876ed83021687e4253bbf1"


class RubertPersonProvider:
    """Verified offline CPU pack; no runtime download or fallback."""

    def __init__(self, model_dir: Path):
        pack = model_dir / PACK_DIR
        manifest_bytes = (pack / "pack.json").read_bytes()
        if hashlib.sha256(manifest_bytes).hexdigest() != PACK_MANIFEST_SHA256:
            raise ValueError("The pinned ruBERT model manifest does not match")
        manifest = json.loads(manifest_bytes)
        # The manifest hash fixes filenames, model config and all content hashes.
        for entry in manifest["files"]:
            path = pack / entry["path"]
            with path.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if path.stat().st_size != entry["size"] or digest != entry["sha256"]:
                raise ValueError("The pinned ruBERT model file does not match")
        self.model = OursText(pack / manifest["model"]["file"],
                              pack / manifest["tokenizer"]["vocab"], threads=1)
        if (self.model.sess.get_providers() != ["CPUExecutionProvider"]
                or {i.name for i in self.model.sess.get_inputs()} != set(manifest["model"]["inputs"].values())
                or [o.name for o in self.model.sess.get_outputs()] != [manifest["model"]["output"]]):
            raise ValueError("The pinned ruBERT CPU interface does not match")
        self.threshold = manifest["recommendedThreshold"]

    def __call__(self, text):
        return [span for span in self.model.spans(text, post=True) if span[3] >= self.threshold]
