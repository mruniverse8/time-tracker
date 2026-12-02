if (typeof ObjC !== "undefined") ObjC.import("Foundation");

function run(args) {
  const source = $.NSString.stringWithContentsOfFileEncodingError("scripts/apple.js", $.NSUTF8StringEncoding, null);
  const apple = eval(ObjC.unwrap(source));
  return JSON.stringify(reminderCommand(args, apple));
}

function reminderCommand(args, apple) {
  const fields = args.slice();
  let listId;
  if (fields[0] === "--list-id") {
    fields.shift();
    listId = fields.shift();
    if (!listId) throw new Error("A list ID is required");
  }
  const app = Application("/System/Applications/Reminders.app");
  const [action, ...raw] = fields;
  if (action === "lists" && raw.length === 0) {
    return app.lists().map(list => ({id: list.id(), name: list.name()}));
  }
  const list = unique(app.lists().filter(item => listId ? item.id() === listId : item.name() === "Reminders"),
    "Reminders list");
  const allowConflict = raw[0] === "--allow-conflict";
  const params = allowConflict ? raw.slice(1) : raw;

  if (action === "list" && params.length <= 2) {
    const [first, last = first] = params;
    if (first) {
      checkedDay(first);
      checkedDay(last);
      if (last < first) throw new Error("The last date must be on or after the first");
    }
    const start = first ? midnight(first) : null;
    const end = last ? midnight(nextDay(last)) : null;
    const reminders = readReminders(list).map(item => item.record).filter(record =>
      !record.canceled && (!first || (record.start ? record.start < end && record.end > start :
        record.date && record.date >= first && record.date <= last)));
    return first ? {from: first, to: last, reminders} : {reminders};
  }
  if (action === "get" && params.length === 1) return findReminder(list, params[0]).record;
  if (action === "add") {
    const tagged = params[0] === "--area";
    const area = tagged && params[1] ? params[1].trim() : null;
    const [day, ...tasks] = tagged ? params.slice(2) : params;
    if (tagged && (!area || tasks.length !== 3)) {
      throw new Error("Use add [--allow-conflict] --area AREA DATE START END TITLE");
    }
    if (!day || !tasks.length || tasks.length % 3 !== 0) {
      throw new Error("Use add [--allow-conflict] DATE START END TITLE [...]");
    }
    const slots = [];
    for (let i = 0; i < tasks.length; i += 3) {
      const [start, end, title] = tasks.slice(i, i + 3);
      if (!title.trim()) throw new Error("Enter an activity title");
      const slot = {...localSlot(day, start, end), name: title.trim()};
      if (area) slot.area = area;
      if (!slots.some(item => sameSlot(item, slot))) slots.push(slot);
    }
    return apple.withLock(() => addReminders(app, list, slots, allowConflict, apple));
  }
  if (action === "add-plan" && params.length === 1) {
    const slots = approvedPlanSlots(JSON.parse(apple.readText(params[0])));
    return apple.withLock(() => addReminders(app, list, slots, allowConflict, apple));
  }
  if (action === "move" && params.length >= 6) {
    const [id, expectedStart, expectedEnd, day, start, end, ...details] = params;
    const slot = localSlot(day, start, end);
    const change = {
      kind: "moved", from: apple.interval(expectedStart, expectedEnd), to: slot, ...changeDetails(details)
    };
    return apple.withLock(() => moveReminder(list, id, change, allowConflict, apple));
  }
  if (action === "cancel" && params.length >= 3 && !allowConflict) {
    const [id, expectedStart, expectedEnd, ...details] = params;
    const change = {kind: "canceled", from: apple.interval(expectedStart, expectedEnd), ...changeDetails(details)};
    return apple.withLock(() => cancelReminder(list, id, change, apple));
  }
  if (action === "complete" && params.length === 1) {
    return apple.withLock(() => {
      const {reference, record} = findReminder(list, params[0]);
      if (record.canceled || record.cancellation_pending) throw new Error("The Reminder is canceled or pending cancellation");
      if (!record.completed) reference.completed = true;
      const saved = findReminder(list, record.id).record;
      if (!saved.completed) throw new Error("Could not verify completion of " + record.id);
      return {status: "saved", reminder: saved, affected_dates: affectedDates(saved)};
    });
  }
  throw new Error("Use lists, list [FROM [TO]], get ID, add DATE START END TITLE [...], add-plan APPROVED_JSON, move ID EXPECTED_START EXPECTED_END DATE START END, cancel ID EXPECTED_START EXPECTED_END, or complete ID");
}

