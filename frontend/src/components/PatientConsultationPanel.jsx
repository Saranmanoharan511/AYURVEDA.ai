import { useState, useEffect } from 'react';
import apiClient from '../services/api';
import { SummaryView } from './ConsultationRecords';

const isCompleted = (c) => ['CONSULTATION_COMPLETED', 'CONSULTATION_CLOSED'].includes(c?.consultation_status);

function formatDate(dateString) {
  if (!dateString) return 'N/A';
  return new Date(dateString).toLocaleDateString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  });
}

function getStatusColor(status) {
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
}

function PatientConsultationPanel({ consultation, patient, onClose }) {
  const [activeTab, setActiveTab] = useState('summary');
  const [reports, setReports] = useState([]);
  const [prescriptionDocs, setPrescriptionDocs] = useState([]);
  const [loadingDocs, setLoadingDocs] = useState(false);

  const completed = isCompleted(consultation);

  useEffect(() => {
    // Prefetch documents as soon as a completed consultation is selected so the
    // Reports tab renders instantly when clicked
    if (!consultation?.id || !completed) return;
    setLoadingDocs(true);
    Promise.all([
      apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/reports`),
      apiClient.get(`/api/v1/clinical/consultations/${consultation.id}/prescription-documents`)
    ])
      .then(([reportsRes, rxDocsRes]) => {
        setReports(reportsRes.data || []);
        setPrescriptionDocs(rxDocsRes.data || []);
      })
      .catch(err => console.error('Error fetching consultation documents:', err))
      .finally(() => setLoadingDocs(false));
  }, [consultation?.id, completed]);

  const appointment = consultation?.appointment;

  return (
    <div className="w-full lg:w-[30%] lg:min-w-[320px] h-[70vh] lg:h-full glass border-t lg:border-t-0 lg:border-l border-gray-200 flex flex-col">
      {/* Header */}
      <div className="px-4 py-3 border-b border-gray-200 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-base font-bold text-teal-800 truncate">
            {patient?.full_name || consultation?.patient?.full_name || 'Patient'}
          </h2>
          <p className="text-xs text-gray-500">
            Client ID: {patient?.client_id || consultation?.patient?.client_id || 'N/A'}
          </p>
        </div>
        <button
          onClick={onClose}
          className="text-gray-400 hover:text-gray-700 shrink-0"
          aria-label="Close panel"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* Consultation info */}
      <div className="px-4 py-3 border-b border-gray-200 space-y-2">
        <div className="flex justify-between items-start gap-2">
          <div className="min-w-0">
            <p className="text-xs text-gray-500">Reason</p>
            <p className="text-sm font-medium text-gray-800">{consultation?.reason || 'N/A'}</p>
          </div>
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium shrink-0 ${getStatusColor(consultation?.consultation_status)}`}>
            {(consultation?.consultation_status || '').replace(/_/g, ' ')}
          </span>
        </div>
        {consultation?.description && (
          <div>
            <p className="text-xs text-gray-500">Description</p>
            <p className="text-sm text-gray-700">{consultation.description}</p>
          </div>
        )}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <p className="text-xs text-gray-500">Appointment Date</p>
            <p className="text-sm font-medium text-gray-800">{formatDate(appointment?.scheduled_date)}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500">Session</p>
            <p className="text-sm font-medium text-gray-800">
              {appointment?.session === 'MORNING' ? 'Morning' : appointment?.session === 'AFTERNOON' ? 'Afternoon' : 'N/A'}
            </p>
          </div>
        </div>
      </div>

      {/* Tabs — only for completed consultations */}
      {completed ? (
        <>
          <div className="flex border-b border-gray-200">
            {['summary', 'reports'].map(tab => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`flex-1 px-3 py-2 text-sm font-medium transition ${
                  activeTab === tab
                    ? 'text-teal-700 border-b-2 border-teal-600'
                    : 'text-gray-500 hover:text-gray-700'
                }`}
              >
                {tab === 'summary' ? 'Consultation Summary' : 'Reports'}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            {activeTab === 'summary' ? (
              <SummaryView consultation={consultation} />
            ) : loadingDocs ? (
              <p className="text-gray-500 text-sm text-center py-8">Loading documents...</p>
            ) : (
              <div className="space-y-3">
                {reports.length === 0 && prescriptionDocs.length === 0 ? (
                  <p className="text-gray-500 text-sm text-center py-8">No reports available yet.</p>
                ) : (
                  <>
                    {reports.map(report => (
                      <div key={report.id} className="border border-gray-200 rounded p-3 flex justify-between items-center gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-gray-800 truncate">{report.original_filename}</p>
                          <p className="text-xs text-gray-500">{report.report_type?.replace(/_/g, ' ')}</p>
                        </div>
                        {report.download_url && (
                          <a
                            href={report.download_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="shrink-0 text-xs bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded transition"
                          >
                            Download
                          </a>
                        )}
                      </div>
                    ))}
                    {prescriptionDocs.map(doc => (
                      <div key={doc.id} className="border border-gray-200 rounded p-3 flex justify-between items-center gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-gray-800 truncate">{doc.original_filename}</p>
                          <p className="text-xs text-gray-500">Prescription</p>
                        </div>
                        {doc.download_url && (
                          <a
                            href={doc.download_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="shrink-0 text-xs bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 rounded transition"
                          >
                            Download
                          </a>
                        )}
                      </div>
                    ))}
                  </>
                )}
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="flex-1 flex items-center justify-center p-6">
          <p className="text-sm text-gray-500 text-center">
            This consultation is not completed yet. Summary and reports will be available once it is completed.
          </p>
        </div>
      )}
    </div>
  );
}

export default PatientConsultationPanel;
