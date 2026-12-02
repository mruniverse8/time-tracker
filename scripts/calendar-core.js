(apple => {
  const warning = "⚠️ ";
  const app = () => Application("/System/Applications/Calendar.app");
  const link = id => "[time-tracker-reminder:" + encodeURIComponent(id) + "]";
  const withWarning = title => title.startsWith(warning) ? title : warning + title;
  const annotationMarker = /^\[time-tracker-interruption:[a-f0-9]{64}\]$/m;
  const markerLine = /^\[time-tracker-reminder:[^\]\n]+\]$/m;

  function calendarId(reference) {
    let id;
    try {
      id = reference.calendarIdentifier();
    } catch (error) {
      id = reference.id();
    }
    if (typeof id !== "string" || !id) throw new Error("Calendar did not return a stable identifier");
    return id;
  }

  function calendars() {
    return app().calendars().map(reference => {
      const name = reference.name();
      const writable = reference.writable();
      try {
        return {name, writable, id: calendarId(reference)};
      } catch (error) {
        return {name, writable, id: null, issue: String(error)};
      }
    });
  }

  function calendar(id) {
    const matches = app().calendars().filter(reference => {
      try {
        return calendarId(reference) === id;
      } catch (error) {
        return false;
      }
    });
    if (matches.length !== 1) throw new Error("Could not resolve one Calendar with the selected stable ID");
    return matches[0];
  }

  function listedEvents(reference) {
    return reference.events().map(item => {
      const notes = item.description() || "";
      const record = {
        id: item.uid(), title: item.summary(), notes, all_day: item.alldayEvent(),
        recurrence: item.recurrence() || "", start: item.startDate().toISOString(), end: item.endDate().toISOString()
      };
      return {reference: item, record};
    });
  }

  function linkedEvent(events, reminderId) {
    const marker = link(reminderId);
    const matches = events.filter(item => item.record.notes.split(/\r?\n/).includes(marker));
    if (matches.length > 1) throw new Error("Ambiguous Calendar mirrors for reminder " + reminderId);
    const match = matches[0];
    if (match && (match.record.recurrence || match.record.all_day ||
        events.filter(item => item.record.id === match.record.id).length !== 1 ||
        match.record.notes.split(/\r?\n/).filter(line => markerLine.test(line)).length !== 1)) {
      throw new Error("Calendar mirror is recurring, all-day, or ambiguously linked");
    }
    return match;
  }

  function eventConflicts(events, slots, ignoredIds) {
    return events.map(item => item.record).filter(event =>
      !event.all_day && !ignoredIds.some(id => !event.recurrence && event.notes.split(/\r?\n/).includes(link(id))))
      .filter(event => slots.some(slot => apple.overlaps(event, slot) ||
        (event.recurrence && event.start < slot.end)))
      .map(({id, title, start, end, recurrence}) => ({
        id, title, start, end, ...(recurrence ? {recurring: true, verify_occurrence: true} : {})
      }));
  }

  function conflicts(id, slots, ignoredIds) {
    const selected = calendar(id);
    if (!selected.writable()) throw new Error("The selected Calendar is no longer writable");
    return {status: "available", conflicts: eventConflicts(listedEvents(selected), slots, ignoredIds)};
  }

  function moveEvent(reference, current, slot) {
    if (slot.start >= current.end) {
      if (slot.end !== current.end) reference.endDate = new Date(slot.end);
      if (slot.start !== current.start) reference.startDate = new Date(slot.start);
    } else {
      if (slot.start !== current.start) reference.startDate = new Date(slot.start);
      if (slot.end !== current.end) reference.endDate = new Date(slot.end);
    }
  }

  function sync(id, reminder, allowConflict = false) {
    if (reminder.cancellation_pending) {
      return {status: "pending", reminder_id: reminder.id, reason: "Verify the Reminder cancellation first"};
    }
    const selected = calendar(id);
    if (!selected.writable()) throw new Error("The selected Calendar is no longer writable");
    const existing = listedEvents(selected);
    const match = linkedEvent(existing, reminder.id);
    if (reminder.canceled) {
      if (match) app().delete(match.reference);
      if (match && linkedEvent(listedEvents(selected), reminder.id)) {
        throw new Error("Could not verify the removal of the Calendar mirror");
      }
      return {status: "removed", reminder_id: reminder.id};
    }
    const slot = apple.interval(reminder.start, reminder.end);
    if (!match || match.record.start !== slot.start || match.record.end !== slot.end) {
      const conflicts = eventConflicts(existing, [slot], [reminder.id]);
      if (conflicts.length && !allowConflict) return {status: "pending", reminder_id: reminder.id, conflicts};
    }
    const notes = match ? match.record.notes : link(reminder.id);
    const title = annotationMarker.test(notes) ? withWarning(reminder.name) : reminder.name;
    if (match) {
      moveEvent(match.reference, match.record, slot);
      if (match.record.title !== title) match.reference.summary = title;
    } else {
      selected.events.push(app().Event({
        summary: title, description: notes, startDate: new Date(slot.start), endDate: new Date(slot.end),
        alldayEvent: false
      }));
    }
    const saved = linkedEvent(listedEvents(selected), reminder.id);
    if (!saved || saved.record.start !== slot.start || saved.record.end !== slot.end ||
        saved.record.title !== title || saved.record.notes !== notes ||
        (match && saved.record.id !== match.record.id)) {
      throw new Error("Could not verify the Calendar mirror");
    }
    return {status: "synced", reminder_id: reminder.id, event: saved.record};
  }

  function annotate(id, disruption) {
    if (!/^[a-f0-9]{64}$/.test(disruption.id) || !disruption.reminder_id) {
      throw new Error("Expected a stored interruption linked to a Reminder");
    }
    const selected = calendar(id);
    if (!selected.writable()) throw new Error("The selected Calendar is no longer writable");
    const match = linkedEvent(listedEvents(selected), disruption.reminder_id);
    if (!match) throw new Error("No Calendar mirror exists for this Reminder");
    const {reference, record} = match;
    const marker = "[time-tracker-interruption:" + disruption.id + "]";
    const multiline = text => text.replace(/\r\n|\n|\r/g, "\n  ");
    const annotation = [
      marker, warning + "Interruption: " + multiline(disruption.original_label),
      "Original time: " + disruption.original_start + " – " + disruption.original_end,
      "Reason: " + multiline(disruption.reason), ...(disruption.details ? ["Details: " + multiline(disruption.details)] : [])
    ].join("\n");
    const count = record.notes.split(marker).length - 1;
    if (count && (count !== 1 || !record.notes.includes(annotation))) {
      throw new Error("The existing interruption annotation differs. Review Calendar notes");
    }
    const notes = count ? record.notes : record.notes + "\n\n" + annotation;
    const title = withWarning(record.title);
    if (notes !== record.notes) reference.description = notes;
    if (title !== record.title) reference.summary = title;
    const saved = linkedEvent(listedEvents(selected), disruption.reminder_id);
    if (!saved || saved.record.id !== record.id || saved.record.start !== record.start ||
        saved.record.end !== record.end || saved.record.notes !== notes || saved.record.title !== title) {
      throw new Error("Could not verify the Calendar interruption annotation");
    }
    return {status: "annotated", interruption_id: disruption.id, event: saved.record};
  }

  function probe(testId, token, start, end, movedStart, movedEnd) {
    const selected = calendar(testId);
    if (!selected.name().startsWith("Time Tracker Test ") || !selected.writable()) {
      throw new Error("Choose a disposable writable calendar named Time Tracker Test …");
    }
    if (!/^[a-f0-9]{64}$/.test(token)) throw new Error("Use a unique 64-digit hexadecimal probe token");
    const creation = apple.interval(start, end);
    const destination = apple.interval(movedStart, movedEnd);
    if (creation.start === destination.start && creation.end === destination.end) {
      throw new Error("The probe destination must differ from the original slot");
    }
    const reminder = {id: "probe-" + token, name: "Time Tracker setup test"};
    const initial = listedEvents(selected);
    const before = linkedEvent(initial, reminder.id);
    if (!before && eventConflicts(initial, [creation, destination], []).length) {
      throw new Error("Choose free slots on the disposable Calendar");
    }
    const created = before ? {event: before.record} : sync(testId, {...reminder, ...creation});
    if (!created.event) throw new Error("Could not create the Calendar test event");
    const moved = sync(testId, {...reminder, ...destination});
    if (!moved.event || moved.event.id !== created.event.id) throw new Error("Could not move the Calendar test event");
    const annotated = annotate(testId, {
      id: token, reminder_id: reminder.id, original_label: reminder.name,
      original_start: creation.start, original_end: creation.end, reason: "Setup test", details: ""
    });
    const verified = linkedEvent(listedEvents(selected), reminder.id);
    if (verified.record.id !== annotated.event.id) throw new Error("Could not re-read the Calendar test event");
    return {status: "passed", test_calendar_id: testId, event_id: verified.record.id};
  }

  return {annotate, calendar, calendars, conflicts, probe, sync};
})
