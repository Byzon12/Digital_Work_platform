from decimal import Decimal


PLATFORM_FEE_RATE = Decimal("0.25")


def snapshot_listing_terms(listing, *, worker_devices=None):
    """Capture the terms the worker is agreeing to at assignment time."""
    return {
        "version": 1,
        "organization_id": listing.organization_id,
        "organization_name": listing.organization.name,
        "title": listing.title,
        "description": listing.description,
        "requirements": listing.requirements,
        "task_guidelines": listing.task_guidelines,
        "category": listing.category.name,
        "category_slug": listing.category.slug,
        "access_mode": listing.access_mode,
        "work_mode": listing.work_mode,
        "location": listing.location,
        **({"latitude": listing.latitude, "longitude": listing.longitude,
            "address": listing.address, "building": listing.building, "instructions": listing.instructions}
           if listing.work_mode == "onsite" else {}),
        "payment_model": listing.payment_model,
        "hourly_rate_minor": listing.hourly_rate_minor,
        "fixed_budget_minor": (listing.per_worker_budget_minor or listing.compensation_minor) if listing.payment_model == "fixed" else None,
        "funded_budget_minor": listing.per_worker_budget_minor or listing.compensation_minor,
        "total_funded_budget_minor": listing.compensation_minor,
        "performance_bonus_budget_minor": listing.performance_bonus_budget_minor,
        "required_workers": listing.required_workers,
        "device_requirements": listing.device_requirements or {"mandatory": [], "alternatives": [], "optional": []},
        "worker_devices": list(worker_devices or []),
        "estimated_duration_hours": str(listing.estimated_duration_hours) if listing.estimated_duration_hours is not None else None,
        "max_payable_hours": str(listing.max_payable_hours) if listing.max_payable_hours is not None else None,
        "tracking_method": listing.tracking_method,
        "deadline": listing.deadline.isoformat() if listing.deadline else None,
        "allow_copy": listing.allow_copy,
        "allow_paste": listing.allow_paste,
        "platform_fee_rate": str(PLATFORM_FEE_RATE),
        "currency": listing.currency,
    }
