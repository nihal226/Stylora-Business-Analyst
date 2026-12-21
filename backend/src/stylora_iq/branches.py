"""Branch-specific Google Sheets source configurations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ColumnMapping:
    transaction_date: int
    timestamp: int
    customer_name: int
    mobile_number: int
    gender: int
    staff_name: int
    services: int
    bill_amount: int
    payment_mode: int
    salon_section: int | None = None


@dataclass(frozen=True)
class BranchConfig:
    branch_id: str
    branch_name: str
    worksheet_name: str
    cell_range: str
    header_row: int
    date_order: str
    timestamp_order: str
    columns: ColumnMapping

    @property
    def first_source_row_number(self) -> int:
        return self.header_row + 1


STANDARD_COLUMNS = ColumnMapping(
    transaction_date=1,
    timestamp=2,
    customer_name=3,
    mobile_number=4,
    gender=5,
    staff_name=6,
    services=7,
    bill_amount=8,
    payment_mode=9,
)


BRANCH_REGISTRY: dict[str, BranchConfig] = {
    "PKPLY": BranchConfig(
        branch_id="PKPLY",
        branch_name="STYLORA_PKPLY",
        worksheet_name="Income",
        cell_range="A2:Q",
        header_row=2,
        date_order="legacy",
        timestamp_order="legacy",
        columns=ColumnMapping(
            transaction_date=1,
            timestamp=2,
            customer_name=3,
            mobile_number=4,
            gender=5,
            staff_name=6,
            services=7,
            bill_amount=8,
            payment_mode=9,
            salon_section=12,
        ),
    ),

    "KGM": BranchConfig(
        branch_id="KGM",
        branch_name="STYLORA_KGM",
        worksheet_name="Form responses 3",
        cell_range="A1:L",
        header_row=1,
        date_order="DMY",
        timestamp_order="DMY",
        columns=STANDARD_COLUMNS,
    ),

    "PBVR": BranchConfig(
        branch_id="PBVR",
        branch_name="STYLORA_PBVR",
        worksheet_name="Form Responses 1",
        cell_range="A1:L",
        header_row=1,
        date_order="MDY",
        timestamp_order="MDY",
        columns=STANDARD_COLUMNS,
    ),

    "ODKLY": BranchConfig(
        branch_id="ODKLY",
        branch_name="STYLORA_ODKLY",
        worksheet_name="Form responses 1",
        cell_range="A2:L",
        header_row=2,
        date_order="DMY",
        timestamp_order="DMY",
        columns=ColumnMapping(
            transaction_date=1,
            timestamp=2,
            customer_name=3,
            mobile_number=4,
            gender=5,
            staff_name=6,
            services=10,
            bill_amount=8,
            payment_mode=9,
        ),
    ),

    "NDBSRY": BranchConfig(
        branch_id="NDBSRY",
        branch_name="STYLORA_NDBSRY",
        worksheet_name="Form Responses 12",
        cell_range="A1:O",
        header_row=1,
        date_order="DMY",
        timestamp_order="MDY",
        columns=ColumnMapping(
            transaction_date=2,
            timestamp=3,
            customer_name=4,
            mobile_number=5,
            gender=6,
            staff_name=7,
            services=8,
            bill_amount=9,
            payment_mode=10,
        ),
    ),
}


def get_branch_config(branch_id: str) -> BranchConfig:
    key = branch_id.strip().upper()

    if key not in BRANCH_REGISTRY:
        raise ValueError("Unknown branch ID.")

    return BRANCH_REGISTRY[key]


def list_branch_ids() -> tuple[str, ...]:
    return tuple(BRANCH_REGISTRY)