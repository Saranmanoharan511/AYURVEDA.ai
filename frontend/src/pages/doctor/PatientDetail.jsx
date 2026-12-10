import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import apiClient from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import PageBackground from '../../components/PageBackground';
import IntakeForm from '../../components/IntakeForm';
import ConsultationRecords from '../../components/ConsultationRecords';
import AIChat from './AIChat';

function formatDate(dateString) {
  if (!dateString) return 'N/A';
  return new Date(dateString).toLocaleDateString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  });
}

function formatSession(session) {
  if (session === 'MORNING') return 'Morning Session (9:00 – 12:30)';
  if (session === 'AFTERNOON') return 'Afternoon Session (2:00 – 5:30)';
  return session || '';
}

function formatDuration(totalSeconds) {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m ${String(s).padStart(2, '0')}s`;
  return `${String(m).padStart(2, '0')}m ${String(s).padStart(2, '0')}s`;
}

function elapsedSeconds(startedAt) {
  return Math.max(0, Math.floor((Date.now() - new Date(startedAt).getTime()) / 1000));
}

function PatientDetail() {
  const { patientId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [patient, setPatient] = useState(null);
  const [consultations, setConsultations] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatMinimized, setChatMinimized] = useState(false);
  const [recordsRefreshKey, setRecordsRefreshKey] = useState(0);
  const timerRef = useRef(null);

  const selected = consultations.find(c => c.id === selectedId) || null;
  const isCompleted = (c) => ['CONSULTATION_COMPLETED', 'CONSULTATION_CLOSED'].includes(c?.consultation_status);
  const isInProgress = (c) => c?.started_at && !isCompleted(c);
  const canStart = (c) => c && !c.started_at && !isCompleted(c);
  const canEnd = (c) => c && isInProgress(c);

  useEffect(() => {
    fetchData();
  }, [patientId]);

  // Tick the timer while a consultation is in progress
  useEffect(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (selected && isInProgress(selected)) {
      setElapsed(elapsedSeconds(selected.started_at));
      timerRef.current = setInterval(() => {
        setElapsed(elapsedSeconds(selected.started_at));
      }, 1000);
    } else {
      setElapsed(0);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [selectedId, selected?.started_at, selected?.consultation_status]);

  const fetchData = async () => {
    try {
      setLoading(true);
      const response = await apiClient.get(`/api/v1/clinical/patients/${patientId}/consultations`);
      setPatient(response.data);
      setConsultations(response.data.consultations || []);
      // Auto-select the first in-progress consultation, else the latest
      const inProgress = (response.data.consultations || []).find(isInProgress);
      setSelectedId((inProgress || response.data.consultations?.[0])?.id || null);
    } catch (err) {
      setError('Failed to load patient details');
      console.error('Error fetching patient:', err);
    } finally {
      setLoading(false);
    }
  };

  // Quiet refresh after intake save - no full-page loading flicker
  const refreshData = async () => {
    try {
      const response = await apiClient.get(`/api/v1/clinical/patients/${patientId}/consultations`);
      setPatient(response.data);
      setConsultations(response.data.consultations || []);
      setRecordsRefreshKey(k => k + 1);
    } catch (err) {
      console.error('Error refreshing patient data:', err);
    }
  };

  const updateConsultation = async (consultationId, payload) => {
    setActionLoading(true);
    try {
      const response = await apiClient.put(`/api/v1/clinical/consultations/${consultationId}/status`, payload);
      setConsultations(prev => prev.map(c => c.id === consultationId ? { ...c, ...response.data } : c));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Action failed');
      console.error('Consultation action failed:', err);
    } finally {
      setActionLoading(false);
    }
  };

  const handleStart = () => {
    updateConsultation(selected.id, { started_at: new Date().toISOString() });
  };

  const handleEnd = () => {
    updateConsultation(selected.id, {
      consultation_status: 'CONSULTATION_COMPLETED',
      completed_at: new Date().toISOString(),
    });
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <PageBackground />
        <div className="text-blue-800">Loading...</div>
      </div>
    );
  }

  if (error || !patient) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <PageBackground />
        <div className="glass rounded-lg shadow-lg p-6 text-red-600">{error || 'Patient not found'}</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col">
      <PageBackground />
      <div className="container mx-auto px-4 py-8 flex-1 min-h-0 flex flex-col">
        {/* Header */}
        <div className="glass rounded-lg shadow-lg p-6 mb-6 shrink-0">
          <div className="flex justify-between items-center">
            <button
              onClick={() => navigate('/doctor/dashboard')}
              className="text-sm text-blue-600 hover:text-blue-800"
            >
              &larr; Back to Dashboard
            </button>
            <div className="text-right text-sm text-gray-600 space-y-0.5">
              <p className="text-lg font-bold text-blue-800">
                {patient.full_name}
                {patient.prakriti && patient.prakriti !== 'Not Assessed Yet' && (
                  <span className="text-sm font-medium text-gray-500"> ({patient.prakriti})</span>
                )}
              </p>
              <p>Client ID: <span className="font-medium text-gray-800">{patient.client_id}</span></p>
              {patient.email && <p>{patient.email}</p>}
              {patient.phone && <p>{patient.phone}</p>}
              {(patient.city || patient.state) && (
                <p>{[patient.city, patient.state].filter(Boolean).join(', ')}</p>
              )}
            </div>
          </div>
        </div>

        {/* Three vertical frames - equal height, each scrolls independently */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 flex-1 min-h-0">
          {/* Frame 1: Consultation list */}
          <div className="lg:col-span-3 glass rounded-lg shadow-lg p-6 flex flex-col min-h-0">
            <h2 className="text-lg font-semibold text-blue-800 mb-4 shrink-0">Consultations</h2>
            <div className="flex-1 overflow-y-auto min-h-0">
            {consultations.length === 0 ? (
              <p className="text-gray-500 text-sm">No consultations yet.</p>
            ) : (
              <div className="space-y-3">
                {consultations.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => setSelectedId(c.id)}
                    className={`w-full text-left border rounded-lg p-3 transition ${
                      selectedId === c.id
                        ? 'border-blue-500 bg-blue-50'
                        : 'border-gray-200 hover:border-blue-300'
                    }`}
                  >
                    <div className="flex justify-between items-start">
                      <div>
                        <p className="font-medium text-gray-800 text-sm">{c.reason}</p>
                        <p className="text-xs text-gray-500 mt-0.5">
                          {formatDate(c.created_at)}
                          {c.appointment?.scheduled_date && ` • ${formatDate(c.appointment.scheduled_date)}`}
                          {c.appointment?.session && ` • ${c.appointment.session === 'MORNING' ? 'Morning' : 'Afternoon'}`}
                        </p>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        isCompleted(c) ? 'bg-green-100 text-green-800'
                        : isInProgress(c) ? 'bg-blue-100 text-blue-800'
                        : 'bg-yellow-100 text-yellow-800'
                      }`}>
                        {c.consultation_status.replace(/_/g, ' ')}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            )}
            </div>
          </div>

          {/* Frame 2: Summary / Reports (completed consultations only) */}
          <div className="lg:col-span-4 glass rounded-lg shadow-lg p-6 flex flex-col min-h-0">
            <h2 className="text-lg font-semibold text-blue-800 mb-4 shrink-0">Consultation Records</h2>
            <div className="flex-1 overflow-y-auto min-h-0">
              {!selected ? (
                <p className="text-gray-500 text-sm">Select a consultation to view records.</p>
              ) : !isCompleted(selected) ? (
                <p className="text-gray-500 text-sm">Complete the consultation to view its summary and reports.</p>
              ) : (
                <ConsultationRecords consultation={selected} patientId={patientId} patient={patient} refreshKey={recordsRefreshKey} />
              )}
            </div>
          </div>

          {/* Frame 3: Consultation window */}
          <div className="lg:col-span-5 glass rounded-lg shadow-lg flex flex-col min-h-0">
            <div className="p-6 pb-4 border-b border-gray-100">
              <div className="flex justify-between items-center flex-wrap gap-y-2 mb-3">
                <h2 className="text-lg font-semibold text-blue-800">Consultation Window</h2>
                {selected && (
                  <div className="flex items-center gap-4">
                    {/* Timer */}
                    <div className="text-center">
                      {isCompleted(selected) ? (
                        <>
                          <p className="text-xs text-gray-500 uppercase tracking-wide">Duration</p>
                          <p className="text-xl font-mono font-bold leading-tight text-green-700">
                            {selected.started_at && selected.completed_at
                              ? formatDuration(Math.floor((new Date(selected.completed_at) - new Date(selected.started_at)) / 1000))
                              : '—'}
                          </p>
                        </>
                      ) : (
                        <>
                          <p className="text-xs text-gray-500 uppercase tracking-wide">Timer</p>
                          <p className={`text-xl font-mono font-bold leading-tight ${isInProgress(selected) ? 'text-blue-700' : 'text-gray-400'}`}>
                            {selected.started_at ? formatDuration(elapsed) : '—'}
                          </p>
                          {selected.started_at && (
                            <p className="text-xs text-gray-500">Since {new Date(selected.started_at).toLocaleTimeString()}</p>
                          )}
                        </>
                      )}
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={handleStart}
                        disabled={!canStart(selected) || actionLoading}
                        className={`px-4 py-1.5 rounded-lg text-sm font-medium transition ${
                          canStart(selected)
                            ? 'bg-blue-600 text-white hover:bg-blue-700'
                            : 'bg-gray-200 text-gray-400 cursor-not-allowed'
                        }`}
                      >
                        {selected.started_at ? 'Started' : 'Start Consultation'}
                      </button>
                      <button
                        onClick={handleEnd}
                        disabled={!canEnd(selected) || actionLoading}
                        className={`px-4 py-1.5 rounded-lg text-sm font-medium transition ${
                          canEnd(selected)
                            ? 'bg-green-600 text-white hover:bg-green-700'
                            : 'bg-gray-200 text-gray-400 cursor-not-allowed'
                        }`}
                      >
                        {isCompleted(selected) ? 'Completed' : 'End Consultation'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
              {!selected ? (
                <p className="text-gray-500 text-sm">Select a consultation from the list to begin.</p>
              ) : (
                <div>
                  <div className="bg-gray-50 rounded-lg p-4">
                    <p className="font-medium text-gray-800 text-sm">{selected.reason}</p>
                    {selected.description && (
                      <p className="text-xs text-gray-600 mt-1">{selected.description}</p>
                    )}
                    <div className="grid grid-cols-2 gap-2 mt-2 text-xs">
                      <div>
                        <p className="text-gray-500">Appointment</p>
                        <p className="text-gray-800">
                          {selected.appointment?.scheduled_date
                            ? `${formatDate(selected.appointment.scheduled_date)} — ${formatSession(selected.appointment.session)}`
                            : 'Not scheduled'}
                        </p>
                      </div>
                      <div>
                        <p className="text-gray-500">Status</p>
                        <p className="text-gray-800">{selected.consultation_status.replace(/_/g, ' ')}</p>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Scrollable intake area */}
            {selected && (
              <div className="flex-1 overflow-y-auto min-h-0 p-6">
                <IntakeForm
                  key={selected.id}
                  consultation={selected}
                  patientPrakriti={patient.prakriti}
                  onSaved={refreshData}
                />
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Floating Samhita AI chat - scoped to this patient & selected consultation */}
      {!chatOpen && (
        <button
          onClick={() => setChatOpen(true)}
          className="fixed bottom-6 right-6 z-50 flex items-center space-x-2 bg-teal-700 hover:bg-teal-800 text-white px-4 py-3 rounded-full shadow-lg transition"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
          </svg>
          <span className="text-sm font-medium">Samhita AI</span>
        </button>
      )}

      {chatOpen && chatMinimized && (
        <button
          onClick={() => setChatMinimized(false)}
          className="fixed bottom-6 right-6 z-50 bg-teal-700 hover:bg-teal-800 text-white px-4 py-2 rounded-full shadow-lg transition text-sm font-medium"
        >
          Samhita AI
        </button>
      )}

      {chatOpen && !chatMinimized && (
        <div className="fixed bottom-6 right-6 z-50 w-[400px] max-w-[calc(100vw-3rem)] h-[600px] max-h-[calc(100vh-3rem)]">
          <AIChat
            patientId={patient.id}
            consultationId={selected?.id || null}
            onClose={() => { setChatOpen(false); setChatMinimized(false); }}
            onMinimize={() => setChatMinimized(true)}
          />
        </div>
      )}
    </div>
  );
}

export default PatientDetail;
