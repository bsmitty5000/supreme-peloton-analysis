import os
import sys

from dotenv import load_dotenv

from data.db import PelotonDB
from peloton.client import PelotonClient
from peloton_analysis import PelotonAnalysis

load_dotenv()


def main():
    username = os.getenv("PELOTON_USERNAME")
    password = os.getenv("PELOTON_PASSWORD")

    if not username or not password:
        print("ERROR: set PELOTON_USERNAME and PELOTON_PASSWORD in .env or environment", file=sys.stderr)
        sys.exit(1)

    client = PelotonClient(username, password)
    db = PelotonDB()
    analysis = PelotonAnalysis(client, db)

    analysis.sync()
    analysis.analyze()


if __name__ == "__main__":
    main()
