import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import PageBackground from '../../components/PageBackground';
import MonthlyCalendar from '../../components/MonthlyCalendar';
import BookingModal from '../../components/BookingModal';

function BookConsultation() {
  const navigate = useNavigate();
  const toast = useToast();
  const [bookingDate, setBookingDate] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleConfirm = async ({ session, reason, description }) => {
    setLoading(true);
    setError(null);
    try {
      await apiClient.post('/api/v1/clinical/consultations', {
        reason,
        description,
        scheduled_date: bookingDate,
        session,
      });
      toast.success('Consultation booked successfully!');
      navigate('/patient/dashboard', { replace: true });
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Failed to book consultation. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen">
      <PageBackground />
      <div className="container mx-auto px-4 py-8">
        <div className="max-w-2xl mx-auto">
          <div className="glass rounded-lg shadow-lg p-6">
            <div className="flex justify-between items-center mb-2">
              <h1 className="text-xl font-bold text-teal-800">Book a Consultation</h1>
              <button
                onClick={() => navigate('/patient/dashboard', { replace: true })}
                className="text-sm text-stone-500 hover:text-stone-700"
              >
                &larr; Back to Dashboard
              </button>
            </div>
            <p className="text-sm text-stone-600 mb-4">
              Select a date for your in-clinic consultation. Sessions: Morning (9:00 AM – 12:30 PM)
              and Afternoon (2:00 PM – 5:30 PM). Lunch break: 12:30 PM – 2:00 PM.
            </p>

            <MonthlyCalendar onDateClick={setBookingDate} />
          </div>
        </div>
      </div>

      {bookingDate && (
        <BookingModal
          dateKey={bookingDate}
          onConfirm={handleConfirm}
          onClose={() => { setBookingDate(null); setError(null); }}
          loading={loading}
          error={error}
        />
      )}
    </div>
  );
}

export default BookConsultation;
