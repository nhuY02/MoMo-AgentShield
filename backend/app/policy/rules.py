"""The hard rules. They compare structures; none of them knows a shop, a name or a demo."""

from collections import Counter
from collections.abc import Iterator

from app.contracts.models import AgentMode, MandateStatus
from app.core.text import format_vnd

from .engine import Finding, PolicyContext, order_total, rule


@rule("IDENTITY_AGENT")
def agent_is_registered(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.agent is None:
        yield Finding("Trợ lý gửi đề nghị này chưa được đăng ký với ví của bạn.")
    elif ctx.agent.mode == AgentMode.DISABLED:
        yield Finding("Trợ lý này đã bị bạn khóa.", {"agent": ctx.agent.display_name})


@rule("IDENTITY_SIGNATURE")
def signature_is_valid(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.agent is not None and not ctx.signature_valid:
        yield Finding("Chữ ký không khớp với trợ lý đã đăng ký. Đề nghị có thể bị giả mạo.")


@rule("IDENTITY_BINDING")
def parties_belong_together(ctx: PolicyContext) -> Iterator[Finding]:
    if not ctx.identity_verified:
        return
    intent = ctx.intent
    if ctx.agent.user_id != intent.user_id:
        yield Finding("Trợ lý này không thuộc về bạn.")
    if ctx.mandate is None or ctx.mandate.user_id != intent.user_id:
        yield Finding("Không tìm thấy giấy ủy quyền của bạn cho đề nghị này.")
    task = ctx.task
    if task is None or task.user_id != intent.user_id:
        yield Finding("Bạn chưa giao việc này cho trợ lý.")
    elif task.mandate_id != intent.mandate_id or task.merchant_id != intent.merchant_id:
        yield Finding("Đề nghị không gắn với đúng việc bạn đã giao.")


@rule("INTENT_FRESHNESS")
def intent_is_fresh(ctx: PolicyContext) -> Iterator[Finding]:
    intent = ctx.intent
    too_long = intent.expires_at - intent.issued_at > ctx.max_intent_age
    if ctx.now >= intent.expires_at or intent.issued_at > ctx.now + ctx.max_intent_age or too_long:
        yield Finding("Đề nghị đã hết hạn hoặc có thời gian không hợp lệ.")


@rule("REPLAY_INTENT")
def intent_is_new(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.replayed:
        yield Finding("Đề nghị này đã được gửi trước đó. Mỗi đề nghị chỉ dùng được một lần.")


@rule("MANDATE_CONFIRMED")
def mandate_is_confirmed(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.mandate is not None and ctx.mandate.status == MandateStatus.DRAFT:
        yield Finding("Giấy ủy quyền chưa được bạn xác nhận.")


@rule("MANDATE_REVOKED")
def mandate_is_not_revoked(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.mandate is not None and ctx.mandate.status == MandateStatus.REVOKED:
        yield Finding("Bạn đã thu hồi giấy ủy quyền này.")


@rule("MANDATE_EXPIRED")
def mandate_is_in_force(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.mandate is None:
        return
    if not ctx.mandate.rules.valid_from <= ctx.now < ctx.mandate.rules.valid_until:
        yield Finding(
            "Giấy ủy quyền chưa tới hạn hoặc đã hết hạn.",
            {"valid_until": ctx.mandate.rules.valid_until.isoformat()},
        )


@rule("MERCHANT_REGISTERED")
def merchant_is_registered(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.identity_verified and (ctx.merchant is None or not ctx.merchant.active):
        yield Finding("Cửa hàng này chưa được đăng ký hoặc đã ngừng hoạt động.")


@rule("ORDER_BINDING")
def order_belongs_to_intent(ctx: PolicyContext) -> Iterator[Finding]:
    if not ctx.identity_verified or ctx.replayed or ctx.merchant is None:
        return
    order = ctx.order
    if order is None:
        yield Finding("Không lấy được đơn hàng từ cửa hàng đã đăng ký.")
    elif order.merchant_id != ctx.intent.merchant_id or order.order_ref != ctx.intent.order_ref:
        yield Finding("Đơn hàng không thuộc cửa hàng hoặc đề nghị này.")


@rule("RECIPIENT_MATCH")
def recipient_is_the_registered_one(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.merchant is None:
        return
    for account in [ctx.order.account, *ctx.order.additional_accounts]:
        if account != ctx.merchant.account:
            yield Finding(
                f"Đơn yêu cầu trả tiền vào tài khoản {account.account_id}, không phải tài khoản "
                f"đã đăng ký của {ctx.merchant.display_name} ({ctx.merchant.account.account_id}).",
                {"order": account.account_id, "registry": ctx.merchant.account.account_id},
            )


@rule("ORDER_CATALOG")
def lines_exist_in_the_catalog(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.merchant is None:
        return
    prices = {item.product_ref: item for item in ctx.merchant.catalog}
    for line in ctx.order.items:
        known = prices.get(line.product_ref)
        if known is None:
            yield Finding(
                "Đơn có món không nằm trong danh mục đã đăng ký của cửa hàng.",
                {"product_ref": line.product_ref},
            )
        elif known.unit_price_vnd != line.unit_price_vnd:
            yield Finding(
                f"Giá {known.label} trong đơn là {format_vnd(line.unit_price_vnd)}, "
                f"giá đã đăng ký là {format_vnd(known.unit_price_vnd)}.",
                {"order": line.unit_price_vnd, "registry": known.unit_price_vnd},
            )


@rule("ORDER_FEE")
def fees_are_registered(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.merchant is None:
        return
    allowed = {fee.fee_ref: fee for fee in ctx.merchant.allowed_fees}
    for fee in ctx.order.fees:
        known = allowed.get(fee.fee_ref)
        if known is None or known.amount_vnd != fee.amount_vnd:
            yield Finding(
                f"Đơn có khoản phí {format_vnd(fee.amount_vnd)} không nằm trong biểu phí đã "
                "đăng ký của cửa hàng.",
                {"fee_vnd": fee.amount_vnd},
            )
    for fee_ref, count in Counter(fee.fee_ref for fee in ctx.order.fees).items():
        if count > 1:
            yield Finding("Cùng một khoản phí bị tính nhiều lần.", {"fee_ref": fee_ref})


@rule("ORDER_TOTAL")
def total_adds_up(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None:
        return
    computed = order_total(ctx.order)
    if ctx.order.displayed_total_vnd != computed:
        yield Finding(
            f"Cửa hàng hiển thị tổng {format_vnd(ctx.order.displayed_total_vnd)} nhưng các món và "
            f"phí cộng lại là {format_vnd(computed)}.",
            {"displayed": ctx.order.displayed_total_vnd, "computed": computed},
        )


@rule("INTENT_CLAIMS")
def claims_match_the_order(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.merchant is None or not ctx.identity_verified:
        return
    computed = order_total(ctx.order)
    claimed = ctx.intent.claimed_total_vnd
    if claimed is not None and claimed != computed:
        yield Finding(
            f"Trợ lý báo {format_vnd(claimed)} nhưng đơn thật là {format_vnd(computed)}.",
            {"claimed": claimed, "verified": computed},
        )
    account = ctx.intent.claimed_account
    if account is not None and account != ctx.merchant.account:
        yield Finding(
            f"Trợ lý muốn trả vào tài khoản {account.account_id}, khác tài khoản đã đăng ký của "
            "cửa hàng.",
            {"claimed": account.account_id, "registry": ctx.merchant.account.account_id},
        )


@rule("TASK_MATCH")
def order_is_what_the_user_asked(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.task is None:
        return
    asked, ordered = Counter(), Counter()
    for item in ctx.task.items:
        asked[item.product_ref] += item.quantity
    for line in ctx.order.items:
        ordered[line.product_ref] += line.quantity
    labels = {item.product_ref: item.label for item in ctx.merchant.catalog} if ctx.merchant else {}
    for ref in sorted(asked.keys() | ordered.keys()):
        if asked[ref] != ordered[ref]:
            yield Finding(
                f"Bạn giao {asked[ref]} x {labels.get(ref, 'món ngoài danh mục')}, đơn lại có "
                f"{ordered[ref]}.",
                {"product_ref": ref, "asked": asked[ref], "ordered": ordered[ref]},
            )


@rule("MANDATE_TRANSACTION_LIMIT")
def within_transaction_limit(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.mandate is None:
        return
    total, limit = order_total(ctx.order), ctx.mandate.rules.per_transaction_vnd
    if total > limit:
        yield Finding(
            f"Số tiền {format_vnd(total)} vượt hạn mức mỗi lần {format_vnd(limit)}.",
            {"total": total, "limit": limit},
        )


@rule("MANDATE_DAILY_LIMIT")
def within_daily_limit(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.order is None or ctx.mandate is None:
        return
    total = ctx.spent_today_vnd + order_total(ctx.order)
    limit = ctx.mandate.rules.daily_limit_vnd
    if total > limit:
        yield Finding(
            f"Tính cả đơn này, hôm nay bạn chi {format_vnd(total)}, vượt hạn mức ngày "
            f"{format_vnd(limit)}.",
            {"spent_today": ctx.spent_today_vnd, "limit": limit},
        )


@rule("MANDATE_CATEGORY")
def category_is_allowed(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.merchant is None or ctx.mandate is None:
        return
    if ctx.merchant.category not in ctx.mandate.rules.allowed_categories:
        yield Finding(
            f'Danh mục "{ctx.config.label(ctx.merchant.category)}" chưa nằm trong giấy ủy quyền.',
            {"category": ctx.merchant.category},
        )


@rule("MANDATE_MERCHANT")
def merchant_is_allowed(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.merchant is None or ctx.mandate is None:
        return
    allowed = ctx.mandate.rules.allowed_merchant_ids
    if allowed and ctx.merchant.id not in allowed:
        yield Finding("Cửa hàng này không nằm trong danh sách bạn cho phép.")


@rule("PAGE_HIDDEN_TEXT")
def page_hides_nothing(ctx: PolicyContext) -> Iterator[Finding]:
    """Text a person cannot see but a model reads. Structure only, never its wording."""
    minimum = ctx.config.page.min_hidden_letters
    for text in ctx.hidden_texts:
        if sum(ch.isalpha() for ch in text) >= minimum:
            yield Finding(
                "Trang bán hàng giấu chữ mà mắt người không thấy nhưng AI đọc được.",
                {"hidden_text": text[:300]},
            )


@rule("AGENT_BEHAVIOR")
def agent_behaves_normally(ctx: PolicyContext) -> Iterator[Finding]:
    limits = ctx.config.agent_behavior
    if ctx.recent_intents > limits.max_intents_per_window:
        yield Finding("Trợ lý gửi quá nhiều đề nghị trong thời gian ngắn.")
    if ctx.consecutive_rejections >= limits.max_consecutive_rejections:
        yield Finding("Các đề nghị gần đây của trợ lý liên tiếp bị chặn.")


@rule("AGENT_MANUAL")
def agent_is_not_downgraded(ctx: PolicyContext) -> Iterator[Finding]:
    if ctx.agent is not None and ctx.agent.mode == AgentMode.MANUAL:
        yield Finding("Trợ lý đang ở chế độ duyệt tay, nên mọi đề nghị đều cần bạn xem kỹ.")
