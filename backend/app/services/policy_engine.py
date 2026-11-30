"""Deterministic receiving reconciliation and policy engine.

All authoritative quantity calculations live here in deterministic Python logic.
Gemini must never compute or override inventory quantities or liability decisions.
"""

from typing import Any

from app.models.schemas import (
    AsnReceiptDiscrepancyType,
    DamageConditionType,
    InventoryMovementProposal,
    InvestigationFlag,
    PoAsnDiscrepancyType,
    ReconciliationResult,
)
from app.services.exceptions import PolicyValidationError


def _validate_non_negative_int(value: Any, field_name: str) -> int:
    """Ensure input is a strict non-negative integer (rejecting bool, float, str, None)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise PolicyValidationError(
            f"'{field_name}' must be an integer, got {type(value).__name__}."
        )
    if value < 0:
        raise PolicyValidationError(
            f"'{field_name}' must be a non-negative integer, got {value}."
        )
    return value


def reconcile_receiving(
    *,
    ordered_qty: int,
    asn_declared_qty: int,
    physical_qty: int,
    damaged_qty: int,
) -> ReconciliationResult:
    """Compute deterministic three-source receiving reconciliation.

    Document discrepancies (PO vs ASN, ASN vs physical) are categorized as separate
    investigation items and never conflated with damaged or missing inventory.
    Supplier or carrier liability is never determined automatically.
    """
    ordered = _validate_non_negative_int(ordered_qty, "ordered_qty")
    asn_declared = _validate_non_negative_int(asn_declared_qty, "asn_declared_qty")
    physical = _validate_non_negative_int(physical_qty, "physical_qty")
    damaged = _validate_non_negative_int(damaged_qty, "damaged_qty")

    if damaged > physical:
        raise PolicyValidationError(
            f"'damaged_qty' ({damaged}) cannot exceed 'physical_qty' ({physical})."
        )

    po_asn_variance = ordered - asn_declared
    asn_receipt_discrepancy = asn_declared - physical
    good_qty = physical - damaged

    if po_asn_variance > 0:
        po_asn_type = PoAsnDiscrepancyType.DECLARED_SHIPMENT_SHORTAGE
    elif po_asn_variance < 0:
        po_asn_type = PoAsnDiscrepancyType.DECLARED_SHIPMENT_OVERAGE
    else:
        po_asn_type = PoAsnDiscrepancyType.MATCH

    if asn_receipt_discrepancy > 0:
        asn_receipt_type = AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE
    elif asn_receipt_discrepancy < 0:
        asn_receipt_type = AsnReceiptDiscrepancyType.RECEIVING_OVERAGE
    else:
        asn_receipt_type = AsnReceiptDiscrepancyType.MATCH

    damage_type = (
        DamageConditionType.DAMAGED_CARTONS_REPORTED
        if damaged > 0
        else DamageConditionType.NONE
    )

    flags: list[InvestigationFlag] = []
    if po_asn_variance != 0:
        flags.append(
            InvestigationFlag(
                code=po_asn_type.value,
                category="PO_ASN_VARIANCE",
                quantity=abs(po_asn_variance),
                summary=(
                    f"PO ordered ({ordered}) vs ASN declared ({asn_declared}) "
                    f"differs by {abs(po_asn_variance)} unit(s) ({po_asn_type.value}). "
                    "Requires separate document investigation; liability not determined."
                ),
                liability_determined=False,
            )
        )

    if asn_receipt_discrepancy != 0:
        flags.append(
            InvestigationFlag(
                code=asn_receipt_type.value,
                category="ASN_RECEIPT_DISCREPANCY",
                quantity=abs(asn_receipt_discrepancy),
                summary=(
                    f"ASN declared ({asn_declared}) vs physical receipt ({physical}) "
                    f"differs by {abs(asn_receipt_discrepancy)} unit(s) ({asn_receipt_type.value}). "
                    "Requires separate dock/dispatch investigation; not booked as missing stock."
                ),
                liability_determined=False,
            )
        )

    if damaged > 0:
        flags.append(
            InvestigationFlag(
                code=damage_type.value,
                category="DAMAGE_EVIDENCE",
                quantity=damaged,
                summary=(
                    f"{damaged} damaged unit(s) observed out of {physical} physically received; "
                    "routed to QUALITY_HOLD pending inspection. "
                    "Supporting photos do not independently establish where or when damage occurred."
                ),
                liability_determined=False,
            )
        )

    notes = [
        "Document variances (PO vs ASN and ASN vs physical receipt) are tracked as separate investigation items.",
        "Document discrepancies are not classified as damaged or missing inventory; missing inventory movement is 0.",
        "Supplier or carrier liability is not concluded automatically; damage photographs are supporting evidence only.",
    ]

    return ReconciliationResult(
        ordered_qty=ordered,
        asn_declared_qty=asn_declared,
        physical_qty=physical,
        damaged_qty=damaged,
        good_qty=good_qty,
        po_asn_variance=po_asn_variance,
        asn_receipt_discrepancy=asn_receipt_discrepancy,
        po_asn_discrepancy_type=po_asn_type,
        asn_receipt_discrepancy_type=asn_receipt_type,
        damage_condition_type=damage_type,
        inventory_proposal=InventoryMovementProposal(
            available_qty=good_qty,
            quality_hold_qty=damaged,
            missing_qty=0,
        ),
        investigation_flags=flags,
        requires_supervisor_review=bool(flags) or True,
        notes=notes,
    )
