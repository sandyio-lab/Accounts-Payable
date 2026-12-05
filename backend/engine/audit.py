"""Step 7: audit log. One function records each stage; a store saves the result once."""
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc)


def format_time(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(pending, invoice_id, step, outcome, detail, moment):
    """Add one audit entry (without an id yet) to the pending list for this invoice."""
    entry = {"invoice_id": invoice_id, "timestamp": format_time(moment),
             "step": step, "outcome": outcome, "detail": detail}
    pending.append(entry)
    return entry


class Store:
    """In-memory decisions and audit log. Shreyas can replace it with a database version
    that offers the same three methods: has_decision, commit, audit_for."""

    def __init__(self):
        self.decisions = {}
        self.audit = []

    def has_decision(self, invoice_id):
        return invoice_id in self.decisions

    def commit(self, invoice_id, decision, pending):
        """Save the decision and its audit entries together, once per invoice."""
        if invoice_id in self.decisions:
            return self.audit_for(invoice_id)
        for entry in pending:
            self.audit.append({"entry_id": f"AUD-{len(self.audit) + 1:06d}", **entry})
        self.decisions[invoice_id] = decision
        return self.audit_for(invoice_id)

    def audit_for(self, invoice_id):
        return [e for e in self.audit if e["invoice_id"] == invoice_id]
