"""文本预处理：屏蔽语料元数据，并保留原文坐标进行完整分句。"""

import re

METADATA_LINE = re.compile(r"(?m)^[ \t]*【(?:出处|存疑)】[^\r\n]*(?=\r?$)")
SENTENCE_END = frozenset("。！？!?")
CLOSING_QUOTES = frozenset("」』”’】）》）\"")


def split_sentences(text: str) -> list[str]:
    return [text[start:end].strip() for start, end in sentence_spans(text) if text[start:end].strip()]


def mask_corpus_metadata(text: str) -> str:
    """等长屏蔽出处/存疑题头，使模型坐标仍可映射回用户原文。"""
    return METADATA_LINE.sub(lambda match: " " * len(match.group(0)), text or "")


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """按完整句末标点切分，吸收闭引号；换行和分号不单独断句。"""
    spans = []
    start = 0
    index = 0
    while index < len(text):
        if text[index] not in SENTENCE_END:
            index += 1
            continue
        end = index + 1
        while end < len(text) and text[end] in CLOSING_QUOTES:
            end += 1
        while end < len(text) and text[end].isspace():
            end += 1
        if text[start:end].strip():
            spans.append((start, end))
        start = end
        index = end

    # Do not create a standalone residual fragment: attach it to the preceding
    # complete sentence. A text without sentence punctuation remains one block.
    if start < len(text) and text[start:].strip():
        if spans:
            spans[-1] = (spans[-1][0], len(text))
        else:
            spans.append((start, len(text)))
    return spans


def sentence_chunks(
    text: str,
    token_lengths: list[int],
    *,
    max_tokens: int,
    overlap_sentences: int = 1,
) -> list[dict]:
    """将相邻完整句组合到 token 预算内，并保留相邻块的一句重叠。"""
    spans = sentence_spans(text)
    if len(spans) != len(token_lengths):
        raise ValueError("token_lengths 与句子数不一致")
    if not spans:
        return []

    chunks = []
    start_index = 0
    while start_index < len(spans):
        end_index = start_index
        used = 0
        while end_index < len(spans):
            needed = token_lengths[end_index]
            if end_index > start_index and used + needed > max_tokens:
                break
            used += needed
            end_index += 1
            if used >= max_tokens:
                break
        start = spans[start_index][0]
        end = spans[end_index - 1][1]
        chunks.append({"start": start, "end": end, "text": text[start:end]})
        if end_index >= len(spans):
            break
        start_index = max(start_index + 1, end_index - overlap_sentences)
    return chunks
