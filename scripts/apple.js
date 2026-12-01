(() => {
  const settingsPath = "data/calendar.json";

  function readText(path) {
    const value = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
    const text = ObjC.unwrap(value);
    if (typeof text !== "string") throw new Error("Could not read " + path);
    return text;
  }

  function load(path) {
    return eval(readText(path));
  }

  function settings() {
    if (!$.NSFileManager.defaultManager.fileExistsAtPath(settingsPath)) return null;
    const value = JSON.parse(readText(settingsPath));
    if (typeof value.calendar_id !== "string" || !value.calendar_id) {
      throw new Error("Calendar setup is incomplete");
    }
    return value;
  }

  function saveSettings(calendarId) {
    const text = JSON.stringify({calendar_id: calendarId}) + "\n";
    if (!$(text).writeToFileAtomicallyEncodingError(settingsPath, true, $.NSUTF8StringEncoding, null)) {
      throw new Error("Could not save Calendar settings");
    }
  }

  function withLock(action) {
    const directory = "data";
    const manager = $.NSFileManager.defaultManager;
    if (!manager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(directory, true, $.NSDictionary.dictionary, null)) {
      throw new Error("Could not open the local data directory");
    }
    ObjC.bindFunction("creat", ["int", ["char *", "int"]]);
    ObjC.bindFunction("flock", ["int", ["int", "int"]]);
    ObjC.bindFunction("close", ["int", ["int"]]);
    const descriptor = $.creat(directory + "/apple.lock", 0o600);
    if (descriptor < 0) throw new Error("Could not open the Apple write lock");
    try {
      if ($.flock(descriptor, 6) !== 0) throw new Error("Another Apple write is in progress");
      return action();
    } finally {
      $.close(descriptor);
    }
  }

  const overlaps = (a, b) => a.start < b.end && b.start < a.end;
  const normalize = value => new Date(value).toISOString();

  function interval(start, end) {
    const iso = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
    if (!iso.test(start) || !iso.test(end) || start >= end ||
        normalize(start) !== start || normalize(end) !== end) {
      throw new Error("Expected an increasing UTC time range from a Reminder");
    }
    return {start, end};
  }

  return {interval, load, overlaps, readText, saveSettings, settings, withLock};
})()
