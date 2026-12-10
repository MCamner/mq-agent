"""Follow-up reports and their delivery queue.

Guarantee: **at least once** per report and enabled channel, bounded by the
delivery budget. Each attempt is recorded (attempt count, next retry time)
*before* the channel is called, and the receipt (``delivered_at``) after it
returns. A crash between the call and the receipt leads to one more attempt,
so the operator can see the same notice twice. macOS notifications have no
idempotency key or read receipt, so exactly one visible notice cannot be
guaranteed. ``delivered_at`` means the channel accepted it, not that a person
read it.

Delivery never reads or writes task records and never triggers observation;
a missing receipt cannot make the cycle redo a task's work.
"""

from __future__ import annotations

import random
import subprocess
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from .follow_up import FollowUp, FollowUpEvent
from .follow_up_report import (
    Channel,
    Delivery,
    DeliveryStatus,
    FollowUpReport,
    build_report,
    report_id,
    should_notify,
)
from .follow_up_store import (
    SETTINGS_LEASE,
    FollowUpStore,
    FollowUpStoreError,
    LeaseBusy,
)

MAX_DELIVERY_ATTEMPTS = 5
MAX_DELIVERIES_PER_RUN = 20
_BASE_RETRY_SECONDS = 60
_MAX_RETRY_SECONDS = 3600
OSASCRIPT_TIMEOUT_SECONDS = 10


