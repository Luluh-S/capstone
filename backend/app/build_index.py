"""Embed every law chunk with alEmbedding once, and save the vectors in data/.

    cd backend
    python -m app.build_index

Faster: copy deepsa_embeddings.npy and deepsa_embeddings_keys.json from the notebook's Drive folder
(o/rag) into backend/data first. Only the chunks those files don't have are embedded here.
Saves after every 20 batches, so a stop loses little: run it again to continue.
"""
import sys
import time

from . import config, deepsa
from .engine import load_articles, load_saved_vectors, make_chunks, save_vectors, text_keys

BATCH = 32


def main():
    if not deepsa.ready():
        sys.exit("Set DEEPSA_API_KEY in backend/.env first.")
    chunks = make_chunks(load_articles(config.BOE_PATH or None, config.MOJ_PATH or None))
    texts = [c['full_text'] for c in chunks]
    keys = text_keys(texts)
    saved = load_saved_vectors()
    todo = list({k: t for k, t in zip(keys, texts) if k not in saved}.items())
    print(f'{len(chunks)} chunks, {len(saved)} vectors saved, {len(todo)} to embed')
    start = time.time()
    for b, i in enumerate(range(0, len(todo), BATCH), 1):
        batch = todo[i:i + BATCH]
        saved.update(zip([k for k, _ in batch], deepsa.embed([t for _, t in batch], 'passage')))
        if b % 20 == 0:
            save_vectors(saved)
            done = i + len(batch)
            print(f'  {done}/{len(todo)}  ({(time.time() - start) / done * (len(todo) - done) / 60:.0f} min left)')
    keep = set(keys)
    saved = {k: v for k, v in saved.items() if k in keep}     # drop vectors of chunks that no longer exist
    if saved:
        save_vectors(saved)
    print('done:', len(saved), 'vectors')


if __name__ == '__main__':
    main()
