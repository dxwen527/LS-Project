from fastapi import APIRouter


router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


@router.get("/status")
def reconciliation_status() -> dict[str, str]:
    return {"module": "对账管理", "status": "planned"}