const clockPattern = /^([01]\d|2[0-3]):[0-5]\d$/;
const rangePattern = /^(\s*)(\d{1,2}:\d\d)\s*(a\.?m\.?|p\.?m\.?)?\s*[-–—]\s*(\d{1,2}:\d\d)\s*(a\.?m\.?|p\.?m\.?)?(\s*)$/i;
const encodedRange = /^Time Tracker: (\S+) \/ (\S+)$/;
const originalPrefix = "Time Tracker original plan: ";
const planIdPattern = /^[0-9a-f]{32}$/;
const movePrefix = "Time Tracker last move: ";
const cancelPrefix = "Time Tracker cancellation: ";

function localDate(date) {
  const year = String(date.getFullYear()).padStart(4, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return year + "-" + month + "-" + day;
}

function localClock(date) {
  return String(date.getHours()).padStart(2, "0") + ":" + String(date.getMinutes()).padStart(2, "0");
}

function checkedDay(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || localDate(new Date(day + "T12:00:00")) !== day) {
    throw new Error("Enter a valid date in YYYY-MM-DD format");
  }
}

function nextDay(day) {
  const next = new Date(day + "T00:00:00Z");
  next.setUTCDate(next.getUTCDate() + 1);
  return next.toISOString().slice(0, 10);
}

function midnight(day) {
  return new Date(day + "T00:00:00").toISOString();
}

function localTimes(day, clock) {
  const nominal = new Date(day + "T" + clock + ":00Z").getTime();
  const offsets = new Set([-36, 0, 36].map(hours =>
    new Date(nominal + hours * 3600000).getTimezoneOffset()));
  return [...offsets].map(offset => new Date(nominal + offset * 60000))
    .filter(value => localDate(value) === day && localClock(value) === clock)
    .sort((a, b) => a - b);
}

function localSlot(day, start, end) {
  checkedDay(day);
  if (!clockPattern.test(start) || !clockPattern.test(end) || start === end) {
    throw new Error("Enter distinct start and end times in 24-hour HH:MM format");
  }
  const starts = localTimes(day, start);
  const ends = localTimes(end < start ? nextDay(day) : day, end);
  if (starts.length !== 1 || ends.length !== 1) {
    throw new Error("The local time is missing or ambiguous because of a clock change");
  }
  return {start: starts[0].toISOString(), end: ends[0].toISOString()};
}

function approvedPlanSlots(plan) {
  if (!plan || plan.status !== "approved" || typeof plan.date !== "string" ||
      typeof plan.plan_id !== "string" || !planIdPattern.test(plan.plan_id) ||
      !Array.isArray(plan.blocks) || !plan.blocks.length) {
    throw new Error("Supply an approved day plan");
  }
  return plan.blocks.map(block => {
    if (!block || typeof block.title !== "string" || !block.title.trim() ||
        typeof block.area !== "string" || !block.area.trim() ||
        (block.topic != null && (typeof block.topic !== "string" || !block.topic.trim()))) {
      throw new Error("Each approved block needs a title and area, and any topic must be nonempty");
    }
    const slot = {...localSlot(plan.date, block.start, block.end), name: block.title.trim(), area: block.area.trim()};
    slot.plan_id = plan.plan_id;
    if (block.topic) slot.topic = block.topic.trim();
    return slot;
  });
}

function formatRange(start, end) {
  function formatTime(time) {
    const [hour, minute] = time.split(":");
    return (Number(hour) % 12 || 12) + ":" + minute;
  }
  const startPeriod = start < "12:00" ? "a.m." : "p.m.";
  const endPeriod = end < "12:00" ? "a.m." : "p.m.";
  const startSuffix = startPeriod === endPeriod ? "" : " " + startPeriod;
  return formatTime(start) + startSuffix + "–" + formatTime(end) + " " + endPeriod;
}

