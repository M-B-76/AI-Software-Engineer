from dataclasses import dataclass

from .tools import ToolResult


@dataclass(frozen=True)
class VerificationResult:
    passes: bool
    reasons: tuple[str, ...]


class EvidenceVerifier:
    def verify(self, tool_results: tuple[ToolResult, ...]) -> VerificationResult:
        if not tool_results:
            return VerificationResult(False, ("No tool results were produced",))
        if not any(result.evidence for result in tool_results):
            return VerificationResult(False, ("No grounded evidence was found",))
        return VerificationResult(True, ())
