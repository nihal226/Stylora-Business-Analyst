"""Thin modular FastAPI router over existing analytics services."""

from __future__ import annotations

from datetime import date
from typing import Callable

from fastapi import APIRouter, Query

from stylora_iq.analytics import (
    AnalyticsFilters,
    AnalyticsService,
    BranchAnalyticsFilters,
    DateRange,
    Granularity,
)
from stylora_iq.analytics.errors import AnalyticsError
from stylora_iq.api.errors import to_http_exception


def create_analytics_router(
    service_factory: Callable[[], AnalyticsService] = AnalyticsService,
) -> APIRouter:
    router = APIRouter(prefix="/analytics", tags=["analytics"])

    def report(
        branch_id: str,
        start_date: date,
        end_date: date,
        granularity: Granularity,
    ) -> dict:
        try:
            filters = AnalyticsFilters(
                branch_id,
                DateRange(start_date, end_date),
                granularity,
            )
            return service_factory().get_report(filters).to_dict()
        except AnalyticsError as exc:
            raise to_http_exception(exc) from None

    def report_section(
        branch_id: str,
        start_date: date,
        end_date: date,
        granularity: Granularity,
        section: str,
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "currency_code": response["currency_code"],
            "business_timezone": response["business_timezone"],
            "requested_start_date": response["requested_start_date"],
            "requested_end_date": response["requested_end_date"],
            "freshness": response["freshness"],
            section: response[section],
        }

    @router.get("/overview")
    def overview(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        return report(branch_id, start_date, end_date, granularity)

    @router.get("/revenue")
    def revenue(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        return report_section(
            branch_id,
            start_date,
            end_date,
            granularity,
            "revenue",
        )

    @router.get("/revenue/time-series")
    def revenue_time_series(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "buckets": response["buckets"][:limit],
        }

    @router.get("/revenue/mtd-ytd")
    def revenue_mtd_ytd(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        revenue_response = response["revenue"]
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "mtd_revenue": revenue_response["mtd_revenue"],
            "ytd_revenue": revenue_response["ytd_revenue"],
        }

    @router.get("/revenue/comparison")
    def revenue_comparison(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "comparison": response["revenue"]["comparison"],
        }

    @router.get("/revenue/daily")
    def revenue_daily(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "daily": response["trends"]["daily"][:limit],
        }

    @router.get("/revenue/sections")
    def revenue_sections(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "section_breakdown": response["revenue"]["section_breakdown"],
        }

    @router.get("/payments")
    def payments(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        return report_section(
            branch_id,
            start_date,
            end_date,
            granularity,
            "payments",
        )

    @router.get("/customers")
    def customers(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        return report_section(
            branch_id,
            start_date,
            end_date,
            granularity,
            "customers",
        )

    @router.get("/customers/retention")
    def customer_retention(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "retention": response["customers"]["retention"],
        }

    @router.get("/customers/cohorts")
    def customer_cohorts(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "cohorts": response["customers"]["cohorts"][:limit],
        }

    @router.get("/services")
    def services(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        services_response = response["services"]
        services_response["popularity"] = services_response["popularity"][:limit]
        services_response["combinations"] = services_response["combinations"][:limit]
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "services": services_response,
        }

    @router.get("/staff")
    def staff(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        staff_response = response["staff"]
        staff_response["summaries"] = staff_response["summaries"][:limit]
        staff_response["period_trends"] = staff_response["period_trends"][:limit]
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "staff": staff_response,
        }

    @router.get("/rfm")
    def rfm(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        return report_section(
            branch_id,
            start_date,
            end_date,
            granularity,
            "rfm",
        )

    @router.get("/trends")
    def trends(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        trends_response = response["trends"]
        trends_response["daily"] = trends_response["daily"][:limit]
        trends_response["weekly"] = trends_response["weekly"][:limit]
        trends_response["monthly"] = trends_response["monthly"][:limit]
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "trends": trends_response,
        }

    @router.get("/anomalies")
    def anomalies(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
            "statuses": response["trends"]["anomaly_statuses"],
            "anomalies": response["trends"]["anomalies"][:limit],
        }

    @router.get("/branches")
    def branches(
        branch_ids: list[str] = Query(...),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        try:
            filters = BranchAnalyticsFilters(
                tuple(branch_ids),
                DateRange(start_date, end_date),
                granularity,
            )
            return service_factory().get_branch_comparison(filters).to_dict()
        except AnalyticsError as exc:
            raise to_http_exception(exc) from None

    @router.get("/freshness")
    def freshness(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        response = report(branch_id, start_date, end_date, granularity)
        return {
            "branch_id": response["branch_id"],
            "freshness": response["freshness"],
        }

    @router.get("/data-quality")
    def data_quality(
        branch_id: str = Query(..., pattern=r"^[A-Z0-9]{2,32}$"),
        start_date: date = Query(...),
        end_date: date = Query(...),
        granularity: Granularity = Query(Granularity.MONTHLY),
    ) -> dict:
        try:
            _ = granularity
            quality = service_factory().get_data_quality(
                branch_id,
                start_date,
                end_date,
            )
            return quality.to_dict()
        except AnalyticsError as exc:
            raise to_http_exception(exc) from None

    return router
