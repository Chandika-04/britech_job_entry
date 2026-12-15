from typing import Protocol

from app.services.shopkeeper.types import (
    CertTemplate,
    CertTemplateWrite,
    CertText,
    CustomerRecord,
    CustomerWrite,
    JobHeaderUpdate,
    JobPageRecord,
    JobWritePayload,
    OperationRow,
    OpTemplate,
    PartEditorRecord,
    PartHeaderUpdate,
    PartMasterListRow,
    PartPicture,
    PartRecord,
    PriceMatrixRow,
    PriceMatrixWrite,
    PriceQuote,
    PrintDocumentData,
    ShipWritePayload,
    ShopKeeperJobRow,
    ShopKeeperPoPage,
    ShopKeeperShipperPage,
    ShopKeeperShipperRow,
    WorkCenter,
)


class ShopKeeperProvider(Protocol):
    def current_database(self) -> str: ...

    def lookup_customers(self, query: str) -> list[CustomerRecord]: ...

    def list_customers(self) -> list[CustomerRecord]: ...

    def get_customer(self, customer_number: str) -> CustomerRecord | None: ...

    def lookup_ship_tos(self, bill_to_number: str) -> list[CustomerRecord]: ...

    def update_customer(self, customer_number: str, payload: CustomerWrite, rowversion: str | None) -> None:
        """Save name, address and cert default on the customer's Bill To / Both row (never its code).

        409 if the row changed in ShopKeeper since rowversion was read.
        """
        ...

    def create_customer(self, customer_number: str, payload: CustomerWrite) -> None:
        """Add a customer as record type Both, active, with ShopKeeper's usual defaults
        (sales tax codes N/A, job taxable code "non", yes/no flags off). 409 if the code exists."""
        ...

    def list_payment_terms(self) -> list[str]:
        """Payment terms already used by customers, most used first."""
        ...

    def lookup_parts(self, part_number: str, part_revision: str | None = None) -> list[PartRecord]: ...

    def get_part(self, part_number: str, part_revision: str) -> PartRecord | None: ...

    def find_jobs_for_line(self, po_number: str, po_line: str, customer_code: str, part_number: str) -> list[str]: ...

    def find_duplicate_jobs(self, po_number: str, customer_code: str, part_number: str) -> list[str]: ...

    def create_job(self, payload: JobWritePayload) -> str: ...

    def delete_job(self, job_number: str, unlink_shipper: bool = False) -> None:
        """Delete the job and its operations, schedule entries, releases and ship lines.

        Refused only when the job is on a shipper and unlink_shipper is false (AppError code
        "job_on_shipper"); with it, the job just leaves the shipper (the shipper itself stays).
        """
        ...

    def find_shipper_for_jobs(self, job_numbers: list[str]) -> str | None: ...

    def create_shipper(self, payload: ShipWritePayload) -> str: ...

    def add_jobs_to_shipper(self, ship_number: str, payload: ShipWritePayload) -> str: ...

    def job_op_count(self, job_number: str) -> int: ...

    def part_has_certification(self, pm_linkid: int) -> bool: ...

    def list_work_centers(self) -> list[WorkCenter]: ...

    def list_op_templates(self) -> list[OpTemplate]: ...

    def list_certification_texts(self) -> list[CertText]: ...

    def list_cert_templates(self) -> list[CertTemplate]: ...

    def create_cert_template(self, row: CertTemplateWrite) -> None: ...

    def update_cert_template(self, row: CertTemplateWrite, rowversion: str | None) -> None: ...

    def get_job_page(self, job_number: str) -> JobPageRecord | None: ...

    def update_job_header(self, job_number: str, payload: JobHeaderUpdate) -> JobPageRecord: ...

    def save_job_operations(self, job_number: str, operations: list[OperationRow]) -> list[OperationRow]: ...

    def replace_job_ops_from_template(self, job_number: str, template_id: int) -> list[OperationRow]: ...

    def replace_part_ops_from_template(self, pm_linkid: int, template_id: int) -> list[OperationRow]: ...

    def replace_job_ops_from_part(self, job_number: str) -> list[OperationRow]: ...

    def get_part_editor(self, pm_linkid: int) -> PartEditorRecord | None: ...

    def list_parts(
        self,
        *,
        query: str | None,
        search_by: str,
        page: int,
        page_size: int,
        part: str | None = None,
        customer: str | None = None,
        description: str | None = None,
    ) -> tuple[list[PartMasterListRow], int]: ...

    def create_part(self, payload: PartHeaderUpdate) -> int: ...

    def update_part_header(self, pm_linkid: int, payload: PartHeaderUpdate) -> None: ...

    def save_part_operations(self, pm_linkid: int, operations: list[OperationRow]) -> list[OperationRow]: ...

    def set_part_quality_hold(self, pm_linkid: int, hold: bool, note: str | None) -> None: ...

    def list_price_matrix(self, pm_linkid: int) -> list[PriceMatrixRow]: ...

    def add_price_matrix_row(self, pm_linkid: int, row: PriceMatrixWrite) -> int: ...

    def update_price_matrix_row(
        self, pm_linkid: int, pmpm_id: int, row: PriceMatrixWrite, rowversion: str | None
    ) -> None: ...

    def delete_price_matrix_row(self, pm_linkid: int, pmpm_id: int, rowversion: str | None) -> None: ...

    def link_part_cert(self, pm_linkid: int, ctxt_id: str) -> None: ...

    def unlink_part_cert(self, pm_linkid: int, ctxt_id: str) -> None: ...

    def add_part_picture(self, pm_linkid: int, dest_unc: str, description: str | None) -> PartPicture: ...

    def unlink_part_picture(self, pm_linkid: int, pmp_id: int) -> None: ...

    def load_print_data(self, job_number: str) -> PrintDocumentData: ...

    def mark_traveler_printed(self, job_number: str) -> None: ...

    def list_purchase_orders(
        self,
        *,
        query: str | None,
        search_by: str,
        page: int,
        page_size: int,
        po: str | None = None,
        job: str | None = None,
        part: str | None = None,
        customer: str | None = None,
    ) -> tuple[list[ShopKeeperJobRow], int]: ...

    def get_purchase_order(self, customer_code: str, po_number: str) -> ShopKeeperPoPage | None: ...

    def list_shippers(
        self,
        *,
        query: str | None,
        search_by: str,
        page: int,
        page_size: int,
        shipper: str | None = None,
        po: str | None = None,
        job: str | None = None,
        customer: str | None = None,
    ) -> tuple[list[ShopKeeperShipperRow], int]: ...

    def get_shipper(self, ship_number: str) -> ShopKeeperShipperPage | None: ...

    def mark_shipper_printed(self, ship_number: str) -> None: ...

    def lookup_prices(
        self,
        customer_number: str,
        part_number: str,
        part_revision: str,
        quantity: int | None = None,
        all_customers: bool = False,
    ) -> list[PriceQuote]:
        """Contract, price-matrix, job-history and proposal prices for a part (every revision).

        all_customers drops the customer filter from job history only (each job carries its customer).
        Contract and proposal prices are this customer's, and are skipped when customer_number is blank.
        """
        ...


def get_shopkeeper_provider() -> ShopKeeperProvider:
    from app.config import get_settings
    from app.services.shopkeeper.fake import FakeShopKeeper
    from app.services.shopkeeper.sqlserver import SqlServerShopKeeper

    settings = get_settings()
    name = (settings.shopkeeper_provider or "shopkeeper").strip().lower()
    if name == "fake":
        return FakeShopKeeper.shared()
    return SqlServerShopKeeper()
