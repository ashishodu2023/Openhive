import os

import uvicorn

from app.config import settings

os.environ.setdefault(
    "OPENHIVE_DATABASE_URL",
    "mysql+pymysql://openhive:openhive@127.0.0.1:3306/openhive?charset=utf8mb4",
)

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
