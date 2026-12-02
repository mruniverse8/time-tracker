const assert = require("node:assert/strict");
const fs = require("node:fs");
const {localSlot, readRange, reminderCommand} = require("../scripts/reminders.js");

const fromRepo = file => fs.readFileSync(file, "utf8");
const apple = eval(fromRepo("scripts/apple.js"));
apple.withLock = action => action();
apple.load = file => eval(fromRepo(file));

let nextId;
let reminders;
let events;
let calendarWritable;
let failAfterCalendarWrite;
let failAfterReminderWrite;
let failReminderDueChange;
let configured;

function property(record, field, writable = false) {
  const get = () => record[field];
  if (!writable) return {get: () => get};
  return {
    get: () => get,
    set: value => {
      if (field === "dueDate" && failReminderDueChange) throw new Error("Reminder due date write failed");
      record[field] = value;
    }
  };
}

function referenceFor(record, mutable) {
  const ref = {};
  for (const field of Object.keys(record)) {
    Object.defineProperty(ref, field, property(record, field, mutable.includes(field)));
  }
  return ref;
}

function reminderRef(row) {
  return referenceFor(row, ["body", "completed", "dueDate", "remindMeDate"]);
}

function addFixtureReminder(props) {
  const row = {id: "r" + nextId++, name: "", dueDate: null, remindMeDate: null, body: "", completed: false, ...props};
  reminders.push(row);
  if (failAfterReminderWrite) throw new Error("Reminder write response lost");
  return row;
}

function eventRef(row) {
  return referenceFor(row, ["summary", "description", "startDate", "endDate"]);
}

function eventRow(props) {
  return {uid: "e" + nextId++, description: "", recurrence: "", alldayEvent: false, ...props};
}

function collection(read, push) {
  const getter = () => read();
  getter.push = push;
  return getter;
}

global.Application = path => {
  if (path.endsWith("Reminders.app")) {
    return {
      lists: () => [{
        id: () => "reminders", name: () => "Reminders",
        reminders: collection(() => reminders.map(reminderRef), addFixtureReminder)
      }],
      Reminder: props => props
    };
  }
  assert(path.endsWith("Calendar.app"));
  return {
    calendars: () => [{
      calendarIdentifier: () => "work", name: () => "Work", writable: () => calendarWritable,
      events: collection(() => events.map(eventRef), props => {
        events.push(eventRow(props));
        if (failAfterCalendarWrite) throw new Error("Calendar write response lost");
      })
    }],
    Event: props => props,
    delete: reference => { events = events.filter(row => row.uid !== reference.uid()); }
  };
};

const calendar = apple.load("scripts/calendar-core.js")(apple);
const reminder = (...args) => reminderCommand(args, apple);
const day = "2026-12-01";
const nextDay = "2026-12-02";

function reset() {
  nextId = 1;
  reminders = [];
  events = [];
  calendarWritable = true;
  failAfterCalendarWrite = false;
  failAfterReminderWrite = false;
  failReminderDueChange = false;
  configured = null;
  apple.settings = () => configured;
}

reset();
const create = ["add", day, "09:00", "10:00", "Read"];
const first = reminder(...create).saved[0].reminder;
assert.equal(reminder(...create).saved[0].reminder.id, first.id);
assert.equal(reminders.length, 1);
assert.throws(() => reminder("add", day, "09:00", "09:30", "Read"), /different time range/);
const closed = reminder("complete", first.id).reminder;
assert(closed.completed);
reminders[0].body = "Keep this note.\n9:00–10:00 a.m.\nKeep this line too.";
const move = ["move", first.id, first.start, first.end, nextDay, "23:30", "00:30"];
const moved = reminder(...move);
assert.equal(moved.reminder.id, first.id);
assert(moved.reminder.completed);
assert(moved.reminder.notes.startsWith("Keep this note.\n"));
assert(moved.reminder.notes.endsWith("\nKeep this line too."));
assert.deepEqual(moved.affected_dates, [day, nextDay, "2026-12-03"]);
assert.deepEqual(reminder(...move).affected_dates, moved.affected_dates);
assert.equal(reminder("list", "2026-12-03").reminders[0].id, first.id);
assert.equal(reminder("list", day).reminders.length, 0);
addFixtureReminder({name: "Read", body: "9:00–10:00 a.m.", dueDate: new Date(first.start)});
addFixtureReminder({name: "Read", body: "9:00–10:00 a.m.", dueDate: new Date(first.start)});
assert.throws(() => reminder(...create), /Ambiguous match/);
assert.throws(() => reminder("add", day, "09:00", "10:00", "New", "09:00", "09:30", "New"), /Conflicting end times/);
assert.equal(reminder("add", day, "09:30", "10:30", "Conflict").status, "conflict");

