# EmpireDrop independent calendar

The saved default is Nov 28, 2026 6:00 PM EST through Dec 28, 2026 6:00 PM EST.

The admin form uses a schedule-specific conflict token so unrelated Shuffle settings changes do not reject date edits. Editing a date selects Custom mode; the saved values are reloaded after POST/redirect.

**Provider clarification:** Official API v2.0.1 has no arbitrary query-date filter. The provider race slug identifies its own window. Backend checks actual `race.start_date` and `race.end_date` against this local schedule, rejecting incompatible rankings.
