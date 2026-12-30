"""Shared SEC company-facts allowlist and annual USD input mapping."""

INCOME = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "gross_profit": ("GrossProfit",),
    "net_income": ("NetIncomeLoss",),
    "operating_income": ("OperatingIncomeLoss",),
}
BALANCE = {
    "equity": ("StockholdersEquity",),
    "current_assets": ("AssetsCurrent",),
    "current_liabilities": ("LiabilitiesCurrent",),
}
CASH = {
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "operating_cash": ("NetCashProvidedByUsedInOperatingActivities",),
    "stock_compensation": ("ShareBasedCompensation",),
}
TAGS = INCOME | BALANCE | CASH
STATEMENTS = {
    tag: category
    for category, fields in (
        ("income_statement", INCOME),
        ("balance_sheet", BALANCE | {"totals": ("Assets", "Liabilities")}),
        ("cash_flow_statement", CASH),
    )
    for tags in fields.values()
    for tag in tags
}
