"""Ask Muin from the lawyer's machine.

Masking, search, checking and unmasking run here. Only the masked question and the
law articles go to the model server.

Run it from the folder that has muin_tools in it.

    set MUIN_SERVER_URL=https://...      (the llama-server address)
    set MUIN_API_KEY=...                 (the --api-key given to llama-server)
    python ask_local.py --moj moj_articles.jsonl --boe laws_boe.jsonl --party "خالد العتيبي" "موكلي خالد العتيبي يسأل: متى يسقط الحق في الحضانة؟"
"""
import argparse
import os
import sys

from muin_tools.citations import load_articles
from muin_tools.rag import answer_question, build_index, load_laws
from muin_tools.remote import LeakError, make_remote_generate


def main():
    parser = argparse.ArgumentParser(description="Ask Muin a legal question")
    parser.add_argument("question")
    parser.add_argument("--moj", required=True, help="path to moj_articles.jsonl")
    parser.add_argument("--boe", help="path to laws_boe.jsonl (optional)")
    parser.add_argument("--party", action="append", default=[], help="a party name, can repeat")
    args = parser.parse_args()

    server_url = os.environ.get("MUIN_SERVER_URL")
    api_key = os.environ.get("MUIN_API_KEY")
    if not server_url or not api_key:
        sys.exit("Set MUIN_SERVER_URL and MUIN_API_KEY first.")

    articles = load_articles(args.boe, args.moj)
    index = build_index(load_laws(moj_path=args.moj, boe_path=args.boe))
    generate = make_remote_generate(server_url, api_key, parties=args.party)

    try:
        result = answer_question(args.question, index, articles, generate, parties=args.party)
    except LeakError as error:
        sys.exit(str(error))

    print(result["answer"])
    print()
    print("sources:", " | ".join(result["sources"]))
    print("check ok:", result["check"]["ok"], result["check"]["problems"])


if __name__ == "__main__":
    main()
