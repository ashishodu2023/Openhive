import os

import uvicorn

os.environ.setdefault(
    "OPENHIVE_DATABASE_URL",
    "mysql+pymysql://openhive:openhive@127.0.0.1:3306/openhive?charset=utf8mb4",
)

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
