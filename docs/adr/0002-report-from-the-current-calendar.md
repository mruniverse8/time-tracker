# Report planned time from Apple Reminders

Apple Reminders holds the current schedule for planned activities. A reminder's due time and range in its notes identify its slot. Reports clip those ranges to each local date and count their union. Work sessions in SQLite measure recorded work. The Reminder's completion flag tracks task completion.

Calendar is an optional mirror. Its timed events inform conflict checks. Only the selected writable calendar and nonrecurring mirrors linked by Reminder ID are eligible for scripted edits. The verified Reminder remains authoritative during a Calendar failure.

Store interruptions in SQLite against the original slot. When a linked mirror becomes available, append the interruption annotation without removing its existing notes. Refresh reports after activity changes and preserve recap revisions.
