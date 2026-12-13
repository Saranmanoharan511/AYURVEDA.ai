import { useState, useEffect } from 'react';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'
];

function toKey(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/**
 * Reusable monthly calendar grid.
 * Props:
 *  - counts: { 'YYYY-MM-DD': number } optional per-day counts
 *  - markedDates: { 'YYYY-MM-DD': 'booked' | 'completed' } optional per-day markers
 *  - onDateClick: (dateKey) => void
 *  - selectedDate: 'YYYY-MM-DD' | null
 *  - disablePast: bool (default true)
 *  - onMonthChange: ('YYYY-MM') => void, fired on mount and navigation
 */
export default function MonthlyCalendar({ counts = {}, markedDates = {}, onDateClick, selectedDate = null, disablePast = true, onMonthChange }) {
  const today = new Date();
  const [viewDate, setViewDate] = useState(new Date(today.getFullYear(), today.getMonth(), 1));

  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();
  const monthKey = `${year}-${String(month + 1).padStart(2, '0')}`;

  useEffect(() => {
    onMonthChange?.(monthKey);
  }, [monthKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const todayKey = toKey(today);

  const cells = [];
  for (let i = 0; i < firstDay; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  const shiftMonth = (delta) => {
    setViewDate(new Date(year, month + delta, 1));
  };

  return (
    <div className="glass rounded-lg shadow-sm border border-stone-200 p-4">
      {/* Month navigation */}
      <div className="flex items-center justify-between mb-4">
        <button
          type="button"
          onClick={() => shiftMonth(-1)}
          className="px-3 py-1 text-sm text-stone-600 hover:text-teal-700 hover:bg-teal-50 rounded-md transition"
        >
          &larr; Prev
        </button>
        <h3 className="text-base font-semibold text-stone-800">
          {MONTH_NAMES[month]} {year}
        </h3>
        <button
          type="button"
          onClick={() => shiftMonth(1)}
          className="px-3 py-1 text-sm text-stone-600 hover:text-teal-700 hover:bg-teal-50 rounded-md transition"
        >
          Next &rarr;
        </button>
      </div>

      {/* Weekday header */}
      <div className="grid grid-cols-7 gap-1 mb-1">
        {WEEKDAYS.map((d) => (
          <div key={d} className="text-center text-xs font-medium text-stone-500 py-1">
            {d}
          </div>
        ))}
      </div>

      {/* Day grid */}
      <div className="grid grid-cols-7 gap-1">
        {cells.map((day, idx) => {
          if (day === null) return <div key={`empty-${idx}`} />;
          const key = `${monthKey}-${String(day).padStart(2, '0')}`;
          const isPast = disablePast && key < todayKey;
          const isToday = key === todayKey;
          const isSelected = key === selectedDate;
          const mark = markedDates[key];

          return (
            <button
              key={key}
              type="button"
              data-testid="calendar-day"
              data-date={key}
              disabled={isPast}
              onClick={() => onDateClick?.(key)}
              className={`relative h-14 rounded-md text-sm transition border                ${isPast
                  ? 'text-stone-300 bg-stone-50 border-transparent cursor-not-allowed'
                  : isSelected
                    ? 'bg-teal-700 text-white border-teal-700 font-semibold'
                    : mark === 'completed'
                      ? 'bg-green-50 text-green-800 border-green-500 border-2 font-semibold hover:bg-green-100'
                      : mark === 'booked'
                        ? 'bg-blue-50 text-blue-800 border-blue-500 border-2 font-semibold hover:bg-blue-100'
                        : isToday
                          ? 'bg-teal-50 text-teal-800 border-teal-300 font-semibold hover:bg-teal-100'
                          : 'text-stone-700 bg-white border-stone-200 hover:border-teal-400 hover:bg-teal-50'
                }`}
            >
              <span className="block pt-1">{day}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
