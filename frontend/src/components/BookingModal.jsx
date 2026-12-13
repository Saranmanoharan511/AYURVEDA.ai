import { useState } from 'react';

const SESSIONS = [
  { value: 'MORNING', label: 'Morning Session', time: '9:00 AM – 12:30 PM' },
  { value: 'AFTERNOON', label: 'Afternoon Session', time: '2:00 PM – 5:30 PM' },
];

/**
 * Modal for booking an in-clinic consultation slot.
 * Props:
 *  - dateKey: 'YYYY-MM-DD' selected date
 *  - onConfirm: ({ session, reason, description }) => void
 *  - onClose: () => void
 *  - loading: bool
 *  - error: string | null
 */
export default function BookingModal({ dateKey, onConfirm, onClose, loading = false, error = null }) {
  const [session, setSession] = useState(null);
  const [reason, setReason] = useState('');
  const [description, setDescription] = useState('');
  const [validationError, setValidationError] = useState('');

  const formattedDate = dateKey
    ? new Date(dateKey + 'T00:00:00').toLocaleDateString('en-US', {
        weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'
      })
    : '';

  const handleConfirm = () => {
    if (!session) {
      setValidationError('Please select a session');
      return;
    }
    if (!reason.trim()) {
      setValidationError('Please enter a reason for consultation');
      return;
    }
    setValidationError('');
    onConfirm({ session, reason: reason.trim(), description: description.trim() });
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div data-testid="booking-modal" className="glass rounded-lg shadow-xl w-full max-w-md">
        <div className="flex justify-between items-center p-5 border-b border-stone-200">
          <h2 data-testid="booking-modal-title" className="text-lg font-semibold text-teal-800">Book Consultation</h2>
          <button onClick={onClose} className="text-stone-400 hover:text-stone-600">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="bg-teal-50 rounded-md px-3 py-2 text-sm text-teal-800 font-medium">
            {formattedDate}
          </div>

          {/* Session selection */}
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-2">Select Session</label>
            <div className="grid grid-cols-2 gap-3">
              {SESSIONS.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  data-testid={`booking-session-${s.value.toLowerCase()}`}
                  data-session={s.value}
                  onClick={() => setSession(s.value)}
                  className={`p-3 rounded-md border text-left transition ${
                    session === s.value
                      ? 'border-teal-600 bg-teal-50 ring-1 ring-teal-600'
                      : 'border-stone-200 hover:border-teal-400'
                  }`}
                >
                  <div className="text-sm font-medium text-stone-800">{s.label}</div>
                  <div className="text-xs text-stone-500 mt-0.5">{s.time}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Reason */}
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">
              Reason for Consultation <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              data-testid="booking-reason-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              placeholder="e.g., Skin allergy, Digestive issues, Joint pain"
            />
          </div>

          {/* Description */}
          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Description</label>
            <textarea
              data-testid="booking-description-input"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              className="w-full px-3 py-2 border border-stone-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              placeholder="Describe your symptoms briefly..."
            />
          </div>

          {(validationError || error) && (
            <div className="text-sm text-red-600">{validationError || error}</div>
          )}

          <div className="flex space-x-3 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 border border-stone-300 rounded-md text-sm font-medium text-stone-700 hover:bg-stone-50 transition"
            >
              Cancel
            </button>
            <button
              type="button"
              data-testid="booking-confirm-button"
              onClick={handleConfirm}
              disabled={loading}
              className="flex-1 px-4 py-2 bg-teal-700 text-white rounded-md text-sm font-medium hover:bg-teal-800 transition disabled:opacity-50"
            >
              {loading ? 'Booking...' : 'Confirm Booking'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
