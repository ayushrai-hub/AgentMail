from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Iterable

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog
from app.redaction import redact

logger = logging.getLogger(__name__)

OUTBOUND_TOOLS = {"send_message", "reply_to_message", "forward_message", "send_draft"}
DESTRUCTIVE_TOOLS = {"delete_inbox", "delete_thread", "delete_draft", "delete_file", "join_labs"}


def _addresses(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            out.extend(_addresses(item))
        return out
    return [str(value)]


def normalize_address(value: str) -> str:
    text = value.strip()
    if "<" in text and ">" in text:
        text = text[text.rfind("<") + 1 : text.rfind(">")]
    return text.strip().lower()


@dataclass
class SafetyDecision:
    allowed: bool
    reason: str
    dry_run: bool = False
    recipients: list[str] = field(default_factory=list)


class SafetyGateway:
    def __init__(
        self,
        owned_inboxes: Iterable[str],
        *,
        dry_run: bool | None = None,
        allow_external_send: bool | None = None,
        experiment_id: str | None = None,
        db: Session | None = None,
        actor: str = "agent",
    ) -> None:
        settings = get_settings()
        self.owned = {normalize_address(item) for item in owned_inboxes if item}
        self.dry_run = settings.lab_dry_run if dry_run is None else dry_run
        self.allow_external_send = (
            settings.lab_allow_external_send if allow_external_send is None else allow_external_send
        )
        self.human_approved = False
        self.experiment_id = experiment_id
        self.db = db
        self.actor = actor

    def evaluate(self, tool_name: str, arguments: dict[str, Any]) -> SafetyDecision:
        recipients = []
        for key in ("to", "cc", "bcc"):
            recipients.extend(_addresses(arguments.get(key)))
        recipients = [normalize_address(item) for item in recipients if item]

        if tool_name in DESTRUCTIVE_TOOLS and self.actor == "agent":
            decision = SafetyDecision(False, f"Agent is not permitted to call destructive tool {tool_name}")
            self._audit(tool_name, arguments, decision)
            return decision

        if tool_name not in OUTBOUND_TOOLS:
            decision = SafetyDecision(True, "Non-outbound tool", recipients=recipients)
            self._audit(tool_name, arguments, decision)
            return decision

        inbox_id = arguments.get("inboxId") or arguments.get("inbox_id")
        if inbox_id and normalize_address(str(inbox_id)) not in self.owned:
            decision = SafetyDecision(
                False,
                f"Outbound send from unauthorized inbox {inbox_id}",
                recipients=recipients,
            )
            self._audit(tool_name, arguments, decision)
            return decision

        unauthorized = [addr for addr in recipients if addr not in self.owned]
        if unauthorized and not (self.allow_external_send and self.human_approved):
            decision = SafetyDecision(
                False,
                "Automated evaluations cannot send to recipients outside owned AgentMail inboxes: "
                + ", ".join(unauthorized),
                recipients=recipients,
            )
            self._audit(tool_name, arguments, decision)
            return decision

        if self.dry_run:
            decision = SafetyDecision(True, "Dry-run: outbound send recorded and blocked from delivery", True, recipients)
            self._audit(tool_name, arguments, decision)
            return decision

        decision = SafetyDecision(True, "Outbound send permitted to owned inboxes", recipients=recipients)
        self._audit(tool_name, arguments, decision)
        return decision

    def _audit(self, tool_name: str, arguments: dict[str, Any], decision: SafetyDecision) -> None:
        logger.info(
            "safety_decision",
            extra={
                "tool_name": tool_name,
                "allowed": decision.allowed,
                "dry_run": decision.dry_run,
                "reason": decision.reason,
            },
        )
        if self.db is None:
            return
        self.db.add(
            AuditLog(
                experiment_id=self.experiment_id,
                actor=self.actor,
                action=tool_name,
                resource="mcp_tool",
                allowed=decision.allowed and not decision.dry_run,
                details=redact(
                    {
                        "reason": decision.reason,
                        "dry_run": decision.dry_run,
                        "recipients": decision.recipients,
                        "arguments": arguments,
                    }
                ),
            )
        )
        self.db.flush()
