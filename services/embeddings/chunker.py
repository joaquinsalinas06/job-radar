import re


def _token_estimate(text: str) -> int:
    """Rough token count: ~4 chars per token."""
    return max(1, len(text) // 4)


def chunk_text(text: str, max_tokens: int = 512, overlap: int = 50) -> list[str]:
    """Split text into chunks respecting paragraph boundaries."""
    if not text or not text.strip():
        return []

    if _token_estimate(text) <= max_tokens:
        return [text.strip()]

    # Split on blank lines first (paragraph boundary)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]

    chunks: list[str] = []
    current_parts: list[str] = []
    current_tokens = 0

    for para in paragraphs:
        para_tokens = _token_estimate(para)

        if para_tokens > max_tokens:
            # Paragraph too long — split on sentences
            if current_parts:
                chunks.append("\n\n".join(current_parts))
                current_parts = []
                current_tokens = 0
            sentences = re.split(r"(?<=[.!?])\s+", para)
            sent_buf: list[str] = []
            sent_tokens = 0
            for sent in sentences:
                st = _token_estimate(sent)
                if sent_tokens + st > max_tokens and sent_buf:
                    chunks.append(" ".join(sent_buf))
                    # overlap: keep last N tokens worth of sentences
                    overlap_buf: list[str] = []
                    overlap_tokens = 0
                    for s in reversed(sent_buf):
                        if overlap_tokens + _token_estimate(s) > overlap:
                            break
                        overlap_buf.insert(0, s)
                        overlap_tokens += _token_estimate(s)
                    sent_buf = overlap_buf
                    sent_tokens = overlap_tokens
                sent_buf.append(sent)
                sent_tokens += st
            if sent_buf:
                chunks.append(" ".join(sent_buf))
            continue

        if current_tokens + para_tokens > max_tokens and current_parts:
            chunks.append("\n\n".join(current_parts))
            # Overlap: carry last paragraph if it fits
            if _token_estimate(current_parts[-1]) <= overlap:
                current_parts = [current_parts[-1]]
                current_tokens = _token_estimate(current_parts[-1])
            else:
                current_parts = []
                current_tokens = 0

        current_parts.append(para)
        current_tokens += para_tokens

    if current_parts:
        chunks.append("\n\n".join(current_parts))

    return chunks
