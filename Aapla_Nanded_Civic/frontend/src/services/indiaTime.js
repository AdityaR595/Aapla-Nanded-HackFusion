// SQLite returns UTC without an offset. PostgreSQL timestamps already have one.
const display = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', year: 'numeric',
  hour: 'numeric', minute: '2-digit', second: '2-digit', hour12: true
});
export function indiaTime(value) {
  if (!value || !/^\d{4}-\d\d-\d\d[T ]/.test(value)) return '';
  const date = new Date(/[zZ]$|[+-]\d\d:?\d\d$/.test(value) ? value : value+'Z');
  return Number.isFinite(date.getTime()) ? display.format(date)+' IST' : '';
}