function legacyClock(value, period) {
  const [hour, minute] = value.split(":").map(Number);
  if (minute > 59 || hour > (period ? 12 : 23) || (period && !hour)) return null;
  const normalized = period ? hour % 12 + (period[0].toLowerCase() === "p" ? 12 : 0) : hour;
  return String(normalized).padStart(2, "0") + ":" + String(minute).padStart(2, "0");
}

function validRange(start, end) {
  return Number.isFinite(Date.parse(start)) && Number.isFinite(Date.parse(end)) &&
    new Date(start).toISOString() === start && new Date(end).toISOString() === end && end > start;
}

function readRange(notes, due) {
  const matches = [];
  const lines = notes.split(/(\r\n|\n|\r)/);
  for (let index = 0; index < lines.length; index += 2) {
    const encoded = lines[index].match(encodedRange);
    if (encoded) {
      const [, start, end] = encoded;
      if (!validRange(start, end)) {
        return {issue: "Invalid Time Tracker range in reminder notes"};
      }
      matches.push({start, end, index});
      continue;
    }
    const legacy = lines[index].match(rangePattern);
    if (!legacy || !due) continue;
    const [, , from, fromPeriod, to, toPeriod] = legacy;
    let startClock = legacyClock(from, fromPeriod || toPeriod);
    const dueClock = localClock(due);
    if (!fromPeriod && startClock !== dueClock && legacyClock(from, dueClock < "12:00" ? "a" : "p") === dueClock) {
      startClock = dueClock;
    }
    const endClock = legacyClock(to, toPeriod || fromPeriod);
    if (startClock !== dueClock || !endClock || endClock === startClock) continue;
    const day = localDate(due);
    const ends = localTimes(endClock < startClock ? nextDay(day) : day, endClock).filter(end => end > due);
    if (ends.length) matches.push({start: due.toISOString(), end: ends[0].toISOString(), index});
  }
  if (matches.length > 1) return {issue: "More than one range matches the reminder notes"};
  const match = matches[0];
  if (match && (!due || match.start !== due.toISOString())) {
    return {issue: "The time range and due time disagree", storedRange: match};
  }
  return match || {};
}

function readOriginalPlan(notes) {
  const lines = notes.split(/\r\n|\n|\r/).filter(line => line.startsWith(originalPrefix));
  if (lines.length !== 1) return null;
  try {
    const {area, title, start, end, topic, plan_ids} = JSON.parse(lines[0].slice(originalPrefix.length));
    if (typeof area === "string" && area.trim() && typeof title === "string" && title.trim() &&
        validRange(start, end)) {
      const plan = {area, title, start, end};
      if (typeof topic === "string" && topic.trim()) plan.topic = topic;
      if (Array.isArray(plan_ids) && plan_ids.every(id => typeof id === "string" && planIdPattern.test(id))) {
        plan.plan_ids = plan_ids;
      }
      return plan;
    }
  } catch (error) {
    if (!(error instanceof SyntaxError || error instanceof TypeError)) throw error;
  }
  return null;
}

function changeDetails(args) {
  const details = {reason: "", details: ""};
  const supplied = new Set();
  for (let index = 0; index < args.length; index += 2) {
    const flag = args[index];
    if ((flag !== "--reason" && flag !== "--details") || supplied.has(flag) || !args[index + 1]?.trim()) {
      throw new Error("Use --reason REASON and --details DETAILS");
    }
    supplied.add(flag);
    details[flag.slice(2)] = args[index + 1].trim();
  }
  return details;
}

