"""Is the deep.sa key in backend/.env working? Run it before a demo:

    cd backend
    python -m app.check_key
"""
import sys

from . import config, deepsa


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if not deepsa.ready():
        sys.exit("DEEPSA_API_KEY is empty in backend/.env")
    ok = True
    for name, test in [
        (f"alEmbedding ({config.EMBED_MODEL})", lambda: deepsa.embed(["اختبار"], "query")),
        (f"Qwen ({config.CHAT_MODEL})", lambda: deepsa.chat([{"role": "user", "content": "قل: جاهز"}], 20)),
    ]:
        try:
            test()
            print("OK  ", name)
        except deepsa.DeepSAError as error:
            ok = False
            print("FAIL", name, "-", error)
    print("\nThe key works, Muin can answer." if ok else "\nFix the key (or the model name) before the demo.")


if __name__ == "__main__":
    main()
