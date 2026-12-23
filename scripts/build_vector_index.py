"""Build the independent plain RAG index without LLM calls or Neo4j access."""
import argparse
import json
from time import perf_counter

from app.rag.embeddings import get_embedding_backend
from app.rag.vector_index import VectorIndex


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--documents-dir')
    parser.add_argument('--index-dir')
    args = parser.parse_args()
    started = perf_counter()
    index = VectorIndex.build(get_embedding_backend(), args.documents_dir, args.index_dir)
    print(json.dumps({**index.manifest, 'build_seconds': round(perf_counter()-started, 2)},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
