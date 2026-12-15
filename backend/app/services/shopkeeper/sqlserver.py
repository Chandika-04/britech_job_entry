from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from app.config import get_settings
from app.exceptions import AppError, job_on_shipper_error
from app.services.shopkeeper.lookup import (
    LOOKUP_LIMIT,
    field_min_len,
    normalize_search_by,
    normalize_shipper_search_by,
    po_group_from_jobs,
    prefix_like,
    ready_term,
    matrix_quotes,
    pick_matrix_revision,
    sort_price_history,
)
from app.services.shopkeeper.ops_util import rowversion_bytes, rowversion_hex
from app.services.shopkeeper.sqlserver_ops import SqlServerOpsMixin
from app.services.shopkeeper.types import (
    CustomerRecord,
    CustomerWrite,
    JobWritePayload,
    PartRecord,
    PriceQuote,
    ShipWritePayload,
    ShopKeeperJobRow,
    ShopKeeperPoPage,
    ShopKeeperShipperPage,
    ShopKeeperShipperRow,
)


def _format_ship_number(next_num: int, prefix: str | None, fmt: str | None, suffix: str | None) -> str:
    # references/job_entry_write_sequence.md step 12: Prefix + zero-pad when Format is zeros + Suffix
    body = str(next_num)
    if fmt and set(fmt) <= {"0"}:
        body = body.zfill(len(fmt))
    return f"{prefix or ''}{body}{suffix or ''}"

CUSTOMER_COLUMNS = """
SELECT [Customer Number], Company, [Customer Record Type], [Bill To Customer Number],
       COALESCE(Active, 1), COALESCE(CreditHold, 0), [Payment Terms], [Shipped Via],
       LEFT(Salesman, 20), COALESCE(Cus_CertDefault, 0), COALESCE(Cus_TaxableDefault, 0),
       Cus_TaxCodeDefault, Street, Suite, City, State, [Zip/Postal Code], Country, SSMA_TimeStamp
FROM dbo.Customers
"""

CUSTOMER_SELECT = CUSTOMER_COLUMNS + " WHERE [Customer Record Type] IN (N'Both', N'Bill To')"

_JOB_CUSTOMER_JOIN = """
            LEFT JOIN (
                SELECT [Customer Number], MAX(Company) AS Company
                FROM dbo.Customers
                WHERE [Customer Record Type] IN (N'Both', N'Bill To')
                GROUP BY [Customer Number]
            ) C ON C.[Customer Number] = J.Jb_Cust_Code
        """

_PO_KEY_SQL = "ISNULL(NULLIF(LTRIM(RTRIM(J.Jb_PO_Num)), ''), '')"

_JOB_LIST_COLUMNS = f"""
                    {_PO_KEY_SQL} AS po_key,
                    J.Jb_Job_Num,
                    JS.Sh_PO_Line,
                    J.Jb_Cust_Code,
                    C.Company,
                    J.Jb_Part_Num,
                    J.Jb_Part_Rev,
                    J.Jb_Part_Desc,
                    J.Jb_Qty_Order,
                    JS.Sh_Status,
                    J.Jb_Order_Date,
                    J.Jb_Cert_Required,
                    JS.Sh_Ship_Num,
                    J.Jb_Price,
                    J.Jb_Unit
"""


def _like(value: str) -> str:
    return f"%{value}%"


def _add_job_field(clauses: list[str], params: list[object], field: str, term: str) -> None:
    like = _like(term)
    if field == "po":
        clauses.append("AND J.Jb_PO_Num LIKE ?")
        params.append(like)
    elif field == "part":
        clauses.append("AND J.Jb_Part_Num LIKE ?")
        params.append(like)
    elif field == "job":
        clauses.append("AND J.Jb_Job_Num LIKE ?")
        params.append(like)
    else:
        clauses.append("AND (J.Jb_Cust_Code LIKE ? OR C.Company LIKE ?)")
        params.extend([like, like])


