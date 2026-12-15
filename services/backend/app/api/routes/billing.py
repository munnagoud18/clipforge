import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limit
from app.models import DmcaNotice, User
from app.schemas import DmcaRequest, UsageResponse

router = APIRouter(prefix="/api", tags=["billing-usage"])
settings = get_settings()

if settings.stripe_secret_key:
    stripe.api_key = settings.stripe_secret_key


@router.get("/usage", response_model=UsageResponse)
def get_usage(user: User = Depends(get_current_user)):
    return UsageResponse(
        plan="free",
        credits=999999,
        monthly_videos_used=user.monthly_videos_used,
        monthly_videos_limit=9999,
        monthly_minutes_used=round(user.monthly_minutes_used, 2),
        monthly_minutes_limit=9999,
        max_resolution="1080p",
        watermark_required=False,
        usage_reset_at=user.usage_reset_at,
    )


@router.post("/stripe/checkout")
def create_checkout_session(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not settings.stripe_secret_key or not settings.stripe_pro_price_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe billing is not configured on this environment.",
        )

    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email, metadata={"user_id": user.id})
        user.stripe_customer_id = customer.id
        db.commit()

    session = stripe.checkout.Session.create(
        customer=user.stripe_customer_id,
        mode="subscription",
        line_items=[{"price": settings.stripe_pro_price_id, "quantity": 1}],
        success_url=f"{settings.next_public_app_url}/settings?billing=success",
        cancel_url=f"{settings.next_public_app_url}/pricing?billing=cancelled",
        metadata={"user_id": user.id},
    )
    return {"checkout_url": session.url}


@router.post("/stripe/portal")
def create_portal_session(user: User = Depends(get_current_user)):
    if not settings.stripe_secret_key or not user.stripe_customer_id:
        raise HTTPException(status_code=400, detail="No active Stripe customer record found.")

    portal = stripe.billing_portal.Session.create(
        customer=user.stripe_customer_id,
        return_url=f"{settings.next_public_app_url}/settings",
    )
    return {"portal_url": portal.url}


@router.post("/stripe/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="stripe-signature"),
    db: Session = Depends(get_db),
):
    payload = await request.body()
    if settings.stripe_webhook_secret and stripe_signature:
        try:
            event = stripe.Webhook.construct_event(payload, stripe_signature, settings.stripe_webhook_secret)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid Stripe signature: {exc}") from exc
    else:
        event = await request.json()

    etype = event.get("type")
    data_obj = event.get("data", {}).get("object", {})

    if etype == "checkout.session.completed":
        customer_id = data_obj.get("customer")
        sub_id = data_obj.get("subscription")
        user_id = (data_obj.get("metadata") or {}).get("user_id")
        user = (
            db.get(User, user_id)
            if user_id
            else db.query(User).filter(User.stripe_customer_id == customer_id).first()
        )
        if user:
            user.plan = "pro"
            user.credits = 999
            user.stripe_customer_id = customer_id or user.stripe_customer_id
            user.stripe_subscription_id = sub_id
            db.commit()

    elif etype in ("customer.subscription.deleted", "customer.subscription.paused"):
        customer_id = data_obj.get("customer")
        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()
        if user:
            user.plan = "free"
            user.credits = settings.free_tier_videos_per_month
            user.stripe_subscription_id = None
            db.commit()

    return {"received": True}


@router.post("/dmca", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit("dmca", 5, 300))])
def submit_dmca_notice(body: DmcaRequest, db: Session = Depends(get_db)):
    if not body.good_faith_confirmed:
        raise HTTPException(status_code=400, detail="Good-faith statement confirmation is required.")

    notice = DmcaNotice(
        reporter_name=body.reporter_name.strip(),
        reporter_email=body.reporter_email.strip().lower(),
        target_url=body.target_url.strip(),
        project_id=body.project_id,
        work_description=body.work_description.strip(),
        good_faith_confirmed=True,
        signature=body.signature.strip(),
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return {"id": notice.id, "status": notice.status, "message": "DMCA takedown notice logged for immediate review."}