function readScheduleChange(notes, prefix) {
  const lines = notes.split(/\r\n|\n|\r/).filter(line => line.startsWith(prefix));
  if (!lines.length) return null;
  if (lines.length !== 1) throw new Error("More than one " + prefix.trim() + " entry");
  const change = JSON.parse(lines[0].slice(prefix.length));
  const kind = prefix === movePrefix ? "moved" : "canceled";
  if (change?.kind !== kind || !validRange(change.from?.start, change.from?.end) ||
      (kind === "moved" && !validRange(change.to?.start, change.to?.end)) ||
      typeof change.reason !== "string" || typeof change.details !== "string") {
    throw new Error("Invalid " + prefix.trim() + " entry");
  }
  return change;
}

function writeScheduleChange(notes, prefix, change) {
  const lines = notes.split(/(\r\n|\n|\r)/);
  const index = lines.findIndex(line => line.startsWith(prefix));
  const marker = prefix + JSON.stringify(change);
  if (index < 0) return notes + (notes ? lines[1] || "\n" : "") + marker;
  lines[index] = marker;
  return lines.join("");
}

function readReminder(reference) {
  const due = reference.dueDate();
  const notes = reference.body() || "";
  const range = readRange(notes, due);
  const record = {
    id: reference.id(), name: reference.name(), notes, completed: reference.completed(),
    due: due ? due.toISOString() : null, date: due ? localDate(due) : null,
    start: range.start || null, end: range.end || null
  };
  if (range.issue) record.issue = range.issue;
  const originalPlan = readOriginalPlan(notes);
  if (originalPlan) record.original_plan = originalPlan;
  try {
    if (readScheduleChange(notes, cancelPrefix)) {
      if (due || reference.remindMeDate()) {
        record.cancellation_pending = true;
      } else {
        record.canceled = true;
        delete record.issue;
      }
    }
  } catch (error) {
    record.issue = String(error);
  }
  return {reference, record, range};
}

function readReminders(list) {
  return list.reminders().map(readReminder).sort((a, b) =>
    (a.record.due || "").localeCompare(b.record.due || "") || a.record.id.localeCompare(b.record.id));
}

function unique(items, label) {
  if (items.length > 1) throw new Error("Ambiguous match for " + label);
  if (!items.length) throw new Error("Could not find " + label);
  return items[0];
}

function findReminder(list, id) {
  const result = unique(list.reminders().filter(reference => reference.id() === id), "reminder " + id);
  return readReminder(result);
}

function sameSlot(left, right) {
  return left.name === right.name && left.start === right.start && left.end === right.end;
}

function storedSlot(records, slot, ignoredId) {
  const matches = records.filter(record =>
    !record.canceled && record.id !== ignoredId && record.name === slot.name && record.due === slot.start);
  if (!matches.length) return null;
  const match = unique(matches, slot.name + " at " + slot.start);
  if (!sameSlot(match, slot)) throw new Error("The existing reminder has a different time range: " + slot.name);
  return match;
}

function checkConflicts(slots, records, ignoredIds, allow, apple, useCalendar) {
  const byReminder = slots.flatMap(slot => records.filter(record =>
    !record.canceled && record.start && !ignoredIds.includes(record.id) && apple.overlaps(slot, record)));
  const withinRequest = slots.filter((slot, index) => slots.slice(0, index).some(other => apple.overlaps(slot, other)));
  let calendar = {status: "unavailable"};
  if (useCalendar) {
    try {
      const configured = apple.settings();
      if (configured) {
        calendar = apple.load("scripts/calendar-core.js")(apple).conflicts(configured.calendar_id, slots, ignoredIds);
      }
    } catch (error) {
      calendar = {status: "unavailable", reason: String(error)};
    }
  }
  const found = {reminders: byReminder, requested: withinRequest, calendar};
  if (!allow && (byReminder.length || withinRequest.length || (calendar.conflicts || []).length)) {
    return {status: "conflict", ...found};
  }
  return null;
}

function mirror(record, apple, useCalendar, allowConflict) {
  if (!useCalendar) return {status: "unavailable"};
  try {
    const configured = apple.settings();
    if (!configured) return {status: "unavailable"};
    return apple.load("scripts/calendar-core.js")(apple).sync(configured.calendar_id, record, allowConflict);
  } catch (error) {
    return {status: "pending", reminder_id: record.id, reason: String(error)};
  }
}

