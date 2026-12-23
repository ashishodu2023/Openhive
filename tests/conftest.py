import os
from pathlib import Path

TEST_DB = Path(__file__).resolve().parent / "test_openhive.db"
if TEST_DB.exists():
    TEST_DB.unlink()
for leftover in TEST_DB.parent.glob("test_openhive.db*"):
    leftover.unlink()

os.environ["OPENHIVE_DB"] = str(TEST_DB)
os.environ.pop("OPENHIVE_DATABASE_URL", None)
os.environ["OPENHIVE_AUTONOMY"] = "0"
os.environ["OPENHIVE_PULL_MODELS"] = "0"
os.environ["OPENHIVE_CSRF"] = "0"
os.environ["OPENHIVE_RATE_LIMIT"] = "0"
os.environ["OPENHIVE_ENV"] = "test"
os.environ["OPENHIVE_SECRET"] = "test-secret-for-openhive"
os.environ["OPENHIVE_CSRF"] = "0"
os.environ["OPENHIVE_RATE_LIMIT"] = "0"
os.environ["OPENHIVE_ENV"] = "test"
os.environ["OPENHIVE_SECRET"] = "test-secret-for-openhive"