reset();
const legacy = reminder(...create).saved[0].reminder;
assert.equal(reminder("get", legacy.id).original_plan, undefined);
assert.throws(() => reminder("add", "--area", "ML", ...create.slice(1)), /original plan/);
const tagged = ["add", "--area", "ML", day, "10:00", "11:30", "Train a model"];
failAfterReminderWrite = true;
const uncertain = reminder(...tagged);
assert.equal(uncertain.status, "uncertain");
assert.deepEqual(uncertain.saved, []);
failAfterReminderWrite = false;
const taggedSaved = reminder(...tagged).saved[0].reminder;
assert.deepEqual(taggedSaved.original_plan, {
  area: "ML", title: "Train a model",
  start: "2026-12-01T14:00:00.000Z", end: "2026-12-01T15:30:00.000Z"
});
assert.deepEqual(reminder("get", taggedSaved.id), taggedSaved);
assert.equal(reminders.length, 2);
assert.equal(reminder(...tagged).saved[0].reminder.id, taggedSaved.id);
const taggedMoved = reminder("move", taggedSaved.id, taggedSaved.start, taggedSaved.end, nextDay, "12:00", "13:30");
assert.deepEqual(taggedMoved.reminder.original_plan, taggedSaved.original_plan);
const newlyScheduled = reminder(...tagged).saved[0].reminder;
assert.notEqual(newlyScheduled.id, taggedSaved.id);
assert.equal(newlyScheduled.start, taggedSaved.start);
assert.equal(reminders.length, 3);

reset();
const approvedPlan = {
  status: "approved", plan_id: "821b6429a7c442599de28a46355b881b", date: day, new_areas: ["Calculus"], blocks: [
    {start: "09:00", end: "10:00", title: "Read", area: "ML", topic: null},
    {start: "23:30", end: "00:30", title: "Read proof", area: "Calculus", topic: "Analysis"}
  ]
};
apple.readText = () => JSON.stringify({...approvedPlan, status: "ready"});
assert.throws(() => reminder("add-plan", "preview.json"), /approved day plan/);
assert.equal(reminders.length, 0);
const alreadySaved = reminder("add", "--area", "ML", ...create.slice(1)).saved[0].reminder;
apple.readText = () => JSON.stringify(approvedPlan);
failAfterReminderWrite = true;
const partialPlan = reminder("add-plan", "approved.json");
assert.equal(partialPlan.status, "uncertain");
assert.equal(partialPlan.saved[0].reminder.id, alreadySaved.id);
failAfterReminderWrite = false;
const movedBeforeReplay = reminder("move", alreadySaved.id, alreadySaved.start, alreadySaved.end,
  nextDay, "14:00", "15:00");
const publishedPlan = reminder("add-plan", "approved.json");
assert.deepEqual(publishedPlan.affected_dates, [day, nextDay]);
assert.equal(publishedPlan.saved[0].reminder.id, alreadySaved.id);
assert.equal(publishedPlan.saved[0].reminder.start, movedBeforeReplay.reminder.start);
assert.deepEqual(publishedPlan.saved.map(({reminder}) => reminder.original_plan.area), ["ML", "Calculus"]);
assert.equal(publishedPlan.saved[1].reminder.original_plan.topic, "Analysis");
assert.deepEqual(reminder("add-plan", "approved.json").saved.map(({reminder}) => reminder.id),
  publishedPlan.saved.map(({reminder}) => reminder.id));
assert.equal(reminders.length, 2);

reset();
const original = reminder(...create).saved[0].reminder;
const target = localSlot(nextDay, "11:00", "12:00");
reminders[0].body = "Time Tracker: " + target.start + " / " + target.end;
assert.match(reminder("get", original.id).issue, /disagree/);
const recovered = reminder("move", original.id, original.start, original.end, nextDay, "11:00", "12:00");
assert.equal(recovered.reminder.start, target.start);
assert.deepEqual(recovered.affected_dates, [day, nextDay]);

reset();
configured = {calendar_id: "work"};
const manuallyCreated = eventRow({
  summary: "Manual meeting", description: "Human notes",
  startDate: new Date(localSlot(day, "09:30", "10:30").start),
  endDate: new Date(localSlot(day, "09:30", "10:30").end)
});
events.push(manuallyCreated);
const manualBefore = JSON.stringify(manuallyCreated);
const conflict = reminder(...create);
assert.equal(conflict.status, "conflict");
assert.equal(conflict.calendar.conflicts[0].id, manuallyCreated.uid);
assert.equal(reminders.length, 0);
failAfterCalendarWrite = true;
const partial = reminder("add", "--allow-conflict", ...create.slice(1));
assert.equal(partial.status, "saved");
const stored = partial.saved[0];
assert.equal(stored.calendar.status, "pending");
assert.equal(reminders.length, 1);
assert.equal(events.length, 2);
const mirrorID = events[1].uid;
failAfterCalendarWrite = false;
const changed = reminder("move", stored.reminder.id, stored.reminder.start, stored.reminder.end, nextDay, "13:00", "14:00");
assert.equal(changed.calendar.event.id, mirrorID);
assert.equal(calendar.sync("work", reminder("get", stored.reminder.id)).event.id, mirrorID);
assert.equal(events.length, 2);
assert.equal(JSON.stringify(manuallyCreated), manualBefore);