function rangeNote(slot) {
  const start = localClock(new Date(slot.start));
  const end = localClock(new Date(slot.end));
  return end > start ? formatRange(start, end) : encodedNote(slot);
}

function encodedNote(slot) {
  return "Time Tracker: " + slot.start + " / " + slot.end;
}

function affectedDates(record) {
  if (!record.start) return record.date ? [record.date] : [];
  const days = [];
  const last = localDate(new Date(Date.parse(record.end) - 1));
  for (let day = localDate(new Date(record.start)); day <= last; day = nextDay(day)) days.push(day);
  return days;
}

function storedAddSlot(records, slot) {
  const approved = slot.plan_id ? records.filter(({original_plan: plan}) =>
    plan?.plan_ids?.includes(slot.plan_id) && plan.title === slot.name && sameRange(plan, slot)) : [];
  const match = approved.length ? unique(approved, "approved block " + slot.name) : storedSlot(records, slot);
  if (!match || !slot.area) return match;
  const plan = match.original_plan;
  if (!plan || plan.title !== slot.name || plan.start !== slot.start || plan.end !== slot.end) {
    throw new Error("The existing Reminder has no matching original plan: " + slot.name);
  }
  if (plan.area !== slot.area) {
    throw new Error("The original plan belongs to " + plan.area + ": " + slot.name);
  }
  if (slot.topic && plan.topic !== slot.topic) {
    throw new Error("The original plan has a different topic: " + slot.name);
  }
  return match;
}

function attachPlan(list, record, slot) {
  if (!slot.plan_id || record.original_plan.plan_ids?.includes(slot.plan_id)) return record;
  const {reference, record: current} = findReminder(list, record.id);
  if (!sameSlot(current, slot) || !current.original_plan) throw new Error("Reminder changed: " + slot.name);
  const plan = current.original_plan;
  const updated = {...plan, plan_ids: [...(plan.plan_ids || []), slot.plan_id]};
  const notes = current.notes.split(/(\r\n|\n|\r)/).map(line =>
    line.startsWith(originalPrefix) ? originalPrefix + JSON.stringify(updated) : line).join("");
  reference.body = notes;
  const saved = findReminder(list, record.id).record;
  if (saved.notes !== notes || !sameSlot(saved, slot)) throw new Error("Could not verify " + slot.name);
  return saved;
}

function addReminders(app, list, slots, allowConflict, apple) {
  const existing = readReminders(list).map(item => item.record);
  const found = slots.map(slot => storedAddSlot(existing, slot));
  const useCalendar = list.name() === "Reminders";
  const pending = slots.filter((_, index) => !found[index]);
  const pairs = [];
  for (const slot of slots) {
    if (pairs.some(other => other.name === slot.name && other.start === slot.start)) {
      throw new Error("Conflicting end times for " + slot.name + " at " + slot.start);
    }
    pairs.push(slot);
  }
  const conflict = checkConflicts(pending, existing, [], allowConflict, apple, useCalendar);
  if (conflict) return conflict;

  const saved = [];
  for (const slot of slots) {
    try {
      let record = storedAddSlot(readReminders(list).map(item => item.record), slot);
      if (!record) {
        const {name, area, topic, start, end, plan_id} = slot;
        let body = rangeNote(slot);
        if (area) {
          const plan_ids = plan_id ? [plan_id] : undefined;
          body += "\n" + originalPrefix + JSON.stringify({area, title: name, start, end, topic, plan_ids});
        }
        list.reminders.push(app.Reminder({name, dueDate: new Date(start), body}));
        record = storedAddSlot(readReminders(list).map(item => item.record), slot);
      }
      if (!record || (slot.area && (!record.id || (!record.start && !record.canceled)))) {
        throw new Error("Could not verify " + slot.name);
      }
      record = attachPlan(list, record, slot);
      saved.push({reminder: record, calendar: mirror(record, apple, useCalendar, allowConflict)});
    } catch (error) {
      return {status: "uncertain", saved, affected_dates: collectDates(saved), reason: String(error)};
    }
  }
  return {status: "saved", saved, affected_dates: collectDates(saved)};
}

