ObjC.import("Foundation");

function run(args) {
  const source = $.NSString.stringWithContentsOfFileEncodingError("scripts/apple.js", $.NSUTF8StringEncoding, null);
  const apple = eval(ObjC.unwrap(source));
  const calendar = apple.load("scripts/calendar-core.js")(apple);
  const [action, ...params] = args;
  if (action === "list" && !params.length) return JSON.stringify({calendars: calendar.calendars()});
  if (action === "status" && !params.length) {
    const settings = apple.settings();
    return JSON.stringify(settings ? {status: "configured", ...settings} : {status: "unavailable"});
  }
  if (action === "setup" && params.length === 7) {
    const [selectedId, ...probe] = params;
    return JSON.stringify(apple.withLock(() => {
      const settings = apple.settings();
      if (settings && settings.calendar_id !== selectedId) {
        throw new Error("Calendar mirroring already has a destination");
      }
      if (selectedId === probe[0]) throw new Error("Choose a destination separate from the disposable test Calendar");
      if (!calendar.calendar(selectedId).writable()) throw new Error("Choose a writable Calendar");
      const result = calendar.probe(...probe);
      apple.saveSettings(selectedId);
      return {...result, calendar_id: selectedId};
    }));
  }
  if (action === "probe" && params.length === 6) {
    return JSON.stringify(apple.withLock(() => calendar.probe(...params)));
  }
  const settings = apple.settings();
  if (!settings) return JSON.stringify({status: "unavailable", reason: "Calendar setup has not passed"});
  try {
    const id = settings.calendar_id;
    if (action === "conflicts" && (params.length === 2 || params.length === 3)) {
      const [start, end, reminderId] = params;
      return JSON.stringify(calendar.conflicts(id, [apple.interval(start, end)], reminderId ? [reminderId] : []));
    }
    if (action === "sync" && (params.length === 1 || (params.length === 2 && params[1] === "--allow-conflict"))) {
      return JSON.stringify(apple.withLock(() => {
        const reminderCommand = apple.load("scripts/reminders.js");
        const reminder = reminderCommand(["get", params[0]], apple);
        return calendar.sync(id, reminder, params[1] === "--allow-conflict");
      }));
    }
    if (action === "annotate" && params.length === 1) {
      const interruption = JSON.parse(apple.readText(params[0]));
      return JSON.stringify(apple.withLock(() => calendar.annotate(id, interruption)));
    }
  } catch (error) {
    return JSON.stringify({status: action === "conflicts" ? "unavailable" : "pending", reason: String(error)});
  }
  throw new Error("Use list, status, probe TEST_ID TOKEN START END MOVED_START MOVED_END, setup DEST_ID TEST_ID TOKEN START END MOVED_START MOVED_END, conflicts START END [REMINDER_ID], sync REMINDER_ID [--allow-conflict], or annotate INTERRUPTION_JSON_FILE");
}
