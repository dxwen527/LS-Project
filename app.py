import argparse

import uvicorn

from backend.app.main import create_app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="隆深采购订单助手")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()
    uvicorn.run(create_app(), host=args.host, port=args.port)
