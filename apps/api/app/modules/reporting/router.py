"""Report endpoints (M1.11): profit and loss, balance sheet, day book (report.view)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.authz import PermissionSet
from app.core.deps import TenantSessionDep
from app.core.errors import UnprocessableError
from app.modules.identity.authz import require
from app.modules.reporting import dashboard as dashboard_service
from app.modules.reporting import export as exporting
from app.modules.reporting import registers, service
from app.modules.reporting.schemas import (
    BalanceSheetOut,
    CashFlowOut,
    DashboardOut,
    DayBookOut,
    DocumentRegisterOut,
    OpenOrdersOut,
    ProfitLossOut,
    SummaryOut,
)

router = APIRouter(tags=["reports"])
ReportView = Annotated[PermissionSet, require("report.view")]


@router.get("/reports/dashboard", operation_id="dashboard")
async def dashboard(perms: ReportView, session: TenantSessionDep, business_id: uuid.UUID) -> DashboardOut:
    """The owner's six home-screen figures for today."""
    perms.require_see("report.view", business_id)
    return await dashboard_service.dashboard(session, business_id)


@router.get("/reports/profit-loss", operation_id="profit_loss")
async def profit_loss(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> ProfitLossOut:
    """Income and expenses in the period: sales - cost of goods sold = gross profit; + other income - expenses
    = net profit."""
    perms.require_see("report.view", business_id)
    return await service.profit_loss(session, business_id, date_from, date_to)


@router.get("/reports/cash-flow", operation_id="cash_flow")
async def cash_flow(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> CashFlowOut:
    """Where the cash came from and went (indirect): net profit, working capital, fixed assets, financing."""
    perms.require_see("report.view", business_id)
    return await service.cash_flow(session, business_id, date_from, date_to)


@router.get("/reports/balance-sheet", operation_id="balance_sheet")
async def balance_sheet(
    perms: ReportView, session: TenantSessionDep, business_id: uuid.UUID, as_of: date
) -> BalanceSheetOut:
    """Assets, liabilities and equity on a date, with the profit not yet closed into equity (R10)."""
    perms.require_see("report.view", business_id)
    return await service.balance_sheet(session, business_id, as_of)


@router.get("/reports/day-book", operation_id="day_book")
async def day_book(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> DayBookOut:
    """Every posted journal entry in the period with its lines, oldest first (at most 500 entries)."""
    perms.require_see("report.view", business_id)
    return await service.day_book(session, business_id, date_from, date_to)


class UnknownReportError(UnprocessableError):
    code = "unknown_report"
    title = "There is no such report to export"


REPORT_KEYS = (
    "sales-register",
    "purchase-register",
    "sales-by-customer",
    "sales-by-item",
    "purchases-by-supplier",
    "open-purchase-orders",
    "trial-balance",
    "profit-loss",
    "balance-sheet",
    "cash-flow",
    "day-book",
    "receivables-ageing",
    "payables-ageing",
)


@router.get("/reports/sales-register", operation_id="sales_register")
async def sales_register(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> DocumentRegisterOut:
    """Every posted sales invoice and return of the period (a return is negative), with the totals."""
    perms.require_see("report.view", business_id)
    return await registers.build_register(session, business_id, "sales", date_from, date_to)


@router.get("/reports/purchase-register", operation_id="purchase_register")
async def purchase_register(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> DocumentRegisterOut:
    """Every posted purchase bill and return of the period (a return is negative), with the totals."""
    perms.require_see("report.view", business_id)
    return await registers.build_register(session, business_id, "purchases", date_from, date_to)


@router.get("/reports/sales-summary", operation_id="sales_summary")
async def sales_summary(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    by: Annotated[str, Query(pattern="^(party|item)$")] = "party",
) -> SummaryOut:
    """What was sold in the period by customer or by item, returns taken off, biggest first."""
    perms.require_see("report.view", business_id)
    return await registers.build_summary(session, business_id, "sales", by, date_from, date_to)


@router.get("/reports/purchase-summary", operation_id="purchase_summary")
async def purchase_summary(
    perms: ReportView,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    by: Annotated[str, Query(pattern="^(party|item)$")] = "party",
) -> SummaryOut:
    """What was bought in the period by supplier or by item, returns taken off, biggest first."""
    perms.require_see("report.view", business_id)
    return await registers.build_summary(session, business_id, "purchases", by, date_from, date_to)


@router.get("/reports/open-purchase-orders", operation_id="open_purchase_orders")
async def open_purchase_orders(
    perms: ReportView, session: TenantSessionDep, business_id: uuid.UUID
) -> OpenOrdersOut:
    """Posted purchase orders with goods still to receive, oldest first."""
    perms.require_see("report.view", business_id)
    return await registers.open_orders(session, business_id)


@router.get("/exports/{report}", operation_id="export_report", response_class=Response)
async def export_report(
    report: str,
    perms: Annotated[PermissionSet, require("report.export")],
    session: TenantSessionDep,
    business_id: uuid.UUID,
    file_format: Annotated[str, Query(alias="format", pattern="^(xlsx|csv)$")] = "xlsx",
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    as_of: date | None = None,
) -> Response:
    """A report as an Excel or CSV file. Period reports need ``from`` and ``to``; others ``as_of`` (default
    today)."""
    from app.modules.accounting import periods
    from app.modules.accounting import service as accounting
    from app.modules.tenancy import service as tenancy

    perms.require_see("report.export", business_id)
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    day = as_of or date_to or today
    if report in ("profit-loss", "cash-flow", "day-book"):
        if date_from is None or date_to is None:
            raise UnprocessableError("This report needs a from and a to date.", field="from")
        if report == "profit-loss":
            table = exporting.profit_loss(await service.profit_loss(session, business_id, date_from, date_to))
        elif report == "cash-flow":
            table = exporting.cash_flow(await service.cash_flow(session, business_id, date_from, date_to))
        else:
            table = exporting.day_book(await service.day_book(session, business_id, date_from, date_to))
        stamp = f"{date_from.isoformat()}_{date_to.isoformat()}"
    elif report in (
        "sales-register",
        "purchase-register",
        "sales-by-customer",
        "sales-by-item",
        "purchases-by-supplier",
    ):
        if date_from is None or date_to is None:
            raise UnprocessableError("This report needs a from and a to date.", field="from")
        if report.endswith("register"):
            side = "sales" if report.startswith("sales") else "purchases"
            table = exporting.register(
                await registers.build_register(session, business_id, side, date_from, date_to)
            )
        else:
            side = "purchases" if report.startswith("purchases") else "sales"
            by = "item" if report.endswith("item") else "party"
            table = exporting.summary(
                await registers.build_summary(session, business_id, side, by, date_from, date_to)
            )
        stamp = f"{date_from.isoformat()}_{date_to.isoformat()}"
    elif report == "open-purchase-orders":
        table = exporting.open_orders(await registers.open_orders(session, business_id))
        stamp = day.isoformat()
    elif report == "trial-balance":
        table = exporting.trial_balance(await accounting.trial_balance(session, business_id, day))
        stamp = day.isoformat()
    elif report == "balance-sheet":
        table = exporting.balance_sheet(await service.balance_sheet(session, business_id, day))
        stamp = day.isoformat()
    elif report in ("receivables-ageing", "payables-ageing"):
        table = exporting.ageing(
            await accounting.ageing(session, business_id, receivable=report.startswith("receiv"), today=day)
        )
        stamp = day.isoformat()
    else:
        raise UnknownReportError(report=report, known=list(REPORT_KEYS))
    name = f"{report}-{stamp}"
    if file_format == "csv":
        return Response(
            content=exporting.to_csv(table),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
        )
    return Response(
        content=exporting.to_xlsx(table, report.replace("-", " ").title()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
    )
