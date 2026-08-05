from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .core.database import DatabaseConfig, database_config_from_env
from .core.paths import ACCOUNTS_DB_PATH, DB_PATH, FRONTEND_DIST, INVENTORY_DB_PATH, PURCHASE_ORDERS_DB_PATH, SUPPLIERS_DB_PATH
from .features.accounts.router import create_account_router
from .features.accounts.storage import AccountStore
from .features.contracts.router import create_contract_router, generated_file_path
from .features.contracts.storage import OrderStore
from .features.production.router import create_production_router
from .features.purchase_orders.router import create_purchase_order_router
from .features.purchase_orders.storage import PurchaseOrderStore
from .features.reconciliation.router import create_reconciliation_router
from .shared.files import resolve_frontend_asset


def create_app(
    contract_store: OrderStore | None = None,
    frontend_dist: Path = FRONTEND_DIST,
    accounts_db_path: Path | None = None,
    initial_admin_password: str | None = None,
    suppliers_db_path: Path | None = None,
    inventory_db_path: Path | None = None,
    purchase_order_store: PurchaseOrderStore | None = None,
) -> FastAPI:
    app = FastAPI(title="隆深业务管理系统")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    runtime_database = database_config_from_env(DB_PATH)
    account_database = _store_config(runtime_database, ACCOUNTS_DB_PATH, accounts_db_path)
    supplier_database = _store_config(runtime_database, SUPPLIERS_DB_PATH, suppliers_db_path)
    inventory_database = _store_config(runtime_database, INVENTORY_DB_PATH, inventory_db_path)
    purchase_database = runtime_database if runtime_database.backend == "mysql" and purchase_order_store is None else PURCHASE_ORDERS_DB_PATH
    contract_database = runtime_database if runtime_database.backend == "mysql" and contract_store is None else DB_PATH

    account_store = AccountStore(account_database, initial_admin_password or os.getenv("INITIAL_ADMIN_PASSWORD", ""))
    account_router, require_permission, require_any_permission = create_account_router(account_store)
    app.include_router(account_router, prefix="/api")
    app.include_router(
        create_contract_router(
            contract_store or OrderStore(contract_database),
            require_permission,
            inventory_database,
            supplier_database,
        ),
        prefix="/api",
    )
    app.include_router(
        create_production_router(
            inventory_database,
            supplier_database,
            require_permission,
            account_store.list_active_user_summaries,
        ),
        prefix="/api",
    )
    app.include_router(
        create_reconciliation_router(supplier_database),
        prefix="/api",
        dependencies=[Depends(require_permission("nav_reconciliation"))],
    )
    app.include_router(
        create_purchase_order_router(purchase_order_store or PurchaseOrderStore(purchase_database), supplier_database, require_permission),
        prefix="/api",
    )

    @app.get("/downloads/{raw_name:path}")
    def download_file(
        raw_name: str,
        _: object = Depends(require_any_permission("nav_contract_new", "nav_contract_history", "nav_purchase_orders")),
    ) -> FileResponse:
        path = generated_file_path(raw_name)
        if not path.exists():
            raise HTTPException(status_code=404, detail="文件不存在")

        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        return FileResponse(path, media_type=media_type, filename=path.name)

    @app.get("/{path:path}")
    def frontend(path: str = "") -> FileResponse:
        asset = resolve_frontend_asset(f"/{path}", frontend_dist)
        if asset is None:
            raise HTTPException(status_code=404, detail="页面不存在")
        asset_path, content_type = asset
        return FileResponse(asset_path, media_type=content_type, headers={"Cache-Control": "no-store"})

    return app


def _store_config(runtime_database: DatabaseConfig, default_path: Path, override_path: Path | None) -> Path | DatabaseConfig:
    if override_path is not None:
        return override_path
    if runtime_database.backend == "mysql":
        return runtime_database
    return default_path
