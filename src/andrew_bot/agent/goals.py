"""Goal engine — Andrew's mission tracker with deadlines.

Andrew's job: plan the group's summer holiday so everything is booked
by April (3 months before July/August). He tracks progress against
concrete goals with deadlines, and knows what's blocking him.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime

import duckdb

logger = logging.getLogger(__name__)


@dataclass
class Goal:
    name: str
    description: str
    deadline: date
    phase: str  # which TripPhase this maps to
    done: bool = False
    blocker: str = ""

    @property
    def days_remaining(self) -> int:
        return (self.deadline - date.today()).days

    @property
    def is_overdue(self) -> bool:
        return not self.done and self.days_remaining < 0

    @property
    def is_at_risk(self) -> bool:
        """At risk if <7 days remaining and not done."""
        return not self.done and 0 <= self.days_remaining < 7

    @property
    def status_emoji(self) -> str:
        if self.done:
            return "✅"
        if self.is_overdue:
            return "🚨"
        if self.is_at_risk:
            return "⚠️"
        return "⏳"

    def status_line(self) -> str:
        if self.done:
            return f"✅ {self.description}"
        days = self.days_remaining
        if days < 0:
            return f"🚨 {self.description} — {abs(days)} days OVERDUE"
        if days < 7:
            return f"⚠️ {self.description} — {days} days left"
        return f"⏳ {self.description} — {days} days left"


@dataclass
class GoalTracker:
    """Annual goal tracker for a trip conversation."""

    holiday_year: int = 2026
    goals: list[Goal] = field(default_factory=list)

    @classmethod
    def for_year(cls, year: int = 2026) -> GoalTracker:
        """Create default goals for a holiday year.

        Deadlines assume July/August holiday, everything booked by April.
        """
        return cls(
            holiday_year=year,
            goals=[
                Goal(
                    name="dates_locked",
                    description="Lock travel dates",
                    deadline=date(year, 2, 1),
                    phase="dates",
                ),
                Goal(
                    name="location_voted",
                    description="Vote on destination",
                    deadline=date(year, 2, 15),
                    phase="location",
                ),
                Goal(
                    name="accommodation_booked",
                    description="Book accommodation",
                    deadline=date(year, 3, 15),
                    phase="accommodation",
                ),
                Goal(
                    name="money_collected",
                    description="Collect money from everyone",
                    deadline=date(year, 4, 1),
                    phase="booking",
                ),
                Goal(
                    name="activities_planned",
                    description="Plan activities and itinerary",
                    deadline=date(year, 4, 15),
                    phase="activities",
                ),
                Goal(
                    name="feedback_collected",
                    description="Collect post-holiday feedback",
                    deadline=date(year, 9, 15),
                    phase="confirmed",
                ),
            ],
        )

    def mark_done(self, goal_name: str) -> None:
        for g in self.goals:
            if g.name == goal_name:
                g.done = True
                return

    def set_blocker(self, goal_name: str, blocker: str) -> None:
        for g in self.goals:
            if g.name == goal_name:
                g.blocker = blocker
                return

    @property
    def current_goal(self) -> Goal | None:
        """First uncompleted goal."""
        for g in self.goals:
            if not g.done:
                return g
        return None

    @property
    def overdue_goals(self) -> list[Goal]:
        return [g for g in self.goals if g.is_overdue]

    @property
    def at_risk_goals(self) -> list[Goal]:
        return [g for g in self.goals if g.is_at_risk]

    @property
    def done_goals(self) -> list[Goal]:
        return [g for g in self.goals if g.done]

    @property
    def progress_fraction(self) -> str:
        done = len(self.done_goals)
        total = len(self.goals)
        return f"{done}/{total}"

    def get_briefing(self) -> str:
        """Andrew's internal daily briefing — what's his status?"""
        lines = [f"## Goal Status ({self.progress_fraction} complete)"]

        for g in self.goals:
            lines.append(g.status_line())

        # Urgency section
        overdue = self.overdue_goals
        at_risk = self.at_risk_goals
        current = self.current_goal

        if overdue:
            names = ", ".join(g.name for g in overdue)
            lines.append(f"\n🚨 OVERDUE: {names}")

        if at_risk:
            names = ", ".join(g.description for g in at_risk)
            lines.append(f"\n⚠️ AT RISK: {names}")

        if current:
            lines.append(f"\n**Focus now:** {current.description}")
            if current.blocker:
                lines.append(f"**Blocked by:** {current.blocker}")

        return "\n".join(lines)


def sync_goals_from_db(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    tracker: GoalTracker,
) -> GoalTracker:
    """Sync goal completion status from the database state.

    Checks what phase the conversation is in and marks goals accordingly.
    """
    conv = conn.execute(
        "SELECT phase FROM conversations WHERE id = ?", [conversation_id]
    ).fetchone()

    if not conv:
        return tracker

    phase = conv[0]

    # Map phases to completed goals
    phase_to_goals = {
        "dates": ["dates_locked"],
        "location": ["dates_locked", "location_voted"],
        "accommodation": ["dates_locked", "location_voted", "accommodation_booked"],
        "booking": [
            "dates_locked",
            "location_voted",
            "accommodation_booked",
        ],
        "activities": [
            "dates_locked",
            "location_voted",
            "accommodation_booked",
            "money_collected",
        ],
        "confirmed": [
            "dates_locked",
            "location_voted",
            "accommodation_booked",
            "money_collected",
            "activities_planned",
        ],
    }

    # Current phase means previous phases are done
    # e.g. if we're in "location", dates are locked
    completed = set()
    for p, goals in phase_to_goals.items():
        if p == phase:
            break
        completed.update(goals)

    # Also check: if we're IN a phase, the previous goals are done
    for p, goals in phase_to_goals.items():
        if p == phase:
            completed.update(goals)
            break

    # But the current phase's own goal is only done if we've moved PAST it
    # So remove the goal that maps to the current phase
    current_phase_goal = None
    for g in tracker.goals:
        if g.phase == phase:
            current_phase_goal = g.name
            break

    if current_phase_goal:
        completed.discard(current_phase_goal)

    for goal_name in completed:
        tracker.mark_done(goal_name)

    # Add blockers from DB state
    if phase in ("location", "accommodation"):
        # Check how many people have voted
        total = conn.execute(
            "SELECT COUNT(*) FROM participants WHERE conversation_id = ?",
            [conversation_id],
        ).fetchone()[0]
        voted = conn.execute(
            "SELECT COUNT(DISTINCT participant_id) FROM votes WHERE conversation_id = ?",
            [conversation_id],
        ).fetchone()[0]
        if total > 0 and voted < total:
            waiting = total - voted
            tracker.set_blocker(
                current_phase_goal or "",
                f"{waiting} of {total} people haven't voted yet",
            )

    return tracker
