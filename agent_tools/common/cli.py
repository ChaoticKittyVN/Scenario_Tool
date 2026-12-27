import argparse
import json
import sys


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def failure(message, code=1, **context):
    error = {"status": "failed", "exit_code": code, "error": str(message), **context}
    print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
    return code
