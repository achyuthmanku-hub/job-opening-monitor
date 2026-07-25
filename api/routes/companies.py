import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.deps.auth import require_user
from api.schemas.companies import (
    DiscoverRequest,
    DiscoverResponse,
    ImportPackRequest,
    ImportPackResponse,
)
from api.schemas.jobs import CompanyOut
from api.services.discovery import discover_company, import_company_pack
from src.config import ROOT, load_settings
from src.db import get_db
from src.db.models import Company, User
from src.discovery.url_guard import UnsafeUrlError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/companies", tags=["companies"])
PACKS_DIR = ROOT / "data" / "company_packs"


@router.get("", response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)) -> list[CompanyOut]:
    companies = db.query(Company).order_by(Company.name).all()
    return [CompanyOut.model_validate(company) for company in companies]


@router.post("/discover", response_model=DiscoverResponse, status_code=status.HTTP_201_CREATED)
def discover_company_endpoint(
    body: DiscoverRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> DiscoverResponse:
    settings = load_settings()
    try:
        result = discover_company(
            db,
            str(body.url),
            company_name=body.company_name,
            add_to_yaml=body.add_to_yaml,
            probe=body.probe,
            settings=settings,
        )
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        # Detail is deliberately generic; internals go to the log, not the client.
        logger.exception("Company discovery failed for %s", body.url)
        raise HTTPException(status_code=502, detail="Could not inspect that careers URL.") from exc
    return DiscoverResponse(**result)


@router.post("/import-pack", response_model=ImportPackResponse)
def import_pack_endpoint(
    body: ImportPackRequest,
    user: User = Depends(require_user),
) -> ImportPackResponse:
    try:
        result = import_company_pack(body.pack, merge=body.merge)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ImportPackResponse(**result)


@router.get("/packs", response_model=list[str])
def list_packs() -> list[str]:
    if not PACKS_DIR.is_dir():
        return []
    return sorted(p.name for p in PACKS_DIR.glob("*.yaml"))
