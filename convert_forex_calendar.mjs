import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = process.cwd();
const inputPath = path.join(root, "forex_factory_calendar.txt");
const csvPath = path.join(root, "forex_factory_calendar.csv");
const warningsPath = path.join(root, "parse_warnings.csv");
const xlsxPath = path.join(root, "forex_factory_calendar.xlsx");
const previewPath = path.join(root, "forex_factory_calendar_preview.png");

const text = (await fs.readFile(inputPath, "utf8")).replace(/^\uFEFF/, "");
const lines = text.split(/\r?\n/);
const currencyRe = /^(USD|EUR|GBP|JPY|AUD|CAD|NZD|CHF|CNY)\s*$/;
const dateRe = /^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2})$/;
const rangeRe = /^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}, (\d{4}) - /;
const timeRe = /^(\d{1,2}):(\d{2})(am|pm)$/i;
const specialTimeRe = /^(All Day|Tentative|Day \d+|[A-Z][a-z]{2} \d+(?:st|nd|rd|th))$/;
const weekdayRe = /^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)$/;
const monthNumber = {Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12};

const csvCell = value => {
  const s = String(value ?? "");
  return /[",\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
};
const toCsv = rows => "\uFEFF" + rows.map(row => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
const isoDate = (year, mon, day) => `${year}-${String(monthNumber[mon]).padStart(2,"0")}-${String(day).padStart(2,"0")}`;
const normalizedTime = raw => {
  const m = raw.match(timeRe);
  if (!m) return raw;
  let hour = Number(m[1]);
  if (m[3].toLowerCase() === "pm" && hour !== 12) hour += 12;
  if (m[3].toLowerCase() === "am" && hour === 12) hour = 0;
  return `${String(hour).padStart(2,"0")}:${m[2]}`;
};
const isStructural = s => !s || weekdayRe.test(s) || dateRe.test(s) || timeRe.test(s) || specialTimeRe.test(s) || currencyRe.test(s) || rangeRe.test(s) || s.startsWith("Date\t");

const records = [];
const warnings = [];
let active = false;
let blockStartYear = null;
let currentYear = null;
let lastMonth = null;
let currentDate = "";
let currentTime = "";

for (let i = 0; i < lines.length; i++) {
  const raw = lines[i];
  const line = raw.trim();
  const range = line.match(rangeRe);
  if (range) {
    blockStartYear = Number(range[2]);
    currentYear = blockStartYear;
    lastMonth = null;
    currentDate = "";
    currentTime = "";
    active = false;
    continue;
  }
  if (line.startsWith("Date\t")) {
    active = true;
    continue;
  }
  if (!active) continue;
  if (line === "Central Bank Rates") {
    active = false;
    continue;
  }

  const dm = line.match(dateRe);
  if (dm) {
    const mon = monthNumber[dm[1]];
    if (lastMonth !== null && mon < lastMonth && lastMonth >= 11 && mon <= 2) currentYear++;
    lastMonth = mon;
    currentDate = isoDate(currentYear, dm[1], Number(dm[2]));
    currentTime = "";
    continue;
  }
  if (timeRe.test(line) || specialTimeRe.test(line)) {
    currentTime = normalizedTime(line);
    continue;
  }

  const cm = line.match(currencyRe);
  if (!cm) continue;
  const sourceLine = i + 1;
  let j = i + 1;
  while (j < lines.length && !lines[j].trim()) j++;
  const event = (lines[j] ?? "").trim();
  j++;
  // A tabs-only row is a valid values row whose Actual/Forecast/Previous are blank.
  while (j < lines.length && lines[j] === "") j++;

  let actual = "", forecast = "", previous = "";
  if (j < lines.length && lines[j].startsWith("\t")) {
    const parts = lines[j].split("\t");
    actual = (parts[1] ?? "").trim();
    forecast = (parts[2] ?? "").trim();
    previous = (parts[3] ?? "").trim();
    j++;
    if (!previous) {
      let k = j;
      while (k < lines.length && !lines[k].trim()) k++;
      const candidate = (lines[k] ?? "").trim();
      if (candidate && !isStructural(candidate) && !lines[k].startsWith("\t")) {
        previous = candidate;
        j = k + 1;
      }
    }
  } else {
    warnings.push([sourceLine, "missing_values_row", line, event, (lines[j] ?? "").trim()]);
  }

  if (!currentDate) warnings.push([sourceLine, "missing_date", line, event, ""]);
  if (!currentTime) warnings.push([sourceLine, "missing_time", line, event, ""]);
  if (!event || isStructural(event) || event.startsWith("\t")) warnings.push([sourceLine, "invalid_event", line, event, ""]);
  records.push([currentDate, currentTime, cm[1], event, actual, forecast, previous]);
  i = j - 1;
}

records.sort((a, b) => a[0].localeCompare(b[0]) || a[1].localeCompare(b[1]) || a[2].localeCompare(b[2]) || a[3].localeCompare(b[3]));
const headers = ["date", "time", "currency", "event", "actual", "forecast", "previous"];
await fs.writeFile(csvPath, toCsv([headers, ...records]), "utf8");
await fs.writeFile(warningsPath, toCsv([["source_line", "warning", "currency", "event", "context"], ...warnings]), "utf8");

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("Calendar");
sheet.getRangeByIndexes(0, 0, records.length + 1, headers.length).values = [headers, ...records];
sheet.freezePanes.freezeRows(1);
sheet.showGridLines = false;
sheet.getRange(`A1:G1`).format = {fill: "#17365D", font: {bold: true, color: "#FFFFFF"}, rowHeight: 24};
sheet.getRange(`A2:A${records.length + 1}`).format.numberFormat = "yyyy-mm-dd";
sheet.getRange(`A1:G${records.length + 1}`).format.font = {name: "Aptos", size: 10};
sheet.getRange("A:A").format.columnWidth = 13;
sheet.getRange("B:B").format.columnWidth = 12;
sheet.getRange("C:C").format.columnWidth = 10;
sheet.getRange("D:D").format.columnWidth = 42;
sheet.getRange("E:G").format.columnWidth = 14;
sheet.tables.add(`A1:G${records.length + 1}`, true, "CalendarTable");

const check = await workbook.inspect({kind: "table", range: "Calendar!A1:G8", include: "values", tableMaxRows: 8, tableMaxCols: 7, maxChars: 3000});
const errors = await workbook.inspect({kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: {useRegex: true, maxResults: 50}, summary: "final formula error scan"});
const preview = await workbook.render({sheetName: "Calendar", range: "A1:G18", scale: 1.25, format: "png"});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(xlsxPath);

console.log(JSON.stringify({records: records.length, warnings: warnings.length, first: records[0], last: records.at(-1), check: check.ndjson, errors: errors.ndjson}));