def _job_search_clause(
    query: str | None,
    search_by: str,
    *,
    po: str | None = None,
    job: str | None = None,
    part: str | None = None,
    customer: str | None = None,
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    field = normalize_search_by(search_by)
    q = ready_term(query, field_min_len(field))
    if q:
        _add_job_field(clauses, params, field, q)
    if term := ready_term(po, 2):
        _add_job_field(clauses, params, "po", term)
    if term := ready_term(job, 2):
        _add_job_field(clauses, params, "job", term)
    if term := ready_term(part):
        _add_job_field(clauses, params, "part", term)
    if term := ready_term(customer):
        _add_job_field(clauses, params, "customer", term)
    return (" ".join(clauses), params) if clauses else ("", [])


def _add_shipper_field(clauses: list[str], params: list[object], field: str, term: str) -> None:
    like = _like(term)
    if field == "shipper":
        clauses.append("AND m.Jsm_Ship_Num LIKE ?")
        params.append(like)
    elif field == "po":
        clauses.append(
            """
            AND EXISTS (
                SELECT 1
                FROM dbo.JobShip js
                JOIN dbo.Jobs j ON j.Jb_Job_Num = js.Sh_Job_Num
                WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num AND j.Jb_PO_Num LIKE ?
            )
            """
        )
        params.append(like)
    elif field == "job":
        clauses.append(
            """
            AND EXISTS (
                SELECT 1 FROM dbo.JobShip js
                WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num AND js.Sh_Job_Num LIKE ?
            )
            """
        )
        params.append(like)
    else:
        clauses.append(
            """
            AND EXISTS (
                SELECT 1
                FROM dbo.JobShip js
                JOIN dbo.Jobs j ON j.Jb_Job_Num = js.Sh_Job_Num
                LEFT JOIN (
                    SELECT [Customer Number], MAX(Company) AS Company
                    FROM dbo.Customers
                    WHERE [Customer Record Type] IN (N'Both', N'Bill To')
                    GROUP BY [Customer Number]
                ) C ON C.[Customer Number] = j.Jb_Cust_Code
                WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                  AND (j.Jb_Cust_Code LIKE ? OR C.Company LIKE ?)
            )
            """
        )
        params.extend([like, like])


def _shipper_search_clause(
    query: str | None,
    search_by: str,
    *,
    shipper: str | None = None,
    po: str | None = None,
    job: str | None = None,
    customer: str | None = None,
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    field = normalize_shipper_search_by(search_by)
    q = ready_term(query, field_min_len(field))
    if q:
        _add_shipper_field(clauses, params, field, q)
    if term := ready_term(shipper):
        _add_shipper_field(clauses, params, "shipper", term)
    if term := ready_term(po, 2):
        _add_shipper_field(clauses, params, "po", term)
    if term := ready_term(job, 2):
        _add_shipper_field(clauses, params, "job", term)
    if term := ready_term(customer):
        _add_shipper_field(clauses, params, "customer", term)
    return (" ".join(clauses), params) if clauses else ("", [])


def _job_row_from_list(row) -> ShopKeeperJobRow:
    return ShopKeeperJobRow(
        job_number=str(row[1] or "").strip(),
        po_number=str(row[0] or ""),
        po_line=_as_optional_str(row[2]),
        customer_code=str(row[3] or "").strip(),
        customer_name=_as_optional_str(row[4]),
        part_number=str(row[5] or "").strip(),
        part_revision=str(row[6] or "").strip(),
        description=_as_optional_str(row[7]),
        quantity=int(row[8]) if row[8] is not None else None,
        status=str(row[9] or "").strip(),
        order_date=_as_date(row[10]),
        cert_required=_as_bool(row[11]),
        shipper_number=_as_optional_str(row[12]),
        unit_price=_as_money(row[13]),
        unit=_as_optional_str(row[14]),
    )


def _as_bool(value: object) -> bool:
    return bool(value) if value is not None else False


def _job_shippers(cur, job_number: str) -> list[str]:
    """Shipper numbers the job's ship lines (JobShip) are on."""
    rows = cur.execute(
        "SELECT DISTINCT Sh_Ship_Num FROM dbo.JobShip WHERE Sh_Job_Num = ? AND Sh_Ship_Num IS NOT NULL",
        job_number,
    ).fetchall()
    return sorted({str(row[0]).strip() for row in rows if row[0] and str(row[0]).strip()})

def _as_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _as_optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_money(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _row_to_customer(row) -> CustomerRecord:
    return CustomerRecord(
        customer_number=str(row[0]).strip(),
        company=row[1],
        record_type=row[2],
        bill_to_customer_number=row[3],
        active=_as_bool(row[4]),
        credit_hold=_as_bool(row[5]),
        payment_terms=row[6],
        shipped_via=row[7],
        salesman=row[8],
        cert_default=_as_bool(row[9]),
        taxable_default=_as_bool(row[10]),
        tax_code=(str(row[11]).strip() if row[11] else None),
        street=_as_optional_str(row[12]),
        suite=_as_optional_str(row[13]),
        city=_as_optional_str(row[14]),
        state=_as_optional_str(row[15]),
        postal_code=_as_optional_str(row[16]),
        country=_as_optional_str(row[17]),
        rowversion=rowversion_hex(row[18]) if len(row) > 18 else None,
    )


def _text_or_null(value: str | None) -> str | None:
    """ShopKeeper's Customers columns refuse empty strings: blank is stored as NULL."""
    text = (value or "").strip()
    return text or None


def _row_to_part(row) -> PartRecord:
    return PartRecord(
        part_number=str(row[0]).strip(),
        part_revision=str(row[1] or "").strip(),
        description=row[2],
        master_type=row[3] or "Production",
        pm_linkid=int(row[4]),
        inactive=_as_bool(row[5]),
        material=_as_optional_str(row[6]) if len(row) > 6 else None,
    )


class SqlServerShopKeeper(SqlServerOpsMixin):
    def _connect(self):
        settings = get_settings()
        if not settings.shopkeeper_connection_string:
            raise AppError("ShopKeeper is not configured.", status_code=503)
        try:
            import pyodbc
        except ImportError as exc:
            raise AppError("pyodbc is not installed on this server.", status_code=503) from exc
        try:
            conn = pyodbc.connect(settings.shopkeeper_connection_string, autocommit=False)
        except Exception as exc:
            raise AppError("Unable to connect to ShopKeeper.", status_code=503) from exc
        try:
            name = conn.cursor().execute("SELECT DB_NAME()").fetchone()[0]
        except Exception as exc:
            conn.close()
            raise AppError("Unable to connect to ShopKeeper.", status_code=503) from exc
        if name != settings.shopkeeper_expected_database:
            conn.close()
            raise AppError(
                f"Connected to {name}, expected {settings.shopkeeper_expected_database}.",
                status_code=409,
            )
        return conn, name

    def current_database(self) -> str:
        conn, name = self._connect()
        conn.close()
        return name

    def lookup_customers(self, query: str) -> list[CustomerRecord]:
        pattern = prefix_like(query)
        if not pattern:
            return []
        conn, _ = self._connect()
        try:
            sql = CUSTOMER_SELECT.replace("SELECT ", f"SELECT TOP {LOOKUP_LIMIT} ", 1) + """
                AND ([Customer Number] LIKE ? OR Company LIKE ?)
                ORDER BY CASE WHEN [Customer Number] LIKE ? THEN 0 ELSE 1 END, [Customer Number]
            """
            rows = conn.cursor().execute(sql, pattern, pattern, pattern).fetchall()
            return [_row_to_customer(row) for row in rows]
        finally:
            conn.close()

    def list_customers(self) -> list[CustomerRecord]:
        conn, _ = self._connect()
        try:
            rows = conn.cursor().execute(CUSTOMER_SELECT).fetchall()
            return [_row_to_customer(row) for row in rows]
        finally:
            conn.close()

    def get_customer(self, customer_number: str) -> CustomerRecord | None:
        conn, _ = self._connect()
        try:
            row = conn.cursor().execute(
                CUSTOMER_SELECT + " AND [Customer Number] = ?",
                customer_number,
            ).fetchone()
            return _row_to_customer(row) if row else None
        finally:
            conn.close()

    def lookup_ship_tos(self, bill_to_number: str) -> list[CustomerRecord]:
        code = (bill_to_number or "").strip()
        if not code:
            return []
        conn, _ = self._connect()
        try:
            rows = conn.cursor().execute(
                CUSTOMER_COLUMNS + " WHERE [Customer Record Type] = N'Ship To' AND [Bill To Customer Number] = ?",
                code,
            ).fetchall()
            return [_row_to_customer(row) for row in rows]
        finally:
            conn.close()

    def _customer_log(self, cur, customer_number: str, comment: str) -> None:
        # ShopKeeper logs its own customer edits as LockInfo form "Customer".
        cur.execute(
            "INSERT INTO dbo.LockInfo (Lk_Form, Lk_ID, Lk_Date, Lk_Initials, Lk_Comment) VALUES (?, ?, ?, ?, ?)",
            "Customer",
            customer_number,
            datetime.now(),
            "AUTO",
            comment,
        )

    def update_customer(self, customer_number: str, payload: CustomerWrite, rowversion: str | None) -> None:
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            row = cur.execute(
                """SELECT [Customer Number], SSMA_TimeStamp FROM dbo.Customers
                   WHERE [Customer Number] = ? AND [Customer Record Type] IN (N'Both', N'Bill To')""",
                customer_number,
            ).fetchone()
            if row is None:
                raise AppError(f"Customer {customer_number} was not found in ShopKeeper.", status_code=404)
            expected = rowversion_bytes(rowversion) if rowversion else row[1]
            cur.execute(
                """
                UPDATE dbo.Customers
                SET Company = ?, Street = ?, Suite = ?, City = ?, State = ?, [Zip/Postal Code] = ?, Country = ?,
                    Cus_CertDefault = ?
                WHERE [Customer Number] = ? AND [Customer Record Type] IN (N'Both', N'Bill To')
                  AND SSMA_TimeStamp = ?
                """,
                _text_or_null(payload.company),
                _text_or_null(payload.street),
                _text_or_null(payload.suite),
                _text_or_null(payload.city),
                _text_or_null(payload.state),
                _text_or_null(payload.postal_code),
                _text_or_null(payload.country),
                bool(payload.cert_default),
                row[0],
                expected,
            )
            if cur.rowcount != 1:
                raise AppError(
                    "This customer was changed in ShopKeeper since you opened it. Reload and try again.",
                    status_code=409,
                )
            self._customer_log(cur, str(row[0]).strip(), "Edit via Automation")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_customer(self, customer_number: str, payload: CustomerWrite) -> None:
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            if cur.execute(
                "SELECT 1 FROM dbo.Customers WHERE [Customer Number] = ?", customer_number
            ).fetchone():
                raise AppError(f"Customer code {customer_number} is already used in ShopKeeper.", status_code=409)
            # Defaults match what ShopKeeper holds for its existing customers: record type Both, active,
            # sales tax codes N/A, new job/SO taxable code "non", yes/no flags off, amounts and percents 0.
            cur.execute(
                """
                INSERT INTO dbo.Customers (
                    [Customer Number], Active, [Customer Record Type], Company,
                    Street, Suite, City, State, [Zip/Postal Code], Country, [Payment Terms],
                    [Sales Tax Code], [Sales Tax2 Code], Cus_TaxCodeDefault,
                    CreditHold, [Tax Exempt], [Finance Charges], Cus_CertDefault, Cus_TaxableDefault,
                    Cus_ShowCustPOonLbl, Cus_TraceReq,
                    [Credit Limit], [Discount Percent], [Markup Percent], [Credit Balance], [Current Balance],
                    Cus_OtherChargeAmt, Cus_DaysToShip, [Finance Charge Pct]
                ) VALUES (
                    ?, 1, N'Both', ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    N'N/A', N'N/A', N'non',
                    0, 0, 0, ?, 0,
                    0, 0,
                    0, 0, 0, 0, 0,
                    0, 0, 0
                )
                """,
                customer_number,
                _text_or_null(payload.company),
                _text_or_null(payload.street),
                _text_or_null(payload.suite),
                _text_or_null(payload.city),
                _text_or_null(payload.state),
                _text_or_null(payload.postal_code),
                _text_or_null(payload.country),
                _text_or_null(payload.payment_terms),
                bool(payload.cert_default),
            )
            self._customer_log(cur, customer_number, "Add via Automation")
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if not isinstance(exc, AppError) and ("(2627)" in str(exc) or "duplicate key" in str(exc).lower()):
                raise AppError(f"Customer code {customer_number} is already used in ShopKeeper.", status_code=409) from exc
            raise
        finally:
            conn.close()

    def list_payment_terms(self) -> list[str]:
        conn, _ = self._connect()
        try:
            rows = conn.cursor().execute(
                """SELECT [Payment Terms] FROM dbo.Customers
                   WHERE [Payment Terms] IS NOT NULL AND LTRIM(RTRIM([Payment Terms])) <> N''
                   GROUP BY [Payment Terms] ORDER BY COUNT(*) DESC, [Payment Terms]"""
            ).fetchall()
            return [str(row[0]).strip() for row in rows]
        finally:
            conn.close()

    def lookup_parts(self, part_number: str, part_revision: str | None = None) -> list[PartRecord]:
        pattern = prefix_like(part_number)
        if not pattern:
            return []
        conn, _ = self._connect()
        try:
            sql = f"""
                SELECT TOP {LOOKUP_LIMIT} Pm_PartNum, Pm_PartRev, Pm_PartDesc, COALESCE(Pm_MasterType, N'Production'),
                       Pm_LinkID, COALESCE(Pm_InActive, 0), Pm_MaterialNote
                FROM dbo.PartMaster
                WHERE Pm_PartNum LIKE ? AND COALESCE(Pm_InActive, 0) = 0
            """
            # Every revision of the part matches; the revision never narrows the search.
            # Highest revisions first so the newest survive the TOP limit; final order is set in writer.lookup_parts.
            sql += " ORDER BY Pm_PartNum, Pm_PartRev DESC"
            rows = conn.cursor().execute(sql, pattern).fetchall()
            return [_row_to_part(row) for row in rows]
        finally:
            conn.close()

    def get_part(self, part_number: str, part_revision: str) -> PartRecord | None:
        conn, _ = self._connect()
        try:
            row = conn.cursor().execute(
                """
                SELECT Pm_PartNum, Pm_PartRev, Pm_PartDesc, COALESCE(Pm_MasterType, N'Production'),
                       Pm_LinkID, COALESCE(Pm_InActive, 0), Pm_MaterialNote
                FROM dbo.PartMaster
                WHERE Pm_PartNum = ? AND Pm_PartRev = ? AND COALESCE(Pm_InActive, 0) = 0
                """,
                part_number,
                part_revision,
            ).fetchone()
            return _row_to_part(row) if row else None
        finally:
            conn.close()

    def find_jobs_for_line(self, po_number: str, po_line: str, customer_code: str, part_number: str) -> list[str]:
        conn, _ = self._connect()
        try:
            rows = conn.cursor().execute(
                """
                SELECT j.Jb_Job_Num
                FROM dbo.Jobs j
                JOIN dbo.JobShip s ON s.Sh_Job_Num = j.Jb_Job_Num
                WHERE j.Jb_PO_Num = ? AND s.Sh_PO_Line = ? AND j.Jb_Cust_Code = ? AND j.Jb_Part_Num = ?
                ORDER BY TRY_CONVERT(bigint, j.Jb_Job_Num) DESC, j.Jb_Job_Num DESC
                """,
                po_number,
                po_line,
                customer_code,
                part_number,
            ).fetchall()
            return [str(row[0]) for row in rows]
        finally:
            conn.close()

    def find_duplicate_jobs(self, po_number: str, customer_code: str, part_number: str) -> list[str]:
        conn, _ = self._connect()
        try:
            rows = conn.cursor().execute(
                """
                SELECT j.Jb_Job_Num
                FROM dbo.Jobs j
                WHERE j.Jb_PO_Num = ? AND j.Jb_Cust_Code = ? AND j.Jb_Part_Num = ?
                ORDER BY TRY_CONVERT(bigint, j.Jb_Job_Num) DESC, j.Jb_Job_Num DESC
                """,
                po_number,
                customer_code,
                part_number,
            ).fetchall()
            return [str(row[0]).strip() for row in rows if row[0]]
        finally:
            conn.close()

    def create_job(self, payload: JobWritePayload) -> str:
        settings = get_settings()
        conn, _ = self._connect()
        try:
            job_num = self._reserve_job_number(conn)
            cur = conn.cursor()
            now = datetime.now()
            today = datetime(now.year, now.month, now.day)
            due = datetime(payload.due_date.year, payload.due_date.month, payload.due_date.day)
            cur.execute(
                "INSERT INTO dbo.LockInfo (Lk_Form, Lk_ID, Lk_Date, Lk_Initials, Lk_Comment) VALUES (?, ?, ?, ?, ?)",
                "Jobs",
                job_num,
                now,
                "AUTO",
                "New Job Input via Automation",
            )
            cur.execute(
                """INSERT INTO dbo.Jobs (
                       Jb_Job_Num, Jb_Cust_Code, Jb_Shipto_Code, Jb_PO_Num,
                       Jb_Part_Num, Jb_Part_Rev, Jb_Order_Date, Jb_Part_Desc,
                       Jb_Qty_Order, Jb_Price, Jb_Unit, Jb_Cert_Required,
                       Jb_Taxable, Jb_TaxCode, Jb_Status, Jb_SalesPerson,
                       Jb_NeedPOConfirm, Jb_Locked, Jb_Facility, Jb_Terms, Jb_ShipVia
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)""",
                job_num,
                payload.customer_code,
                payload.customer_code,
                payload.po_number,
                payload.part_number,
                payload.part_revision,
                today,
                payload.part_description,
                payload.quantity,
                payload.unit_price,
                payload.unit,
                1 if payload.cert_required else 0,
                1 if payload.taxable else 0,
                payload.tax_code,
                payload.status or settings.shopkeeper_new_job_status,
                payload.salesperson,
                payload.terms,
                payload.ship_via,
            )
            cur.execute(
                """INSERT INTO dbo.JobShip (
                       Sh_Job_Num, Sh_Release_Num, Sh_ReleaseInt, Sh_PO_Line,
                       Sh_Due_Date, Sh_Qty_Due, Sh_DockDate, Sh_OrigDate, Sh_ShipType
                   ) VALUES (?, 1, 1, ?, ?, ?, ?, ?, ?)""",
                job_num,
                payload.po_line,
                due,
                payload.quantity,
                due,
                due,
                "MTO",
            )
            cur.execute(
                """INSERT INTO dbo.JobRelease (
                       Jr_JobNum, Jr_ReleaseNum, Jr_FirstDueDate, Jr_ShopDueDate,
                       Jr_MasterType, Jr_PartMasterLink
                   ) VALUES (?, 1, ?, ?, ?, ?)""",
                job_num,
                due,
                due,
                payload.master_type,
                payload.pm_linkid,
            )
            ts = cur.execute(
                "SELECT SSMA_TimeStamp FROM dbo.JobRelease WHERE Jr_JobNum = ? AND Jr_ReleaseNum = 1",
                job_num,
            ).fetchone()[0]
            cur.execute(
                """UPDATE dbo.JobRelease
                   SET Jr_StartDate = ?, Jr_StartQty = ?, Jr_MinDueQty = ?
                   WHERE Jr_JobNum = ? AND Jr_ReleaseNum = 1 AND SSMA_TimeStamp = ?""",
                today,
                payload.quantity,
                payload.quantity,
                job_num,
                ts,
            )
            if cur.rowcount != 1:
                raise RuntimeError("Step 6 JobRelease update matched 0 rows (timestamp conflict).")
            cur.execute(
                """
                INSERT INTO dbo.OpStatus (
                    Os_OMLink, Os_JobNum, Os_ReleaseNum, Os_SeqNum, Os_WCCode,
                    Os_Description, Os_RunTime, Os_SetupTime, Os_Subcontract,
                    Os_ProcessCode, Os_Process, Os_FA, Os_Note, Os_Qty, Os_SchedDays, Os_QtyToMake
                )
                SELECT Om_LinkID, ?, 1, Om_SeqNum, Om_WCCode,
                       Om_Description, Om_RunTime, Om_SetupTime, Om_Subcontract,
                       NULLIF(LTRIM(RTRIM(Om_ProcessCode)), N''), Om_Process, Om_FA, Om_Note, Om_Qty, Om_SchedDays, ?
                FROM   dbo.OpMaster
                WHERE  Om_PmLinkID = ?
                ORDER  BY Om_SeqNum
                """,
                job_num,
                payload.quantity,
                payload.pm_linkid,
            )
            conn.commit()
            return job_num
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def delete_job(self, job_number: str, unlink_shipper: bool = False) -> None:
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            job_id = cur.execute("SELECT ID FROM dbo.Jobs WHERE Jb_Job_Num = ?", job_number).fetchone()
            if job_id is None:
                raise AppError(f"ShopKeeper job {job_number} was not found.", status_code=404)
            shippers = _job_shippers(cur, job_number)
            if shippers and not unlink_shipper:
                raise job_on_shipper_error(job_number, ", ".join(shippers))
            # Schedule entries are useless without the job's operations. Time cards, clock entries, QC logs,
            # kits, purchase-order lines and serials are kept as history.
            cur.execute(
                "DELETE FROM dbo.ScheduledOps WHERE SchO_OSId IN (SELECT Os_ID FROM dbo.OpStatus WHERE Os_JobNum = ?)",
                job_number,
            )
            cur.execute("DELETE FROM dbo.OpStatus WHERE Os_JobNum = ?", job_number)
            cur.execute("DELETE FROM dbo.JobRelease WHERE Jr_JobNum = ?", job_number)
            # Deleting the ship lines also takes the job off its shipper; the shipper header stays.
            cur.execute("DELETE FROM dbo.JobShip WHERE Sh_Job_Num = ?", job_number)
            cur.execute("DELETE FROM dbo.Jobs WHERE ID = ?", job_id[0])
            cur.execute(
                "INSERT INTO dbo.LockInfo (Lk_Form, Lk_ID, Lk_Date, Lk_Initials, Lk_Comment) VALUES (?, ?, ?, ?, ?)",
                "Jobs",
                job_number,
                datetime.now(),
                "AUTO",
                "Delete Job",
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _reserve_job_number(self, conn) -> str:
        settings = get_settings()
        cur = conn.cursor()
        for _ in range(settings.shopkeeper_job_reserve_retries):
            dummy, counter, prefix, ts = cur.execute(
                "SELECT SK_MasterDummy, SK_NextJobNumber, Sk_NextJobNumberPrefix, SSMA_TimeStamp FROM dbo.SkMaster"
            ).fetchone()
            cur.execute(
                "UPDATE dbo.SkMaster SET SK_NextJobNumber = ? WHERE SK_MasterDummy = ? AND SSMA_TimeStamp = ?",
                counter + 1,
                dummy,
                ts,
            )
            if cur.rowcount == 1:
                conn.commit()
                return f"{prefix or ''}{counter}"
            conn.rollback()
        raise RuntimeError("Could not reserve a ShopKeeper job number after retries.")

    def find_shipper_for_jobs(self, job_numbers: list[str]) -> str | None:
        if not job_numbers:
            return None
        conn, _ = self._connect()
        try:
            placeholders = ",".join("?" * len(job_numbers))
            rows = conn.cursor().execute(
                f"""
                SELECT j.Jb_Job_Num, s.Sh_Ship_Num
                FROM dbo.Jobs j
                JOIN dbo.JobShip s ON s.Sh_Job_Num = j.Jb_Job_Num AND s.Sh_ReleaseInt = 1
                WHERE j.Jb_Job_Num IN ({placeholders})
                """,
                *job_numbers,
            ).fetchall()
            by_job = {str(row[0]).strip(): (str(row[1]).strip() if row[1] else None) for row in rows}
            found = [by_job.get(job) for job in job_numbers]
            if any(not ship_num for ship_num in found):
                return None
            unique = set(found)
            return unique.pop() if len(unique) == 1 else None
        finally:
            conn.close()

    def create_shipper(self, payload: ShipWritePayload) -> str:
        # SQL order: references/job_entry_write_sequence.md §5 steps 12–14.
        conn, _ = self._connect()
        try:
            ship_num = self._reserve_ship_number(conn)
            cur = conn.cursor()
            now = datetime.now()
            ship_date = datetime(
                payload.ship_date.year, payload.ship_date.month, payload.ship_date.day
            )
            cur.execute(
                "INSERT INTO dbo.LockInfo (Lk_Form, Lk_ID, Lk_Date, Lk_Initials, Lk_Comment) VALUES (?, ?, ?, ?, ?)",
                "Jobs",
                ship_num,
                now,
                "AUTO",
                "Shipper via Automation",
            )
            cur.execute(
                """INSERT INTO dbo.JobShipMaster (
                       Jsm_Ship_Num, Jsm_Status, Jsm_ShipVia, Jsm_ShipBy, Jsm_ShipperPrinted
                   ) VALUES (?, N'S', ?, ?, 0)""",
                ship_num,
                payload.ship_via,
                payload.ship_by,
            )
            self._attach_job_ship_rows(cur, ship_num, payload.lines, ship_date)
            conn.commit()
            return ship_num
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def add_jobs_to_shipper(self, ship_number: str, payload: ShipWritePayload) -> str:
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            master = cur.execute(
                "SELECT Jsm_Ship_Num FROM dbo.JobShipMaster WHERE Jsm_Ship_Num = ?",
                ship_number,
            ).fetchone()
            if not master:
                raise RuntimeError(f"Shipper {ship_number} not found.")
            ship_date = datetime(
                payload.ship_date.year, payload.ship_date.month, payload.ship_date.day
            )
            pending = []
            for line in payload.lines:
                row = cur.execute(
                    "SELECT Sh_Ship_Num FROM dbo.JobShip WHERE Sh_Job_Num = ? AND Sh_ReleaseInt = 1",
                    line.job_number,
                ).fetchone()
                current = str(row[0]).strip() if row and row[0] else None
                if current == str(ship_number).strip():
                    continue
                if current:
                    raise RuntimeError(f"Job {line.job_number} is already on shipper {current}.")
                pending.append(line)
            if pending:
                self._attach_job_ship_rows(cur, ship_number, pending, ship_date)
            conn.commit()
            return ship_number
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _attach_job_ship_rows(self, cur, ship_num: str, lines, ship_date: datetime) -> None:
        for line in lines:
            release_ts = cur.execute(
                "SELECT SSMA_TimeStamp FROM dbo.JobRelease WHERE Jr_JobNum = ? AND Jr_ReleaseNum = 1",
                line.job_number,
            ).fetchone()
            if not release_ts:
                raise RuntimeError(f"JobRelease not found for job {line.job_number} release 1.")
            cur.execute(
                """UPDATE dbo.JobRelease
                   SET Jr_Complete = 1, Jr_CloseDate = ?
                   WHERE Jr_JobNum = ? AND Jr_ReleaseNum = 1 AND SSMA_TimeStamp = ?""",
                ship_date,
                line.job_number,
                release_ts[0],
            )
            if cur.rowcount != 1:
                raise RuntimeError(
                    f"Step 14 JobRelease update matched 0 rows for job {line.job_number} (timestamp conflict)."
                )
            ship_row = cur.execute(
                "SELECT Sh_ID, SSMA_TimeStamp FROM dbo.JobShip WHERE Sh_Job_Num = ? AND Sh_ReleaseInt = 1",
                line.job_number,
            ).fetchone()
            if not ship_row:
                raise RuntimeError(f"JobShip not found for job {line.job_number} release 1.")
            cur.execute(
                """UPDATE dbo.JobShip
                   SET Sh_Ship_Date = ?, Sh_Qty_Shipped = ?, Sh_Ship_Num = ?, Sh_Status = N'S'
                   WHERE Sh_ID = ? AND SSMA_TimeStamp = ?""",
                ship_date,
                line.quantity,
                ship_num,
                ship_row[0],
                ship_row[1],
            )
            if cur.rowcount != 1:
                raise RuntimeError(
                    f"Step 14 JobShip update matched 0 rows for job {line.job_number} (timestamp conflict)."
                )

    def _reserve_ship_number(self, conn) -> str:
        settings = get_settings()
        cur = conn.cursor()
        for _ in range(settings.shopkeeper_job_reserve_retries):
            row = cur.execute(
                "SELECT [Next Number], Prefix, Format, Suffix FROM dbo.SystemID WHERE Code = N'ShipNum'"
            ).fetchone()
            if not row:
                raise RuntimeError("SystemID ShipNum row is missing.")
            next_num, prefix, fmt, suffix = row
            if next_num is None:
                raise RuntimeError("SystemID ShipNum Next Number is NULL.")
            cur.execute(
                """UPDATE dbo.SystemID
                   SET [Next Number] = ?
                   WHERE Code = N'ShipNum' AND [Next Number] = ?
                     AND (Prefix = ? OR (Prefix IS NULL AND ? IS NULL))
                     AND (Format = ? OR (Format IS NULL AND ? IS NULL))
                     AND (Suffix = ? OR (Suffix IS NULL AND ? IS NULL))""",
                next_num + 1,
                next_num,
                prefix,
                prefix,
                fmt,
                fmt,
                suffix,
                suffix,
            )
            if cur.rowcount == 1:
                conn.commit()
                return _format_ship_number(int(next_num), prefix, fmt, suffix)
            conn.rollback()
        raise RuntimeError("Could not reserve a ShopKeeper ship number after retries.")

    def list_purchase_orders(
        self,
        *,
        query: str | None = None,
        search_by: str = "po",
        page: int = 1,
        page_size: int = 20,
        po: str | None = None,
        job: str | None = None,
        part: str | None = None,
        customer: str | None = None,
    ) -> tuple[list[ShopKeeperJobRow], int]:
        offset = max(0, (page - 1) * page_size)
        search_sql, search_params = _job_search_clause(
            query, search_by, po=po, job=job, part=part, customer=customer
        )
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT COUNT(*)
                FROM dbo.Jobs J
                {_JOB_CUSTOMER_JOIN}
                WHERE 1 = 1
                {search_sql}
                """,
                *search_params,
            )
            total = int(cur.fetchone()[0] or 0)
            cur.execute(
                f"""
                SELECT
                    {_JOB_LIST_COLUMNS}
                FROM dbo.Jobs J
                {_JOB_CUSTOMER_JOIN}
                LEFT JOIN dbo.JobShip JS
                    ON JS.Sh_Job_Num = J.Jb_Job_Num AND JS.Sh_ReleaseInt = 1
                WHERE 1 = 1
                {search_sql}
                ORDER BY TRY_CONVERT(bigint, J.Jb_Job_Num) DESC, J.Jb_Job_Num DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
                """,
                *search_params,
                offset,
                page_size,
            )
            return [_job_row_from_list(row) for row in cur.fetchall()], total
        finally:
            conn.close()

    def get_purchase_order(self, customer_code: str, po_number: str) -> ShopKeeperPoPage | None:
        code = (customer_code or "").strip()
        po = (po_number or "").strip()
        if not code:
            return None
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT
                    {_JOB_LIST_COLUMNS}
                FROM dbo.Jobs J
                {_JOB_CUSTOMER_JOIN}
                LEFT JOIN dbo.JobShip JS
                    ON JS.Sh_Job_Num = J.Jb_Job_Num AND JS.Sh_ReleaseInt = 1
                WHERE J.Jb_Cust_Code = ?
                  AND {_PO_KEY_SQL} = ?
                ORDER BY TRY_CONVERT(bigint, J.Jb_Job_Num) DESC, J.Jb_Job_Num DESC
                """,
                code,
                po,
            )
            jobs = [_job_row_from_list(row) for row in cur.fetchall()]
            if not jobs:
                return None
            group = po_group_from_jobs(jobs)
            return ShopKeeperPoPage(
                customer_code=group.customer_code,
                customer_name=group.customer_name,
                po_number=group.po_number,
                job_count=group.job_count,
                shipper_numbers=group.shipper_numbers,
                order_date=group.order_date,
                jobs=jobs,
            )
        finally:
            conn.close()

    def list_shippers(
        self,
        *,
        query: str | None = None,
        search_by: str = "shipper",
        page: int = 1,
        page_size: int = 20,
        shipper: str | None = None,
        po: str | None = None,
        job: str | None = None,
        customer: str | None = None,
    ) -> tuple[list[ShopKeeperShipperRow], int]:
        offset = max(0, (page - 1) * page_size)
        search_sql, search_params = _shipper_search_clause(
            query, search_by, shipper=shipper, po=po, job=job, customer=customer
        )

        # Only shippers with at least one job: one left empty (e.g. its jobs were deleted) is not listed.
        search_sql = (
            "AND EXISTS (SELECT 1 FROM dbo.JobShip has_job WHERE has_job.Sh_Ship_Num = m.Jsm_Ship_Num) "
            + search_sql
        )
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT COUNT(*) FROM dbo.JobShipMaster m WHERE 1 = 1 {search_sql}",
                *search_params,
            )
            total = int(cur.fetchone()[0] or 0)
            cur.execute(
                f"""
                SELECT
                    m.Jsm_Ship_Num,
                    m.Jsm_Status,
                    m.Jsm_ShipVia,
                    m.Jsm_ShipBy,
                    COALESCE(m.Jsm_ShipperPrinted, 0),
                    (
                        SELECT COUNT(*)
                        FROM dbo.JobShip js
                        WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                    ),
                    (
                        SELECT MIN(js.Sh_Ship_Date)
                        FROM dbo.JobShip js
                        WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                    ),
                    CASE WHEN EXISTS (
                        SELECT 1 FROM dbo.JobShip js
                        WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num AND js.Sh_Status = N'I'
                    ) THEN 1 ELSE 0 END,
                    (
                        SELECT TOP 1 COALESCE(C.Company, j.Jb_Cust_Code)
                        FROM dbo.JobShip js
                        JOIN dbo.Jobs j ON j.Jb_Job_Num = js.Sh_Job_Num
                        LEFT JOIN (
                            SELECT [Customer Number], MAX(Company) AS Company
                            FROM dbo.Customers
                            WHERE [Customer Record Type] IN (N'Both', N'Bill To')
                            GROUP BY [Customer Number]
                        ) C ON C.[Customer Number] = j.Jb_Cust_Code
                        WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                        ORDER BY js.Sh_Job_Num
                    ),
                    (
                        SELECT STRING_AGG(po, N', ') WITHIN GROUP (ORDER BY po)
                        FROM (
                            SELECT DISTINCT NULLIF(LTRIM(RTRIM(j.Jb_PO_Num)), N'') AS po
                            FROM dbo.JobShip js
                            JOIN dbo.Jobs j ON j.Jb_Job_Num = js.Sh_Job_Num
                            WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                        ) pos
                    ),
                    (
                        SELECT TOP 1 j.Jb_Cust_Code
                        FROM dbo.JobShip js
                        JOIN dbo.Jobs j ON j.Jb_Job_Num = js.Sh_Job_Num
                        WHERE js.Sh_Ship_Num = m.Jsm_Ship_Num
                        ORDER BY js.Sh_Job_Num
                    )
                FROM dbo.JobShipMaster m
                WHERE 1 = 1
                {search_sql}
                ORDER BY TRY_CONVERT(bigint, m.Jsm_Ship_Num) DESC, m.Jsm_Ship_Num DESC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
                """,
                *search_params,
                offset,
                page_size,
            )
            rows = [
                ShopKeeperShipperRow(
                    shipper_number=str(row[0] or "").strip(),
                    status=_as_optional_str(row[1]),
                    ship_via=_as_optional_str(row[2]),
                    ship_by=_as_optional_str(row[3]),
                    printed=_as_bool(row[4]),
                    job_count=int(row[5] or 0),
                    ship_date=_as_date(row[6]),
                    invoiced=_as_bool(row[7]),
                    customer_name=_as_optional_str(row[8]),
                    po_numbers=_as_optional_str(row[9]),
                    customer_code=_as_optional_str(row[10]),
                )
                for row in cur.fetchall()
            ]
            return rows, total
        finally:
            conn.close()

    def get_shipper(self, ship_number: str) -> ShopKeeperShipperPage | None:
        number = (ship_number or "").strip()
        if not number:
            return None
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            header = cur.execute(
                """
                SELECT Jsm_Ship_Num, Jsm_Status, Jsm_ShipVia, Jsm_ShipBy,
                       COALESCE(Jsm_ShipperPrinted, 0), Jsm_TrackingNumber, Jsm_ShipperNote
                FROM dbo.JobShipMaster
                WHERE Jsm_Ship_Num = ?
                """,
                number,
            ).fetchone()
            if header is None:
                return None
            cur.execute(
                """
                SELECT
                    ISNULL(NULLIF(LTRIM(RTRIM(J.Jb_PO_Num)), ''), '') AS po_key,
                    J.Jb_Job_Num,
                    JS.Sh_PO_Line,
                    J.Jb_Cust_Code,
                    C.Company,
                    J.Jb_Part_Num,
                    J.Jb_Part_Rev,
                    J.Jb_Part_Desc,
                    J.Jb_Qty_Order,
                    JS.Sh_Status,
                    J.Jb_Order_Date,
                    J.Jb_Cert_Required,
                    JS.Sh_Ship_Num,
                    JS.Sh_Ship_Date,
                    J.Jb_Unit,
                    JS.Sh_Qty_Shipped,
                    J.Jb_Price
                FROM dbo.JobShip JS
                JOIN dbo.Jobs J ON J.Jb_Job_Num = JS.Sh_Job_Num
                LEFT JOIN (
                    SELECT [Customer Number], MAX(Company) AS Company
                    FROM dbo.Customers
                    WHERE [Customer Record Type] IN (N'Both', N'Bill To')
                    GROUP BY [Customer Number]
                ) C ON C.[Customer Number] = J.Jb_Cust_Code
                WHERE JS.Sh_Ship_Num = ?
                ORDER BY TRY_CONVERT(bigint, J.Jb_Job_Num), J.Jb_Job_Num
                """,
                number,
            )
            jobs: list[ShopKeeperJobRow] = []
            dates: list[date] = []
            for row in cur.fetchall():
                jobs.append(
                    ShopKeeperJobRow(
                        job_number=str(row[1] or "").strip(),
                        po_number=str(row[0] or ""),
                        po_line=_as_optional_str(row[2]),
                        customer_code=str(row[3] or "").strip(),
                        customer_name=_as_optional_str(row[4]),
                        part_number=str(row[5] or "").strip(),
                        part_revision=str(row[6] or "").strip(),
                        description=_as_optional_str(row[7]),
                        quantity=int(row[8]) if row[8] is not None else None,
                        status=str(row[9] or "").strip(),
                        order_date=_as_date(row[10]),
                        cert_required=_as_bool(row[11]),
                        shipper_number=_as_optional_str(row[12]),
                        unit=_as_optional_str(row[14]),
                        quantity_shipped=int(row[15]) if row[15] is not None else None,
                        unit_price=_as_money(row[16]),
                    )
                )
                ship_date = _as_date(row[13])
                if ship_date is not None:
                    dates.append(ship_date)
            invoiced = any(job.status == "I" for job in jobs)
            pos = sorted({job.po_number for job in jobs if job.po_number.strip()})
            names = [job.customer_name or job.customer_code for job in jobs if job.customer_name or job.customer_code]
            codes = [job.customer_code for job in jobs if job.customer_code]
            return ShopKeeperShipperPage(
                shipper_number=str(header[0] or "").strip(),
                status=_as_optional_str(header[1]),
                ship_via=_as_optional_str(header[2]),
                ship_by=_as_optional_str(header[3]),
                printed=_as_bool(header[4]),
                tracking_number=_as_optional_str(header[5]),
                note=_as_optional_str(header[6]),
                invoiced=invoiced,
                job_count=len(jobs),
                customer_name=names[0] if names else None,
                po_numbers=", ".join(pos) if pos else None,
                ship_date=min(dates) if dates else None,
                jobs=jobs,
                customer_code=codes[0] if codes else None,
            )
        finally:
            conn.close()

    def mark_shipper_printed(self, ship_number: str) -> None:
        """Step 15 of the job-entry write sequence: Jsm_ShipperPrinted = 1 after a real print."""
        number = (ship_number or "").strip()
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            ts = cur.execute(
                "SELECT SSMA_TimeStamp FROM dbo.JobShipMaster WHERE Jsm_Ship_Num = ?",
                number,
            ).fetchone()
            if not ts:
                raise AppError("Shipper not found.", status_code=404)
            cur.execute(
                """
                UPDATE dbo.JobShipMaster
                SET Jsm_ShipperPrinted = 1
                WHERE Jsm_Ship_Num = ? AND SSMA_TimeStamp = ?
                """,
                number,
                ts[0],
            )
            if cur.rowcount != 1:
                raise AppError("Could not mark the shipper printed (timestamp conflict).", status_code=409)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def lookup_prices(
        self,
        customer_number: str,
        part_number: str,
        part_revision: str,
        quantity: int | None = None,
        all_customers: bool = False,
    ) -> list[PriceQuote]:
        today = date.today()
        customer = (customer_number or "").strip()
        quotes: list[PriceQuote] = []
        conn, _ = self._connect()
        try:
            cur = conn.cursor()
            # Contract and proposal prices belong to one customer: skipped when none is given.
            contract_rows = cur.execute(
                """
                SELECT Ccp_Price, Ccp_Note
                FROM dbo.CustomerContractPrices
                WHERE Ccp_PartNum = ? AND Ccp_Customer = ?
                  AND Ccp_Price IS NOT NULL
                  AND (Ccp_ExpirationDate IS NULL OR Ccp_ExpirationDate >= ?)
                """,
                part_number,
                customer,
                today,
            ).fetchall() if customer else []
            for row in contract_rows:
                price = _as_money(row[0])
                if price is None:
                    continue
                quotes.append(
                    PriceQuote(
                        source="contract",
                        unit_price=price,
                        note=_as_optional_str(row[1]) or "Contract",
                    )
                )

            # One price matrix: the given revision's when the part has it, otherwise the newest revision's.
            revisions = {
                str(row[1] or "").strip(): int(row[0])
                for row in cur.execute(
                    """
                    SELECT Pm_LinkID, Pm_PartRev
                    FROM dbo.PartMaster
                    WHERE Pm_PartNum = ? AND COALESCE(Pm_InActive, 0) = 0
                    """,
                    part_number,
                ).fetchall()
            }
            matrix_rev = pick_matrix_revision(list(revisions), part_revision)
            part_row = (revisions[matrix_rev],) if matrix_rev is not None else None
            if part_row:
                breaks = [
                    (
                        int(row[0]) if row[0] is not None else 0,
                        _as_money(row[1]),
                        _as_optional_str(row[2]),
                        _as_date(row[3]),
                    )
                    for row in cur.execute(
                        """
                        SELECT Pmpm_Qty, Pmpm_Price, Pmpm_Note, Pmpm_ExpirationDate
                        FROM dbo.PartMasterPriceMatrix
                        WHERE Pmpm_LinkID = ?
                          AND Pmpm_Price IS NOT NULL
                        ORDER BY Pmpm_Qty
                        """,
                        int(part_row[0]),
                    ).fetchall()
                ]
                # Expired rows come back too, marked expired; they are never used as the price.
                quotes += matrix_quotes(breaks, quantity, matrix_rev, today)

            history: list[PriceQuote] = []
            # Job history: this customer's jobs, or every customer's when all_customers is set.
            job_filter, job_params = (
                ("Jb_Part_Num = ?", [part_number])
                if all_customers
                else ("Jb_Cust_Code = ? AND Jb_Part_Num = ?", [customer, part_number])
            )
            job_rows = cur.execute(
                f"""
                SELECT TOP 200 Jb_Job_Num, Jb_PO_Num, Jb_Price, Jb_Qty_Order, Jb_Order_Date, Jb_Part_Rev, Jb_Cust_Code
                FROM dbo.Jobs
                WHERE {job_filter}
                  AND Jb_Price IS NOT NULL
                ORDER BY Jb_Order_Date DESC, TRY_CONVERT(bigint, Jb_Job_Num) DESC, Jb_Job_Num DESC
                """,
                *job_params,
            ).fetchall() if (customer or all_customers) else []
            for row in job_rows:
                price = _as_money(row[2])
                if price is None:
                    continue
                history.append(
                    PriceQuote(
                        source="history",
                        unit_price=price,
                        quantity=int(row[3]) if row[3] is not None else None,
                        job_number=str(row[0] or "").strip() or None,
                        po_number=_as_optional_str(row[1]),
                        order_date=_as_date(row[4]),
                        part_revision=_as_optional_str(row[5]),
                        customer=_as_optional_str(row[6]),
                    )
                )
            proposal_rows = cur.execute(
                """
                SELECT TOP 200
                    Q.ProQ_Num, Q.ProQ_QuoteNum, I.ProI_Price, I.ProI_QuoteQty,
                    COALESCE(Q.ProQ_Date, M.ProM_Date), Q.ProQ_PartRev
                FROM dbo.ProposalQuotes Q
                INNER JOIN dbo.ProposalItems I
                    ON I.ProI_Num = Q.ProQ_Num AND I.ProI_QuoteNum = Q.ProQ_QuoteNum
                INNER JOIN dbo.ProposalMaster M
                    ON M.ProM_Num = Q.ProQ_Num
                WHERE M.ProM_CustCode = ?
                  AND Q.ProQ_PartNum = ?
                  AND I.ProI_Price IS NOT NULL
                  AND COALESCE(Q.ProQ_ObsoletePrice, 0) = 0
                ORDER BY COALESCE(Q.ProQ_Date, M.ProM_Date) DESC, Q.ProQ_Num DESC, I.ProI_QuoteQty
                """,
                customer,
                part_number,
            ).fetchall() if customer else []
            for row in proposal_rows:
                price = _as_money(row[2])
                if price is None:
                    continue
                history.append(
                    PriceQuote(
                        source="proposal",
                        unit_price=price,
                        quantity=int(row[3]) if row[3] is not None else None,
                        job_number=_as_optional_str(row[0]),
                        po_number=_as_optional_str(row[1]),
                        order_date=_as_date(row[4]),
                        note="Proposal",
                        part_revision=_as_optional_str(row[5]),
                        customer=customer,
                    )
                )
            quotes.extend(sort_price_history(history))
            return quotes
        finally:
            conn.close()
