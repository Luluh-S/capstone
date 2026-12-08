LOW_CONFIDENCE = 70  # Tesseract word confidence, 0 to 100


def mark_low_confidence(words, threshold=LOW_CONFIDENCE):
    """words: [(text, confidence)] from Tesseract.
    Low words go inside [[ ]] so the model and the lawyer know not to trust them.
    Tesseract gives -1 for boxes that are not words, so those are not marked."""
    parts = []
    for text, confidence in words:
        text = text.strip()
        if not text:
            continue
        if 0 <= confidence < threshold:
            parts.append(f"[[{text}]]")
        else:
            parts.append(text)
    return " ".join(parts)
