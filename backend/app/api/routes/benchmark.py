"""Real-World Interview Simulation & Benchmarking API Routes (Phase 15)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.benchmark import (
    BenchmarkReportResponse,
    HistoricalBenchmarkComparisonResponse,
    RoleBenchmarkProfile,
    SimulationStructurePlan,
    SimulationType,
    TargetLevel,
)
from backend.app.services.benchmarking_service import (
    compare_benchmark_history,
    generate_session_benchmark,
    list_role_benchmark_profiles,
    plan_simulation_structure,
)

router = APIRouter(prefix="/api/v1/benchmarks", tags=["Simulation & Benchmarking"])


@router.get(
    "/profiles",
    response_model=list[RoleBenchmarkProfile],
    summary="List configurable internal practice benchmark profiles",
)
def get_benchmark_profiles() -> list[RoleBenchmarkProfile]:
    return list_role_benchmark_profiles()


@router.get(
    "/structure-plan",
    response_model=SimulationStructurePlan,
    summary="Get realistic interview structure sections for simulation type and duration",
)
def get_simulation_structure(
    simulation_type: SimulationType = Query(...),
    target_level: TargetLevel = Query(default="Internship"),
    duration_minutes: int = Query(default=20, ge=5, le=180),
) -> SimulationStructurePlan:
    return plan_simulation_structure(
        simulation_type=simulation_type,
        target_level=target_level,
        duration_minutes=duration_minutes,
    )


@router.get(
    "/compare",
    response_model=HistoricalBenchmarkComparisonResponse,
    summary="Compare two completed interview simulations fairly",
)
def compare_simulations(
    previous_session_id: str = Query(..., min_length=1),
    latest_session_id: str = Query(..., min_length=1),
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HistoricalBenchmarkComparisonResponse:
    return compare_benchmark_history(
        db=db,
        previous_session_id=previous_session_id,
        latest_session_id=latest_session_id,
        settings=settings,
        candidate_session_id=candidate_session_id,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=BenchmarkReportResponse,
    summary="Generate or retrieve internal practice benchmark report for a session",
)
def get_session_benchmark(
    session_id: str,
    profile_name: Optional[str] = Query(default=None),
    target_level: TargetLevel = Query(default="Internship"),
    simulation_type: Optional[SimulationType] = Query(default=None),
    candidate_session_id: Optional[str] = Query(default=None),
    force_recompute: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkReportResponse:
    return generate_session_benchmark(
        db=db,
        session_id=session_id,
        settings=settings,
        profile_name=profile_name,
        target_level=target_level,
        simulation_type=simulation_type,
        candidate_session_id=candidate_session_id,
        force_recompute=force_recompute,
    )
