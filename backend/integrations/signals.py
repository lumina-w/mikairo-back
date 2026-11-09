"""Events for the notifications module.

- calendar_link_broken(habit): a linked series disappeared (R14).
- calendar_sync_error(connection, code): a sync failed and the user must act.
"""

from django.dispatch import Signal

calendar_link_broken = Signal()
calendar_sync_error = Signal()