class DeliveryError(RuntimeError):
    """A channel refused or failed; ``kind`` is transient or permanent."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind if kind in {"transient", "permanent"} else "transient"


class Notifier(Protocol):
    channel: Channel

    def send(self, report: FollowUpReport) -> None: ...


def _utcnow() -> datetime:
    return datetime.now(UTC)


# -- opt-in ---------------------------------------------------------------
def enabled_channels(store: FollowUpStore) -> dict[Channel, datetime]:
    return dict(store.load_settings().channels)


def enable_channel(store: FollowUpStore, channel: Channel, *, now: datetime) -> None:
    with store.lease(SETTINGS_LEASE, "settings"):
        channels = dict(store.load_settings().channels)
        channels.setdefault(channel, now)
        store.save_settings(store.load_settings().model_copy(update={"channels": channels}))


def disable_channel(store: FollowUpStore, channel: Channel) -> None:
    with store.lease(SETTINGS_LEASE, "settings"):
        channels = dict(store.load_settings().channels)
        channels.pop(channel, None)
        store.save_settings(store.load_settings().model_copy(update={"channels": channels}))


# -- reporting (called by the cycle under the task lease) -----------------
def _reason(events: list[FollowUpEvent], job: FollowUp) -> Any:
    for event in reversed(events):
        if event.to_state == job.state:
            return event.reason
    return None


def ensure_report(store: FollowUpStore, job: FollowUp, *, now: datetime) -> str | None:
    """Create the report and deliveries for a stopping point, idempotently.

    Called on every visit, so a crash between saving the task and writing the
    report is repaired by the next cycle. Returns the id if newly created.
    """
    rid = report_id(job)
    created = False
    if rid in store.report_ids():
        report = store.load_report(rid)
    else:
        report = build_report(
            job,
            reason=_reason(store.events(job.task_id), job),
            generated_at=max(now, job.updated_at),
        )
        created = store.create_report(report)
    if should_notify(report):
        # Always reconcile: deliveries lost in a crash after the report are
        # recreated; existing ones are left alone by create_delivery.
        for channel, enabled_at in enabled_channels(store).items():
            if report.result_at < enabled_at:
                continue  # enabling a channel does not replay history
            store.create_delivery(
                Delivery(
                    delivery_id=f"{rid}.{channel.value}",
                    report_id=rid,
                    task_id=job.task_id,
                    channel=channel,
                    status=DeliveryStatus.PENDING,
                    created_at=report.generated_at,
                    max_attempts=MAX_DELIVERY_ATTEMPTS,
                    next_attempt_at=report.generated_at,
                )
            )
    return rid if created else None


# -- channels -------------------------------------------------------------
_APPLESCRIPT = (
    "on run argv",
    "display notification (item 2 of argv) with title (item 1 of argv)",
    "end run",
)


def notification_text(report: FollowUpReport) -> tuple[str, str]:
    target = f"{report.target.repo}#{report.target.pull_request}"
    if report.kind == "needs_operator":
        title = "mq follow-up: needs operator"
    else:
        title = f"mq follow-up: {report.state.value}"
    detail = report.reason.value if report.reason else report.state.value
    revision = (report.verified_revision or report.target.head_sha)[:7]
    body = f"{target} {report.completion.value} @{revision} — {detail}"
    return title, body


class MacOSNotifier:
    """Notification Center via osascript; text travels as argv, never as code."""

    channel = Channel.MACOS_NOTIFICATION

    def send(self, report: FollowUpReport) -> None:
        title, body = notification_text(report)
        argv = ["osascript"]
        for line in _APPLESCRIPT:
            argv += ["-e", line]
        argv += ["--", title, body]
        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                check=False,
                timeout=OSASCRIPT_TIMEOUT_SECONDS,
            )
        except FileNotFoundError as exc:
            raise DeliveryError("permanent") from exc
        except subprocess.TimeoutExpired as exc:
            raise DeliveryError("transient") from exc
        except OSError as exc:  # e.g. not executable
            raise DeliveryError("permanent") from exc
        if result.returncode != 0:
            raise DeliveryError("transient")


def default_notifiers(store: FollowUpStore) -> dict[Channel, Notifier]:
    available: dict[Channel, Notifier] = {Channel.MACOS_NOTIFICATION: MacOSNotifier()}
    return {c: available[c] for c in enabled_channels(store) if c in available}


# -- delivery -------------------------------------------------------------
def retry_seconds(attempts: int, rng: random.Random) -> float:
    base = min(_BASE_RETRY_SECONDS * 2 ** max(attempts - 1, 0), _MAX_RETRY_SECONDS)
    return min(base * rng.uniform(0.8, 1.2), _MAX_RETRY_SECONDS)


def _row(delivery_id: str, action: str, **extra: Any) -> dict[str, Any]:
    return {"delivery_id": delivery_id, "action": action, **extra}


def _attempt(
    store: FollowUpStore,
    delivery: Delivery,
    notifier: Notifier,
    *,
    clock: Callable[[], datetime],
    rng: random.Random,
) -> dict[str, Any]:
    did = delivery.delivery_id
    now = clock()
    if delivery.attempts >= delivery.max_attempts:
        # A crash during the last allowed attempt: no budget left to retry.
        store.save_delivery(
            Delivery.model_validate(
                {**delivery.model_dump(), "status": DeliveryStatus.FAILED,
                 "next_attempt_at": None, "last_error": "transient"}
            )
        )
        return _row(did, "failed", error="transient", attempts=delivery.attempts)
    report = store.load_report(delivery.report_id)
    attempts = delivery.attempts + 1
    # Write-ahead: count the attempt and schedule a retry before calling out.
    intent = delivery.model_copy(
        update={
            "attempts": attempts,
            "last_attempt_at": now,
            "next_attempt_at": now + timedelta(seconds=retry_seconds(attempts, rng)),
        }
    )
    store.save_delivery(Delivery.model_validate(intent.model_dump()))
    try:
        try:
            notifier.send(report)
        except DeliveryError:
            raise
        except Exception as exc:  # noqa: BLE001 - a channel bug must not stop the queue
            raise DeliveryError("transient") from exc
    except DeliveryError as exc:
        exhausted = exc.kind == "permanent" or attempts >= delivery.max_attempts
        update: dict[str, Any] = {"last_error": exc.kind}
        if exhausted:
            update.update(status=DeliveryStatus.FAILED, next_attempt_at=None)
        failed = Delivery.model_validate({**intent.model_dump(), **update})
        store.save_delivery(failed)
        return _row(did, "failed" if exhausted else "retry", error=exc.kind,
                    attempts=attempts, next_attempt_at=failed.next_attempt_at)
    done = Delivery.model_validate(
        {
            **intent.model_dump(),
            "status": DeliveryStatus.DELIVERED,
            "next_attempt_at": None,
            "delivered_at": clock(),
            "last_error": None,
        }
    )
    store.save_delivery(done)
    return _row(did, "delivered", attempts=attempts)


def deliver_pending(
    store: FollowUpStore,
    notifiers: Mapping[Channel, Notifier],
    *,
    clock: Callable[[], datetime] = _utcnow,
    rng: random.Random | None = None,
    max_deliveries: int = MAX_DELIVERIES_PER_RUN,
) -> dict[str, Any]:
    """Attempt due deliveries once each; own budget, independent of tasks."""
    rng = rng or random.SystemRandom()
    results: list[dict[str, Any]] = []
    attempted = 0
    for did in store.delivery_ids():
        try:
            with store.lease(did, "delivery"):
                try:
                    delivery = store.load_delivery(did)
                except FollowUpStoreError as exc:
                    results.append(_row(did, "unavailable", error=str(exc)))
                    continue
                if delivery.status != DeliveryStatus.PENDING:
                    continue
                notifier = notifiers.get(delivery.channel)
                if notifier is None:
                    results.append(_row(did, "channel_disabled"))
                    continue
                assert delivery.next_attempt_at is not None
                if clock() < delivery.next_attempt_at:
                    results.append(_row(did, "not_due", next_attempt_at=delivery.next_attempt_at))
                    continue
                if attempted >= max_deliveries:
                    results.append(_row(did, "deferred"))
                    continue
                attempted += 1
                try:
                    results.append(_attempt(store, delivery, notifier, clock=clock, rng=rng))
                except FollowUpStoreError as exc:
                    results.append(_row(did, "unavailable", error=str(exc)))
        except LeaseBusy:
            results.append(_row(did, "busy"))
        except FollowUpStoreError as exc:  # e.g. a read-only store: no lock file
            results.append(_row(did, "unavailable", error=str(exc)))
    return {"kind": "mq-follow-up-delivery", "attempted": attempted, "results": results}
