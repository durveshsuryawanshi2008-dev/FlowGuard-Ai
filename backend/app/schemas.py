"""Pydantic schemas for FlowGuard AI API."""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class GenerateDataRequest(BaseModel):
    num_accounts: int = Field(default=200, ge=60, le=1000)
    num_transactions: int = Field(default=5000, ge=200, le=15000)
    seed: Optional[int] = Field(default=2026)
    auto_detect: bool = Field(default=True)
    preserve_imported: bool = Field(default=True)


class DetectRequest(BaseModel):
    use_isolation_forest: bool = Field(default=True)
    medium_threshold: float = Field(default=38.0, ge=15.0, le=70.0)
    high_threshold: float = Field(default=68.0, ge=45.0, le=95.0)
    alert_status_reset: bool = Field(default=True)


class AlertStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|reviewing|dismissed|escalated)$")


class ImportIbmRequest(BaseModel):
    max_transactions: int = Field(default=800, ge=100, le=5000)
    target_fraud_accounts: int = Field(default=35, ge=5, le=200)
    scale_to_inr: float = Field(default=85.0, gt=0.0, le=1000.0)
    auto_detect: bool = Field(default=True)


class ScenarioRunRequest(BaseModel):
    allow_duplicate: bool = Field(default=False)


class CaseCreateRequest(BaseModel):
    account_id: str
    related_alert_id: Optional[str] = None
    related_transactions: List[str] = Field(default_factory=list)
    assigned_investigator: str = Field(default="Analyst Demo-1")
    notes: str = Field(default="")
    status: str = Field(default="open", pattern="^(open|under_review|escalated|resolved|dismissed)$")
    amount_under_review: float = Field(default=0.0, ge=0.0)
    amount_traced: float = Field(default=0.0, ge=0.0)
    # Explicitly zero by default — never auto-claimed on flagging
    simulated_amount_frozen: float = Field(default=0.0, ge=0.0)
    simulated_amount_recovered: float = Field(default=0.0, ge=0.0)


class CaseNoteRequest(BaseModel):
    author: str = Field(default="Investigator Demo-1", min_length=1, max_length=80)
    note_text: str = Field(..., min_length=1, max_length=2000)


class CaseUpdateRequest(BaseModel):
    assigned_investigator: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(open|under_review|escalated|resolved|dismissed)$")
    related_transactions: Optional[List[str]] = None
    amount_under_review: Optional[float] = Field(default=None, ge=0.0)
    amount_traced: Optional[float] = Field(default=None, ge=0.0)
    simulated_amount_frozen: Optional[float] = Field(default=None, ge=0.0)
    simulated_amount_recovered: Optional[float] = Field(default=None, ge=0.0)


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database_ready: bool
    counts: Dict[str, int]
    timestamp: str
