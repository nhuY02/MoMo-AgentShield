from app.contracts.models import CheckerInput, CheckerResult, RiskLevel


class StubCheckerPort:
    """Safe integration default until Antigravity's checker is merged."""

    async def analyze(self, request: CheckerInput) -> CheckerResult:
        return CheckerResult(
            level=RiskLevel.YELLOW,
            injection_suspected=False,
            intent_mismatch=False,
            suspicious_spans=[],
            explanation_vi="Chưa có kết quả kiểm tra AI. Bạn cần xem kỹ trước khi duyệt.",
            degraded=True,
        )
