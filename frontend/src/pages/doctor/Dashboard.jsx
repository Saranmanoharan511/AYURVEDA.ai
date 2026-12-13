import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { useToast } from '../../contexts/ToastContext';
import apiClient from '../../services/api';
import AIChat from './AIChat';
import PageBackground from '../../components/PageBackground';
import MonthlyCalendar from '../../components/MonthlyCalendar';

// Module-level cache survives route unmounts - returning from a patient page
// renders instantly while fresh data is fetched silently in the background
let dashboardCache = { doctor: null, patients: null, ts: 0 };
const CACHE_TTL = 60 * 1000; // 1 minute

function DoctorDashboard() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const hasFreshCache =
    dashboardCache.doctor && dashboardCache.patients &&
    Date.now() - dashboardCache.ts < CACHE_TTL;
  const [doctor, setDoctor] = useState(hasFreshCache ? dashboardCache.doctor : null);
  const [loading, setLoading] = useState(!hasFreshCache);
  const [view, setView] = useState('directory'); // 'directory' | 'calendar'
  const [patients, setPatients] = useState(hasFreshCache ? dashboardCache.patients : []);
  const [loadingDirectory, setLoadingDirectory] = useState(false);
  const [selectedDay, setSelectedDay] = useState(null);
  const [dayAppointments, setDayAppointments] = useState([]);
  const [dayLoading, setDayLoading] = useState(false);
  const [daySession, setDaySession] = useState('MORNING');
  const [daySearch, setDaySearch] = useState('');
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [profileEditing, setProfileEditing] = useState(false);
  const [profileData, setProfileData] = useState({});
  const [profileSaving, setProfileSaving] = useState(false);
  const [showAIChat, setShowAIChat] = useState(false);
  const [chatMinimized, setChatMinimized] = useState(false);
  const [detailPatient, setDetailPatient] = useState(null);
  const [patientSearch, setPatientSearch] = useState('');

  useEffect(() => {
    Promise.all([fetchDoctorData(), fetchPatients()])
      .finally(() => setLoading(false));
  }, []);

  const fetchDoctorData = async () => {
    try {
      const response = await apiClient.get('/api/v1/clinical/doctors/me');
      setDoctor(response.data);
      dashboardCache.doctor = response.data;
      dashboardCache.ts = Date.now();
    } catch (err) {
      console.error('Error fetching doctor data:', err);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/', { replace: true });
  };

  const openProfileModal = () => {
    setProfileData({
      name: doctor?.name || '',
      qualifications: doctor?.qualifications || '',
      specialization: doctor?.specialization || '',
    });
    setProfileEditing(false);
    setShowProfileModal(true);
  };

  const handleProfileUpdate = async (e) => {
    e.preventDefault();
    setProfileSaving(true);
    try {
      const response = await apiClient.put('/api/v1/clinical/doctors/me', profileData);
      setDoctor(response.data);
      setProfileEditing(false);
      toast.success('Profile updated successfully');
    } catch (err) {
      toast.error('Failed to update profile');
      console.error('Error updating doctor profile:', err);
    } finally {
      setProfileSaving(false);
    }
  };

  const fetchPatients = async () => {
    try {
      setLoadingDirectory(true);
      const response = await apiClient.get('/api/v1/clinical/patients');
      setPatients(response.data);
      dashboardCache.patients = response.data;
      dashboardCache.ts = Date.now();
    } catch (err) {
      console.error('Error fetching patients:', err);
    } finally {
      setLoadingDirectory(false);
    }
  };

  const fetchDayAppointments = async (dateKey) => {
    try {
      setDayLoading(true);
      const response = await apiClient.get('/api/v1/clinical/doctors/me/appointments/day', {
        params: { date: dateKey }
      });
      setDayAppointments(response.data);
    } catch (err) {
      console.error('Error fetching day appointments:', err);
      setDayAppointments([]);
    } finally {
      setDayLoading(false);
    }
  };

  const handleDayClick = (dateKey) => {
    setSelectedDay(dateKey);
    setDaySession('MORNING');
    setDaySearch('');
    fetchDayAppointments(dateKey);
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

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
      <PageBackground />
        <div className="text-blue-800">Loading...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col">
      <PageBackground />
      <div className="container mx-auto px-4 py-8 flex-1 min-h-0 flex flex-col lg:flex-row gap-6">
        <div className="flex-1 min-w-0 min-h-0 flex flex-col">
        {/* Header */}
        <div className="glass rounded-lg shadow-lg p-6 mb-6 shrink-0 relative z-30">
          <div className="flex justify-between items-center">
            <div>
              <h1 className="text-xl font-bold text-blue-800 mb-2">
                {doctor?.name && doctor?.qualifications 
                  ? `${doctor.name}, ${doctor.qualifications}` 
                  : 'Doctor Dashboard'}
              </h1>
              <p className="text-gray-600">Manage your consultations and patients</p>
            </div>
            <div className="flex items-center space-x-3">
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
        </div>

        {/* Main content: Patient Directory / Appointment Calendar - fills remaining viewport height */}
        <div className="glass rounded-lg shadow-lg p-6 flex-1 min-h-0 flex flex-col">
          <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-3 mb-6 shrink-0">
            <h2
              data-testid={view === 'directory' ? 'patient-directory-heading' : 'appointment-calendar-heading'}
              className="text-xl font-semibold text-blue-800"
            >
              {view === 'directory' ? 'Patient Directory' : 'Appointment Calendar'}
            </h2>
            <div className="flex rounded-md bg-gray-100 p-1">
              <button
                onClick={() => setView('directory')}
                className={`px-4 py-1.5 text-sm font-medium rounded transition ${view === 'directory' ? 'bg-blue-600 text-white shadow-sm' : 'text-gray-600 hover:text-gray-800'}`}
              >
                Patient Directory
              </button>
              <button
                onClick={() => setView('calendar')}
                className={`px-4 py-1.5 text-sm font-medium rounded transition ${view === 'calendar' ? 'bg-blue-600 text-white shadow-sm' : 'text-gray-600 hover:text-gray-800'}`}
              >
                Appointment Calendar
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto min-h-0">
          {view === 'directory' && (
            <>
            <div className="mb-4 relative">
              <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-4.35-4.35M17 10a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              <input
                type="text"
                value={patientSearch}
                onChange={(e) => setPatientSearch(e.target.value)}
                placeholder="Search by patient name or client ID..."
                className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
              />
            </div>
            {(() => {
              if (loadingDirectory) {
                return (
                  <div className="flex items-center justify-center py-8">
                    <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                    <span className="ml-3 text-gray-600">Loading patients...</span>
                  </div>
                );
              }
              const q = patientSearch.trim().toLowerCase();
              const filtered = q
                ? patients.filter(p =>
                    (p.full_name || '').toLowerCase().includes(q) ||
                    (p.client_id || '').toLowerCase().includes(q))
                : patients;
              if (filtered.length === 0) {
                return (
                  <p className="text-gray-600 text-center py-8">
                    {patients.length === 0 ? 'No patients found.' : 'No patients match your search.'}
                  </p>
                );
              }
              return (
                <div className="space-y-3">
                  {filtered.map((patient) => (
                  <div
                    key={patient.id}
                    onClick={() => navigate(`/doctor/patient/${patient.id}`)}
                    className="flex items-center justify-between border border-gray-200 rounded-lg p-4 hover:shadow-md hover:border-blue-300 transition cursor-pointer"
                  >
                    <div>
                      <h3 className="font-semibold text-gray-800">{patient.full_name}</h3>
                      <p className="text-sm text-gray-600 mt-0.5">ID: {patient.client_id}</p>
                      {patient.city && <p className="text-sm text-gray-500 mt-0.5">{patient.city}</p>}
                    </div>
                    <button
                      onClick={(e) => { e.stopPropagation(); setDetailPatient(patient); }}
                      className="p-2 text-gray-400 hover:text-blue-600 transition shrink-0"
                      title="Client details"
                      aria-label="Client details"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                      </svg>
                    </button>
                  </div>
                  ))}
                </div>
              );
            })()}
            </>
          )}

          {view === 'calendar' && (
            <MonthlyCalendar
              onDateClick={handleDayClick}
              disablePast={false}
            />
          )}
          </div>

        </div>
        </div>

        {/* Day Appointments Modal */}
        {selectedDay && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="glass rounded-lg shadow-xl w-full max-w-lg max-h-[85vh] flex flex-col">
              <div className="flex justify-between items-center p-5 border-b border-gray-200">
                <h2 className="text-lg font-semibold text-blue-800">
                  Appointments — {new Date(selectedDay + 'T00:00:00').toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
                </h2>
                <button onClick={() => setSelectedDay(null)} className="text-gray-400 hover:text-gray-600">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>

              {/* Session toggle */}
              <div className="px-5 pt-4">
                <div className="flex rounded-md bg-gray-100 p-1">
                  {['MORNING', 'AFTERNOON'].map((s) => (
                    <button
                      key={s}
                      onClick={() => setDaySession(s)}
                      className={`flex-1 py-1.5 text-sm font-medium rounded transition ${
                        daySession === s ? 'bg-blue-600 text-white shadow-sm' : 'text-gray-600 hover:text-gray-800'
                      }`}
                    >
                      {s === 'MORNING' ? 'Morning (9:00 – 12:30)' : 'Afternoon (2:00 – 5:30)'}
                    </button>
                  ))}
                </div>
              </div>

              {/* Search within the selected session */}
              <div className="px-5 pt-4">
                <div className="relative">
                  <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-4.35-4.35M17 10a7 7 0 11-14 0 7 7 0 0114 0z" />
                  </svg>
                  <input
                    type="text"
                    value={daySearch}
                    onChange={(e) => setDaySearch(e.target.value)}
                    placeholder="Search patients by name or client ID..."
                    className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
                  />
                </div>
              </div>

              {/* Patient list */}
              <div className="p-5 overflow-y-auto flex-1">
                {dayLoading ? (
                  <div className="flex items-center justify-center py-8">
                    <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600"></div>
                  </div>
                ) : (
                  (() => {
                    const q = daySearch.trim().toLowerCase();
                    const sessionList = dayAppointments.filter(a => a.session === daySession);
                    const list = q
                      ? sessionList.filter(a =>
                          (a.patient_name || '').toLowerCase().includes(q) ||
                          (a.client_id || '').toLowerCase().includes(q))
                      : sessionList;
                    if (sessionList.length === 0) {
                      return <p className="text-gray-500 text-center py-8 text-sm">No patients booked for the {daySession === 'MORNING' ? 'morning' : 'afternoon'} session.</p>;
                    }
                    if (list.length === 0) {
                      return <p className="text-gray-500 text-center py-8 text-sm">No patients match your search.</p>;
                    }
                    return (
                      <div className="space-y-3">
                        {list.map((a) => (
                          <button
                            key={a.appointment_id}
                            onClick={() => navigate(`/doctor/patient/${a.patient_id}`)}
                            className="w-full text-left border border-gray-200 rounded-lg p-4 hover:border-blue-400 hover:shadow-md transition"
                          >
                            <div className="flex justify-between items-start">
                              <div>
                                <h3 className="font-semibold text-gray-800">{a.patient_name}</h3>
                                <p className="text-sm text-gray-600">ID: {a.client_id}</p>
                                <p className="text-sm text-gray-600 mt-1">{a.reason}</p>
                              </div>
                              <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${getStatusColor(a.consultation_status)}`}>
                                {a.consultation_status.replace(/_/g, ' ')}
                              </span>
                            </div>
                          </button>
                        ))}
                      </div>
                    );
                  })()
                )}
              </div>
            </div>
          </div>
        )}

        {/* Patient Details Modal */}
        {detailPatient && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="glass rounded-lg shadow-xl w-full max-w-sm p-6">
              <div className="flex justify-between items-center mb-4">
                <h2 className="text-lg font-semibold text-blue-800">Client Details</h2>
                <button onClick={() => setDetailPatient(null)} className="text-gray-400 hover:text-gray-600">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <div className="space-y-2 text-sm">
                {[
                  ['Full Name', detailPatient.full_name],
                  ['Client ID', detailPatient.client_id],
                  ['Email', detailPatient.email],
                  ['Phone', detailPatient.phone],
                  ['Date of Birth', detailPatient.date_of_birth ? new Date(detailPatient.date_of_birth).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }) : null],
                  ['Gender', detailPatient.gender],
                  ['City', detailPatient.city],
                  ['State', detailPatient.state],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-4 py-1 border-b border-gray-100 last:border-0">
                    <span className="text-gray-500 shrink-0">{label}</span>
                    <span className="font-medium text-gray-800 text-right">{value || '—'}</span>
                  </div>
                ))}
              </div>
              <button
                onClick={() => { setDetailPatient(null); navigate(`/doctor/patient/${detailPatient.id}`); }}
                className="mt-5 w-full bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg text-sm font-medium transition"
              >
                Open Patient Page
              </button>
            </div>
          </div>
        )}

        {/* Doctor Profile Modal */}
        {showProfileModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="glass rounded-lg shadow-xl w-full max-w-sm p-6">
              <div className="flex justify-between items-center mb-4">
                <h2 className="text-lg font-semibold text-blue-800">{profileEditing ? 'Edit Profile' : 'Profile'}</h2>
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
                <form onSubmit={handleProfileUpdate} className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
                    <input
                      type="text"
                      value={profileData.name || ''}
                      onChange={(e) => setProfileData({ ...profileData, name: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Qualifications</label>
                    <textarea
                      value={profileData.qualifications || ''}
                      onChange={(e) => setProfileData({ ...profileData, qualifications: e.target.value })}
                      rows={3}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Specialization</label>
                    <input
                      type="text"
                      value={profileData.specialization || ''}
                      onChange={(e) => setProfileData({ ...profileData, specialization: e.target.value })}
                      className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                    />
                  </div>
                  <div className="flex justify-end space-x-4 pt-2">
                    <button
                      type="button"
                      onClick={() => { setProfileEditing(false); openProfileModal(); }}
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
                <>
                  <div className="space-y-2 text-sm">
                    {[
                      ['Name', doctor?.name],
                      ['Qualifications', doctor?.qualifications],
                      ['Specialization', doctor?.specialization],
                      ['Email', user?.email],
                      ['Status', doctor?.status],
                    ].map(([label, value]) => (
                      <div key={label} className="flex justify-between gap-4 py-1 border-b border-gray-100 last:border-0">
                        <span className="text-gray-500 shrink-0">{label}</span>
                        <span className="font-medium text-gray-800 text-right">{value || '—'}</span>
                      </div>
                    ))}
                  </div>
                  <div className="flex justify-end mt-6">
                    <button
                      onClick={() => setShowProfileModal(false)}
                      className="text-sm bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded-none transition"
                    >
                      Close
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        {/* Floating Samhita AI chat - same pattern as the patient page.
            Kept mounted while minimized so the conversation is preserved. */}
        {!showAIChat && (
          <button
            onClick={() => setShowAIChat(true)}
            className="fixed bottom-6 right-6 z-50 flex items-center space-x-2 bg-teal-700 hover:bg-teal-800 text-white px-4 py-3 rounded-full shadow-lg transition"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
            </svg>
            <span className="text-sm font-medium">Samhita AI</span>
          </button>
        )}

        {showAIChat && chatMinimized && (
          <button
            onClick={() => setChatMinimized(false)}
            className="fixed bottom-6 right-6 z-50 bg-teal-700 hover:bg-teal-800 text-white px-4 py-2 rounded-full shadow-lg transition text-sm font-medium"
          >
            Samhita AI
          </button>
        )}

        {showAIChat && (
          <div className={`fixed bottom-6 right-6 z-50 w-[400px] max-w-[calc(100vw-3rem)] h-[600px] max-h-[calc(100vh-3rem)] ${chatMinimized ? 'hidden' : ''}`}>
            <AIChat
              onClose={() => { setShowAIChat(false); setChatMinimized(false); }}
              onMinimize={() => setChatMinimized(true)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

export default DoctorDashboard;