events[1].description += "\nExisting event prose";
function annotation(id, reason) {
  return {
    id: id.repeat(64), reminder_id: stored.reminder.id, original_label: stored.reminder.name,
    original_start: stored.reminder.start, original_end: stored.reminder.end, reason, details: "Notes"
  };
}
const personCalled = annotation("a", "Call");
const secondInterruption = annotation("b", "Delivery");
calendar.annotate("work", personCalled);
calendar.annotate("work", personCalled);
const updated = calendar.annotate("work", secondInterruption).event;
assert.equal(updated.title, "⚠️ Read");
assert.match(updated.notes, /Existing event prose/);
assert.equal(updated.notes.match(/⚠️ Interruption/g).length, 2);
assert.equal(updated.notes.match(/time-tracker-interruption/g).length, 2);
assert.equal(updated.start, changed.reminder.start);
assert.equal(updated.end, changed.reminder.end);
assert.equal(JSON.stringify(manuallyCreated), manualBefore);

events[1].recurrence = "FREQ=DAILY";
const recurringBefore = JSON.stringify(events[1]);
assert.throws(() => calendar.annotate("work", annotation("c", "Call")), /recurring/);
assert.throws(() => calendar.sync("work", changed.reminder), /recurring/);
assert.equal(JSON.stringify(events[1]), recurringBefore);
events[1].recurrence = "";
calendarWritable = false;
assert.throws(() => calendar.sync("work", changed.reminder), /writable/);

reset();
configured = {calendar_id: "work"};
const planned = reminder(...tagged).saved[0].reminder;
const acrossWeeks = ["move", planned.id, planned.start, planned.end, "2026-12-08", "12:00", "13:30"];
const rescheduled = reminder(...acrossWeeks);
assert.equal(rescheduled.schedule_change.kind, "moved");
assert.deepEqual(rescheduled.schedule_change.from, {start: planned.start, end: planned.end});
assert.deepEqual(reminder(...acrossWeeks).schedule_change, rescheduled.schedule_change);
assert.deepEqual(rescheduled.reminder.original_plan, planned.original_plan);

const atDestination = rescheduled.reminder;
const cancel = ["cancel", atDestination.id, atDestination.start, atDestination.end,
  "--reason", "Other", "--details", "The reviewer was unavailable"];
assert.throws(() => reminder("cancel", atDestination.id, planned.start, planned.end), /changed/);
reminders[0].remindMeDate = new Date(atDestination.start);
failReminderDueChange = true;
assert.throws(() => reminder(...cancel), /due date write failed/);
const pendingCancel = reminder("get", planned.id);
assert.equal(pendingCancel.cancellation_pending, true);
assert.equal(reminder("list", "2026-12-08").reminders[0].id, planned.id);
assert.equal(calendar.sync("work", pendingCancel).status, "pending");
assert.equal(events.length, 1);
failReminderDueChange = false;
calendarWritable = false;
const canceled = reminder(...cancel);
assert.equal(canceled.reminder.id, planned.id);
assert.equal(canceled.reminder.canceled, true);
assert.equal(canceled.reminder.due, null);
assert.equal(reminders[0].remindMeDate, null);
assert.equal(canceled.reminder.completed, false);
assert.deepEqual(canceled.reminder.original_plan, planned.original_plan);
assert.deepEqual(canceled.schedule_change, {
  kind: "canceled", from: {start: atDestination.start, end: atDestination.end},
  reason: "Other", details: "The reviewer was unavailable"
});
assert.deepEqual(canceled.affected_dates, [day, "2026-12-08"]);
assert.deepEqual(reminder("list", "2026-12-08").reminders, []);
assert.equal(canceled.calendar.status, "pending");
assert.equal(events.length, 1);
calendarWritable = true;
assert.equal(calendar.sync("work", reminder("get", planned.id)).status, "removed");
assert.equal(reminder(...cancel).calendar.status, "removed");
assert.equal(events.length, 0);
assert.throws(() => reminder(...acrossWeeks), /canceled/);
assert.notEqual(
  reminder("add", "--area", "ML", "2026-12-08", "12:00", "13:30", planned.name).saved[0].reminder.id,
  planned.id
);

process.env.TZ = "America/New_York";
assert.throws(() => localSlot("2026-11-01", "01:30", "03:00"), /ambiguous/);
assert.throws(() => localSlot("2026-03-08", "02:30", "03:30"), /missing/);
const late = readRange("Before\n1:30–2:30 a.m.\nAfter", new Date("2026-11-01T06:30:00Z"));
assert.equal(late.end, "2026-11-01T07:30:00.000Z");