function collectDates(saved) {
  const records = saved.flatMap(({reminder}) => [reminder, reminder.original_plan].filter(Boolean));
  return [...new Set(records.flatMap(affectedDates))].sort();
}

function scheduleReceipt(list, record, change, allowConflict, apple, includeChange = true) {
  const affected = [change.from, record, record.original_plan].filter(Boolean).flatMap(affectedDates);
  return {status: "saved", reminder: record, calendar: mirror(record, apple, list.name() === "Reminders", allowConflict),
    affected_dates: [...new Set(affected)].sort(), ...(includeChange ? {schedule_change: change} : {})};
}

function sameRange(left, right) {
  return left.start === right.start && left.end === right.end;
}

function moveReminder(list, id, change, allowConflict, apple) {
  const {from: expected, to: slot} = change;
  const {reference, record, range} = findReminder(list, id);
  if (record.canceled || record.cancellation_pending) throw new Error("The Reminder is canceled or pending cancellation");
  const target = {...slot, name: record.name};
  const useCalendar = list.name() === "Reminders";
  const existing = readReminders(list).map(item => item.record);
  if (storedSlot(existing, target, id)) throw new Error("A different reminder already occupies the exact destination");
  const previous = readScheduleChange(record.notes, movePrefix);
  const sameDestination = previous && sameRange(previous.to, slot);
  if (sameSlot(record, target)) {
    if (sameDestination && sameRange(previous.from, expected)) {
      return scheduleReceipt(list, record, previous, allowConflict, apple);
    }
    return scheduleReceipt(list, record, change, allowConflict, apple, false);
  }
  const recovered = range.storedRange && sameSlot({...range.storedRange, name: record.name}, target);
  const pendingChange = recovered && sameDestination ? previous : null;
  if ((!record.start && !recovered) || record.due !== expected.start || (!recovered && record.end !== expected.end) ||
      (pendingChange && !sameRange(pendingChange.from, expected))) {
    throw new Error("Reminder has changed or lacks a unique time range. Read it again before moving");
  }
  const conflict = checkConflicts([target], existing, [id], allowConflict, apple, useCalendar);
  if (conflict) return conflict;
  const lines = record.notes.split(/(\r\n|\n|\r)/);
  const index = recovered ? range.storedRange.index : range.index;
  lines[index] = encodedNote(target);
  const baseNotes = lines.join("");
  const noted = record.original_plan || change.reason || change.details ? pendingChange || change : null;
  const notes = noted ? writeScheduleChange(baseNotes, movePrefix, noted) : baseNotes;
  if (notes !== record.notes) reference.body = notes;
  reference.dueDate = new Date(target.start);
  const saved = findReminder(list, id).record;
  if (!sameSlot(saved, target) || saved.notes !== notes || saved.completed !== record.completed) {
    throw new Error("The move could not be verified. Read the original ID and inspect the destination before retrying");
  }
  return scheduleReceipt(list, saved, noted || change, allowConflict, apple, Boolean(noted));
}

function cancelReminder(list, id, change, apple) {
  const {reference, record} = findReminder(list, id);
  const previous = readScheduleChange(record.notes, cancelPrefix);
  if (!sameRange(previous?.from || record, change.from)) {
    throw new Error("Reminder has changed. Read it before canceling");
  }
  const cancellation = previous || change;
  const notes = previous ? record.notes : writeScheduleChange(record.notes, cancelPrefix, cancellation);
  if (!previous) reference.body = notes;
  if (reference.remindMeDate()) reference.remindMeDate = null;
  if (record.due) reference.dueDate = null;
  const saved = findReminder(list, id).record;
  if (!saved.canceled || saved.due || saved.notes !== notes || saved.completed !== record.completed) {
    throw new Error("Could not verify the cancellation of " + id + ". Read it and retry with the same arguments");
  }
  return scheduleReceipt(list, saved, cancellation, false, apple);
}

if (typeof module !== "undefined") module.exports = {affectedDates, localSlot, readRange, reminderCommand};
reminderCommand;
