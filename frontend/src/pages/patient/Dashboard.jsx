import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { useToast } from '../../contexts/ToastContext';
import apiClient from '../../services/api';
import PageBackground from '../../components/PageBackground';
import MonthlyCalendar from '../../components/MonthlyCalendar';
import BookingModal from '../../components/BookingModal';
import PatientConsultationPanel from '../../components/PatientConsultationPanel';

function PatientDashboard() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [patient, setPatient] = useState(null);
  const [consultations, setConsultations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [profileEditing, setProfileEditing] = useState(false);
  const [profileData, setProfileData] = useState({});
  const [profileSaving, setProfileSaving] = useState(false);
  const [selectedConsultation, setSelectedConsultation] = useState(null);
  const [consultationView, setConsultationView] = useState('history'); // 'history' | 'book'
  const [bookingDate, setBookingDate] = useState(null);
  const [bookingLoading, setBookingLoading] = useState(false);
  const [bookingError, setBookingError] = useState(null);
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  useEffect(() => {
    fetchPatientData();
  }, []);

  // silent=true refreshes data in place without unmounting the page
  const fetchPatientData = async (silent = false) => {
    try {
      if (!silent) setLoading(true);
      const [patientResponse, consultationsResponse] = await Promise.all([
        apiClient.get('/api/v1/clinical/patients/me'),
        apiClient.get('/api/v1/clinical/patients/me/consultations')
      ]);
      setPatient(patientResponse.data);
      setProfileData(patientResponse.data);
      setConsultations(consultationsResponse.data);
    } catch (err) {
      if (!silent) setError('Failed to load patient data');
      console.error('Error fetching patient data:', err);
    } finally {
      if (!silent) setLoading(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/', { replace: true });
  };

  const openProfileModal = () => {
    setProfileData(patient || {});
    setProfileEditing(false);
    setShowProfileModal(true);
  };

  const handleProfileUpdate = async (e) => {
    e.preventDefault();
    setProfileSaving(true);
    try {
      const response = await apiClient.put('/api/v1/clinical/patients/me', profileData);
      setPatient(response.data);
      setProfileData(response.data);
      setProfileEditing(false);
      toast.success('Profile updated successfully');
    } catch (err) {
      toast.error('Failed to update profile');
      console.error('Error updating profile:', err);
    } finally {
      setProfileSaving(false);
    }
  };

  // Dates the patient has booked: blue outline; completed consultations: green
  const markedDates = useMemo(() => {
    const map = {};
    const completedStatuses = ['CONSULTATION_COMPLETED', 'CONSULTATION_CLOSED', 'REPORT_SENT'];
    consultations.forEach((c) => {
      const dateStr = c.appointment?.scheduled_date;
      if (!dateStr) return;
      const key = dateStr.slice(0, 10);
      const status = c.consultation_status || c.appointment?.status || '';
      if (status.includes('CANCEL')) return;
      const done = completedStatuses.includes(status) || completedStatuses.includes(c.appointment?.status);
      // 'completed' wins if the same date has multiple consultations
      if (done || map[key] !== 'completed') map[key] = done ? 'completed' : 'booked';
    });
    return map;
  }, [consultations]);

  const handleConsultationClick = (consultation) => {
    setSelectedConsultation(consultation);
  };

  const handleBookingConfirm = async ({ session, reason, description }) => {
    setBookingLoading(true);
    setBookingError(null);
    try {
      await apiClient.post('/api/v1/clinical/consultations', {
        reason,
        description,
        scheduled_date: bookingDate,
        session,
      });
      setBookingDate(null);
      setConsultationView('history');
      toast.success('Consultation booked successfully!');
      fetchPatientData(true);
    } catch (err) {
      const detail = err.response?.data?.detail;
      const message = typeof detail === 'string' ? detail : 'Booking failed. Please try again.';
      setBookingError(message);
      toast.error(message);
    } finally {
      setBookingLoading(false);
    }
  };

  const getStatusColor = (status) => {
    const colors = {
      'APPOINTMENT_BOOKED': 'bg-yellow-100 text-yellow-800',
      'WAITING_FOR_MEETING_SCHEDULE': 'bg-orange-100 text-orange-800',
      'MEETING_SCHEDULED': 'bg-blue-100 text-blue-800',
      'WAITING_FOR_CONSULTATION': 'bg-purple-100 text-purple-800',
      'CONSULTATION_COMPLETED': 'bg-green-100 text-green-800',
      'WAITING_FOR_DOCTOR_REPORT': 'bg-indigo-100 text-indigo-800',
      'REPORT_UPLOADED': 'bg-teal-100 text-teal-800',
      'REPORT_SENT': 'bg-cyan-100 text-cyan-800',
      'CONSULTATION_CLOSED': 'bg-gray-100 text-gray-800',
    };
    return colors[status] || 'bg-gray-100 text-gray-800';
  };

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A';
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric'
    });
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
      <PageBackground />
        <div className="text-teal-800">Loading...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center">
      <PageBackground />
        <div className="glass rounded-lg shadow-lg p-6 text-red-600">{error}</div>
      </div>
    );
  }

  const profileFields = [
    ['Full Name', patient?.full_name],
    ['Email', patient?.email],
    ['Phone', patient?.phone],
    ['Date of Birth', patient?.date_of_birth ? formatDate(patient.date_of_birth) : null],
    ['Gender', patient?.gender],
    ['City', patient?.city],
    ['State', patient?.state],
  ];

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col lg:flex-row">
      <PageBackground />
      <div className="flex-1 min-w-0 flex flex-col lg:min-h-0">
        <div className="container mx-auto px-4 py-8 flex-1 min-h-0 flex flex-col">
          {/* Header */}
          <div className="glass rounded-lg shadow-lg p-6 mb-6 shrink-0 relative z-30">
            <div className="flex justify-between items-center">
              <div>
                <h1 data-testid="patient-welcome" className="text-xl font-bold text-teal-800">
                  Welcome, {patient?.full_name || 'Patient'}
                </h1>
                <p className="text-gray-600 mt-1">Client ID: {patient?.client_id || 'N/A'}</p>
              </div>
              <div className="relative">
                <button
                  onClick={() => setUserMenuOpen(prev => !prev)}
                  className="flex items-center space-x-2 bg-teal-700 hover:bg-teal-800 text-white px-3 py-2 rounded-none transition"
                  aria-label="Account menu"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                  </svg>
                  <svg className={`w-4 h-4 transition-transform ${userMenuOpen ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                  </svg>
                </button>
                {userMenuOpen && (
                  <>
                    <div className="fixed inset-0 z-40" onClick={() => setUserMenuOpen(false)} />
                    <div className="absolute right-0 mt-2 w-40 glass rounded-lg shadow-xl py-1 z-50">
                      <button
                        onClick={() => { setUserMenuOpen(false); openProfileModal(); }}
                        className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-teal-50 transition"
                      >
                        Profile
                      </button>
                      <button
                        onClick={() => { setUserMenuOpen(false); handleLogout(); }}
                        className="w-full text-left px-4 py-2 text-sm text-red-600 hover:bg-red-50 transition"
                      >
                        Logout
                      </button>
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* Consultations */}
          <div className="glass rounded-lg shadow-lg p-6 flex-1 min-h-0 flex flex-col">
            <div className="flex justify-between items-center mb-4 shrink-0">
              <h2 data-testid="consultations-heading" className="text-xl font-semibold text-teal-800">Consultations</h2>
              <div className="flex rounded-md bg-stone-100 p-1">
                <button
                  data-testid="consultation-tab-history"
                  onClick={() => { setConsultationView('history'); setSelectedConsultation(null); }}
                  className={`px-4 py-1.5 text-sm font-medium rounded transition ${
                    consultationView === 'history'
                      ? 'bg-teal-700 text-white shadow-sm'
                      : 'text-stone-600 hover:text-stone-800'
                  }`}
                >
                  History
                </button>
                <button
                  data-testid="consultation-tab-book"
                  onClick={() => { setConsultationView('book'); setSelectedConsultation(null); }}
                  className={`px-4 py-1.5 text-sm font-medium rounded transition ${
                    consultationView === 'book'
                      ? 'bg-teal-700 text-white shadow-sm'
                      : 'text-stone-600 hover:text-stone-800'
                  }`}
                >
                  Book Consultation
                </button>
              </div>
            </div>

            {consultationView === 'book' ? (
              <div className="overflow-y-auto">
                <p className="text-sm text-stone-600 mb-4">
                  Select a date to book an in-clinic consultation. Sessions: Morning (9:00 AM – 12:30 PM) and Afternoon (2:00 PM – 5:30 PM).
                </p>
                <MonthlyCalendar onDateClick={setBookingDate} markedDates={markedDates} />
              </div>
            ) : consultations.length === 0 ? (
              <div className="text-center py-8">
                <p className="text-gray-600">No consultations yet. Use the Book Consultation tab to schedule your first visit.</p>
              </div>
            ) : (
              <div className="space-y-4 overflow-y-auto">
                {consultations.map((consultation) => (
                  <div
                    key={consultation.id}
                    data-testid="consultation-card"
                    data-reason={consultation.reason}
                    className={`border rounded-lg p-4 hover:shadow-md transition cursor-pointer ${
                      selectedConsultation?.id === consultation.id ? 'border-teal-500 ring-1 ring-teal-500' : ''
                    }`}
                    onClick={() => handleConsultationClick(consultation)}
                  >
                    <div className="flex justify-between items-start mb-2">
                      <div>
                        <h3 className="font-semibold text-gray-800">{consultation.reason}</h3>
                        <p className="text-sm text-gray-600">
                          Booked on {formatDate(consultation.created_at)}
                        </p>
                        {consultation.appointment?.scheduled_date && (
                          <p className="text-sm text-teal-700 font-medium mt-0.5">
                            Appointment: {formatDate(consultation.appointment.scheduled_date)}
                            {consultation.appointment.session && ` • ${consultation.appointment.session === 'MORNING' ? 'Morning' : 'Afternoon'} Session`}
                          </p>
                        )}
                      </div>
                      <span className={`px-3 py-1 rounded-full text-xs font-medium ${getStatusColor(consultation.consultation_status)}`}>
                        {consultation.consultation_status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    {consultation.description && (
                      <p className="text-sm text-gray-600 mt-2">{consultation.description}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Booking Modal */}
          {bookingDate && (
            <BookingModal
              dateKey={bookingDate}
              onConfirm={handleBookingConfirm}
              onClose={() => { setBookingDate(null); setBookingError(null); }}
              loading={bookingLoading}
              error={bookingError}
            />
          )}
        </div>
      </div>

      {/* Consultation details panel */}
      {selectedConsultation && (
        <PatientConsultationPanel
          consultation={selectedConsultation}
          patient={patient}
          onClose={() => setSelectedConsultation(null)}
        />
      )}

      {/* Profile Modal */}
      {showProfileModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="glass rounded-lg shadow-lg p-6 w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-center mb-6">
              <h2 className="text-2xl font-bold text-teal-800">{profileEditing ? 'Edit Profile' : 'Profile'}</h2>
              {!profileEditing && (
                <button
                  onClick={() => setProfileEditing(true)}
                  className="text-sm bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded-none transition"
                >
                  Edit
                </button>
              )}
            </div>

            {profileEditing ? (
              <form onSubmit={handleProfileUpdate}>
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Full Name</label>
                    <input
                      type="text"
                      value={profileData.full_name || ''}
                      onChange={(e) => setProfileData({ ...profileData, full_name: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Email</label>
                    <input
                      type="email"
                      value={profileData.email || ''}
                      onChange={(e) => setProfileData({ ...profileData, email: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Phone</label>
                    <input
                      type="tel"
                      value={profileData.phone || ''}
                      onChange={(e) => setProfileData({ ...profileData, phone: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Date of Birth</label>
                    <input
                      type="date"
                      value={profileData.date_of_birth || ''}
                      onChange={(e) => setProfileData({ ...profileData, date_of_birth: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Gender</label>
                    <select
                      value={profileData.gender || ''}
                      onChange={(e) => setProfileData({ ...profileData, gender: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    >
                      <option value="">Select Gender</option>
                      <option value="Male">Male</option>
                      <option value="Female">Female</option>
                      <option value="Other">Other</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">City</label>
                    <input
                      type="text"
                      value={profileData.city || ''}
                      onChange={(e) => setProfileData({ ...profileData, city: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">State</label>
                    <input
                      type="text"
                      value={profileData.state || ''}
                      onChange={(e) => setProfileData({ ...profileData, state: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                </div>
                <div className="flex justify-end space-x-4 mt-6">
                  <button
                    type="button"
                    onClick={() => { setProfileEditing(false); setProfileData(patient || {}); }}
                    className="text-sm border border-teal-600 text-teal-700 hover:bg-teal-50 px-3 py-1.5 rounded-none transition"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={profileSaving}
                    className="text-sm bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded-none transition disabled:opacity-50"
                  >
                    {profileSaving ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </form>
            ) : (
              <div>
                <div className="space-y-3">
                  {profileFields.map(([label, value]) => (
                    <div key={label} className="flex justify-between border-b border-gray-100 pb-2">
                      <span className="text-sm text-gray-500">{label}</span>
                      <span className="text-sm font-medium text-gray-800 text-right">{value || 'N/A'}</span>
                    </div>
                  ))}
                  <div className="flex justify-between border-b border-gray-100 pb-2">
                    <span className="text-sm text-gray-500">Client ID</span>
                    <span className="text-sm font-medium text-gray-800">{patient?.client_id || 'N/A'}</span>
                  </div>
                </div>
                <div className="flex justify-end mt-6">
                  <button
                    onClick={() => setShowProfileModal(false)}
                    className="text-sm bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded-none transition"
                  >
                    Close
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default PatientDashboard;
