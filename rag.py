"""CLI entry point.

  python rag.py backfill            index the whole mailbox
  python rag.py sync                poll for new mail forever (Ctrl+C to stop)
  python rag.py sync --once         single incremental pass
  python rag.py query "..."         semantic search over your email
"""
import argparse


def main() -> None:
    ap = argparse.ArgumentParser(description="Local Gmail RAG")
    sub = ap.add_subparsers(dest="command", required=True)

    p_backfill = sub.add_parser("backfill", help="index the entire mailbox")
    p_backfill.add_argument(
        "--reset", action="store_true", help="wipe the index first"
    )

    p_sync = sub.add_parser("sync", help="poll for changes")
    p_sync.add_argument("--once", action="store_true", help="run a single pass")

    p_query = sub.add_parser("query", help="search your email")
    p_query.add_argument("text", help="what to search for")
    p_query.add_argument("--top-k", type=int, default=None)

    args = ap.parse_args()

    if args.command == "backfill":
        from gmail_rag.sync import backfill

        backfill(reset=args.reset)
    elif args.command == "sync":
        from gmail_rag.sync import sync_loop, sync_once

        sync_once() if args.once else sync_loop()
    elif args.command == "query":
        from gmail_rag import config
        from gmail_rag.indexer import search

        hits = search(args.text, top_k=args.top_k or config.QUERY_TOP_K)
        if not hits:
            print("No results. Have you run `python rag.py backfill`?")
            return
        for i, h in enumerate(hits, 1):
            m = h["metadata"]
            print(f"\n[{i}] {h['score']:.2f}  {m['subject']}")
            print(f"    from {m['sender']} on {m['date']}")
            snippet = h["text"].split("\n\n", 1)[-1][:300].replace("\n", " ")
            print(f"    {snippet}")


if __name__ == "__main__":
    main()
