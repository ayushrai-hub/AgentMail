from app.safety.gateway import SafetyGateway


OWNED = ["agent@agentmail.to", "counter@agentmail.to"]


def test_blocks_external_recipient():
    gateway = SafetyGateway(OWNED, dry_run=False, allow_external_send=False)
    decision = gateway.evaluate(
        "send_message",
        {"inboxId": "agent@agentmail.to", "to": ["person@gmail.com"], "text": "hi"},
    )
    assert decision.allowed is False


def test_allows_owned_inbox_to_inbox():
    gateway = SafetyGateway(OWNED, dry_run=False, allow_external_send=False)
    decision = gateway.evaluate(
        "send_message",
        {"inboxId": "agent@agentmail.to", "to": ["counter@agentmail.to"], "text": "hi"},
    )
    assert decision.allowed is True
    assert decision.dry_run is False


def test_dry_run_does_not_deliver():
    gateway = SafetyGateway(OWNED, dry_run=True, allow_external_send=False)
    decision = gateway.evaluate(
        "reply_to_message",
        {"inboxId": "agent@agentmail.to", "messageId": "<abc>", "text": "ok"},
    )
    assert decision.allowed is True
    assert decision.dry_run is True


def test_agent_cannot_delete_inbox():
    gateway = SafetyGateway(OWNED, actor="agent")
    decision = gateway.evaluate("delete_inbox", {"inboxId": "agent@agentmail.to"})
    assert decision.allowed is False
