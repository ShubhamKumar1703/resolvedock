"""Unit tests for the deterministic receiving reconciliation policy engine."""

import pytest

from app.models.schemas import (
    AsnReceiptDiscrepancyType,
    DamageConditionType,
    PoAsnDiscrepancyType,
)
from app.services.exceptions import PolicyValidationError
from app.services.policy_engine import reconcile_receiving


def test_demo_scenario_po_7842() -> None:
    """Verify exact hackathon demo quantities: PO=120, ASN=118, physical=116, damaged=2."""
    result = reconcile_receiving(
        ordered_qty=120,
        asn_declared_qty=118,
        physical_qty=116,
        damaged_qty=2,
    )

    assert result.po_asn_variance == 2
    assert result.asn_receipt_discrepancy == 2
    assert result.good_qty == 114

    assert result.po_asn_discrepancy_type == PoAsnDiscrepancyType.DECLARED_SHIPMENT_SHORTAGE
    assert result.asn_receipt_discrepancy_type == AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE
    assert result.damage_condition_type == DamageConditionType.DAMAGED_CARTONS_REPORTED

    assert result.inventory_proposal.available_qty == 114
    assert result.inventory_proposal.quality_hold_qty == 2
    assert result.inventory_proposal.missing_qty == 0

    # Three distinct investigation flags, none determining supplier/carrier liability
    assert len(result.investigation_flags) == 3
    categories = {flag.category for flag in result.investigation_flags}
    assert categories == {"PO_ASN_VARIANCE", "ASN_RECEIPT_DISCREPANCY", "DAMAGE_EVIDENCE"}
    assert all(flag.liability_determined is False for flag in result.investigation_flags)


def test_zero_quantities() -> None:
    res_all_zero = reconcile_receiving(
        ordered_qty=0, asn_declared_qty=0, physical_qty=0, damaged_qty=0
    )
    assert res_all_zero.po_asn_variance == 0
    assert res_all_zero.asn_receipt_discrepancy == 0
    assert res_all_zero.good_qty == 0
    assert res_all_zero.inventory_proposal.available_qty == 0
    assert res_all_zero.inventory_proposal.quality_hold_qty == 0
    assert res_all_zero.inventory_proposal.missing_qty == 0
    assert res_all_zero.investigation_flags == []

    res_zero_received = reconcile_receiving(
        ordered_qty=120, asn_declared_qty=118, physical_qty=0, damaged_qty=0
    )
    assert res_zero_received.asn_receipt_discrepancy == 118
    assert res_zero_received.good_qty == 0
    assert res_zero_received.inventory_proposal.missing_qty == 0


def test_clean_exact_match() -> None:
    result = reconcile_receiving(
        ordered_qty=120, asn_declared_qty=120, physical_qty=120, damaged_qty=0
    )
    assert result.po_asn_variance == 0
    assert result.asn_receipt_discrepancy == 0
    assert result.good_qty == 120
    assert result.po_asn_discrepancy_type == PoAsnDiscrepancyType.MATCH
    assert result.asn_receipt_discrepancy_type == AsnReceiptDiscrepancyType.MATCH
    assert result.damage_condition_type == DamageConditionType.NONE
    assert result.investigation_flags == []


@pytest.mark.parametrize(
    ("ordered", "asn", "physical", "damaged"),
    [
        (-1, 118, 116, 2),
        (120, -1, 116, 2),
        (120, 118, -1, 0),
        (120, 118, 116, -2),
    ],
)
def test_negative_quantities_rejected(
    ordered: int, asn: int, physical: int, damaged: int
) -> None:
    with pytest.raises(PolicyValidationError):
        reconcile_receiving(
            ordered_qty=ordered,
            asn_declared_qty=asn,
            physical_qty=physical,
            damaged_qty=damaged,
        )


def test_damaged_greater_than_physical_rejected() -> None:
    with pytest.raises(PolicyValidationError, match="cannot exceed"):
        reconcile_receiving(
            ordered_qty=120, asn_declared_qty=118, physical_qty=5, damaged_qty=6
        )


def test_physical_exceeding_asn_overage() -> None:
    result = reconcile_receiving(
        ordered_qty=120, asn_declared_qty=118, physical_qty=121, damaged_qty=1
    )
    assert result.asn_receipt_discrepancy == -3
    assert result.asn_receipt_discrepancy_type == AsnReceiptDiscrepancyType.RECEIVING_OVERAGE
    assert result.good_qty == 120
    assert result.inventory_proposal.available_qty == 120
    assert result.inventory_proposal.quality_hold_qty == 1
    assert result.inventory_proposal.missing_qty == 0


def test_asn_exceeding_po_overage() -> None:
    result = reconcile_receiving(
        ordered_qty=120, asn_declared_qty=125, physical_qty=125, damaged_qty=0
    )
    assert result.po_asn_variance == -5
    assert result.po_asn_discrepancy_type == PoAsnDiscrepancyType.DECLARED_SHIPMENT_OVERAGE
    assert result.asn_receipt_discrepancy == 0
    assert result.good_qty == 125


@pytest.mark.parametrize("bad_value", [True, False, 116.5, "116", None, [116]])
def test_invalid_input_types_rejected(bad_value: object) -> None:
    with pytest.raises(PolicyValidationError):
        reconcile_receiving(
            ordered_qty=120,
            asn_declared_qty=118,
            physical_qty=bad_value,  # type: ignore[arg-type]
            damaged_qty=0,
        )


def test_boundary_all_damaged() -> None:
    result = reconcile_receiving(
        ordered_qty=10, asn_declared_qty=10, physical_qty=10, damaged_qty=10
    )
    assert result.good_qty == 0
    assert result.inventory_proposal.available_qty == 0
    assert result.inventory_proposal.quality_hold_qty == 10
    assert result.inventory_proposal.missing_qty == 0


def test_boundary_large_integers() -> None:
    result = reconcile_receiving(
        ordered_qty=1_000_000,
        asn_declared_qty=999_990,
        physical_qty=999_980,
        damaged_qty=5,
    )
    assert result.po_asn_variance == 10
    assert result.asn_receipt_discrepancy == 10
    assert result.good_qty == 999_975
